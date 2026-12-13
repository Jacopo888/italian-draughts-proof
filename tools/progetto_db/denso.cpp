// denso -- probes for docs/DESIGN_DB_9_10_VERIFICATION.md. NOT trusted, not part of any proof.
//
//   denso risolvi --db <dir> --uscita <dir> [--tutte <N>] [--bersagli a,b,..] [--thread T]
//                 [--db-pezzi P] [--campione K] [--scrivi a,b,..] [--lavoro <dir>]
//     Dense prototype of the design. For every slice of the dependency closure
//     of the targets (captures and promotions), in dependency order:
//       A  every position is classified with the scan's own classify(); a
//          position without moves gets S, a valid leaf its database value, a
//          position whose side to move has a capture the minimax of its
//          successors (all in slices already done); the other excluded
//          positions stay unknown;
//       B  sweeps over the unknown positions (win if a successor is lost for
//          the opponent, value known when every successor is known) until a
//          sweep changes nothing; the rest is drawn (exact value, COHERENCE_SCAN 3.2);
//       D  the LOCAL CHECK the design would trust: for every position, the
//          table agrees with the rule / the database (K0), every leaf label is
//          preserved by the table (K1 = the scan's violations), every excluded
//          position's entry is closed (K2), and the table is the minimax of
//          the successors' entries (diagnostic).
//     Writes per slice the report lines that can be compared with the
//     existing scan reports, and a TSV of counts and timings.
//     --campione K: K random excluded positions per slice (<= 8 pieces) are
//     solved with the scan's Solver<DamaGraph> and compared with the table.
//
//   denso stima --db <dir> --uscita <file> --fette a,b,.. | --pezzi 9,10 [--n N] [--thread T]
//     Random positions of 9/10-piece slices: composition (kinds, reasons),
//     successors by destination, time of classify / successors / index.
//
// Slice names: wm wk bm bk digits, as in the scan reports.
#include "dama_verify/kingsrow2.hpp"
#include "dama_verify/rules.hpp"
#include "dama_verify/scan.hpp"
#include "dama_verify/scan_fast.hpp"
#include "dama_verify/scan_solver.hpp"
#include "egdb_raw/egdb_raw.hpp"
#include "egdb_raw/fast.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <bit>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <map>
#include <memory>
#include <mutex>
#include <random>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

using dv::Masks;
using dv::scan::Cls;
using dv::scan::Kind;
using dv::scan::Material;
using dv::scan::Reason;
using dv::scan::fast::MenKings;
namespace fast = dv::scan::fast;

namespace {

using Clock = std::chrono::steady_clock;
double since(Clock::time_point t0) { return std::chrono::duration<double>(Clock::now() - t0).count(); }

int pack(const Material& m) { return ((m.wm * 6 + m.wk) * 6 + m.bm) * 6 + m.bk; }
Material material_of(const Masks& p) {
    return Material{std::popcount(p.w & ~p.k), std::popcount(p.w & p.k), std::popcount(p.b & ~p.k), std::popcount(p.b & p.k)};
}
bool parse_material(const std::string& s, Material& m) {
    if (s.size() != 4) return false;
    for (char c : s) {
        if (c < '0' || c > '5') return false;
    }
    m = Material{s[0] - '0', s[1] - '0', s[2] - '0', s[3] - '0'};
    return m.white() >= 1 && m.white() <= 5 && m.black() >= 1 && m.black() <= 5;
}
std::vector<std::string> split(const std::string& s) {
    std::vector<std::string> out;
    std::stringstream in(s);
    std::string x;
    while (std::getline(in, x, ',')) {
        if (!x.empty()) out.push_back(x);
    }
    return out;
}

// Entry of the extended table: 0 unknown (or invalid placement), 1 V, 2 P, 3 S, for the side to move.
struct Table {
    Material m;
    MenKings mk;
    std::uint64_t n;
    std::unique_ptr<std::atomic<std::uint64_t>[]> w[2];
    explicit Table(const Material& mm) : m(mm), mk(mm), n(mk.size()) {
        for (auto& a : w) {
            a = std::make_unique<std::atomic<std::uint64_t>[]>((n + 31) / 32);
            for (std::uint64_t i = 0; i < (n + 31) / 32; ++i) a[i].store(0, std::memory_order_relaxed);
        }
    }
    int get(int side, std::uint64_t i) const {
        return static_cast<int>((w[side][i >> 5].load(std::memory_order_relaxed) >> ((i & 31) * 2)) & 3);
    }
    void set(int side, std::uint64_t i, int v) {  // from 0 only
        w[side][i >> 5].fetch_or(static_cast<std::uint64_t>(v) << ((i & 31) * 2), std::memory_order_relaxed);
    }
};

std::array<std::unique_ptr<Table>, 1296> g_tab;

// Entry of a successor s (for the side to move of s).
int entry(const Masks& s) {
    if (s.side == 0 ? s.w == 0 : s.b == 0) return 3;  // the side to move has no pieces: no moves, it loses (rule)
    if (s.w == 0 || s.b == 0) throw std::logic_error("successore con un colore senza pezzi e l'altro al tratto");
    const Table* t = g_tab[static_cast<std::size_t>(pack(material_of(s)))].get();
    if (t == nullptr) throw std::logic_error("fetta non in memoria: " + material_of(s).name());
    const std::uint64_t i = t->mk.index(s);
    if (i == UINT64_MAX) throw std::logic_error("indice non valido");
    return t->get(s.side, i);
}

struct Succ {
    dv::Generator gen;
    std::vector<dv::Position> pos;
    std::vector<Masks> out;
    void of(const Masks& p, bool capture) {
        if (!capture) {
            dv::quiet_moves(p, out);
            return;
        }
        std::string error;
        if (!gen.successors(dv::to_position(p), pos, &error)) throw std::logic_error("generatore: " + error);
        out.clear();
        for (const dv::Position& s : pos) out.push_back(dv::to_masks(s));
    }
};

// Valid placements with index in [c0, c1), in MenKings order (as scan_unit of scan_fast.cpp).
template <class F>
void enumerate(const MenKings& mk, std::uint64_t c0, std::uint64_t c1, std::uint64_t& invalid, F&& f) {
    const std::uint64_t K = mk.king_count();
    const int nm = mk.men_pieces(), nk = mk.king_pieces();
    int rel[12], colour[12], freesq[32], msq[12], mcol[12];
    std::uint64_t kr = c0 % K;
    mk.men(c0 / K, msq, mcol);
    for (std::uint64_t idx = c0; idx < c1; kr = 0) {
        const std::uint64_t here = std::min(K - kr, c1 - idx);
        std::uint32_t wmen = 0, bmen = 0;
        for (int i = 0; i < nm; ++i) (mcol[i] == 0 ? wmen : bmen) |= std::uint32_t{1} << msq[i];
        if (!std::next_permutation(mcol, mcol + nm)) fast::next_subset(msq, nm, 32);
        if (!dv::masks_valid(Masks{wmen, bmen, 0, 0})) {
            invalid += here;
            idx += here;
            continue;
        }
        int fr = 0;
        for (std::uint32_t x = ~(wmen | bmen); x != 0; x &= x - 1) freesq[fr++] = std::countr_zero(x);
        mk.kings(kr, rel, colour);
        for (std::uint64_t j = 0; j < here; ++j, ++idx) {
            Masks p{wmen, bmen, 0, 0};
            for (int i = 0; i < nk; ++i) {
                const std::uint32_t b = std::uint32_t{1} << freesq[rel[i]];
                (colour[i] == 0 ? p.w : p.b) |= b;
                p.k |= b;
            }
            if (!std::next_permutation(colour, colour + nk)) fast::next_subset(rel, nk, 32 - nm);
            f(idx, p);
        }
    }
}

Masks position_at(const MenKings& mk, std::uint64_t idx, bool& valid) {
    const std::uint64_t K = mk.king_count();
    std::uint32_t wmen = 0, bmen = 0;
    mk.men(idx / K, wmen, bmen);
    Masks p{wmen, bmen, 0, 0};
    valid = dv::masks_valid(p);
    if (!valid) return p;
    int rel[12], colour[12], freesq[32], fr = 0;
    for (std::uint32_t x = ~(wmen | bmen); x != 0; x &= x - 1) freesq[fr++] = std::countr_zero(x);
    mk.kings(idx % K, rel, colour);
    for (int i = 0; i < mk.king_pieces(); ++i) {
        const std::uint32_t b = std::uint32_t{1} << freesq[rel[i]];
        (colour[i] == 0 ? p.w : p.b) |= b;
        p.k |= b;
    }
    return p;
}

struct Counters {
    std::uint64_t invalid = 0, pos[2] = {}, sm[2] = {}, leaves[2] = {}, exc[2][dv::scan::kReasons] = {}, val[2][3] = {};
    std::uint64_t unknown = 0;                     // excluded positions left to the sweeps
    std::uint64_t expanded = 0, changed = 0;       // sweeps
    std::uint64_t label[2] = {}, viol[2] = {}, mism = 0;  // check, leaves
    std::uint64_t k0 = 0, k2 = 0, eq = 0, undef = 0, nf_draw = 0, succ = 0;  // check, table
    void add(const Counters& o) {
        invalid += o.invalid;
        unknown += o.unknown;
        expanded += o.expanded;
        changed += o.changed;
        mism += o.mism;
        k0 += o.k0;
        k2 += o.k2;
        eq += o.eq;
        undef += o.undef;
        nf_draw += o.nf_draw;
        succ += o.succ;
        for (int s = 0; s < 2; ++s) {
            pos[s] += o.pos[s];
            sm[s] += o.sm[s];
            leaves[s] += o.leaves[s];
            label[s] += o.label[s];
            viol[s] += o.viol[s];
            for (int r = 0; r < dv::scan::kReasons; ++r) exc[s][r] += o.exc[s][r];
            for (int v = 0; v < 3; ++v) val[s][v] += o.val[s][v];
        }
    }
};

constexpr std::uint64_t kChunk = 1 << 14;

template <class F>
Counters parallel_chunks(int T, std::uint64_t n, F&& body) {
    const std::uint64_t chunks = (n + kChunk - 1) / kChunk;
    std::atomic<std::uint64_t> next{0};
    std::mutex mu;
    Counters total;
    std::string failure;
    auto worker = [&]() {
        Counters loc;
        Succ sc;
        try {
            for (;;) {
                const std::uint64_t c = next.fetch_add(1);
                if (c >= chunks) break;
                body(c, c * kChunk, std::min(n, (c + 1) * kChunk), loc, sc);
            }
        } catch (const std::exception& e) {
            std::lock_guard<std::mutex> lock(mu);
            if (failure.empty()) failure = e.what();
            next = chunks;
        }
        std::lock_guard<std::mutex> lock(mu);
        total.add(loc);
    };
    std::vector<std::thread> th;
    for (int t = 0; t < T; ++t) th.emplace_back(worker);
    for (auto& t : th) t.join();
    if (!failure.empty()) throw std::runtime_error(failure);
    return total;
}

// non_perde_X of a position with `side` to move and entry e (1 V, 2 P, 3 S).
inline bool nl(int x, int side, int e) { return x == side ? e != 3 : e != 1; }

struct Db {
    std::unique_ptr<dv::cert::RawReader> reader;
    std::unique_ptr<egdb_raw::Database> raw;
    std::unique_ptr<egdb_raw::FastReader> fast;
    std::unique_ptr<fast::Values> values;
};

Db open_db(const std::string& dir, int pieces, int T) {
    Db db;
    db.reader = dv::cert::open_kingsrow2(dir);
    db.raw = egdb_raw::Database::open(dir, 10, egdb_raw::Database::Loading::OnFirstUse);
    const auto t0 = Clock::now();
    db.fast = std::make_unique<egdb_raw::FastReader>(*db.raw, pieces, T);
    db.values = fast::values_from_egdb(*db.reader, *db.fast);
    std::cout << "database " << db.fast->manifest_hex() << " punti di controllo fino a " << pieces << " pezzi: "
              << db.fast->checkpoint_bytes() / 1048576 << " MiB, " << since(t0) << " s\n"
              << std::flush;
    return db;
}

// ------------------------------------------------------------ risolvi
struct SliceRow {
    std::string name;
    int pieces = 0;
    std::uint64_t placements = 0;
    Counters a, b, d;
    int sweeps = 0;
    double ta = 0, tb = 0, td = 0, tflat = 0;
    std::uint64_t cmp = 0, cmp_diff = 0, cmp_skipped = 0;
};

void closure(const Material& m, std::map<int, Material>& out) {
    if (m.white() < 1 || m.black() < 1 || out.count(pack(m))) return;
    out[pack(m)] = m;
    if (m.wm > 0) closure(Material{m.wm - 1, m.wk + 1, m.bm, m.bk}, out), closure(Material{m.wm - 1, m.wk, m.bm, m.bk}, out);
    if (m.bm > 0) closure(Material{m.wm, m.wk, m.bm - 1, m.bk + 1}, out), closure(Material{m.wm, m.wk, m.bm - 1, m.bk}, out);
    if (m.wk > 0) closure(Material{m.wm, m.wk - 1, m.bm, m.bk}, out);
    if (m.bk > 0) closure(Material{m.wm, m.wk, m.bm, m.bk - 1}, out);
}

SliceRow solve_slice(const Material& m, Db& db, int T, std::uint64_t sample, const std::string& out_dir) {
    SliceRow row;
    row.name = m.name();
    row.pieces = m.pieces();
    g_tab[static_cast<std::size_t>(pack(m))] = std::make_unique<Table>(m);
    Table& tab = *g_tab[static_cast<std::size_t>(pack(m))];
    row.placements = tab.n;
    const fast::Values& values = *db.values;
    auto t0 = Clock::now();
    fast::FlatKeeper flats(db.fast.get());
    std::uint64_t used = 0;
    flats.keep(m, std::uint64_t{160} << 30, used, T);
    row.tflat = since(t0);
    const std::uint64_t chunks = (tab.n + kChunk - 1) / kChunk;
    std::vector<std::atomic<std::uint8_t>> open(chunks);
    for (auto& o : open) o.store(0, std::memory_order_relaxed);

    // A: rule, database, captures.
    t0 = Clock::now();
    row.a = parallel_chunks(T, tab.n, [&](std::uint64_t c, std::uint64_t lo, std::uint64_t hi, Counters& loc, Succ& sc) {
        bool any = false;
        enumerate(tab.mk, lo, hi, loc.invalid, [&](std::uint64_t idx, Masks p) {
            for (int s = 0; s < 2; ++s) {
                p.side = s;
                ++loc.pos[s];
                const Cls cl = fast::classify(p, values);
                if (cl.kind == Kind::SenzaMosse) {
                    ++loc.sm[s];
                    tab.set(s, idx, 3);
                } else if (cl.kind == Kind::Foglia) {
                    ++loc.leaves[s];
                    ++loc.val[s][static_cast<int>(cl.value)];
                    tab.set(s, idx, 1 + static_cast<int>(cl.value));
                } else {
                    ++loc.exc[s][static_cast<int>(cl.reason)];
                    if (cl.reason == Reason::PresaAlTratto) {
                        sc.of(p, true);
                        int best = 4;
                        for (const Masks& q : sc.out) {
                            const int e = entry(q);
                            if (e == 0) throw std::logic_error("successore di presa non risolto: " + dv::to_fen(dv::to_position(q)));
                            best = std::min(best, 4 - e);
                        }
                        tab.set(s, idx, best);
                    } else {
                        ++loc.unknown;
                        any = true;
                    }
                }
            }
        });
        if (any) open[c].store(1, std::memory_order_relaxed);
    });
    row.ta = since(t0);

    // B: sweeps over the unknown excluded positions.
    t0 = Clock::now();
    for (;;) {
        ++row.sweeps;
        const Counters sw = parallel_chunks(T, tab.n, [&](std::uint64_t c, std::uint64_t lo, std::uint64_t hi, Counters& loc, Succ& sc) {
            if (open[c].load(std::memory_order_relaxed) == 0) return;
            bool any = false;
            std::uint64_t inv = 0;
            enumerate(tab.mk, lo, hi, inv, [&](std::uint64_t idx, Masks p) {
                for (int s = 0; s < 2; ++s) {
                    if (tab.get(s, idx) != 0) continue;
                    p.side = s;
                    ++loc.expanded;
                    sc.of(p, false);
                    int best = 4;
                    bool unk = false;
                    for (const Masks& q : sc.out) {
                        const int e = entry(q);
                        if (e == 0) unk = true;
                        else best = std::min(best, 4 - e);
                    }
                    if (best == 1 || !unk) {
                        tab.set(s, idx, best);
                        ++loc.changed;
                    } else {
                        any = true;
                    }
                }
            });
            if (!any) open[c].store(0, std::memory_order_relaxed);
        });
        row.b.expanded += sw.expanded;
        row.b.changed += sw.changed;
        if (sw.changed == 0) break;
    }
    // The rest is drawn.
    parallel_chunks(T, tab.n, [&](std::uint64_t c, std::uint64_t lo, std::uint64_t hi, Counters&, Succ&) {
        if (open[c].load(std::memory_order_relaxed) == 0) return;
        std::uint64_t inv = 0;
        enumerate(tab.mk, lo, hi, inv, [&](std::uint64_t idx, Masks) {
            for (int s = 0; s < 2; ++s) {
                if (tab.get(s, idx) == 0) tab.set(s, idx, 2);
            }
        });
    });
    row.tb = since(t0);

    // D: the local check.
    t0 = Clock::now();
    row.d = parallel_chunks(T, tab.n, [&](std::uint64_t, std::uint64_t lo, std::uint64_t hi, Counters& loc, Succ& sc) {
        enumerate(tab.mk, lo, hi, loc.invalid, [&](std::uint64_t idx, Masks p) {
            for (int s = 0; s < 2; ++s) {
                p.side = s;
                const int e = tab.get(s, idx);
                const Cls cl = fast::classify(p, values);
                if (cl.kind == Kind::SenzaMosse) {
                    if (e != 3) ++loc.k0;
                    continue;
                }
                const bool capture = cl.kind == Kind::NonFoglia && cl.reason == Reason::PresaAlTratto;
                sc.of(p, capture);
                loc.succ += sc.out.size();
                int best = 4;
                bool exists[2] = {false, false}, all[2] = {true, true};
                for (const Masks& q : sc.out) {
                    const int es = entry(q);
                    if (es == 0) {
                        ++loc.undef;
                        continue;
                    }
                    best = std::min(best, 4 - es);
                    for (int x = 0; x < 2; ++x) {
                        const bool good = nl(x, 1 - s, es);
                        exists[x] = exists[x] || good;
                        all[x] = all[x] && good;
                    }
                }
                if (cl.kind == Kind::Foglia) {
                    if (e != 1 + static_cast<int>(cl.value)) ++loc.k0;
                    for (int x = 0; x < 2; ++x) {
                        if (!nl(x, s, e)) continue;
                        ++loc.label[x];
                        if (!(x == s ? exists[x] : all[x])) ++loc.viol[x];
                    }
                    if (best != e) ++loc.mism;
                } else {
                    if (e == 2) ++loc.nf_draw;
                    for (int x = 0; x < 2; ++x) {
                        if (nl(x, s, e) && !(x == s ? exists[x] : all[x])) ++loc.k2;
                    }
                    if (best != e) ++loc.eq;
                }
            }
        });
    });
    row.td = since(t0);

    // Comparison with the scan's own solver on random excluded positions.
    if (sample > 0) {
        fast::SharedSolved memo(std::size_t{1} << 22);
        fast::DamaGraph graph(values, memo);
        dv::scan::Solver<fast::DamaGraph> solver(graph, 5'000'000);
        std::mt19937_64 rng(20261122u + static_cast<unsigned>(pack(m)));
        for (std::uint64_t k = 0; k < sample; ++k) {
            const std::uint64_t idx = rng() % tab.n;
            bool valid = false;
            Masks p = position_at(tab.mk, idx, valid);
            if (!valid) continue;
            for (int s = 0; s < 2; ++s) {
                p.side = s;
                if (fast::classify(p, values).kind != Kind::NonFoglia) continue;
                try {
                    const dv::scan::Solved r = solver.solve(p);
                    ++row.cmp;
                    if (1 + static_cast<int>(r.value) != tab.get(s, idx)) ++row.cmp_diff;
                } catch (const std::exception&) {
                    ++row.cmp_skipped;
                }
            }
        }
    }

    // The lines of the slice report that do not depend on the engine (COHERENCE_SCAN 5.1).
    std::ofstream f(out_dir + "/nostro_" + std::to_string(m.pieces()) + "_" + m.name() + ".txt");
    const Counters& a = row.a;
    const Counters& d = row.d;
    auto wb = [&](const char* key, const std::uint64_t v[2]) { f << key << " W " << v[0] << " B " << v[1] << '\n'; };
    wb("posizioni", a.pos);
    wb("senza_mosse", a.sm);
    wb("foglie", a.leaves);
    static const char* names[] = {"", "presa_al_tratto", "presa_avversaria", "senza_pezzi", "non_coperta", "sconosciuto", "altro"};
    for (int r = 1; r < dv::scan::kReasons; ++r) {
        f << "escluse_" << names[r] << " W " << a.exc[0][r] << " B " << a.exc[1][r] << '\n';
    }
    for (int s = 0; s < 2; ++s) {
        f << "valori_" << (s == 0 ? 'W' : 'B') << " V " << a.val[s][0] << " P " << a.val[s][1] << " S " << a.val[s][2] << '\n';
    }
    wb("etichette_non_perde", d.label);
    wb("violazioni", d.viol);
    f << "discordanze_normativa " << d.mism << '\n';
    return row;
}

void dump(const Table& t, const std::string& path) {
    std::ofstream f(path, std::ios::binary);
    std::vector<std::uint64_t> buf;
    for (int s = 0; s < 2; ++s) {
        const std::uint64_t words = (t.n + 31) / 32;
        buf.resize(words);
        for (std::uint64_t i = 0; i < words; ++i) buf[i] = t.w[s][i].load(std::memory_order_relaxed);
        f.write(reinterpret_cast<const char*>(buf.data()), static_cast<std::streamsize>(words * 8));
    }
}

int cmd_risolvi(std::map<std::string, std::string>& a) {
    const int T = std::max(1, std::atoi(a["--thread"].c_str()));
    const std::string out_dir = a["--uscita"];
    std::map<int, Material> todo;
    if (a.count("--tutte")) {
        for (int n = 2; n <= std::atoi(a["--tutte"].c_str()); ++n) {
            for (const Material& m : dv::scan::slices_with(n)) closure(m, todo);
        }
    }
    for (const std::string& s : split(a["--bersagli"])) {
        Material m;
        if (!parse_material(s, m)) throw std::runtime_error("fetta non valida: " + s);
        closure(m, todo);
    }
    std::vector<Material> order;
    int maxp = 2;
    for (const auto& [k, m] : todo) order.push_back(m), maxp = std::max(maxp, m.pieces());
    // Dependencies: fewer pieces first; with the same pieces, fewer men first (promotions).
    std::sort(order.begin(), order.end(), [](const Material& x, const Material& y) {
        if (x.pieces() != y.pieces()) return x.pieces() < y.pieces();
        if (x.wm + x.bm != y.wm + y.bm) return x.wm + x.bm < y.wm + y.bm;
        return x.name() < y.name();
    });
    Db db = open_db(a["--db"], a.count("--db-pezzi") ? std::atoi(a["--db-pezzi"].c_str()) : maxp, T);
    const std::uint64_t sample = a.count("--campione") ? std::strtoull(a["--campione"].c_str(), nullptr, 10) : 0;
    const std::vector<std::string> to_dump = split(a["--scrivi"]);
    std::ofstream tsv(out_dir + "/denso.tsv");
    tsv << "fetta\tpezzi\tcollocazioni\tposizioni\tsenza_mosse\tfoglie\tpresa_al_tratto\tpresa_avversaria\tnon_coperta\tsconosciuto"
           "\tignote_dopo_A\tpassate\tespansioni_B\tescluse_patte\tsuccessori_D\tviolazioni_W\tviolazioni_B\tdiscordanze\tk0\tk2\teq\tindefiniti"
           "\tconfrontate\tdiverse\tsaltate\tsec_piatte\tsec_A\tsec_B\tsec_D\tns_A\tns_B_per_esp\tns_D\n";
    const auto t_all = Clock::now();
    for (const Material& m : order) {
        const SliceRow r = solve_slice(m, db, T, m.pieces() <= 8 ? sample : sample / 100, out_dir);
        const Counters& x = r.a;
        const std::uint64_t pos = x.pos[0] + x.pos[1];
        auto sum = [](const std::uint64_t v[2]) { return v[0] + v[1]; };
        std::ostringstream line;
        line << r.name << '\t' << r.pieces << '\t' << r.placements << '\t' << pos << '\t' << sum(x.sm) << '\t' << sum(x.leaves) << '\t'
             << x.exc[0][1] + x.exc[1][1] << '\t' << x.exc[0][2] + x.exc[1][2] << '\t' << x.exc[0][4] + x.exc[1][4] << '\t'
             << x.exc[0][5] + x.exc[1][5] << '\t' << x.unknown << '\t' << r.sweeps << '\t' << r.b.expanded << '\t' << r.d.nf_draw << '\t'
             << r.d.succ << '\t' << r.d.viol[0] << '\t' << r.d.viol[1] << '\t' << r.d.mism << '\t' << r.d.k0 << '\t' << r.d.k2 << '\t'
             << r.d.eq << '\t' << r.d.undef << '\t' << r.cmp << '\t' << r.cmp_diff << '\t' << r.cmp_skipped << '\t' << r.tflat << '\t'
             << r.ta << '\t' << r.tb << '\t' << r.td << '\t' << (pos ? r.ta * 1e9 * T / static_cast<double>(pos) : 0) << '\t'
             << (r.b.expanded ? r.tb * 1e9 * T / static_cast<double>(r.b.expanded) : 0) << '\t'
             << (pos ? r.td * 1e9 * T / static_cast<double>(pos) : 0);
        tsv << line.str() << '\n' << std::flush;
        if (m.pieces() >= 7) std::cout << line.str() << "\n" << std::flush;
        if (std::find(to_dump.begin(), to_dump.end(), m.name()) != to_dump.end() && a.count("--lavoro")) {
            dump(*g_tab[static_cast<std::size_t>(pack(m))], a["--lavoro"] + "/E_" + m.name() + ".bin");
        }
    }
    std::cout << "fette " << order.size() << " secondi " << since(t_all) << '\n';
    return 0;
}

// ------------------------------------------------------------ stima
struct Est {
    std::string name;
    int pieces = 0;
    double placements = 0, valid_share = 0;
    std::uint64_t n = 0, kind[5] = {}, reason[dv::scan::kReasons] = {}, val[3] = {};
    std::uint64_t cap_succ = 0, cap_down[6] = {}, quiet_pos = 0, quiet_succ = 0, q_same = 0, q_men = 0, q_promo = 0;
    double t_cls = 0, t_cap = 0, t_quiet = 0, t_index = 0;
    std::uint64_t n_index = 0, n_cap = 0;
};

Est estimate(const Material& m, const fast::Values& values, std::uint64_t N, std::array<std::unique_ptr<MenKings>, 1296>& mks) {
    Est e;
    e.name = m.name();
    e.pieces = m.pieces();
    const MenKings mk(m);
    e.placements = static_cast<double>(mk.size());
    std::mt19937_64 rng(977u * static_cast<unsigned>(pack(m)) + 5u);
    std::vector<Masks> ps;
    std::uint64_t tried = 0;
    while (ps.size() < N && tried < N * 50) {
        ++tried;
        bool valid = false;
        const Masks p = position_at(mk, rng() % mk.size(), valid);
        if (valid) ps.push_back(p);
    }
    e.valid_share = tried ? static_cast<double>(ps.size()) / static_cast<double>(tried) : 0;
    e.n = ps.size() * 2;
    std::vector<Cls> cls(ps.size() * 2);
    auto t0 = Clock::now();
    for (std::size_t i = 0; i < ps.size(); ++i) {
        for (int s = 0; s < 2; ++s) {
            Masks p = ps[i];
            p.side = s;
            cls[i * 2 + static_cast<std::size_t>(s)] = fast::classify(p, values);
        }
    }
    e.t_cls = since(t0);
    Succ sc;
    std::vector<Masks> all;
    t0 = Clock::now();
    for (std::size_t i = 0; i < cls.size(); ++i) {
        const Cls& c = cls[i];
        if (c.kind != Kind::NonFoglia || c.reason != Reason::PresaAlTratto) continue;
        Masks p = ps[i / 2];
        p.side = static_cast<int>(i % 2);
        sc.of(p, true);
        ++e.n_cap;
        e.cap_succ += sc.out.size();
        for (const Masks& q : sc.out) {
            const int down = m.pieces() - std::popcount(q.w | q.b);
            ++e.cap_down[std::min(down, 5)];
            all.push_back(q);
        }
    }
    e.t_cap = since(t0);
    t0 = Clock::now();
    for (std::size_t i = 0; i < cls.size(); ++i) {
        const Cls& c = cls[i];
        ++e.kind[static_cast<int>(c.kind)];
        if (c.kind == Kind::NonFoglia) ++e.reason[static_cast<int>(c.reason)];
        if (c.kind == Kind::Foglia) ++e.val[static_cast<int>(c.value)];
        if (c.kind == Kind::SenzaMosse || (c.kind == Kind::NonFoglia && c.reason == Reason::PresaAlTratto)) continue;
        Masks p = ps[i / 2];
        p.side = static_cast<int>(i % 2);
        sc.of(p, false);
        ++e.quiet_pos;
        e.quiet_succ += sc.out.size();
        const std::uint32_t men = (p.w | p.b) & ~p.k;
        for (const Masks& q : sc.out) {
            const std::uint32_t men2 = (q.w | q.b) & ~q.k;
            if (men2 == men) ++e.q_same;
            else if (std::popcount(men2) == std::popcount(men)) ++e.q_men;
            else ++e.q_promo;
            all.push_back(q);
        }
    }
    e.t_quiet = since(t0);
    for (const Masks& q : all) {
        const Material mq = material_of(q);
        if (mq.white() < 1 || mq.black() < 1) continue;
        auto& slot = mks[static_cast<std::size_t>(pack(mq))];
        if (!slot) slot = std::make_unique<MenKings>(mq);
    }
    std::uint64_t sink = 0;
    t0 = Clock::now();
    for (const Masks& q : all) {
        const Material mq = material_of(q);
        if (mq.white() < 1 || mq.black() < 1) continue;
        sink += mks[static_cast<std::size_t>(pack(mq))]->index(q);
        ++e.n_index;
    }
    e.t_index = since(t0);
    if (sink == 42) std::cerr << "";
    return e;
}

int cmd_stima(std::map<std::string, std::string>& a) {
    const int T = std::max(1, std::atoi(a["--thread"].c_str()));
    std::vector<Material> list;
    for (const std::string& s : split(a["--fette"])) {
        Material m;
        if (!parse_material(s, m)) throw std::runtime_error("fetta non valida: " + s);
        list.push_back(m);
    }
    for (const std::string& s : split(a["--pezzi"])) {
        for (const Material& m : dv::scan::slices_with(std::atoi(s.c_str()))) list.push_back(m);
    }
    const std::uint64_t N = a.count("--n") ? std::strtoull(a["--n"].c_str(), nullptr, 10) : 100000;
    Db db = open_db(a["--db"], 10, T);
    std::vector<Est> res(list.size());
    std::atomic<std::size_t> next{0};
    std::vector<std::thread> th;
    for (int t = 0; t < T; ++t) {
        th.emplace_back([&]() {
            std::array<std::unique_ptr<MenKings>, 1296> mks;
            for (;;) {
                const std::size_t i = next.fetch_add(1);
                if (i >= list.size()) break;
                res[i] = estimate(list[i], *db.values, N, mks);
            }
        });
    }
    for (auto& t : th) t.join();
    std::ofstream f(a["--uscita"]);
    f << "fetta\tpezzi\tcollocazioni_per_tratto\tquota_valide\tcampione\tsenza_mosse\tfoglie\tV\tP\tS\tpresa_al_tratto\tpresa_avversaria"
         "\tnon_coperta\tsconosciuto\tsucc_presa\tgiu1\tgiu2\tgiu3\tgiu4\tgiu5\tpos_quiete\tsucc_quiete\tstessa_config\taltra_config\tpromozione"
         "\tns_classifica\tns_presa\tns_quiete\tns_indice\n";
    for (const Est& e : res) {
        f << e.name << '\t' << e.pieces << '\t' << e.placements << '\t' << e.valid_share << '\t' << e.n << '\t' << e.kind[1] << '\t'
          << e.kind[2] << '\t' << e.val[0] << '\t' << e.val[1] << '\t' << e.val[2] << '\t' << e.reason[1] << '\t' << e.reason[2] << '\t'
          << e.reason[4] << '\t' << e.reason[5] << '\t' << e.cap_succ << '\t' << e.cap_down[1] << '\t' << e.cap_down[2] << '\t'
          << e.cap_down[3] << '\t' << e.cap_down[4] << '\t' << e.cap_down[5] << '\t' << e.quiet_pos << '\t' << e.quiet_succ << '\t'
          << e.q_same << '\t' << e.q_men << '\t' << e.q_promo << '\t' << (e.n ? e.t_cls * 1e9 / static_cast<double>(e.n) : 0) << '\t'
          << (e.n_cap ? e.t_cap * 1e9 / static_cast<double>(e.n_cap) : 0) << '\t'
          << (e.quiet_pos ? e.t_quiet * 1e9 / static_cast<double>(e.quiet_pos) : 0) << '\t'
          << (e.n_index ? e.t_index * 1e9 / static_cast<double>(e.n_index) : 0) << '\n';
    }
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    try {
        if (argc < 2) throw std::runtime_error("uso: denso risolvi|stima ...");
        std::map<std::string, std::string> a;
        for (int i = 2; i + 1 < argc; i += 2) a[argv[i]] = argv[i + 1];
        if (!a.count("--thread")) a["--thread"] = "1";
        const std::string cmd = argv[1];
        if (cmd == "risolvi") return cmd_risolvi(a);
        if (cmd == "stima") return cmd_stima(a);
        throw std::runtime_error("comando sconosciuto: " + cmd);
    } catch (const std::exception& e) {
        std::cerr << "errore: " << e.what() << '\n';
        return 1;
    }
}
