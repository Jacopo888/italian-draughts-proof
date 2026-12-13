// selftest.cpp - unit tests of the solver (run by `dama_solver selftest [vectors.tsv]`).
// The end-to-end tests with the checkers are in solver/tests/*.py.
#include "dama_keys.hpp"
#include "job.hpp"
#include "selfcheck.hpp"
#include "simple_solver.hpp"

#include "dama/solver.hpp"

#include <algorithm>
#include <bit>
#include <fstream>
#include <map>
#include <iostream>
#include <sstream>
#ifdef __linux__
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>
#include <csignal>
#endif

namespace solver {

namespace {
int failures = 0;
int checks = 0;
#define CHECK(cond)                                                                  \
    do {                                                                             \
        ++checks;                                                                    \
        if (!(cond)) {                                                               \
            ++failures;                                                              \
            std::cerr << "FALLITO " << __FILE__ << ":" << __LINE__ << ": " #cond "\n"; \
        }                                                                            \
    } while (0)

Config test_config(int goal, bool immediate) {
    Config c;
    c.goal = goal;
    c.immediate = immediate;
    c.max_espansioni = 100000;
    c.voci_tabella = 1 << 12;
    c.controlli_interni = true;
    return c;
}

void test_keys() {
    Key a{1, 2, 3, 0}, b{1, 2, 4, 0}, c{0, 9, 9, 1};
    CHECK(a < b);
    CHECK(b < c);
    auto bytes = c.bytes();
    CHECK(Key::from_bytes(bytes.data()) == c);
    CHECK(bytes[0] == 1 && bytes[4] == 0 && bytes[8] == 9);
    u64 sat = 0;
    CHECK(sat_add(MAXF, 1, sat) == MAXF && sat == 1);
    CHECK(sat_add(INF, 0, sat) == INF);
    CHECK(sat_add(3, 4, sat) == 7);
    bool equivalent = true;
    for (unsigned i = 0; i < 100000; ++i) {
        u64 h = mix64(i);
        Key x{std::uint32_t(h), std::uint32_t(h >> 32), std::uint32_t(mix64(h)), std::uint8_t(i & 1)};
        Key y = x;
        if (i & 2) reinterpret_cast<unsigned char*>(&y)[i % 13] ^= 1;
        // Even padding differs: the kernel must not accidentally compare it.
        for (unsigned j = 13; j < sizeof(Key); ++j) reinterpret_cast<unsigned char*>(&y)[j] = std::uint8_t(h >> j);
        equivalent &= key_equal_cpp(x, y) == key_equal_simd(x, y);
    }
    CHECK(equivalent);
}

void test_conversion(const std::string& vectors) {
    // square n of core = bit n-1; of egdb_raw = bit 4r + 3 - c
    std::uint32_t all = 0;
    for (int n = 1; n <= 32; ++n) {
        std::uint32_t m = core_mask_to_egdb(1u << (n - 1));
        CHECK(std::popcount(m) == 1);
        CHECK(m == (1u << egdb_raw::square_to_bit(n)));
        all |= m;
    }
    CHECK(all == 0xffffffffu);
    CHECK(core_mask_to_egdb(1u) == (1u << 3));  // square 1: r = 0, c = 0 -> bit 3
    Key k;
    dama::Position p;
    CHECK(dama::parse_fen("W:WK3:BK20", p));
    k = pos_to_key(p);
    auto e = key_to_egdb(k);
    CHECK(e.to_move == egdb_raw::Color::White);
    CHECK(dama::parse_fen("B:WK3:BK20", p));
    e = key_to_egdb(pos_to_key(p));
    CHECK(e.to_move == egdb_raw::Color::Black);
    if (vectors.empty()) return;
    std::ifstream in(vectors);
    CHECK(bool(in));
    std::string line;
    int n = 0;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == '#') continue;
        std::istringstream ls(line);
        std::string idx, fen, orig, pieces, tm, value, bl, wh, kg;
        std::getline(ls, idx, '\t');
        std::getline(ls, fen, '\t');
        std::getline(ls, orig, '\t');
        std::getline(ls, pieces, '\t');
        std::getline(ls, tm, '\t');
        std::getline(ls, value, '\t');
        std::getline(ls, bl, '\t');
        std::getline(ls, wh, '\t');
        std::getline(ls, kg, '\t');
        dama::Position q;
        CHECK(dama::parse_fen(fen, q));
        auto g = key_to_egdb(pos_to_key(q));
        CHECK(g.black == std::uint32_t(std::stoul(bl, nullptr, 16)));
        CHECK(g.white == std::uint32_t(std::stoul(wh, nullptr, 16)));
        CHECK(g.kings == std::uint32_t(std::stoul(kg, nullptr, 16)));
        CHECK((g.to_move == egdb_raw::Color::White) == (tm == "W"));
        ++n;
    }
    CHECK(n == 377);
}

void test_pend() {
    Pend p;
    Key k1{1, 0, 0, 0}, k2{2, 0, 0, 0}, k3{3, 0, 0, 0};
    p.add(k1, false, Key{}, 0);
    u64 s = p.next_mark();
    p.add(k2, false, Key{}, 2);
    p.add(k3, false, Key{}, 1);
    auto t = p.take_tail(s, [](const PendElem& x) { return x.cond >= 2; });
    CHECK(t.size() == 1 && t[0].key == k2);
    CHECK(p.size() == 2 && p.find(k3) && p.find(k1) && !p.find(k2));
    CHECK(p.tail_begin(s) == 1);
}

void test_tt() {
    {
        TT too_large;
        bool refused = false;
        try { too_large.init(UINT64_MAX); }
        catch (const UsageError&) { refused = true; }
        CHECK(refused);
    }
    TT t;
    t.init(4);
    Stats st;
    std::vector<TTEntry> e;
    for (std::uint32_t i = 0; i < 4; ++i) {
        TTEntry x = t.insert(Key{i, 0, 0, 0}, st);
        CHECK(bool(x));
        x.set_state(TTState::Aperto);
        x.set_lavoro(10 - i);
        x.add_flags(TTEntry::BLOCCATA);
        e.push_back(x);
    }
    CHECK(!t.insert(Key{9, 0, 0, 0}, st));  // all locked
    CHECK(st.inserimenti_falliti == 1);
    {
        TT aged;
        aged.init(4, true);
        for (unsigned i = 0; i < 4; ++i) {
            auto ae = aged.insert(Key{i, 0, 0, 0}, st);
            ae.set_state(TTState::Aperto);
            ae.set_lavoro(i == 0 ? UINT32_MAX : 1);
        }
        for (unsigned i = 4; i < 80; ++i) {
            auto ae = aged.insert(Key{i, 0, 0, 0}, st);
            CHECK(bool(ae));
            ae.set_state(TTState::Aperto);
            ae.set_lavoro(1);
        }
        CHECK(!aged.find(Key{0, 0, 0, 0})); // even a saturated old tree expires
        auto locked = aged.find(Key{79, 0, 0, 0});
        locked.add_flags(TTEntry::BLOCCATA);
        for (unsigned i = 80; i < 160; ++i) {
            auto ae = aged.insert(Key{i, 0, 0, 0}, st);
            CHECK(bool(ae));
            ae.set_state(TTState::Aperto);
        }
        CHECK(aged.find(Key{79, 0, 0, 0}) == locked);
    }
    e[1].set_flags(0);
    e[2].set_flags(0);
    TTEntry x = t.insert(Key{9, 0, 0, 0}, st);  // smallest `lavoro` among unlocked: key 2
    CHECK(x == e[2]);
    CHECK(!t.find(Key{2, 0, 0, 0}));
    CHECK(t.find(Key{1, 0, 0, 0}) == e[1]);
    // fresh entry = the baseline's TTEntry{}: pn = dn = 1, md 0, lavoro 0, flags 0
    CHECK(x.pn() == 1 && x.dn() == 1 && x.md() == 0 && x.lavoro() == 0 && x.flags() == 0);
    CHECK(x.key() == (Key{9, 0, 0, 0}));
    // the side to move is part of the key and does not disturb the flags
    TT t2;
    t2.init(1024);
    Key kw{5, 6, 4, 0}, kb{5, 6, 4, 1};
    TTEntry a = t2.insert(kw, st);
    a.set_state(TTState::Aperto);
    a.add_flags(TTEntry::ESPANSO | TTEntry::CLASSIFICATA);
    CHECK(!t2.find(kb));
    TTEntry b = t2.insert(kb, st);
    b.set_state(TTState::TermBuono);
    CHECK(t2.find(kw) == a && t2.find(kb) == b && a.key() == kw && b.key() == kb);
    CHECK(a.expanded() && a.classified() && !a.locked() && b.flags() == 0);
    b.add_flags(TTEntry::BLOCCATA);
    b.clear_flags(TTEntry::BLOCCATA);
    CHECK(b.key() == kb && b.flags() == 0);
    // all-zero key with side 0 (abstract node 0) is found only when stored
    Key z{};
    CHECK(!t2.find(z));
    TTEntry c = t2.insert(z, st);
    c.set_state(TTState::Aperto);
    CHECK(t2.find(z) == c);
}

void test_tt_probe_twin() {
    for (bool aging : {false, true}) {
        TT table;
        table.init(256, aging);
        Stats stats;
        u64 seed = 129412;
        auto rnd = [&] { return mix64(seed += 0x9e3779b97f4a7c15ULL); };
        bool equal = true;
        for (unsigned step = 0; step < 30000; ++step) {
            const u64 r = rnd();
            Key k{std::uint32_t(r % 400), 3, 1, std::uint8_t(r & 1)};
            const u64 h = key_hash(k);
            TTEntry e = table.find_reference(k, h);
            if (!e) e = table.insert(k, h, stats);
            if (e) {
                // Includes freshly allocated/reset Empty entries, hints removed
                // in bulk, and entries whose lock changes independently.
                e.set_state(TTState((r >> 8) % 7));
                e.set_flags(std::uint8_t((r >> 16) & 7));
                e.set_lavoro(std::uint32_t(r >> 32));
            }
            if (step % 37 == 0) table.drop_indizi();
            for (unsigned j = 0; j < 3; ++j) {
                Key q{std::uint32_t(rnd() % 400), 3, 1, std::uint8_t(rnd() & 1)};
                equal &= table.find(q) == table.find_reference(q, key_hash(q));
            }
        }
        for (unsigned j = 0; j < 400; ++j) {
            Key q{j, 3, 1, std::uint8_t(j & 1)};
            equal &= table.find(q) == table.find_reference(q, key_hash(q));
        }
        CHECK(equal);
    }
}

void test_tt_generations() {
#if defined(__linux__) && !defined(SOLVER_TT_COMPATTA) && !defined(SOLVER_TT_RIGHE)
    constexpr std::size_t bytes = 4096 + 8 * sizeof(TTRecord);
    void* mem = mmap(nullptr, bytes, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    CHECK(mem != MAP_FAILED);
    if (mem == MAP_FAILED) return;
    TTStorage storage{static_cast<char*>(mem) + 4096, 8 * sizeof(TTRecord), static_cast<std::uint8_t*>(mem)};
    const Key key{42, 0, 0, 0};
    for (unsigned job = 0; job < 96; ++job) {
        // A child really writes the shared mapping, then dies with locked,
        // half-updated records. Include table size changes and three wraps.
        const pid_t child = fork();
        CHECK(child >= 0);
        if (child == 0) {
            tt_set_storage(&storage);
            TT t;
            t.init(job % 2 ? 4 : 8, job % 3 == 0);
            Stats s;
            auto e = t.insert(key, s);
            e.set_state(TTState(1 + job % 6));
            e.set_flags(255);
            e.set_md(65535);
            e.set_lavoro(UINT32_MAX);
            e.set_pn_dn(INF, INF);
            kill(getpid(), SIGKILL);
            _exit(1);
        }
        if (child < 0) break;
        int status = 0;
        CHECK(waitpid(child, &status, 0) == child && WIFSIGNALED(status));
        tt_set_storage(&storage);
        {
            TT t;
            t.init(8, true);
            CHECK(t.occupancy() == 0 && t.occupancy_scan() == 0 && t.locked_count() == 0);
            CHECK(!t.find(key) && !t.find_reference(key, key_hash(key)));
            t.drop_indizi();
            CHECK(t.occupancy() == 0);
            Stats s;
            auto e = t.insert(key, s);
            CHECK(e && e.flags() == 0 && e.lavoro() == 0 && e.md() == 0 && e.pn() == 1 && e.dn() == 1);
            e.set_state(TTState::Aperto);
            CHECK(t.find(key) == e && t.occupancy_scan() == 1);
        }
        tt_set_storage(nullptr);
    }
    munmap(mem, bytes);
#endif
}

void test_tt_growth() {
    CHECK(table_mib_for_budget((1ULL << 53) + 1, 1ULL << 40) == (24ULL << 33) + 16);
    CHECK(table_mib_for_budget(UINT64_MAX, 1ULL << 40) == (1ULL << 40));
    for (bool aging : {false, true}) {
        TT t;
        t.init(12, aging, 192); // three buckets: exercise exact modulo, not a power-of-two mask
        Stats s;
        std::vector<Key> keys;
        std::vector<unsigned> counts(3);
        for (unsigned k = 0; keys.size() < 12; ++k) {
            Key key{k, 0, 0, 0};
            const unsigned b = key_hash(key) % 3;
            if (counts[b] == 4) continue;
            ++counts[b];
            auto e = t.insert(key, s);
            CHECK(bool(e));
            if (!e) continue;
            e.set_state(TTState(1 + keys.size() % 6));
            e.set_flags(TTEntry::CLASSIFICATA | TTEntry::ESPANSO);
            e.set_md(k % 65536);
            e.set_lavoro(k + 9);
            e.set_pn_dn(k + 10, k + 11);
            keys.push_back(key);
        }
        TTEntry locked = t.find(keys[0]);
        locked.add_flags(TTEntry::BLOCCATA);
        TT::Pin pin(t, locked);
        for (unsigned split = 0; split < 4; ++split) {
            const auto insertions = s.tt_inserimenti;
            CHECK(t.grow());
            CHECK(t.capacity() == (24ULL << split));
            CHECK(t.occupancy() == 12 && t.occupancy_scan() == 12 && t.locked_count() == 1);
            CHECK(t.find(keys[0]) == locked && locked.locked());
            for (std::size_t i = 0; i < keys.size(); ++i) {
                auto e = t.find(keys[i]);
                CHECK(e && e == t.find_reference(keys[i], key_hash(keys[i])));
                if (!e) continue;
                CHECK(e.state() == TTState(1 + i % 6));
                CHECK(e.expanded() && e.classified() && e.md() == keys[i].white % 65536);
                CHECK(e.lavoro() == keys[i].white + 9 && e.pn() == keys[i].white + 10 && e.dn() == keys[i].white + 11);
            }
            CHECK(s.tt_inserimenti == insertions); // no replacement/insertion statistics from rehash
        }
        CHECK(!t.grow());
        t.drop_indizi();
        CHECK(t.occupancy() == t.occupancy_scan());
        CHECK(t.find(keys[0]) == locked);
    }
}

void test_cert_io() {
    DamaDbConfig d;
    auto inst = make_dama_instance(d);
    Certificate c;
    c.abstract = false;
    c.np = false;
    c.goal = W;
    dama::Position p;
    dama::parse_fen("W:W30:BK22", p);
    c.root = pos_to_key(p);
    c.rules_hex = std::string(64, 'a');
    c.generator_hex = std::string(64, 'b');
    c.records.push_back(CertRecord{Genre::Tutte, c.root, Key{}, 3});
    dama::parse_fen("B:W25:BK22", p);
    c.records.push_back(CertRecord{Genre::Scelta, pos_to_key(p), c.root, 2});
    std::string bin = write_binary(c);
    Certificate r;
    std::string err;
    CHECK(read_binary(bin, r, err));
    CHECK(r.records.size() == 2 && r.np == false && r.root == c.root);
    std::string txt = write_text(c, *inst);
    Certificate t;
    CHECK(read_text(txt, *inst, t, err));
    CHECK(t.records.size() == 2 && t.records[1].witness == c.root && t.records[0].rank == 3);
}

void test_initial_arithmetic() {
    auto inst = make_dama_instance({});
    Config cfg = test_config(W, true);
    cfg.eps_a = UINT64_MAX;
    cfg.eps_b = 1;
    cfg.lab.mobilita = 1;
    cfg.lab.mob_scala = 10000;
    cfg.lab.valutazione = 1;
    cfg.lab.val_b = 1000000;
    cfg.lab.profondita = 1;
    cfg.lab.rimescolo = 1;
    cfg.lab.rimescolo_fattore = 1000000;
    Stats st;
    Session s(cfg, *inst, nullptr, st);
    CHECK(s.threshold_g(1) == MAXF + 1);
    Key k;
    CHECK(inst->parse("W:WK1,K2,K3:BK20", k));
    // The exact expression is already greater than MAXF throughout this
    // interval. A wrapped 64-bit product sometimes falls below MAXF instead.
    for (int depth = 100000; depth < 1000000; depth += 7919)
        CHECK(s.iniz(k, depth, 1).second == MAXF);
    // docs/worklog/ENGINE_DIAGNOSIS.md (--lab-pezzi): pn times (a/b)^(pieces above the threshold), rounded
    // up at each step, never above MAXF, dn untouched; off for a position within the threshold.
    Config base = test_config(W, true);
    base.lab.mobilita = 1;
    Config scaled = base;
    scaled.lab.pezzi_a = 3;
    scaled.lab.pezzi_b = 2;
    scaled.lab.pezzi_soglia = 2;
    Config huge = base;
    huge.lab.pezzi_a = 1000000;
    huge.lab.pezzi_soglia = 0;
    Stats s1, s2, s3;
    Session plain(base, *inst, nullptr, s1), mult(scaled, *inst, nullptr, s2), sat(huge, *inst, nullptr, s3);
    Key six;
    CHECK(inst->parse("W:W21,22,23:B1,2,3", six));  // six pieces: four above the threshold of two
    const auto p0 = plain.iniz(six), p1 = mult.iniz(six);
    u64 expect = p0.first;
    for (int i = 0; i < 4; ++i) expect = (expect * 3 + 1) / 2;
    CHECK(p1.first == expect && p1.second == p0.second);
    CHECK(sat.iniz(six).first == MAXF && sat.iniz(six).second == p0.second);
    scaled.lab.pezzi_soglia = 6;
    Stats s4;
    Session off(scaled, *inst, nullptr, s4);
    CHECK(off.iniz(six) == p0);
}

// Historical quiescence, deliberately retaining the old geometry/control
// order. No DB in this unit test; stored-reference jobs exercise the real DB.
int reference_quiet(const dama::Position& p, int goal, int ply, unsigned& nodes) {
    const bool mine = (p.side == dama::WHITE ? W : B) == goal;
    auto material = [&] {
        const auto a = goal == W ? p.white : p.black, b = goal == W ? p.black : p.white;
        int v = 2 * (std::popcount(a & ~p.kings) - std::popcount(b & ~p.kings)) +
                5 * (std::popcount(a & p.kings) - std::popcount(b & p.kings));
        return v >= 2 ? 1 : v <= -2 ? -1 : 0;
    };
    if (!dama::has_legal_move(p)) return mine ? -2 : 2;
    if (dama::has_capture(p)) {
        if (ply >= 16 || ++nodes > 256) return material();
        dama::SuccessorList list;
        dama::generate_successors(p, list);
        int best = mine ? -3 : 3;
        for (const auto& c : list) {
            int v = reference_quiet(c, goal, ply + 1, nodes);
            best = mine ? std::max(best, v) : std::min(best, v);
            if (best == (mine ? 2 : -2)) break;
        }
        return best;
    }
    return material();
}

void test_quiet_equivalence() {
    auto inst = make_dama_instance({});
    dama::Position p = dama::initial_position();
    for (unsigned i = 0; i < 2000; ++i) {
        const Key k = pos_to_key(p);
        for (int goal : {W, B}) {
            unsigned nodes = 0;
            const int expected = reference_quiet(p, goal, 0, nodes);
            CHECK(inst->iniz_valore(k, goal, 2) == expected);
            CHECK(inst->iniz_valore(k, goal, 2) == expected);
            const auto paired = inst->iniz_mobilita_valore(k, goal, 2);
            CHECK(paired.first == unsigned(dama::count_successors(p)));
            CHECK(paired.second == expected);
            // docs/worklog/ENGINE_DIAGNOSIS.md (--lab-pezzi): the quiescence that also reports the pieces
            // left gives the same mobility and value; the pieces are those of the position
            // when it is quiet, never more, and never fewer than two when captures follow.
            int pieces = -1;
            const auto with_pieces = inst->iniz_mobilita_valore(k, goal, 2, &pieces);
            CHECK(with_pieces == paired);
            const int here = std::popcount(p.white | p.black);
            CHECK(dama::has_capture(p) ? (pieces >= 1 && pieces < here) : pieces == here);
        }
        dama::SuccessorList list;
        dama::generate_successors(p, list);
        p = list.size && i % 64 ? list.pos[mix64(i + 1) % unsigned(list.size)] : dama::initial_position();
    }
}

void test_archive_limit() {
    for (const auto& graph : {
             "GRAFO 1\nnodo r W -> a\nnodo a B -> r\nfine\n",
             "GRAFO 1\nnodo r W -> a\nnodo a W ->\nfine\n"}) {
        auto inst = make_graph_instance(graph);
        Config cfg = test_config(W, true);
        cfg.mib_archivio = 0;
        Stats st;
        inst->set_stats(&st);
        Session s(cfg, *inst, nullptr, st);
        Key root;
        CHECK(inst->parse("r", root));
        const auto result = s.solve(root);
        CHECK(result.esito == Esito::Ignoto && result.motivo == "archivio_pieno");
        CHECK(s.arch.empty() && st.archivio_byte_picco == 0);
        CHECK(s.pend.empty() && s.tt.locked_count() == 0);
        const auto entry = s.tt.find(root);
        CHECK(entry && entry.state() == TTState::Aperto && entry.pn() >= 1 && entry.pn() <= MAXF &&
              entry.dn() >= 1 && entry.dn() <= MAXF);
    }
    auto inst = make_graph_instance("GRAFO 1\nnodo r W -> a\nnodo a B -> r\nfine\n");
    Config cfg = test_config(W, true);
    cfg.max_pendenti = 0;
    cfg.chiusura_finale = false;
    Stats st;
    inst->set_stats(&st);
    Session s(cfg, *inst, nullptr, st);
    Key root;
    CHECK(inst->parse("r", root));
    const auto result = s.solve(root);
    CHECK(result.esito == Esito::Ignoto && result.motivo == "pendenti_pieni");
    CHECK(s.arch.empty() && s.pend.empty() && s.tt.locked_count() == 0 && st.pendenti_max == 0);
}

// SOLVER 4.6, case 1 and its step 6, run in-process on the abstract graph.
void test_counterexample() {
    const std::string g = "GRAFO 1\nnodo a B -> b t\nnodo b W -> a\nnodo t W ->\nfine\n";
    auto inst = make_graph_instance(g);
    Key a, b;
    inst->parse("a", a);
    inst->parse("b", b);
    Stats st;
    inst->set_stats(&st);
    Config cfg = test_config(W, false);  // deferred evaluation, order (B, T)
    Session s(cfg, *inst, nullptr, st);
    RootResult r = s.solve(a);
    CHECK(r.esito == Esito::Perde);
    CHECK(st.condizionali_scartati == 1);
    CHECK(!s.arch.count(b));  // B never archived as proved
    CHECK(s.arch.count(a) && !s.arch.at(a).np && s.arch.at(a).rank == 1);
    Certificate c;
    std::string why;
    CHECK(s.extract(a, false, c, why));
    CHECK(c.records.size() == 2);
    // step 6: second question in the same session, root B
    RootResult r2 = s.solve(b);
    CHECK(r2.esito == Esito::Perde);
    Certificate c2;
    CHECK(s.extract(b, false, c2, why));
    CHECK(c2.records.size() == 3);
    bool rank2 = false;
    for (const auto& rec : c2.records)
        if (rec.key == b && rec.rank == 2) rank2 = true;
    CHECK(rank2);
    // case 2: immediate evaluation, T found at once
    Stats st2;
    inst->set_stats(&st2);
    Config cfg2 = test_config(W, true);
    Session s2(cfg2, *inst, nullptr, st2);
    CHECK(s2.solve(a).esito == Esito::Perde);
    CHECK(st2.espansioni == 1);
    inst->set_stats(nullptr);
}

void test_simple() {
    const std::string g = "GRAFO 1\nnodo a W -> b m\nnodo b B -> m t\nnodo m B -> a b\nnodo t W ->\nfine\n";
    auto inst = make_graph_instance(g);
    for (const char* id : {"a", "b", "m", "t"}) {
        Key k;
        inst->parse(id, k);
        CHECK(simple_fixpoint(*inst, k, W, false, 1000) == SimpleVal::PerdeCerto);
        CHECK(!simple_recursive(*inst, k, W, false));
        CHECK(simple_fixpoint(*inst, k, B, false, 1000) == SimpleVal::NonPerde);
    }
}
// FastMod (tt.hpp bucket index) against the division, on edge and random cases.
void test_fastmod() {
    std::uint64_t s = 0x243f6a8885a308d3ULL;
    auto rnd = [&] {
        s += 0x9e3779b97f4a7c15ULL;
        return mix64(s);
    };
    std::vector<u64> divs = {1, 2, 3, 4, 5, 7, 1677722, 1677721, 4294967295ULL, 4294967296ULL, 4294967297ULL,
                             (u64(1) << 63) - 1, u64(1) << 63, ~u64(0)};
    for (int i = 0; i < 200; ++i) divs.push_back(1 + rnd() % (u64(1) << (1 + i % 62)));
    int bad = 0;
    for (u64 d : divs) {
        FastMod f;
        f.set(d);
        const u64 edge[] = {0, 1, d - 1, d, d + 1, 2 * d - 1, ~u64(0), ~u64(0) - 1, u64(1) << 63};
        for (u64 x : edge)
            if (f.mod(x) != x % d) ++bad;
        for (int j = 0; j < 20000; ++j) {
            const u64 x = rnd();
            if (f.mod(x) != x % d) ++bad;
        }
    }
    CHECK(bad == 0);
}

// FlatMap against std::map under a random sequence of insertions, lookups,
// erasures (backward shift) and erase-while-iterating.
void test_flatmap() {
    FlatMap<int> m;
    std::map<Key, int> ref;
    std::uint64_t s = 7;
    auto rnd = [&] {
        s += 0x9e3779b97f4a7c15ULL;
        return mix64(s);
    };
    bool ok = true;
    for (int it = 0; it < 200000; ++it) {
        Key k{std::uint32_t(rnd() % 3000), 0, std::uint32_t(rnd() % 2), std::uint8_t(rnd() % 2)};
        const u64 op = rnd() % 10;
        if (op < 5) {
            const int v = int(rnd() % 1000);
            const bool a = m.emplace(k, v).second, b = ref.emplace(k, v).second;
            ok = ok && a == b;
        } else if (op < 8) {
            ok = ok && m.erase(k) == ref.erase(k);
        } else {
            auto f = m.find(k);
            auto g = ref.find(k);
            ok = ok && (f == m.end()) == (g == ref.end()) && (f == m.end() || f->second == g->second);
        }
        ok = ok && m.size() == ref.size();
        if (it % 50000 == 49999) {
            m.erase_if([](const auto& kv) { return kv.second % 3 == 0; });
            std::erase_if(ref, [](const auto& kv) { return kv.second % 3 == 0; });
            ok = ok && m.size() == ref.size();
            std::size_t n = 0;
            for (const auto& [kk, v] : m) {
                ++n;
                auto g = ref.find(kk);
                ok = ok && g != ref.end() && g->second == v;
            }
            ok = ok && n == ref.size();
        }
    }
    CHECK(ok);
}

void test_node_index() {
    Archive a;
    Pend p(&a);
    Key k{7, 2, 0, 1};
    a.set_path(k, key_hash(k), 3);
    CHECK(a.empty() && a.begin() == a.end());
    p.add(k, true, k, 1);
    CHECK(a.node(k, key_hash(k))->path == 3 && p.find(k)->cond == 1);
    ArchRec r; r.rank = 9; r.np = false;
    CHECK(a.emplace(k, r).second && a.size() == 1 && a.at(k).rank == 9);
    a.erase(k);
    CHECK(!a.count(k) && a.node(k, key_hash(k))->path == 3 && p.find(k));
    a.set_path(k, key_hash(k), -1);
    auto tail = p.take_tail(0, [](const auto&) { return true; });
    CHECK(tail.size() == 1 && !a.node(k, key_hash(k)));
    for (unsigned i = 0; i < 10000; ++i) {
        Key q{i, 0, 0, 0};
        a.set_path(q, key_hash(q), i);
        if (i % 3 == 0) a.emplace(q, r);
    }
    std::size_t count = 0;
    for (auto it = a.begin(); it != a.end();) { ++count; it = a.erase(it); }
    CHECK(count == 3334 && a.empty());
    for (unsigned i = 0; i < 10000; ++i) {
        Key q{i, 0, 0, 0};
        CHECK(a.node(q, key_hash(q))->path == int(i));
        a.set_path(q, key_hash(q), -1);
    }
}

void test_periodic_closure() {
    for (u64 interval : {0ULL, 1ULL, 2ULL, 7ULL}) {
        const std::string graph = "GRAFO 1\nnodo a B -> b t\nnodo b W -> a\nnodo t W ->\nfine\n";
        auto inst = make_graph_instance(graph);
        Key root; CHECK(inst->parse("a", root));
        Config cfg = test_config(W, false);
        cfg.chiusura_periodica = interval;
        cfg.guardia = 1000000;
        Stats stats;
        inst->set_stats(&stats);
        Session session(cfg, *inst, nullptr, stats);
        CHECK(session.solve(root).esito == Esito::Perde);
        CHECK(session.pend.empty() && session.tt.locked_count() == 0);
        CHECK(session.arch.count(root) && !session.arch.at(root).np);
        if (interval == 1 || interval == 2) CHECK(stats.chiusure > 0);
    }
}

void test_successor_cache() {
    auto inst = make_dama_instance({});
    SuccessorCache cache;
    cache.init(1);
    std::vector<Key> plain, cached;
    std::vector<u64> h;
    Key root;
    CHECK(inst->parse("W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12", root));
    std::vector<Key> layer{root};
    for (int depth = 0; depth < 4; ++depth) {
        std::vector<Key> next;
        for (auto k : layer) {
            inst->successors(k, plain);
            for (int rep = 0; rep < 2; ++rep) {
                cache.children(*inst, k, key_hash(k), cached, h);
                CHECK(plain == cached);
                for (std::size_t i = 0; i < h.size(); ++i) CHECK(h[i] == key_hash(plain[i]));
            }
            next.insert(next.end(), plain.begin(), plain.end());
        }
        layer.swap(next);
    }
}
// The search's ordered_children (core's generate_solver_successors) against the
// old conversion path `successors` (generate_successors, convert, sort) and
// against key_hash recomputed from every child key. Positions: random games
// from the initial position, and the same positions thinned out (pieces
// removed, men turned into kings, side to move flipped) to reach endgames,
// king captures and positions without moves. Returns the number of mismatches.
struct ChildrenCheck {
    u64 positions = 0, children = 0, with_capture = 0, without_moves = 0, max_children = 0, errors = 0;
};

ChildrenCheck compare_children(Instance& inst, u64 count, u64 seed, bool verbose) {
    ChildrenCheck r;
    u64 state = mix64(seed + 0x5eed);
    auto rnd = [&]() { state += 0x9e3779b97f4a7c15ULL; return mix64(state); };
    Key start;
    if (!inst.parse("W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12", start))
        throw InternalError("confronta-figli: FEN iniziale");
    std::vector<Key> plain, fast, scratch;
    std::vector<u64> hashes;
    auto check = [&](const Key& k) {
        ++r.positions;
        inst.successors(k, plain);
        inst.ordered_children(k, key_hash(k), fast, hashes);
        bool ok = plain == fast && hashes.size() == fast.size();
        for (std::size_t i = 0; ok && i < fast.size(); ++i) {
            ok = hashes[i] == key_hash(fast[i]);
#ifdef SOLVER_HASH_ZOBRIST
            ok = ok && hashes[i] == dama::solver_context(key_to_pos(fast[i])).hash;
#else
            ok = ok && hashes[i] == dama::solver_legacy_hash(key_to_pos(fast[i]));
#endif
        }
        r.children += fast.size();
        r.max_children = std::max<u64>(r.max_children, fast.size());
        if (fast.empty()) ++r.without_moves;
        else if (std::popcount((k.white | k.black)) != std::popcount(fast[0].white | fast[0].black)) ++r.with_capture;
        if (!ok) {
            ++r.errors;
            if (verbose && r.errors <= 20)
                std::cerr << "DIVERSO " << inst.text(k) << ": " << plain.size() << " figli contro " << fast.size() << "\n";
        }
    };
    while (r.positions < count) {
        Key k = start;
        const int plies = 1 + int(rnd() % 160);
        for (int ply = 0; ply < plies && r.positions < count; ++ply) {
            check(k);
            if (plain.empty()) break;
            scratch = plain;  // the game continues from k's children
            // a thinned-out variant of every position of the game
            if (r.positions < count) {
                Key t = k;
                const u64 m = rnd();
                const int removals = int(m % 23);
                for (int i = 0; i < removals; ++i) {
                    const std::uint32_t occ = t.white | t.black;
                    if (std::popcount(occ) <= 1) break;
                    int skip = int(rnd() % std::popcount(occ));
                    std::uint32_t b = occ;
                    while (skip--) b &= b - 1;
                    b &= ~(b - 1);
                    t.white &= ~b; t.black &= ~b; t.kings &= ~b;
                }
                t.kings |= (t.white | t.black) & std::uint32_t(rnd()) & std::uint32_t(rnd() >> 32);
                if (m & (u64(1) << 40)) t.side ^= 1;
                check(t);
            }
            k = scratch[rnd() % scratch.size()];
        }
    }
    return r;
}

}  // namespace

int run_children_check(u64 count, u64 seed) {
    auto inst = make_dama_instance({});
    const ChildrenCheck r = compare_children(*inst, count, seed, true);
    std::cout << "confronta-figli: " << r.positions << " posizioni, " << r.children << " figli, " << r.with_capture
              << " con presa, " << r.without_moves << " senza mosse, massimo " << r.max_children << " figli, "
#ifdef SOLVER_HASH_ZOBRIST
              << "hash incrementale, "
#else
              << "hash di riferimento, "
#endif
              << r.errors << " differenze\n";
    return r.errors || r.positions < count ? 1 : 0;
}

// Independent, deliberately slow reference: coordinates and the public move
// generator, never the lab2 masks/tables. Also exercise invalid promotion-row
// men: the feature function must retain its old geometric meaning there.
void test_lab2_features() {
    auto inst = make_dama_instance({});
    u64 state = 0x4172;
    auto rnd = [&]() { state += 0x9e3779b97f4a7c15ULL; return mix64(state); };
    unsigned captures[4]{};
    auto check = [&](dama::Position p) {
        const Key k = pos_to_key(p);
        for (int goal : {W, B}) {
            int qp = 0;
            const auto [mob, qc] = inst->iniz_mobilita_valore(k, goal, 2, &qp);
            auto reference = [&]() {
                dama::Position a = goal == W ? p : dama::color_swap(p);
                dama::Position other = a;
                other.side = a.side == dama::WHITE ? dama::BLACK : dama::WHITE;
                Lab2Features f{};
                auto pc = [](std::uint32_t x) { return std::popcount(x); };
                const auto xm = a.white & ~a.kings, ym = a.black & ~a.kings;
                f.f[L2_ORN] = a.side == dama::WHITE;
                f.f[L2_PEZZI] = pc(a.white | a.black); f.f[L2_PEZZI_Q] = qp;
                f.f[L2_XM] = pc(xm); f.f[L2_XK] = pc(a.white & a.kings);
                f.f[L2_YM] = pc(ym); f.f[L2_YK] = pc(a.black & a.kings);
                f.f[L2_DMEN] = f.f[L2_XM] - f.f[L2_YM]; f.f[L2_DKING] = f.f[L2_XK] - f.f[L2_YK];
                f.f[L2_MOB] = std::min(mob, 255u);
                f.f[L2_MOB_ALTRO] = std::min(dama::count_successors(other), 255);
                f.f[L2_PRESA] = dama::has_capture(a); f.f[L2_PRESA_ALTRO] = dama::has_capture(other);
                f.f[L2_QCLASS] = qc; f.f[L2_SOPRA_DB] = std::max(0, qp - 10);
                f.f[L2_LATO_MAX] = std::max(pc(a.white), pc(a.black));
                for (int i = 0; i < 32; ++i) {
                    const int r = i / 4, c = 2 * (i % 4) + r % 2;
                    const auto bit = std::uint32_t(1) << i;
                    if (r >= 2 && r <= 5 && c >= 2 && c <= 5) {
                        f.f[L2_XCENTRO] += bool(a.white & bit); f.f[L2_YCENTRO] += bool(a.black & bit);
                    }
                    for (int s = 0; s < 2; ++s) {
                        if (!((s == 0 ? xm : ym) & bit)) continue;
                        f.f[s == 0 ? L2_XADV : L2_YADV] += s == 0 ? 7 - r : r;
                        f.f[s == 0 ? L2_XNEAR : L2_YNEAR] += s == 0 ? r == 1 || r == 2 : r == 5 || r == 6;
                        f.f[s == 0 ? L2_XBACK : L2_YBACK] += r == (s == 0 ? 7 : 0);
                        bool blocked = true;
                        for (int j = 0; j < 32; ++j) {
                            const int rj = j / 4, cj = 2 * (j % 4) + rj % 2;
                            if (rj == r + (s == 0 ? -1 : 1) && std::abs(cj - c) == 1 &&
                                !((a.white | a.black) & (std::uint32_t(1) << j))) blocked = false;
                        }
                        f.f[s == 0 ? L2_XBLOC : L2_YBLOC] += blocked;
                    }
                }
                f.f[L2_TEMPO] = f.f[L2_XADV] - f.f[L2_YADV];
                return f;
            };
            const Lab2Features ref = reference();
            for (int path = 0; path < 3; ++path) {
                if (path == 1) {  // same board, opposite side evaluated in between
                    Key other = k; other.side ^= 1;
                    inst->iniz_mobilita_valore(other, goal, 2);
                } else if (path == 2) inst->iniz_mobilita_valore(k, goal, 1);
                Lab2Features got{};
                CHECK(inst->lab2_features(k, goal, mob, qc, qp, got));
                CHECK(std::equal(std::begin(got.f), std::end(got.f), std::begin(ref.f)));
                // A model's selective groups must agree with the full vector.
                for (unsigned need : {0u, LAB2_NEED_ALTRO, LAB2_NEED_GEOMETRIA}) {
                    Lab2Features partial{};
                    inst->lab2_features(k, goal, mob, qc, qp, partial, need);
                    bool same = true;
                    for (int i = 0; i < LAB2_NF; ++i)
                        same &= partial.f[i] == ((lab2_need_of(i) & ~need) ? 0 : ref.f[i]);
                    CHECK(same);
                }
            }
            ++captures[unsigned(ref.f[L2_PRESA]) + 2 * unsigned(ref.f[L2_PRESA_ALTRO])];
        }
    };
    // Every square, colour, side, man/king; every possible single blocker.
    for (int i = 0; i < 32; ++i) for (int j = 0; j < 32; ++j) if (i != j)
        for (int king = 0; king < 2; ++king) for (int side = 0; side < 2; ++side) {
            dama::Position p{};
            p.white = std::uint32_t(1) << i; p.black = std::uint32_t(1) << j;
            p.kings = king ? p.white | p.black : 0;
            p.side = side == 0 ? dama::WHITE : dama::BLACK;
            check(p);
        }
    for (int n = 0; n < 4000; ++n) {
        dama::Position p{};
        p.white = std::uint32_t(rnd()) & std::uint32_t(rnd());
        p.black = std::uint32_t(rnd()) & std::uint32_t(rnd()) & ~p.white;
        p.kings = std::uint32_t(rnd()) & (p.white | p.black);
        // Use valid promotion rows in the random part (captures included).
        p.kings |= (p.white & 0xfu) | (p.black & 0xf0000000u);
        p.side = rnd() & 1 ? dama::WHITE : dama::BLACK;
        check(p);
    }
    CHECK(std::all_of(std::begin(captures), std::end(captures), [](unsigned n) { return n > 0; }));
}

int run_selftest(const std::string& vectors_path) {
    {
        auto inst = make_dama_instance({});
        const ChildrenCheck r = compare_children(*inst, 20000, 1, true);
        CHECK(r.errors == 0 && r.positions == 20000 && r.with_capture > 0 && r.without_moves > 0);
    }
    test_fastmod();
    test_flatmap();
    test_node_index();
    test_periodic_closure();
    test_successor_cache();
    test_keys();
    test_conversion(vectors_path);
    test_pend();
    test_tt();
    test_tt_probe_twin();
    test_tt_generations();
    test_tt_growth();
    test_cert_io();
    test_initial_arithmetic();
    test_quiet_equivalence();
    test_lab2_features();
    test_archive_limit();
    test_counterexample();
    test_simple();
    std::cout << "selftest: " << checks << " controlli, " << failures << " falliti\n";
    return failures ? 1 : 0;
}

}  // namespace solver
