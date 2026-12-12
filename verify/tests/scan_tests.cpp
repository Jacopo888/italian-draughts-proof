// Unit tests of the consistency scan (docs/SCANSIONE.md 7, SCANSIONE_VELOCE.md).
//
//   verify_scan_tests              synthetic tests (abstract graphs, fake tables,
//                                  functions of the fast engine against the generator)
//   verify_scan_tests db           the real 2-piece slices; needs DAMA_EGDB_DIR, else exit 77
//   verify_scan_tests motori       fast engine == reference engine, report for report, on
//                                  every slice of 2..4 pieces and some of 5; thread counts;
//                                  needs DAMA_EGDB_DIR (DAMA_SCAN_TEST_THREADS, default 3)
//   verify_scan_tests rapporti     fast engine == the stored reports (DAMA_SCAN_REPORTS) of
//                                  every slice of 2..5 pieces and the slices listed in
//                                  DAMA_SCAN_REPORTS_EXTRA (default four of 6 pieces);
//                                  DAMA_SCAN_REPORTS_ONLY=1: the listed ones only
#include "dama_verify/kingsrow2.hpp"
#include "dama_verify/scan.hpp"
#include "dama_verify/scan_fast.hpp"
#include "dama_verify/scan_solver.hpp"

#include "egdb_raw/fast.hpp"
#include "egdb_raw/format.hpp"

#include <algorithm>
#include <bit>
#include <chrono>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <map>
#include <memory>
#include <random>
#include <set>
#include <sys/wait.h>
#include <sstream>
#include <string>
#include <vector>

using namespace dv;
using namespace dv::scan;

namespace {

int g_failures = 0;
#define CHECK(cond)                                                                    \
    do {                                                                               \
        if (!(cond)) {                                                                 \
            ++g_failures;                                                              \
            std::cerr << __FILE__ << ":" << __LINE__ << ": CHECK failed: " #cond "\n"; \
        }                                                                              \
    } while (0)

// A slice report without the fields that SCANSIONE.md 5.1 declares
// statistics or identity of the run (eseguibile, thread, secondi,
// espansioni_*) and without the final hash, which covers them.
std::string strip_statistics(const std::string& report) {
    std::istringstream in(report);
    std::string line, out;
    while (std::getline(in, line)) {
        const std::string key = line.substr(0, line.find(' '));
        if (key == "eseguibile" || key == "thread" || key == "secondi" || key == "espansioni_normativa" ||
            key == "espansioni_alternativa" || key == "impronta") {
            continue;
        }
        out += line + "\n";
    }
    return out;
}

std::string comparable_report(const SliceResult& r) {
    ReportIdentity id;
    id.tool = kToolVersion;
    id.executable = "-";
    id.rules = "-";
    id.db = "-";
    id.db_restricted = "-";
    return strip_statistics(format_report(r, id));
}

// The same for a derived report (SCANSIONE 1.7): without its line "origine",
// which must be there.
std::string comparable_derived(const SliceResult& r) {
    if (r.origin.empty()) return "(manca la riga origine)";
    SliceResult x = r;
    x.origin.clear();
    return comparable_report(x);
}

// ------------------------------------------------------------ abstract graphs
struct GraphRun {
    std::map<std::string, LeafCheck> leaves;  // per valid leaf
    bool failed = false;
    std::string failure;
    int violations(int x) const {
        int n = 0;
        for (const auto& [id, c] : leaves) n += c.violation[x] ? 1 : 0;
        return n;
    }
    int mismatches() const {
        int n = 0;
        for (const auto& [id, c] : leaves) n += c.mismatch ? 1 : 0;
        return n;
    }
};

// Runs the per-position check on every valid leaf of the graph (format of
// CERTIFICATI 5.2), with the abstract instance as Instance: once with
// scan_core (Expander, check_leaf) and once with Solver<G> of the fast engine
// (scan_solver.hpp); the two runs must give the same answers.
GraphRun run_graph_with(const std::string& text, std::size_t max_nodes, bool solver) {
    GraphRun r;
    auto inst = cert::parse_graph(text);
    std::vector<std::string> ids;
    std::istringstream in(text);
    std::string line;
    while (std::getline(in, line)) {
        std::istringstream ls(line);
        std::string w, id;
        if (ls >> w >> id && w == "nodo") ids.push_back(id);
    }
    DirectClassifier cls(*inst, 1000);
    HashMemo memo(1000);
    Expander exp(*inst, cls, memo, max_nodes);
    fast::InstanceGraph graph(*inst, cls, memo);
    Solver<fast::InstanceGraph> sol(graph, max_nodes);
    std::vector<NodeKey> succ;
    try {
        for (const auto& id : ids) {
            const Cls c = cls.get(id);
            if (c.kind != Kind::Foglia) continue;
            r.leaves[id] = solver ? sol.check_leaf(id, c.value) : check_leaf(*inst, cls, exp, id, c.value, succ);
        }
    } catch (const ScanFailure& e) {
        r.failed = true;
        r.failure = e.what();
    }
    return r;
}

int g_graph_disagreements = 0;

GraphRun run_graph(const std::string& text, std::size_t max_nodes = 1000) {
    const GraphRun a = run_graph_with(text, max_nodes, false);
    const GraphRun b = run_graph_with(text, max_nodes, true);
    bool same = a.failed == b.failed && a.failure == b.failure && a.leaves.size() == b.leaves.size();
    for (const auto& [id, c] : a.leaves) {
        const auto it = b.leaves.find(id);
        if (it == b.leaves.end()) {
            same = false;
            continue;
        }
        const LeafCheck& d = it->second;
        same = same && c.label_nl[0] == d.label_nl[0] && c.label_nl[1] == d.label_nl[1] && c.violation[0] == d.violation[0] &&
               c.violation[1] == d.violation[1] && c.recomputed == d.recomputed && c.mismatch == d.mismatch;
    }
    if (!same) ++g_graph_disagreements;
    CHECK(same);
    return a;
}

void test_graphs() {
    // Consistent labels: accepted, no mismatch.
    {
        const GraphRun r = run_graph("GRAFO 1\nnodo a W -> b\nnodo b B -> c\nnodo c W ->\ndb a S\ndb b V\nfine\n");
        CHECK(!r.failed);
        CHECK(r.leaves.size() == 2);
        CHECK(r.violations(0) == 0 && r.violations(1) == 0 && r.mismatches() == 0);
    }
    // G10: lying label. v is labelled P ("W does not lose", B to move), but
    // its only move reaches w, where White has no moves. Safety violation for
    // X = W at v; diagnostic mismatch (recomputed V for Black).
    {
        const GraphRun r = run_graph("GRAFO 1\nnodo u W -> v\nnodo v B -> w\nnodo w W ->\ndb v P\nfine\n");
        CHECK(!r.failed);
        CHECK(r.leaves.count("v") == 1);
        const LeafCheck& c = r.leaves.at("v");
        CHECK(c.label_nl[0] && c.label_nl[1]);
        CHECK(c.violation[0] && !c.violation[1]);
        CHECK(c.mismatch && c.recomputed == Value::V);
    }
    // Cycle among NON-leaf positions with a losing exit (G03 behind a leaf):
    // r (leaf, P) -> a -> b -> {a, l}, l = White without moves. The cycle a-b
    // looks closed for White but Black leaves it to l: NL_W(a) is false.
    {
        const GraphRun r = run_graph(
            "GRAFO 1\nnodo r B -> a\nnodo a W -> b\nnodo b B -> a l\nnodo l W ->\ndb r P\nfine\n");
        CHECK(!r.failed);
        const LeafCheck& c = r.leaves.at("r");
        CHECK(c.violation[0] && !c.violation[1]);
        CHECK(c.mismatch && c.recomputed == Value::V);
    }
    // The same cycle without the exit: a draw by infinite play. The greatest
    // fixed point keeps {a, b} for both players: no violation, no mismatch
    // (a least fixed point would wrongly reject r).
    {
        const GraphRun r = run_graph("GRAFO 1\nnodo r B -> a\nnodo a W -> b\nnodo b B -> a\ndb r P\nfine\n");
        CHECK(!r.failed);
        const LeafCheck& c = r.leaves.at("r");
        CHECK(!c.violation[0] && !c.violation[1] && !c.mismatch);
    }
    // G04: a win/loss pair that is really a draw (p W -> q, q B -> p, p
    // labelled S, q labelled V). Locally consistent: NOT a safety violation and
    // not even a diagnostic mismatch. SCANSIONE.md 2.5 explains why this is fine.
    {
        const GraphRun r = run_graph("GRAFO 1\nnodo p W -> q\nnodo q B -> p\ndb p S\ndb q V\nfine\n");
        CHECK(!r.failed);
        CHECK(r.leaves.size() == 2);
        CHECK(r.violations(0) == 0 && r.violations(1) == 0 && r.mismatches() == 0);
        CHECK(!r.leaves.at("p").label_nl[0] && r.leaves.at("p").label_nl[1]);  // only "Black does not lose"
        CHECK(!r.leaves.at("q").label_nl[0] && r.leaves.at("q").label_nl[1]);
    }
    // Leaf -> non-leaf -> leaf: the frontier label is read from the database.
    {
        const GraphRun r = run_graph(
            "GRAFO 1\nnodo r W -> a\nnodo a B -> f\nnodo f W -> g\nnodo g B ->\ndb r V\ndb f V\nfine\n");
        CHECK(!r.failed);
        CHECK(r.violations(0) == 0 && r.violations(1) == 0 && r.mismatches() == 0);
    }
    // A lie at the frontier propagates through the non-leaf node: f is
    // labelled S (White to move loses) although White wins; then r (V) is a
    // safety violation for X = W, while f itself is consistent with nothing
    // checked against it (f claims "Black does not lose": Black, not to move,
    // needs every move of White in NL_B, and g (Black without moves) is not).
    {
        const GraphRun r = run_graph(
            "GRAFO 1\nnodo r W -> a\nnodo a B -> f\nnodo f W -> g\nnodo g B ->\ndb r V\ndb f S\nfine\n");
        CHECK(!r.failed);
        CHECK(r.leaves.at("r").violation[0]);
        CHECK(r.leaves.at("f").violation[1]);
    }
    // Self-loop on a non-leaf node (abstract only): infinite play, draw.
    {
        const GraphRun r = run_graph("GRAFO 1\nnodo r B -> a\nnodo a W -> a\ndb r P\nfine\n");
        CHECK(!r.failed);
        CHECK(!r.leaves.at("r").violation[0] && !r.leaves.at("r").violation[1] && !r.leaves.at("r").mismatch);
    }
    // Non-alternating sides, two leaves sharing a non-leaf (memo reuse).
    {
        const GraphRun r = run_graph(
            "GRAFO 1\nnodo r1 W -> m\nnodo r2 B -> m\nnodo m W -> m2 z\nnodo m2 W -> m\nnodo z B ->\n"
            "db r1 V\ndb r2 S\nfine\n");
        CHECK(!r.failed);
        CHECK(r.violations(0) == 0 && r.violations(1) == 0 && r.mismatches() == 0);
    }
    // Hard bound on the expansion: a chain of 20 non-leaf nodes, limit 5.
    {
        std::string g = "GRAFO 1\nnodo r W -> n0\n";
        for (int i = 0; i < 20; ++i) {
            g += "nodo n" + std::to_string(i) + (i % 2 == 0 ? " B" : " W") + " -> n" + std::to_string(i + 1) + "\n";
        }
        g += "nodo n20 B ->\ndb r V\nfine\n";
        const GraphRun r = run_graph(g, 5);
        CHECK(r.failed);
        CHECK(r.failure.find("limite") != std::string::npos);
        const GraphRun ok = run_graph(g, 100);
        CHECK(!ok.failed && ok.mismatches() == 0 && ok.violations(0) == 0);
    }
}

// A shared memo can receive the root of an expansion from another thread
// between the first lookup and the construction of the graph (a bug found by
// the 8-thread run: the root became a terminal and was returned as "lost for
// both"). This memo misses the first lookup of every key and hits afterwards.
class LateMemo final : public SolvedMemo {
public:
    explicit LateMemo(std::map<NodeKey, std::uint8_t> truth) : truth_(std::move(truth)) {}
    bool find(const NodeKey& key, std::uint8_t& b) override {
        if (seen_.insert(key).second) return false;
        auto it = truth_.find(key);
        if (it == truth_.end()) return false;
        b = it->second;
        return true;
    }
    void put(const NodeKey&, std::uint8_t) override {}

private:
    std::map<NodeKey, std::uint8_t> truth_;
    std::set<NodeKey> seen_;
};

void test_memo_race() {
    const std::string text = "GRAFO 1\nnodo r B -> a\nnodo a W -> b\nnodo b B -> a\ndb r P\nfine\n";
    auto inst = cert::parse_graph(text);
    DirectClassifier cls(*inst, 100);
    HashMemo plain(100);
    Expander e1(*inst, cls, plain, 100);
    const Solved a = e1.solve("a");
    CHECK(a.nl_w && a.nl_b && a.value == Value::P);
    LateMemo late({{"a", encode_solved(a)}, {"b", encode_solved(e1.solve("b"))}});
    Expander e2(*inst, cls, late, 100);
    const Solved a2 = e2.solve("a");
    CHECK(a2.nl_w == a.nl_w && a2.nl_b == a.nl_b && a2.value == a.value);
    // The same race on Solver<G> (scan_solver.hpp).
    LateMemo late2({{"a", encode_solved(a)}, {"b", encode_solved(e1.solve("b"))}});
    fast::InstanceGraph graph(*inst, cls, late2);
    Solver<fast::InstanceGraph> sol(graph, 100);
    const Solved a3 = sol.solve("a");
    CHECK(a3.nl_w == a.nl_w && a3.nl_b == a.nl_b && a3.value == a.value);
}

// ------------------------------------------------------------ placements
void test_placement() {
    const std::vector<Material> ms = {{1, 0, 1, 0}, {1, 0, 0, 1}, {0, 1, 1, 0}, {0, 1, 0, 1}, {1, 1, 1, 0},
                                      {0, 2, 1, 0}, {2, 0, 0, 1}, {1, 1, 1, 1}, {0, 1, 2, 1}, {2, 0, 2, 0}};
    for (const Material& m : ms) {
        Placement pl(m);
        const int n = m.pieces();
        int sq[32];
        pl.unrank_combo(0, sq);
        std::uint64_t idx = 0, valid[2] = {0, 0}, bad = 0;
        std::uint64_t c = 0;
        do {
            int sq2[32];
            pl.unrank_combo(c, sq2);
            for (int i = 0; i < n; ++i) bad += sq2[i] != sq[i] ? 1 : 0;
            std::vector<Piece> w = pl.first_word();
            do {
                Position p;
                for (int i = 0; i < n; ++i) p.board[static_cast<std::size_t>(sq[i] - 1)] = w[static_cast<std::size_t>(i)];
                for (int s = 0; s < 2; ++s) {
                    p.to_move = s == 0 ? Side::White : Side::Black;
                    if (pl.rank(p) != idx) ++bad;
                    if (validate(p)) {
                        ++valid[s];
                        const NodeKey k = cert::encode_key(p);
                        auto u32 = [&](std::size_t at) {
                            auto b = [&](std::size_t i) { return std::uint32_t{static_cast<unsigned char>(k[i])}; };
                            return (b(at) << 24) | (b(at + 1) << 16) | (b(at + 2) << 8) | b(at + 3);
                        };
                        if (pl.rank_masks(u32(1), u32(5), u32(9)) != idx) ++bad;
                    }
                }
                ++idx;
            } while (std::next_permutation(w.begin(), w.end()));
            ++c;
        } while (Placement::next_combo(sq, n));
        CHECK(bad == 0);
        CHECK(c == pl.combos());
        CHECK(idx == pl.size());
        for (int s = 0; s < 2; ++s) {
            const egdb_raw::Material em{m.bm, m.bk, m.wm, m.wk};
            egdb_raw::Color out;
            const auto nm = egdb_raw::format::normalized_material(em, s == 0 ? egdb_raw::Color::White : egdb_raw::Color::Black, &out);
            CHECK(valid[s] == egdb_raw::format::slice_size(nm));
        }
    }
    CHECK(slices_with(2).size() == 4);
    CHECK(slices_with(6).size() == 70);
}

// ------------------------------------------------------------ fast engine: functions on masks
// Every new function of scan_fast.cpp against the reference it replaces, on
// every position (both sides to move) of every slice with 2..4 pieces and on
// random positions with 2..12 pieces (any material, 0..12 pieces per side).
struct PrimitiveCounts {
    std::uint64_t positions = 0, differences = 0;
};

std::map<NodeKey, Value> exact_two_pieces();
std::string table_for(const std::map<NodeKey, Value>& values, const NodeKey* lie, Value lie_value);

void compare_primitives(const Position& pos, const fast::Values& values, Instance& dama, PrimitiveCounts& out) {
    static thread_local Generator gen;
    static thread_local std::vector<Position> ref;
    static thread_local std::vector<CaptureSequence> seqs;
    static thread_local std::vector<fast::Bits> mine;
    static thread_local std::vector<NodeKey> succ;
    const fast::Bits p = fast::from_position(pos);
    std::uint64_t bad = 0;
    // conversions
    bad += fast::to_position(p) == pos ? 0 : 1;
    bad += fast::to_key(p) == cert::encode_key(pos) ? 0 : 1;
    bad += fast::from_key(cert::encode_key(pos)) == p ? 0 : 1;
    bad += fast::valid(p) == validate(pos) ? 0 : 1;
    if (!validate(pos)) {
        out.differences += bad;
        return;
    }
    // has_capture == complete_capture_sequences not empty, for both sides
    for (int s = 0; s < 2; ++s) {
        Position q = pos;
        q.to_move = s == 0 ? Side::White : Side::Black;
        complete_capture_sequences(q, seqs);
        bad += has_capture(p, s) == !seqs.empty() ? 0 : 1;
    }
    // successors on masks == Generator::successors (as sets)
    gen.successors(pos, ref);
    std::vector<std::uint64_t> a, b;
    std::uint64_t c = 0;
    for (const Position& q : ref) {
        bad += fast::code57(fast::from_position(q), c) ? 0 : 1;
        a.push_back(c);
    }
    static thread_local std::unique_ptr<fast::SharedSolved> memo = std::make_unique<fast::SharedSolved>(1024);
    fast::DamaGraph graph(values, *memo);
    graph.successors(p, mine);
    for (const fast::Bits& q : mine) {
        bad += fast::code57(q, c) ? 0 : 1;
        b.push_back(c);
    }
    std::sort(a.begin(), a.end());
    std::sort(b.begin(), b.end());
    bad += a == b && std::adjacent_find(b.begin(), b.end()) == b.end() ? 0 : 1;
    // Without a capture the successors are the quiet moves: has_quiet == successors not empty.
    if (!has_capture(p, p.side)) bad += has_quiet_move(p) == !ref.empty() ? 0 : 1;
    // classify on masks == scan::classify through the checker's DamaInstance
    const Cls x = fast::classify(p, values);
    const Cls y = classify(dama, cert::encode_key(pos), succ);
    bad += encode(x) == encode(y) ? 0 : 1;
    // code57 is exact: decode it back
    if (fast::code57(p, c)) {
        fast::Bits d;
        d.side = static_cast<int>((c >> 56) & 1u);
        const auto occ = static_cast<std::uint32_t>(c);
        int i = 0;
        for (std::uint32_t x2 = occ; x2 != 0; x2 &= x2 - 1, ++i) {
            const std::uint32_t bit = x2 & (0u - x2);
            const unsigned kind = static_cast<unsigned>((c >> (32 + 2 * i)) & 3u);
            ((kind & 2u) ? d.b : d.w) |= bit;
            if (kind & 1u) d.k |= bit;
        }
        bad += d == p ? 0 : 1;
    }
    ++out.positions;
    out.differences += bad;
    if (bad != 0 && out.differences <= 5) std::cerr << "funzioni su maschere: differenza in " << to_fen(pos) << "\n";
}

void test_fast_primitives() {
    // A fake table covering 1 piece per side, leaves of 2 pieces with their exact values:
    // classify meets all its cases (no moves, captures, not covered, unknown, leaves).
    const std::map<NodeKey, Value> exact = exact_two_pieces();
    auto reader = cert::parse_fake_table(table_for(exact, nullptr, Value::P));
    auto values = fast::values_from_reader(*reader);
    auto dama = cert::make_dama_instance(share_reader(*reader));
    PrimitiveCounts all;
    std::uint64_t ranks = 0, rank_bad = 0;
    for (int n = 2; n <= 4; ++n) {
        for (const Material& m : slices_with(n)) {
            Placement pl(m);
            const fast::MenKings mk(m);
            std::vector<char> seen(mk.size(), 0);
            int sq[32];
            pl.unrank_combo(0, sq);
            std::uint64_t idx = 0;
            do {
                std::vector<Piece> w = pl.first_word();
                do {
                    Position p;
                    for (int i = 0; i < n; ++i) p.board[static_cast<std::size_t>(sq[i] - 1)] = w[static_cast<std::size_t>(i)];
                    const fast::Bits b = fast::from_position(p);
                    ++ranks;
                    // SCANSIONE 4.2: the own index and the index by men are bijections onto [0, size).
                    const std::uint64_t i2 = mk.index(b);
                    rank_bad += pl.rank_masks(b.w, b.b, b.k) == idx && i2 < mk.size() && !seen[i2] ? 0 : 1;
                    if (i2 < mk.size()) seen[i2] = 1;
                    for (int s = 0; s < 2; ++s) {
                        p.to_move = s == 0 ? Side::White : Side::Black;
                        compare_primitives(p, *values, *dama, all);
                    }
                    ++idx;
                } while (std::next_permutation(w.begin(), w.end()));
            } while (Placement::next_combo(sq, n));
            rank_bad += idx == mk.size() && std::count(seen.begin(), seen.end(), 1) == static_cast<long>(mk.size()) ? 0 : 1;
        }
    }
    // Random positions, 2..12 pieces, kings and men anywhere they may stand.
    std::mt19937_64 rng(2026);
    std::uint64_t random = 0;
    for (int i = 0; i < 300000; ++i) {
        Position p;
        const int pieces = 2 + static_cast<int>(rng() % 11);
        for (int k = 0; k < pieces; ++k) {
            const int s = 1 + static_cast<int>(rng() % 32);
            Piece q = static_cast<Piece>(1 + rng() % 4);
            if (q == Piece::WhiteMan && s <= 4) q = Piece::WhiteKing;
            if (q == Piece::BlackMan && s >= 29) q = Piece::BlackKing;
            p.board[static_cast<std::size_t>(s - 1)] = q;
        }
        p.to_move = (rng() & 1) ? Side::White : Side::Black;
        compare_primitives(p, *values, *dama, all);
        ++random;
        // and MenKings on the material of this position: in range, and men() / kings() give it back
        const fast::Bits b = fast::from_position(p);
        const Material m{std::popcount(b.w & ~b.k), std::popcount(b.w & b.k), std::popcount(b.b & ~b.k), std::popcount(b.b & b.k)};
        const fast::MenKings mk(m);
        const std::uint64_t i2 = mk.index(b);
        fast::Bits back;
        if (i2 < mk.size()) {
            mk.men(i2 / mk.king_count(), back.w, back.b);
            int rel[12], col[12], fs[32], f = 0;
            for (std::uint32_t x = ~(back.w | back.b); x != 0; x &= x - 1) fs[f++] = std::countr_zero(x);
            mk.kings(i2 % mk.king_count(), rel, col);
            for (int i = 0; i < mk.king_pieces(); ++i) {
                (col[i] == 0 ? back.w : back.b) |= std::uint32_t{1} << fs[rel[i]];
                back.k |= std::uint32_t{1} << fs[rel[i]];
            }
            back.side = b.side;
        }
        rank_bad += i2 < mk.size() && back == b ? 0 : 1;
        if (!(i2 < mk.size() && back == b) && rank_bad < 4)
            std::cerr << "indice per pedine: " << to_fen(p) << " " << i2 << " / " << mk.size() << " -> " << to_fen(to_position(back)) << "\n";
        ++ranks;
    }
    std::cout << "fast primitives: " << all.positions << " positions (" << random << " random), " << all.differences
              << " differences; own index: " << ranks << " placements, " << rank_bad << " differences\n";
    CHECK(all.positions > 12000000);
    CHECK(all.differences == 0);
    CHECK(rank_bad == 0);
}

// The two memories of solved nodes of the fast engine: what is put is found,
// exactly, for every position of a slice; WindowSolved refuses another
// material and a result that breaks the duality NL_X = not(attractor of Y).
void test_fast_memos() {
    const Material m{1, 1, 1, 0};
    const fast::MenKings mkm(m);
    fast::WindowSolved slice(mkm, 0, mkm.size());
    fast::SharedSolved shared(1 << 20);
    Placement pl(m);
    std::map<NodeKey, std::uint8_t> truth;
    std::mt19937_64 rng(5);
    int sq[32];
    pl.unrank_combo(0, sq);
    std::uint64_t bad = 0, n = 0;
    do {
        std::vector<Piece> w = pl.first_word();
        do {
            Position p;
            for (int i = 0; i < 3; ++i) p.board[static_cast<std::size_t>(sq[i] - 1)] = w[static_cast<std::size_t>(i)];
            for (int s = 0; s < 2; ++s) {
                p.to_move = s == 0 ? Side::White : Side::Black;
                if (!validate(p)) continue;
                const fast::Bits b = fast::from_position(p);
                // A result that satisfies the duality, for this side to move.
                const auto v = static_cast<Value>(rng() % 3);
                Solved x;
                x.value = v;
                x.nl_w = s == 0 ? v != Value::S : v != Value::V;
                x.nl_b = s == 1 ? v != Value::S : v != Value::V;
                const std::uint8_t byte = encode_solved(x);
                std::uint8_t got = 0;
                bad += slice.find(b, got) == 0 ? 0 : 1;  // not solved yet
                bad += slice.put(b, byte) ? 0 : 1;
                shared.put(b, byte);
                truth[cert::encode_key(p)] = byte;
                ++n;
            }
        } while (std::next_permutation(w.begin(), w.end()));
    } while (Placement::next_combo(sq, 3));
    std::uint64_t shared_found = 0;
    for (const auto& [k, byte] : truth) {
        const fast::Bits b = fast::from_key(k);
        std::uint8_t got = 0;
        bad += slice.find(b, got) == 1 && got == byte ? 0 : 1;
        if (shared.find(b, got)) {
            ++shared_found;
            bad += got == byte ? 0 : 1;  // the shared table may forget, never answer wrongly
        }
    }
    // Another material: not the slice's business.
    Position other;
    CHECK(parse_fen("W:W20,21:B5", other));
    std::uint8_t got = 0;
    CHECK(slice.find(fast::from_position(other), got) == -1);
    CHECK(!slice.put(fast::from_position(other), 0x80));
    // A byte that breaks the duality is refused.
    Position mine;
    CHECK(parse_fen("W:W20,K21:B5", mine));
    bool refused = false;
    try {
        Solved x;
        x.value = Value::V;
        x.nl_w = true;
        x.nl_b = true;  // White to move wins: Black cannot "not lose"
        slice.put(fast::from_position(mine), encode_solved(x));
    } catch (const ScanFailure&) {
        refused = true;
    }
    CHECK(refused);
    std::cout << "memorie del motore veloce: " << n << " nodi, " << shared_found << " ritrovati nella tabella condivisa, " << bad
              << " errori\n";
    CHECK(bad == 0);
    CHECK(shared_found > n / 2);

    // SliceClassified: the first answer is classify(), the stored one (second and
    // third read) is the same, for every position of 2-piece and 3-piece slices;
    // with a fake table that produces every kind of answer.
    const std::map<NodeKey, Value> exact = exact_two_pieces();
    auto reader = cert::parse_fake_table(table_for(exact, nullptr, Value::P));
    auto values = fast::values_from_reader(*reader);
    std::uint64_t checked = 0, wrong = 0;
    for (int pieces = 2; pieces <= 3; ++pieces) {
        for (const Material& mm : slices_with(pieces)) {
            const fast::MenKings mk(mm);
            // a window in the middle of the slice: the positions outside it are classified, not stored
            fast::WindowClassified table(mk, mk.size() / 3, mk.size() - mk.size() / 4);
            Placement pp(mm);
            const int k = mm.pieces();
            for (int pass = 0; pass < 3; ++pass) {
                pp.unrank_combo(0, sq);
                do {
                    std::vector<Piece> w = pp.first_word();
                    do {
                        Position p;
                        for (int i = 0; i < k; ++i) p.board[static_cast<std::size_t>(sq[i] - 1)] = w[static_cast<std::size_t>(i)];
                        for (int s = 0; s < 2; ++s) {
                            p.to_move = s == 0 ? Side::White : Side::Black;
                            if (!validate(p)) continue;
                            const fast::Bits b = fast::from_position(p);
                            wrong += encode(table.get(b, *values)) == encode(fast::classify(b, *values)) ? 0 : 1;
                            ++checked;
                        }
                    } while (std::next_permutation(w.begin(), w.end()));
                } while (Placement::next_combo(sq, k));
            }
            // a position of another material is classified, not stored
            Position o;
            CHECK(parse_fen("W:W20,21,22,23:B5", o));
            const fast::Bits ob = fast::from_position(o);
            wrong += encode(table.get(ob, *values)) == encode(fast::classify(ob, *values)) ? 0 : 1;
        }
    }
    std::cout << "memoria delle classificazioni: " << checked << " letture, " << wrong << " differenze\n";
    CHECK(checked > 0 && wrong == 0);
}

// ------------------------------------------------------------ R4, alternative reading
void test_r4() {
    Position p;
    std::vector<Position> norm, alt;
    // E8: the two readings differ (REGOLE 8).
    CHECK(parse_fen("W:WK30:B10,K12,K18,20,K26,K27", p));
    norm = successors(p);
    successors_alt_r4(p, alt);
    CHECK(norm.size() == 1 && alt.size() == 2);
    CHECK(std::find(alt.begin(), alt.end(), norm[0]) != alt.end());
    // E7 and E9: same legal move under both readings.
    for (const char* fen : {"W:WK30:B10,12,18,K20,K26,27", "W:WK30:BK10,12,K18,20,26,K27"}) {
        CHECK(parse_fen(fen, p));
        norm = successors(p);
        successors_alt_r4(p, alt);
        CHECK(norm.size() == 1 && alt == norm);
    }
    // Quiet positions: identical.
    CHECK(parse_fen("W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12", p));
    successors_alt_r4(p, alt);
    CHECK(alt == successors(p));
}

// ------------------------------------------------------------ fake tables on real positions
// Exact values of every 2-piece position from the rules alone: a fake table
// covering nothing makes every position with moves a non-leaf node, so the
// expander solves the whole game below it.
std::map<NodeKey, Value> exact_two_pieces() {
    auto inst = cert::make_dama_instance(cert::parse_fake_table("TABELLA-FINTA 1\ncopertura 0\nfine\n"));
    DirectClassifier cls(*inst, 1'000'000);
    HashMemo memo(1'000'000);
    Expander exp(*inst, cls, memo, 1'000'000);
    std::map<NodeKey, Value> out;
    for (const Material& m : slices_with(2)) {
        Placement pl(m);
        int sq[32];
        pl.unrank_combo(0, sq);
        do {
            std::vector<Piece> w = pl.first_word();
            do {
                Position p;
                for (int i = 0; i < 2; ++i) p.board[static_cast<std::size_t>(sq[i] - 1)] = w[static_cast<std::size_t>(i)];
                for (int s = 0; s < 2; ++s) {
                    p.to_move = s == 0 ? Side::White : Side::Black;
                    if (!validate(p)) continue;
                    const NodeKey k = cert::encode_key(p);
                    const Cls c = cls.get(k);
                    out[k] = c.kind == Kind::SenzaMosse ? Value::S : exp.solve(k).value;
                }
            } while (std::next_permutation(w.begin(), w.end()));
        } while (Placement::next_combo(sq, 2));
    }
    return out;
}

// Fake table with the given values on every structural leaf (no capture for
// either side), coverage 1 piece per side.
std::string table_for(const std::map<NodeKey, Value>& values, const NodeKey* lie, Value lie_value) {
    std::string t = "TABELLA-FINTA 1\ncopertura 1\n";
    std::vector<CaptureSequence> seqs;
    for (const auto& [k, v] : values) {
        Position p;
        cert::decode_key(k, p);
        complete_capture_sequences(p, seqs);
        if (!seqs.empty()) continue;
        Position f = p;
        f.to_move = opponent(p.to_move);
        complete_capture_sequences(f, seqs);
        if (!seqs.empty()) continue;
        const Value w = (lie && *lie == k) ? lie_value : v;
        t += to_fen(p) + " " + value_char(w) + "\n";
    }
    return t + "fine\n";
}

void test_fake_two_pieces() {
    const std::map<NodeKey, Value> exact = exact_two_pieces();
    CHECK(exact.size() > 3000);
    // Consistent table: every 2-piece slice passes, with any number of threads.
    const std::string good = table_for(exact, nullptr, Value::P);
    auto reader = cert::parse_fake_table(good);
    for (const Material& m : slices_with(2)) {
        std::string first_report;
        for (int variant = 0; variant < 3; ++variant) {  // reference; fast with the shared memo only; fast with the slice memo
            const Engine engine = variant == 0 ? Engine::Riferimento : Engine::Veloce;
            for (int threads : {1, 2}) {
                SliceOptions opt;
                opt.threads = threads;
                opt.alt_r4 = true;  // the R4 diagnostic is off by default; this test has always run it
                opt.engine = engine;
                opt.flat_budget = variant == 2 ? std::uint64_t{1} << 26 : 0;
                const SliceResult r = scan_slice(m, *reader, opt, nullptr);
                CHECK(r.complete);
                CHECK(r.violations[0] == 0 && r.violations[1] == 0);
                CHECK(r.mismatches == 0 && r.mismatches_alt == 0);
                CHECK(r.leaves[0] + r.leaves[1] > 0);
                CHECK(r.positions[0] == r.expected[0] && r.positions[1] == r.expected[1]);
                const std::string text = comparable_report(r);
                if (first_report.empty()) first_report = text;
                CHECK(text == first_report);  // every engine, every thread count: the same report
            }
        }
    }
    // A lie: the first structural leaf whose true value is S for the side to
    // move is labelled P ("the side to move does not lose").
    const NodeKey* lie = nullptr;
    std::vector<CaptureSequence> seqs;
    for (const auto& [k, v] : exact) {
        if (v != Value::S) continue;
        Position p;
        cert::decode_key(k, p);
        complete_capture_sequences(p, seqs);
        if (!seqs.empty()) continue;
        Position f = p;
        f.to_move = opponent(p.to_move);
        complete_capture_sequences(f, seqs);
        if (!seqs.empty()) continue;
        auto inst = cert::make_dama_instance(nullptr);
        std::vector<NodeKey> s;
        inst->successors(k, s);
        if (s.empty()) continue;  // a leaf has moves
        lie = &k;
        break;
    }
    CHECK(lie != nullptr);
    if (lie) {
        Position lp;
        cert::decode_key(*lie, lp);
        auto bad = cert::parse_fake_table(table_for(exact, lie, Value::P));
        std::vector<std::string> reports[3];
        for (int variant = 0; variant < 3; ++variant) {
            const Engine engine = variant == 0 ? Engine::Riferimento : Engine::Veloce;
            std::uint64_t viol = 0, mism = 0;
            bool found = false;
            for (const Material& m : slices_with(2)) {
                SliceOptions opt;
                opt.threads = 2;
                opt.samples = 1000;
                opt.engine = engine;
                opt.flat_budget = variant == 2 ? std::uint64_t{1} << 26 : 0;
                const SliceResult r = scan_slice(m, *bad, opt, nullptr);
                CHECK(r.complete);
                viol += r.violations[0] + r.violations[1];
                mism += r.mismatches;
                const std::string x = lp.to_move == Side::White ? "W " : "B ";
                for (const auto& s : r.sample_violations) found = found || s == x + to_fen(lp) + " P";
                reports[variant].push_back(comparable_report(r));
            }
            CHECK(viol >= 1);
            CHECK(mism >= 1);
            CHECK(found);
        }
        // Same counters and the same example lines from both engines.
        CHECK(reports[0] == reports[1]);
        CHECK(reports[0] == reports[2]);
    }
}

// ------------------------------------------------------------ units and symmetry (SCANSIONE 5.2, 1.7)
// A fake table with the exact 2-piece values on the structural leaves and the
// given lies (a leaf whose side to move loses, labelled P).
std::string table_with_lies(const std::map<NodeKey, Value>& values, const std::set<NodeKey>& lies) {
    std::string t = "TABELLA-FINTA 1\ncopertura 1\n";
    std::vector<CaptureSequence> seqs;
    for (const auto& [k, v] : values) {
        Position p;
        cert::decode_key(k, p);
        complete_capture_sequences(p, seqs);
        if (!seqs.empty()) continue;
        Position f = p;
        f.to_move = opponent(p.to_move);
        complete_capture_sequences(f, seqs);
        if (!seqs.empty()) continue;
        t += to_fen(p) + " " + value_char(lies.count(k) ? Value::P : v) + "\n";
    }
    return t + "fine\n";
}

// The structural leaves with moves whose side to move loses: candidates for lies.
std::vector<NodeKey> losing_leaves(const std::map<NodeKey, Value>& exact) {
    std::vector<NodeKey> out;
    std::vector<CaptureSequence> seqs;
    auto inst = cert::make_dama_instance(nullptr);
    for (const auto& [k, v] : exact) {
        if (v != Value::S) continue;
        Position p;
        cert::decode_key(k, p);
        complete_capture_sequences(p, seqs);
        if (!seqs.empty()) continue;
        Position f = p;
        f.to_move = opponent(p.to_move);
        complete_capture_sequences(f, seqs);
        if (!seqs.empty()) continue;
        std::vector<NodeKey> s;
        inst->successors(k, s);
        if (!s.empty()) out.push_back(k);
    }
    return out;
}

// Runs the units of `cuts` (boundaries, increasing, from 0 to the size) in a
// random order with random threads and budgets, through the text of a unit
// report and back.
std::vector<fast::UnitResult> run_units(const Material& m, fast::Mode mode, const cert::RawReader& reader,
                                        const SliceOptions& base, const std::vector<std::uint64_t>& cuts, std::mt19937_64& rng) {
    std::vector<std::size_t> order(cuts.size() - 1);
    for (std::size_t i = 0; i < order.size(); ++i) order[i] = i;
    std::shuffle(order.begin(), order.end(), rng);
    std::vector<fast::UnitResult> out;
    ReportIdentity id;
    id.tool = kToolVersion;
    id.executable = id.rules = id.db = id.db_restricted = "-";
    for (std::size_t i : order) {
        SliceOptions opt = base;
        opt.threads = 1 + static_cast<int>(rng() % 3);
        if (rng() % 2) opt.flat_budget = rng() % 2 ? 0 : std::uint64_t{1} << 26;
        fast::SliceContext ctx(m, reader, opt);  // a fresh process for each unit
        const fast::UnitResult u = fast::scan_unit(ctx, mode, cuts[i], cuts[i + 1], opt, nullptr);
        const std::string text = fast::format_unit(u, id, "piano", i, order.size());
        fast::UnitResult back;
        ReportIdentity bid;
        std::string plan, why;
        std::uint64_t index = 0, units = 0;
        const bool ok = fast::parse_unit(text, back, bid, plan, index, units, why);
        CHECK(ok && index == i && units == order.size() && plan == "piano");
        CHECK(ok && fast::format_unit(back, bid, plan, index, units) == text);  // the text says everything
        if (!ok) std::cerr << "unita' illeggibile: " << why << "\n";
        out.push_back(back);
    }
    return out;
}

std::vector<std::uint64_t> random_cuts(std::uint64_t size, std::mt19937_64& rng) {
    const std::uint64_t k = 1 + rng() % std::min<std::uint64_t>(size, 12);
    std::set<std::uint64_t> c = {0, size};
    while (c.size() < k + 1) c.insert(1 + rng() % (size - 1));
    return std::vector<std::uint64_t>(c.begin(), c.end());
}

// Units with random boundaries, in random orders, composed == the monolithic
// report; every malformed set of units is refused.
void test_units() {
    const std::map<NodeKey, Value> exact = exact_two_pieces();
    const std::vector<NodeKey> cand = losing_leaves(exact);
    std::set<NodeKey> lies;
    for (std::size_t i = 0; i < cand.size(); i += 3) lies.insert(cand[i]);  // many violations: examples are cut
    auto reader = cert::parse_fake_table(table_with_lies(exact, lies));
    std::mt19937_64 rng(77);
    int composed = 0, refused = 0;
    for (const Material& m : slices_with(2)) {
        SliceOptions opt;
        opt.threads = 2;
        opt.samples = 3;
        opt.engine = Engine::Riferimento;
        const std::string ref = comparable_report(scan_slice(m, *reader, opt, nullptr));
        opt.engine = Engine::Veloce;
        CHECK(comparable_report(scan_slice(m, *reader, opt, nullptr)) == ref);
        const std::uint64_t size = fast::MenKings(m).size();
        for (int trial = 0; trial < 8; ++trial) {
            const std::vector<std::uint64_t> cuts = random_cuts(size, rng);
            std::vector<fast::UnitResult> units = run_units(m, fast::Mode::Piena, *reader, opt, cuts, rng);
            SliceResult r;
            std::string why;
            CHECK(fast::compose_units(units, r, nullptr, why));
            CHECK(comparable_report(r) == ref);
            if (comparable_report(r) != ref) std::cerr << "--- composto\n" << comparable_report(r) << "--- monolitico\n" << ref;
            ++composed;
            // Malformed sets: each must be refused.
            std::vector<std::vector<fast::UnitResult>> bad;
            if (units.size() > 1) {
                bad.push_back(std::vector<fast::UnitResult>(units.begin() + 1, units.end()));  // one missing
            }
            bad.push_back(units);
            bad.back().push_back(units.front());  // one twice
            bad.push_back(units);
            bad.back().front().hi += 1;  // overlap (or beyond the end)
            if (units.front().hi - units.front().lo > 1) {
                bad.push_back(units);
                bad.back().front().hi -= 1;  // a hole
            }
            if (units.size() > 1) {  // (a single unit of another slice or with other options is a valid set)
                bad.push_back(units);
                bad.back().front().samples += 1;  // another number of examples
                bad.push_back(units);
                bad.back().front().material = Material{0, 1, 1, 0}.name() == m.name() ? Material{1, 0, 0, 1} : Material{0, 1, 1, 0};
                bad.push_back(units);
                bad.back().front().mode = fast::Mode::Meta;  // another mode
            }
            bad.push_back(units);
            bad.back().front().mode = fast::Mode::Coppia;  // without the mirrored report
            bad.push_back({});
            for (auto& b : bad) {
                SliceResult x;
                std::string w;
                const bool ok = fast::compose_units(b, x, nullptr, w);
                CHECK(!ok);
                refused += ok ? 0 : 1;
            }
        }
        // A corrupted unit report is refused by its hash; a truncated one too.
        ReportIdentity id;
        id.tool = kToolVersion;
        id.executable = id.rules = id.db = id.db_restricted = "-";
        fast::SliceContext ctx(m, *reader, opt);
        const std::string text = fast::format_unit(fast::scan_unit(ctx, fast::Mode::Piena, 0, size, opt, nullptr), id, "p", 0, 1);
        for (int trial = 0; trial < 50; ++trial) {
            std::string t = text;
            const std::size_t at = rng() % t.size();
            t[at] = static_cast<char>(t[at] == '7' ? '8' : '7');
            fast::UnitResult u;
            ReportIdentity uid;
            std::string plan, why;
            std::uint64_t index, units;
            const bool ok = t != text && fast::parse_unit(t, u, uid, plan, index, units, why);
            CHECK(!ok);
            refused += ok ? 0 : 1;
            const bool ok2 = fast::parse_unit(text.substr(0, rng() % text.size()), u, uid, plan, index, units, why);
            CHECK(!ok2);
        }
    }
    // A failed unit makes the composed slice FALLITA.
    {
        const Material m{1, 0, 1, 0};
        SliceOptions opt;
        opt.samples = 3;
        const std::uint64_t size = fast::MenKings(m).size();
        fast::SliceContext ctx(m, *reader, opt);
        std::vector<fast::UnitResult> u = {fast::scan_unit(ctx, fast::Mode::Piena, 0, size / 2, opt, nullptr),
                                           fast::scan_unit(ctx, fast::Mode::Piena, size / 2, size, opt, nullptr)};
        u[1].r.failure = "prova";
        SliceResult r;
        std::string why;
        CHECK(fast::compose_units(u, r, nullptr, why) && !r.complete && r.failure == "prova");
    }
    std::cout << "unita': " << composed << " composizioni uguali al rapporto monolitico, " << refused << " insiemi malformati rifiutati\n";
}

// Colour symmetry (SCANSIONE 1.7) on the 2-piece slices with a fake table:
// with lies closed under T, the derived reports (Meta, Coppia, also in units)
// equal the scanned ones; with one lie not closed under T they do not.
void test_symmetry_fake() {
    const std::map<NodeKey, Value> exact = exact_two_pieces();
    const std::vector<NodeKey> cand = losing_leaves(exact);
    std::set<NodeKey> lies, one;
    for (std::size_t i = 0; i < cand.size(); i += 4) {
        Position p;
        cert::decode_key(cand[i], p);
        lies.insert(cand[i]);
        lies.insert(cert::encode_key(mirror(p)));
    }
    one.insert(cand[cand.size() / 2]);
    auto reader = cert::parse_fake_table(table_with_lies(exact, lies));
    auto asym = cert::parse_fake_table(table_with_lies(exact, one));
    std::mt19937_64 rng(1113);
    int pairs = 0, halves = 0;
    for (const Material& m : slices_with(2)) {
        SliceOptions opt;
        opt.threads = 2;
        opt.samples = 4;
        const std::string full = comparable_report(scan_slice(m, *reader, opt, nullptr));
        const Material y = fast::mirror_material(m);
        if (y == m) {
            const std::vector<SliceResult> r = fast::scan_slice_units(m, fast::Mode::Meta, *reader, opt, nullptr);
            CHECK(r.size() == 1 && r[0].origin == "derivata_meta B" && comparable_derived(r[0]) == full);
            // in units with random boundaries
            const std::vector<fast::UnitResult> u = run_units(m, fast::Mode::Meta, *reader, opt, random_cuts(fast::MenKings(m).size(), rng), rng);
            SliceResult c;
            std::string why;
            CHECK(fast::compose_units(u, c, nullptr, why) && comparable_derived(c) == full);
            ++halves;
            continue;
        }
        const std::string full_y = comparable_report(scan_slice(y, *reader, opt, nullptr));
        const std::vector<SliceResult> r = fast::scan_slice_units(m, fast::Mode::Coppia, *reader, opt, nullptr);
        CHECK(r.size() == 2 && comparable_report(r[0]) == full && r[1].material == y);
        SliceResult d = r[1];
        d.origin = "derivata";
        CHECK(comparable_derived(d) == full_y);
        const std::vector<fast::UnitResult> u =
            run_units(m, fast::Mode::Coppia, *reader, opt, random_cuts(fast::MenKings(m).size(), rng), rng);
        SliceResult c, cm;
        std::string why;
        CHECK(fast::compose_units(u, c, &cm, why) && comparable_report(c) == full);
        cm.origin = "derivata";
        CHECK(comparable_derived(cm) == full_y);
        ++pairs;
    }
    // Negative control: one lie not closed under T. Whichever member of its
    // pair (or half of its self-mirrored slice) holds it, the derived report
    // differs from the scanned one.
    Position lp;
    cert::decode_key(*one.begin(), lp);
    const fast::Bits lb = fast::from_position(lp);
    const Material lm{std::popcount(lb.w & ~lb.k), std::popcount(lb.w & lb.k), std::popcount(lb.b & ~lb.k), std::popcount(lb.b & lb.k)};
    SliceOptions opt;
    opt.threads = 2;
    for (const Material& m : {lm, fast::mirror_material(lm)}) {
        const Material y = fast::mirror_material(m);
        if (y == m) {
            SliceResult d = fast::scan_slice_units(m, fast::Mode::Meta, *asym, opt, nullptr).front();
            CHECK(comparable_derived(d) != comparable_report(scan_slice(m, *asym, opt, nullptr)));
        } else {
            SliceResult d = fast::scan_slice_units(m, fast::Mode::Coppia, *asym, opt, nullptr).back();
            d.origin = "derivata";
            CHECK(comparable_derived(d) != comparable_report(scan_slice(y, *asym, opt, nullptr)));
        }
    }
    std::cout << "simmetria (tabella finta): " << pairs << " coppie e " << halves
              << " fette speculari a se stesse, rapporti derivati uguali; controllo negativo con una bugia asimmetrica\n";
}

int real_db() {
    const char* dir = std::getenv("DAMA_EGDB_DIR");
    if (!dir || !*dir) return 77;
    auto reader = cert::open_kingsrow2(dir);
    // The real 2-piece slices against the exact values from the rules alone.
    const std::map<NodeKey, Value> exact = exact_two_pieces();
    for (const Material& m : slices_with(2)) {
        SliceOptions opt;
        opt.threads = 2;
        const SliceResult r = scan_slice(m, *reader, opt, nullptr);
        CHECK(r.complete);
        CHECK(r.violations[0] == 0 && r.violations[1] == 0 && r.mismatches == 0);
    }
    auto inst = cert::make_dama_instance(share_reader(*reader));
    std::uint64_t leaves = 0, equal = 0;
    for (const auto& [k, v] : exact) {
        std::vector<NodeKey> s;
        const Cls c = classify(*inst, k, s);
        if (c.kind != Kind::Foglia) continue;
        ++leaves;
        equal += c.value == v ? 1 : 0;
    }
    CHECK(leaves > 0 && equal == leaves);
    // The same slices with both engines, the fast one also through egdb_raw::FastReader.
    auto raw = egdb_raw::Database::open(dir);
    egdb_raw::FastReader fr(*raw, 2, 2);
    for (const Material& m : slices_with(2)) {
        SliceOptions opt;
        opt.threads = 2;
        opt.alt_r4 = true;
        opt.engine = Engine::Riferimento;
        const std::string ref = comparable_report(scan_slice(m, *reader, opt, nullptr));
        opt.engine = Engine::Veloce;
        CHECK(comparable_report(scan_slice(m, *reader, opt, nullptr)) == ref);
        opt.fast_reader = &fr;
        opt.flat_budget = 1 << 20;
        CHECK(comparable_report(scan_slice(m, *reader, opt, nullptr)) == ref);
    }
    return 0;
}

double since(std::chrono::steady_clock::time_point t0) {
    return std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
}

int env_threads() {
    const char* t = std::getenv("DAMA_SCAN_TEST_THREADS");
    return t && *t ? std::max(1, std::atoi(t)) : 3;
}

// Task (a) and (e): the fast engine against the reference engine, report for
// report, on every slice of 2..4 pieces and on some 5-piece slices, with 1
// and several threads; the fast engine with 1, 2 and T threads, with and
// without flat slices, gives the same report. Needs DAMA_EGDB_DIR.
int engines_db() {
    const char* dir = std::getenv("DAMA_EGDB_DIR");
    if (!dir || !*dir) return 77;
    auto reader = cert::open_kingsrow2(dir);
    auto raw = egdb_raw::Database::open(dir);
    const int T = env_threads();
    egdb_raw::FastReader fr(*raw, 5, T);
    std::vector<Material> ms;
    for (int n = 2; n <= 4; ++n)
        for (const Material& m : slices_with(n)) ms.push_back(m);
    for (const Material& m : {Material{0, 1, 0, 4}, Material{4, 0, 0, 1}, Material{1, 0, 1, 3}, Material{0, 1, 1, 3},
                              Material{2, 1, 0, 2}})
        ms.push_back(m);
    int slices = 0, different = 0;
    double t_ref = 0, t_fast = 0;
    std::mt19937_64 rng(4242);
    std::map<std::string, std::string> refs;  // comparable reference report of each slice
    for (const Material& m : ms) {
        SliceOptions opt;
        opt.samples = 50;
        opt.threads = m.pieces() <= 3 ? 1 : T;  // the reference with 1 thread on the small slices, T on the others
        opt.engine = Engine::Riferimento;
        auto t0 = std::chrono::steady_clock::now();
        const SliceResult rr = scan_slice(m, *reader, opt, nullptr);
        t_ref += since(t0);
        const std::string ref = comparable_report(rr);
        CHECK(rr.complete);
        opt.engine = Engine::Veloce;
        opt.fast_reader = &fr;
        bool same = true;
        for (int threads : {1, 2, T}) {
            for (std::uint64_t budget : {std::uint64_t{0}, std::uint64_t{1} << 30}) {
                opt.threads = threads;
                opt.flat_budget = budget;
                t0 = std::chrono::steady_clock::now();
                const std::string fast = comparable_report(scan_slice(m, *reader, opt, nullptr));
                t_fast += since(t0);
                if (fast != ref) {
                    same = false;
                    std::cerr << "fetta " << m.name() << ", thread " << threads << ", piatte " << budget << ": rapporti diversi\n";
                }
            }
        }
        // SCANSIONE 5.2: units with random boundaries, in random orders, through their text.
        for (int trial = 0; trial < 2; ++trial) {
            opt.threads = T;
            opt.flat_budget = std::uint64_t{1} << 30;
            const std::vector<std::uint64_t> cuts = random_cuts(fast::MenKings(m).size(), rng);
            SliceResult c;
            std::string why;
            const bool ok = fast::compose_units(run_units(m, fast::Mode::Piena, *reader, opt, cuts, rng), c, nullptr, why);
            if (!ok || comparable_report(c) != ref) {
                same = false;
                std::cerr << "fetta " << m.name() << ", " << cuts.size() - 1 << " unita': rapporto composto diverso\n";
            }
        }
        refs[m.name()] = ref;
        ++slices;
        different += same ? 0 : 1;
    }
    // SCANSIONE 1.7: the derived reports equal the reference reports, on every
    // self-mirrored slice and every mirrored pair of the list (both members).
    int derived = 0, derived_bad = 0;
    for (const Material& m : ms) {
        const Material y = fast::mirror_material(m);
        if (!refs.count(y.name()) || (!(y == m) && y.name() < m.name())) continue;
        SliceOptions opt;
        opt.samples = 50;
        opt.threads = T;
        opt.fast_reader = &fr;
        opt.flat_budget = std::uint64_t{1} << 30;
        if (y == m) {
            const SliceResult d = fast::scan_slice_units(m, fast::Mode::Meta, *reader, opt, nullptr).front();
            derived_bad += comparable_derived(d) == refs[m.name()] ? 0 : 1;
            ++derived;
            continue;
        }
        std::vector<SliceResult> r = fast::scan_slice_units(m, fast::Mode::Coppia, *reader, opt, nullptr);
        r.back().origin = "derivata";
        derived_bad += r.size() == 2 && comparable_report(r[0]) == refs[m.name()] && comparable_derived(r[1]) == refs[y.name()] ? 0 : 1;
        // and in units, both ways round
        SliceResult c, cm;
        std::string why;
        const bool ok = fast::compose_units(
            run_units(m, fast::Mode::Coppia, *reader, opt, random_cuts(fast::MenKings(m).size(), rng), rng), c, &cm, why);
        cm.origin = "derivata";
        derived_bad += ok && comparable_report(c) == refs[m.name()] && comparable_derived(cm) == refs[y.name()] ? 0 : 1;
        derived += 2;
    }
    std::cout << "motori: " << slices << " fette, " << different << " con rapporti diversi (anche in unita'); riferimento " << t_ref
              << " s, veloce (6 esecuzioni per fetta) " << t_fast << " s; simmetria: " << derived << " rapporti derivati, "
              << derived_bad << " diversi\n";
    CHECK(different == 0);
    CHECK(derived > 0 && derived_bad == 0);
    return 0;
}

// Task (b): the fast engine against the stored reports of
// third_party/kingsrow_italian/scansione/ (DAMA_SCAN_REPORTS), every slice
// of 2..5 pieces and some 6-piece slices: every field except the statistics
// of SCANSIONE 5.1. A slice whose stored report has R4 differences is run
// with the R4 diagnostic on. Needs DAMA_EGDB_DIR and DAMA_SCAN_REPORTS.
int stored_reports() {
    const char* dir = std::getenv("DAMA_EGDB_DIR");
    const char* rep = std::getenv("DAMA_SCAN_REPORTS");
    if (!dir || !*dir || !rep || !*rep) return 77;
    auto reader = cert::open_kingsrow2(dir);
    auto raw = egdb_raw::Database::open(dir);
    const int T = env_threads();
    std::vector<Material> ms;
    const char* only = std::getenv("DAMA_SCAN_REPORTS_ONLY");  // "1": only the slices of DAMA_SCAN_REPORTS_EXTRA
    if (!(only && std::string(only) == "1")) {
        for (int n = 2; n <= 5; ++n)
            for (const Material& m : slices_with(n)) ms.push_back(m);
    }
    // Further slices of any size, e.g. "0105 2211 2122" (default: four 6-piece slices).
    const char* extra = std::getenv("DAMA_SCAN_REPORTS_EXTRA");
    std::istringstream in(extra && *extra ? extra : "0105 1005 0150 0114");
    for (std::string s; in >> s;) {
        if (s.size() == 4) ms.push_back(Material{s[0] - '0', s[1] - '0', s[2] - '0', s[3] - '0'});
    }
    int maxp = 2;
    for (const Material& m : ms) maxp = std::max(maxp, m.pieces());
    egdb_raw::FastReader fr(*raw, maxp, T);
    int compared = 0, different = 0, missing = 0, derived = 0;
    const auto t0 = std::chrono::steady_clock::now();
    // DAMA_SCAN_SYMMETRY=1 (SCANSIONE 1.7): every slice is obtained with the
    // colour symmetry instead: a self-mirrored slice with White to move only
    // (Meta), a mirrored pair by scanning the member with the smaller name and
    // deriving the other (Coppia); the derived reports are compared with the
    // stored ones (scanned in full), without their line "origine".
    const char* sym_env = std::getenv("DAMA_SCAN_SYMMETRY");
    const bool sym = sym_env && std::string(sym_env) == "1";
    std::map<std::string, SliceResult> made;  // symmetric mode: the reports obtained so far
    for (const Material& m : ms) {
        const std::string path = std::string(rep) + "/fetta_" + std::to_string(m.pieces()) + "_" + m.name() + ".txt";
        std::ifstream f(path, std::ios::binary);
        if (!f) {
            ++missing;
            std::cerr << "manca " << path << "\n";
            continue;
        }
        std::ostringstream text;
        text << f.rdbuf();
        ParsedReport parsed;
        std::string why;
        CHECK(parse_report(text.str(), parsed, why));
        SliceOptions opt;
        opt.threads = T;
        opt.engine = Engine::Veloce;
        opt.fast_reader = &fr;
        const char* mib = std::getenv("DAMA_SCAN_FLAT_MIB");  // flat slices budget, default 1024 MiB
        opt.flat_budget = static_cast<std::uint64_t>(mib && *mib ? std::atoll(mib) : 1024) << 20;
        opt.alt_r4 = parsed.fields["mosse_diverse_r4"] != "0" || parsed.fields["discordanze_alternativa"] != "0" ||
                     parsed.fields["violazioni_alternativa"] != "W 0 B 0";
        SliceResult r;
        if (sym && !opt.alt_r4) {
            const Material y = fast::mirror_material(m);
            if (!made.count(m.name())) {
                const Material first = y.name() < m.name() ? y : m;
                const std::vector<SliceResult> rs =
                    fast::scan_slice_units(first, y == m ? fast::Mode::Meta : fast::Mode::Coppia, *reader, opt, nullptr);
                for (const SliceResult& x : rs) made[x.material.name()] = x;
                // (the caller marks the mirrored report of a pair; scan_slice_units leaves its origin empty)
                if (rs.size() == 2) made[rs[1].material.name()].origin = "derivata";
            }
            r = made[m.name()];
            if (!r.origin.empty()) {
                ++derived;
                r.origin.clear();
            } else if (y == m || y.name() < m.name()) {
                CHECK(false);  // a derived report must say so
            }
        } else {
            r = scan_slice(m, *reader, opt, nullptr);
        }
        // The identity lines of the stored report (strumento, regole, database...) are copied: the
        // comparison is about what the scan computed.
        ReportIdentity id;
        id.tool = parsed.fields["strumento"];
        id.executable = parsed.fields["eseguibile"];
        id.rules = parsed.fields["regole"];
        id.db = parsed.fields["database"];
        const std::string dr = parsed.fields["database_ridotto"];
        id.db_restricted = dr.substr(dr.find(' ') + 1);
        const std::string mine = strip_statistics(format_report(r, id));
        const std::string theirs = strip_statistics(text.str());
        ++compared;
        if (mine != theirs) {
            ++different;
            std::cerr << "fetta " << m.name() << ": rapporto diverso da " << path << "\n--- calcolato\n" << mine << "--- memorizzato\n"
                      << theirs;
        }
    }
    std::cout << "rapporti memorizzati: " << compared << " confrontati (" << derived << " derivati per simmetria), " << different
              << " diversi, " << missing << " mancanti, " << since(t0) << " s\n";
    CHECK(compared > 0 && different == 0 && missing == 0);
    if (sym) CHECK(derived > 0);
    return 0;
}

// ------------------------------------------------------------ the command line (SCANSIONE 5.2, 1.7)
std::string slurp(const std::string& path) {
    std::ifstream f(path, std::ios::binary);
    std::ostringstream s;
    s << f.rdbuf();
    return s.str();
}

int sh(const std::string& cmd) {
    const int rc = std::system(cmd.c_str());
    return WIFEXITED(rc) ? WEXITSTATUS(rc) : 255;
}

// `dama_verify scansione` end to end, on the 2- and 3-piece slices with a fake
// table: units in files with two processes at once (also with a stale and a
// live lock), the colour symmetry, `componi`, `riepilogo`; every slice report
// equal to the monolithic one (statistics and the line "origine" excepted).
int cli_test(const std::string& exe, const std::string& work) {
    const std::map<NodeKey, Value> exact = exact_two_pieces();
    const std::vector<NodeKey> cand = losing_leaves(exact);
    std::set<NodeKey> lies;
    for (std::size_t i = 0; i < cand.size(); i += 5) {
        Position p;
        cert::decode_key(cand[i], p);
        lies.insert(cand[i]);
        lies.insert(cert::encode_key(mirror(p)));  // closed under T: the symmetric runs must agree
    }
    sh("rm -rf '" + work + "' && mkdir -p '" + work + "'");
    // Two tables: the exact values (no violation: the exit codes and riepilogo can be checked) and
    // the same with lies closed under T (violations and example lines; exit code 1 by design).
    const std::string table = work + "/tabella.txt", table_l = work + "/tabella_bugie.txt";
    std::ofstream(table) << table_with_lies(exact, {});
    std::ofstream(table_l) << table_with_lies(exact, lies);
    auto run_with = [&](const std::string& t, const std::string& dir, const std::string& extra) {
        return "{ '" + exe + "' scansione esegui --db finta '" + t + "' --pezzi 2-3 --esempi 3 --thread 2 --uscita '" + work + "/" +
               dir + "' " + extra + " >> '" + work + "/" + dir + ".log' 2>&1; }";
    };
    auto run = [&](const std::string& dir, const std::string& extra) { return run_with(table, dir, extra); };
    sh(run_with(table_l, "mono_l", ""));
    sh(run_with(table_l, "unita_l", "--unita --collocazioni-per-unita 89") + " & " +
       run_with(table_l, "unita_l", "--unita --collocazioni-per-unita 89") + " & wait");
    sh(run_with(table_l, "unita_l", "--unita --collocazioni-per-unita 89"));
    sh(run_with(table_l, "simu_l", "--simmetria --unita --collocazioni-per-unita 53") + " & " +
       run_with(table_l, "simu_l", "--simmetria --unita --collocazioni-per-unita 53") + " & wait");
    sh(run_with(table_l, "simu_l", "--simmetria --unita --collocazioni-per-unita 53"));
    CHECK(sh(run("mono", "")) == 0);
    // Two processes at once on the same units.
    CHECK(sh(run("unita", "--unita --collocazioni-per-unita 97") + " & " + run("unita", "--unita --collocazioni-per-unita 97") +
             " & wait") == 0);
    CHECK(sh(run("unita", "--unita --collocazioni-per-unita 97")) == 0);  // composes whatever was left
    // A stale lock is taken over; a live one makes the run leave that unit to its owner.
    sh("mkdir -p '" + work + "/vecchio/unita' '" + work + "/vivo/unita'");
    std::ofstream(work + "/vecchio/unita/unita_2_1010_3.lock") << "altro 1 0\n";
    std::ofstream(work + "/vivo/unita/unita_2_1010_3.lock") << "altro 1 0\n";
    CHECK(sh("touch -d '-2 hours' '" + work + "/vecchio/unita/unita_2_1010_3.lock'") == 0);
    CHECK(sh(run("vecchio", "--unita --collocazioni-per-unita 97 --scadenza-unita 30")) == 0);
    CHECK(sh(run("vivo", "--unita --collocazioni-per-unita 97 --scadenza-unita 30")) == 1);  // 1010 waits for its owner
    CHECK(!std::ifstream(work + "/vivo/fetta_2_1010.txt"));
    CHECK(sh("rm '" + work + "/vivo/unita/unita_2_1010_3.lock'") == 0);  // the owner died: the next run finishes it
    CHECK(sh(run("vivo", "--unita --collocazioni-per-unita 97 --scadenza-unita 30")) == 0);
    // Colour symmetry, monolithic and in units (two processes).
    CHECK(sh(run("sim", "--simmetria")) == 0);
    CHECK(sh(run("simu", "--simmetria --unita --collocazioni-per-unita 61") + " & " +
             run("simu", "--simmetria --unita --collocazioni-per-unita 61") + " & wait") == 0);
    CHECK(sh(run("simu", "--simmetria --unita --collocazioni-per-unita 61")) == 0);
    int compared = 0, derived = 0;
    for (int n = 2; n <= 3; ++n) {
        for (const Material& m : slices_with(n)) {
            const std::string name = "/fetta_" + std::to_string(n) + "_" + m.name() + ".txt";
            for (const char* d : {"unita", "vecchio", "vivo", "sim", "simu", "unita_l", "simu_l"}) {
                const std::string mono = strip_statistics(slurp(work + (std::string(d).back() == 'l' ? "/mono_l" : "/mono") + name));
                CHECK(!mono.empty());
                std::string other = strip_statistics(slurp(work + "/" + d + name));
                const std::size_t o = other.find("\norigine ");
                if (o != std::string::npos) {
                    other.erase(o + 1, other.find('\n', o + 1) - o);
                    ++derived;
                }
                CHECK(other == mono);
                if (other != mono) std::cerr << d << name << " diverso:\n" << other << "--- monolitico\n" << mono;
                ++compared;
            }
        }
    }
    CHECK(derived > 0);
    {
        int lines = 0;  // the runs with lies do have violations and example lines
        for (const Material& m : slices_with(2)) {
            const std::string t = slurp(work + "/mono_l/fetta_2_" + m.name() + ".txt");
            for (std::size_t at = t.find("\nviolazione "); at != std::string::npos; at = t.find("\nviolazione ", at + 1)) ++lines;
        }
        CHECK(lines > 4);
    }
    // No lock left behind; `componi` writes the same reports again.
    CHECK(sh("ls '" + work + "'/*/unita/*.lock 2>/dev/null | grep -q .") != 0);
    const std::string before = slurp(work + "/unita/fetta_3_1110.txt");
    CHECK(sh("rm '" + work + "/unita/fetta_3_1110.txt' && '" + exe + "' scansione componi --uscita '" + work +
             "/unita' --pezzi 2-3 > /dev/null") == 0);
    CHECK(slurp(work + "/unita/fetta_3_1110.txt") == before);
    // A corrupted unit report, or one beyond the plan, is refused by `componi`.
    sh("cp -r '" + work + "/unita' '" + work + "/rotto'");
    {
        std::string u = slurp(work + "/rotto/unita/unita_2_1010_1.txt");
        u[u.find("foglie W ") + 9] = u[u.find("foglie W ") + 9] == '1' ? '2' : '1';
        std::ofstream(work + "/rotto/unita/unita_2_1010_1.txt") << u;
        sh("cp '" + work + "/rotto/unita/unita_2_1010_0.txt' '" + work + "/rotto/unita/unita_2_1001_99.txt'");
    }
    CHECK(sh("'" + exe + "' scansione componi --uscita '" + work + "/rotto' --pezzi 2 --fetta 1010 > /dev/null") == 1);
    CHECK(sh("'" + exe + "' scansione componi --uscita '" + work + "/rotto' --pezzi 2 --fetta 1001 > /dev/null") == 1);
    // riepilogo: the derived reports only with --accetta-derivate, and only if they follow from their source.
    const std::string riep = "'" + exe + "' scansione riepilogo --pezzi 3 --uscita '" + work;
    CHECK(sh(riep + "/unita' > /dev/null") == 0);
    CHECK(sh(riep + "/sim' > /dev/null") == 1);
    CHECK(sh(riep + "/sim' --accetta-derivate > '" + work + "/riep_sim.txt'") == 0);
    CHECK(slurp(work + "/riep_sim.txt").find("fette derivate ") != std::string::npos);
    CHECK(sh(riep + "/simu' --accetta-derivate > /dev/null") == 0);
    {
        // A scanned report relabelled as derived from a source it does not follow from.
        sh("cp -r '" + work + "/sim' '" + work + "/falso'");
        const std::string path = work + "/falso/fetta_2_1001.txt";
        std::string t = slurp(path);
        if (t.find("\norigine ") == std::string::npos) t = slurp(work + "/falso/fetta_2_0110.txt");
        const std::string target = t.find("fetta 1001") != std::string::npos ? path : work + "/falso/fetta_2_0110.txt";
        std::string body = t.substr(0, t.rfind("impronta "));
        const std::size_t f = body.find("foglie W ");
        body[f + 9] = body[f + 9] == '1' ? '2' : '1';
        std::ofstream(target) << body + "impronta " + to_hex(sha256(body)) + "\n";
        CHECK(sh(riep + "/falso' --accetta-derivate > /dev/null") == 1);
    }
    std::cout << "riga di comando: " << compared << " rapporti uguali al monolitico (" << derived << " derivati)\n";
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    const std::string mode = argc > 1 ? argv[1] : "";
    if (mode == "cli" && argc == 4) {
        cli_test(argv[2], argv[3]);
        std::cout << (g_failures == 0 ? "scan tests: OK\n" : "scan tests: FAILED\n");
        return g_failures == 0 ? 0 : 1;
    }
    if (mode == "db" || mode == "motori" || mode == "rapporti") {
        const int r = mode == "db" ? real_db() : mode == "motori" ? engines_db() : stored_reports();
        if (r == 77) {
            std::cerr << "DAMA_EGDB_DIR (e per 'rapporti' DAMA_SCAN_REPORTS) non impostata: saltato\n";
            return 77;
        }
    } else {
        test_graphs();
        test_memo_race();
        test_placement();
        test_r4();
        test_fake_two_pieces();
        test_fast_memos();
        test_fast_primitives();
        test_units();
        test_symmetry_fake();
        std::cout << "grafi astratti: " << g_graph_disagreements << " disaccordi tra scan_core e Solver<G>\n";
    }
    std::cout << (g_failures == 0 ? "scan tests: OK\n" : "scan tests: FAILED\n");
    return g_failures == 0 ? 0 : 1;
}
