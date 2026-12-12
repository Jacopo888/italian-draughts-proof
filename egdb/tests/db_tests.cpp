// Tests of egdb against the trusted reader egdb_raw on the real database.
// Run only when DAMA_EGDB_DIR names the directory; otherwise they print
// SKIPPED and exit with 77 (CTest: "Skipped", never "Passed").
//
//   egdb_db_tests diff      random positions, every lookup entry point
//   egdb_db_tests cursor    exhaustive cursor / rank / unrank comparisons
//   egdb_db_tests threads   multi-thread stress against single-thread answers
//
// Environment: DAMA_EGDB_FAST_DIFF_N (default 5000000) positions for `diff`;
// DAMA_EGDB_FAST_CURSOR_6 (default 1) also runs the two 6-piece slices.
#include "egdb/egdb.hpp"
#include "egdb_raw/format.hpp"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <random>
#include <string>
#include <thread>
#include <vector>

namespace raw = egdb_raw;
namespace fmt = egdb_raw::format;

namespace {

int g_failures = 0;
int g_reported = 0;

egdb::Options shared_options() {
    egdb::Options o;
    if (const char* p = std::getenv("DAMA_EGDB_ACCELERATOR")) o.accelerator_path = p;
    if (const char* p = std::getenv("DAMA_EGDB_INDEX_IMAGE")) o.index_image = p;
    if (const char* p = std::getenv("DAMA_EGDB_FLAT_MEN")) o.flat_men_only = std::atoi(p) != 0;
    if (const char* p = std::getenv("DAMA_EGDB_ACCELERATOR_COPY")) o.accelerator_huge_copy = std::atoi(p) != 0;
    if (const char* p = std::getenv("DAMA_EGDB_FLAT_COPY")) o.accelerator_flat_huge_copy = std::atoi(p) != 0;
    if (const char* p = std::getenv("DAMA_EGDB_CHECKPOINT_COPY")) o.accelerator_checkpoint_huge_copy = std::atoi(p) != 0;
    if (const char* p = std::getenv("DAMA_EGDB_PREFETCH_LINES")) o.direct_prefetch_lines = std::atoi(p);
    return o;
}

void fail(const std::string& what) {
    ++g_failures;
    if (g_reported++ < 30) std::cerr << "FAIL: " << what << "\n";
}

std::unique_ptr<egdb::Database> open_test_database(const std::string& dir, const egdb::Options& options) {
    auto db = egdb::Database::open(dir, options);
    const int state = db->memory().image_state;
    if (!options.index_image.empty() && state != 1 && state != 2)
        fail("requested index image was neither mapped nor built");
    if (!options.index_image.empty() && std::getenv("DAMA_EGDB_REQUIRE_IMAGE_MAPPED") && state != 1)
        fail("prebuilt index image was not mapped");
    return db;
}

double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }

// Independent conversion core -> egdb_raw, square by square (not the bit trick of egdb).
raw::Position to_raw_slow(const dama::Position& p) {
    raw::Position r;
    for (int n = 1; n <= 32; ++n) {
        const std::uint32_t c = 1u << (n - 1), e = 1u << raw::square_to_bit(n);
        if (p.black & c) r.black |= e;
        if (p.white & c) r.white |= e;
        if (p.kings & c) r.kings |= e;
    }
    r.to_move = p.side == dama::BLACK ? raw::Color::Black : raw::Color::White;
    return r;
}

std::string pos_text(const dama::Position& p) {
    char b[160];
    std::snprintf(b, sizeof b, "core{white=%08x black=%08x kings=%08x side=%s} fen %s", p.white, p.black, p.kings,
                  p.side == dama::BLACK ? "B" : "W", dama::to_fen(p).c_str());
    return b;
}

// Expected value through egdb_raw (Invalid where it throws std::invalid_argument).
egdb::Value raw_value(const raw::Database& db, const dama::Position& p) {
    try {
        return egdb::from_raw(db.lookup(to_raw_slow(p)));
    } catch (const std::invalid_argument&) {
        return egdb::Value::Invalid;
    }
}

// Random position (core layout) of a material given as counts of black men,
// black kings, white men, white kings. Men avoid their promotion row.
dama::Position random_position(std::mt19937_64& rng, int bm, int bk, int wm, int wk, bool black_to_move) {
    dama::Position p{0, 0, 0, black_to_move ? dama::BLACK : dama::WHITE};
    std::uint32_t used = 0;
    auto place = [&](int count, std::uint32_t allowed, std::uint32_t& colour, bool king) {
        for (int i = 0; i < count; ++i) {
            int b;
            do b = static_cast<int>(rng() % 32);
            while (((used >> b) & 1u) || !((allowed >> b) & 1u));
            used |= 1u << b;
            colour |= 1u << b;
            if (king) p.kings |= 1u << b;
        }
    };
    // core: black men never on squares 29..32 (bits 28..31), white men never on 1..4 (bits 0..3)
    place(bm, 0x0FFFFFFFu, p.black, false);
    place(wm, 0xFFFFFFF0u, p.white, false);
    place(bk, 0xFFFFFFFFu, p.black, true);
    place(wk, 0xFFFFFFFFu, p.white, true);
    return p;
}

std::vector<raw::Material> loaded_slices(int maxp) {
    std::vector<raw::Material> v;
    for (int n = 2; n <= maxp; ++n)
        for (const raw::Material& m : fmt::normalized_slices(n)) v.push_back(m);
    return v;
}

// A mix of positions: stored materials in both orientations, every side to
// move; outside coverage; no pieces; 9-10 pieces; positions at block and
// subslice boundaries (made with egdb's unrank, whose correctness is checked
// against the trusted index function here too); invalid positions.
std::vector<dama::Position> make_positions(const raw::Database& rdb, const egdb::Database& fdb, std::size_t n,
                                           std::uint64_t seed) {
    std::mt19937_64 rng(seed);
    const std::vector<raw::Material> slices = loaded_slices(rdb.max_pieces_loaded());
    std::vector<dama::Position> out;
    out.reserve(n);
    while (out.size() < n) {
        const unsigned kind = static_cast<unsigned>(rng() % 100);
        if (kind < 78) {  // stored material, random orientation and side
            raw::Material m = slices[rng() % slices.size()];
            if (rng() & 1) m = raw::Material{m.wm, m.wk, m.bm, m.bk};
            out.push_back(random_position(rng, m.bm, m.bk, m.wm, m.wk, rng() & 1));
        } else if (kind < 86) {  // anything up to 6 pieces of each kind: no pieces, > 5 per side, ...
            int c[4];
            do {
                for (int& x : c) x = static_cast<int>(rng() % 7);
            } while (c[0] + c[1] + c[2] + c[3] > 14 || c[0] + c[2] > 24);
            out.push_back(random_position(rng, c[0], c[1], c[2], c[3], rng() & 1));
        } else if (kind < 90) {  // 9 and 10 pieces, at most 5 per side
            int nb = 4 + static_cast<int>(rng() % 2), nw = 5;
            if (rng() & 1) std::swap(nb, nw);
            const int bm = static_cast<int>(rng() % (nb + 1)), wm = static_cast<int>(rng() % (nw + 1));
            out.push_back(random_position(rng, bm, nb - bm, wm, nw - wm, rng() & 1));
        } else if (kind < 99) {  // boundaries: near a block start, subslice start, slice end
            const raw::Material m = slices[rng() % slices.size()];
            const egdb::Material em{m.bm, m.bk, m.wm, m.wk};
            const raw::Color c = fdb.stored(em, raw::Color::White) && (rng() & 1) ? raw::Color::White : raw::Color::Black;
            const std::uint64_t size = egdb::Database::slice_size(em);
            std::uint64_t idx;
            switch (rng() % 4) {
                case 0: idx = size - 1 - rng() % std::min<std::uint64_t>(size, 3); break;
                case 1: idx = rng() % std::min<std::uint64_t>(size, 3); break;
                case 2: {
                    const std::uint64_t subs = (size + (1ull << 31) - 1) >> 31;
                    const std::uint64_t s = rng() % subs;
                    idx = std::min(size - 1, (s << 31) + (rng() % 5) - std::min<std::uint64_t>(s << 31, 2));
                    break;
                }
                default: idx = rng() % size; break;
            }
            const raw::Position rp = egdb::Database::unrank_raw(em, c, idx);
            // trusted check of unrank: the index function of egdb_raw gives idx back
            const fmt::Pieces pc = fmt::split(rp);
            if (fmt::slice_index(pc) != idx) fail("unrank(" + std::to_string(idx) + ") does not rank back (egdb_raw index)");
            dama::Position p = egdb::from_raw(rp);
            if (rng() & 1) p = dama::color_swap(p);  // the other orientation of the same position
            out.push_back(p);
        } else {  // invalid
            dama::Position p = random_position(rng, 2, 1, 2, 1, rng() & 1);
            switch (rng() % 4) {
                case 0: p.white |= p.black & (0u - p.black); break;                  // overlap
                case 1: p.kings |= 1u << (rng() % 32) & ~(p.white | p.black); break;  // king on an empty square
                case 2: p.black |= 0x80000000u & ~p.white & ~p.kings; break;          // black man on 32
                default: p.white |= 0x00000001u & ~p.black & ~p.kings; break;         // white man on 1
            }
            out.push_back(p);
        }
    }
    return out;
}

const char* name(egdb::Value v) { return egdb::value_name(v); }

// ------------------------------------------------------------ diff
void check_all_entry_points(const raw::Database& rdb, const egdb::Database& fdb, const std::vector<dama::Position>& ps,
                            const char* label) {
    std::vector<egdb::Value> expected(ps.size());
    const double t0 = now();
    for (std::size_t i = 0; i < ps.size(); ++i) expected[i] = raw_value(rdb, ps[i]);
    const double t1 = now();
    std::size_t counts[9] = {};
    for (egdb::Value v : expected) ++counts[static_cast<int>(v)];
    std::size_t cheap_answered = 0, excluded = 0, wrong = 0;
    // single (core and raw layout), checked, conditional, two-phase
    for (std::size_t i = 0; i < ps.size(); ++i) {
        const dama::Position& p = ps[i];
        const egdb::Value e = expected[i];
        auto chk = [&](egdb::Value got, const char* entry) {
            if (got != e) {
                ++wrong;
                fail(std::string(label) + " " + entry + ": " + pos_text(p) + " egdb " + name(got) + " egdb_raw " + name(e));
            }
        };
        // conditional first: on a fresh database it must refuse (NotCheap) the blocks not decoded yet
        const egdb::Value c = fdb.lookup_if_cheap(p);
        if (c != egdb::Value::NotCheap) {
            ++cheap_answered;
            chk(c, "lookup_if_cheap");
        }
        chk(fdb.lookup(p), "lookup");
        if (fdb.lookup_if_cheap(p) != e) chk(egdb::Value::NotCheap, "lookup_if_cheap after lookup");
        if (egdb::to_raw(p).black != to_raw_slow(p).black || egdb::to_raw(p).white != to_raw_slow(p).white ||
            egdb::to_raw(p).kings != to_raw_slow(p).kings || egdb::to_raw(p).to_move != to_raw_slow(p).to_move) {
            fail("to_raw differs from the square-by-square conversion: " + pos_text(p));
        }
        chk(fdb.lookup(to_raw_slow(p)), "lookup(raw layout)");
        const egdb::Probe pr = fdb.prepare(p);
        chk(fdb.finish(pr), "prepare/finish");
        const egdb::Value x = fdb.lookup_checked(p);
        if (x == egdb::Value::Excluded) {
            ++excluded;
            dama::Position q = p;
            q.side ^= 1u;
            if (static_cast<int>(e) > 3 || !(dama::has_capture(p) || dama::has_capture(q))) {
                fail(std::string(label) + " lookup_checked: Excluded without a capture or for a non-value " + pos_text(p));
            }
        } else {
            chk(x, "lookup_checked");
            if (static_cast<int>(e) <= 3) {
                dama::Position q = p;
                q.side ^= 1u;
                if (dama::has_capture(p) || dama::has_capture(q)) fail("lookup_checked: capture not excluded " + pos_text(p));
            }
        }
    }
    // batch, in groups of random size (successor lists are 1..~40)
    {
        std::mt19937_64 rng(7);
        std::vector<egdb::Value> got(ps.size());
        for (std::size_t i = 0; i < ps.size();) {
            const std::size_t m = std::min<std::size_t>(ps.size() - i, 1 + rng() % 70);
            fdb.lookup_batch(ps.data() + i, m, got.data() + i);
            i += m;
        }
        for (std::size_t i = 0; i < ps.size(); ++i) {
            if (got[i] != expected[i]) {
                ++wrong;
                fail(std::string(label) + " lookup_batch: " + pos_text(ps[i]) + " egdb " + name(got[i]) + " egdb_raw " +
                     name(expected[i]));
            }
        }
    }
    const double t2 = now();
    std::cout << label << ": " << ps.size() << " positions; egdb_raw";
    for (int v = 0; v < 7; ++v) std::cout << " " << name(static_cast<egdb::Value>(v)) << "=" << counts[v];
    std::cout << "; conditional answered " << cheap_answered << ", excluded " << excluded << "; mismatches " << wrong
              << " (raw " << (t1 - t0) << " s, egdb all entry points " << (t2 - t1) << " s)\n";
}

int run_diff(const raw::Database& rdb, const std::string& dir) {
    std::size_t n = 5000000;
    if (const char* e = std::getenv("DAMA_EGDB_FAST_DIFF_N")) n = std::strtoull(e, nullptr, 10);
    {
        // Default options: flat arrays up to 5 pieces, lazy checkpoints.
        auto fdb = open_test_database(dir, shared_options());
        const std::vector<dama::Position> ps = make_positions(rdb, *fdb, n, 2026);
        check_all_entry_points(rdb, *fdb, ps, "diff[default]");
        // Second pass on the same positions: now most checkpoint lines are built,
        // so the conditional lookup answers and the "hit" path is exercised.
        check_all_entry_points(rdb, *fdb, ps, "diff[default, second pass]");
    }
    {
        // No flat arrays (every compressed subslice decoded from blocks); with
        // DAMA_EGDB_FAST_PREBUILD=T also every checkpoint line built at open by
        // T threads (reads the whole database).
        egdb::Options o;
        o.flat_max_pieces = 0;
        if (const char* p = std::getenv("DAMA_EGDB_INDEX_IMAGE")) o.index_image = p;
        if (const char* e = std::getenv("DAMA_EGDB_FAST_PREBUILD")) o.prebuild_threads = std::atoi(e);
        auto fdb = open_test_database(dir, o);
        const std::vector<dama::Position> ps = make_positions(rdb, *fdb, std::max<std::size_t>(n / 5, 1000), 4049);
        check_all_entry_points(rdb, *fdb, ps, o.prebuild_threads > 0 ? "diff[no flat, prebuilt]" : "diff[no flat]");
    }
    return 0;
}

// ------------------------------------------------------------ cursor
// Every position of (slice, colour): cursor position ranks back (trusted index
// function) and its value equals egdb_raw; decode_values gives the same values.
void cursor_slice(const raw::Database& rdb, const egdb::Database& fdb, const egdb::Material& m, raw::Color c,
                  std::uint64_t& total) {
    const std::uint64_t size = egdb::Database::slice_size(m);
    std::vector<std::uint8_t> vals(static_cast<std::size_t>(size));
    fdb.decode_values(m, c, 0, size, vals.data());
    egdb::Cursor cur(fdb, m, c);
    std::uint64_t expect_index = 0;
    std::size_t errs = 0;
    while (cur.next()) {
        if (cur.index() != expect_index) {
            fail("cursor index sequence broken");
            return;
        }
        const raw::Position rp = cur.raw_position();
        const fmt::Normalized nz = fmt::normalize(fmt::split(rp), rp.to_move);
        const bool ok_rank = !nz.reversed && nz.to_move == c && fmt::slice_index(nz.pieces) == cur.index() &&
                             fmt::count(nz.pieces) == raw::Material{m.bm, m.bk, m.wm, m.wk};
        const egdb::Value e = egdb::from_raw(rdb.lookup(rp));
        if ((!ok_rank || e != cur.value() || vals[cur.index()] != static_cast<std::uint8_t>(e) ||
             to_raw_slow(cur.position()).black != rp.black) &&
            errs++ < 5) {
            fail("cursor " + std::to_string(m.bm) + std::to_string(m.bk) + std::to_string(m.wm) + std::to_string(m.wk) +
                 (c == raw::Color::Black ? "b" : "w") + " index " + std::to_string(cur.index()) +
                 (ok_rank ? "" : " (position does not rank back)") + " egdb " + name(cur.value()) + " decode_values " +
                 std::to_string(vals[cur.index()]) + " egdb_raw " + name(e));
        }
        ++expect_index;
    }
    if (expect_index != size) fail("cursor produced " + std::to_string(expect_index) + " of " + std::to_string(size));
    total += size;
}

int run_cursor(const raw::Database& rdb, const std::string& dir) {
    bool with6 = true;
    if (const char* e = std::getenv("DAMA_EGDB_FAST_CURSOR_6")) with6 = std::atoi(e) != 0;
    for (int flat : {5, 0}) {
        egdb::Options o;
        o.flat_max_pieces = flat;
        if (flat == 5) o = shared_options();
        if (const char* p = std::getenv("DAMA_EGDB_INDEX_IMAGE")) o.index_image = p;
        auto fdb = open_test_database(dir, o);
        const double t0 = now();
        std::uint64_t total = 0;
        std::size_t slices = 0;
        for (int n = 2; n <= 4; ++n) {
            for (const raw::Material& rm : fmt::normalized_slices(n)) {
                const egdb::Material m{rm.bm, rm.bk, rm.wm, rm.wk};
                for (raw::Color c : {raw::Color::Black, raw::Color::White}) {
                    if (!fdb->stored(m, c)) continue;
                    cursor_slice(rdb, *fdb, m, c, total);
                    ++slices;
                }
            }
        }
        // A few complete 5- and 6-piece slices (both colours where stored).
        std::vector<egdb::Material> extra = {{3, 0, 2, 0}, {1, 1, 1, 2}, {0, 3, 0, 2}, {2, 1, 2, 0}};
        if (with6) {
            extra.push_back({0, 3, 0, 3});  // 6 pieces, kings only
            extra.push_back({3, 0, 3, 0});  // 6 pieces, men only
        }
        for (const egdb::Material& m : extra) {
            for (raw::Color c : {raw::Color::Black, raw::Color::White}) {
                if (!fdb->stored(m, c)) continue;
                cursor_slice(rdb, *fdb, m, c, total);
                ++slices;
            }
        }
        // A subslice boundary (index 2^31): the cursor crosses it. The first
        // slices larger than 2^31 have 8 pieces (FORMATO 2.3).
        egdb::Material big{};
        bool have_big = false;
        for (const raw::Material& rm : fmt::normalized_slices(8)) {
            if (rdb.max_pieces_loaded() >= 8 && fmt::slice_size(rm) > (1ull << 31) + 100000) {
                big = egdb::Material{rm.bm, rm.bk, rm.wm, rm.wk};
                have_big = true;
                break;
            }
        }
        if (!have_big) {
            std::cout << "cursor[flat " << flat << "]: no slice larger than 2^31 loaded, subslice crossing not tested\n";
        } else {
            const egdb::Material m = big;
            {
                egdb::Cursor cur(*fdb, m, raw::Color::Black, (1ull << 31) - 100000, (1ull << 31) + 100000);
                std::uint64_t k = 0;
                while (cur.next()) {
                    const raw::Position rp = cur.raw_position();
                    if (fmt::slice_index(fmt::split(rp)) != cur.index() || egdb::from_raw(rdb.lookup(rp)) != cur.value()) {
                        fail("cursor across subslice boundary, index " + std::to_string(cur.index()));
                        break;
                    }
                    ++k;
                }
                if (k != 200000) fail("cursor across subslice boundary: wrong count");
                std::cout << "cursor[flat " << flat << "]: crossed index 2^31 of slice " << m.bm << m.bk << m.wm << m.wk
                          << " (" << k << " positions)\n";
                total += k;
            }
        }
        std::cout << "cursor[flat " << flat << "]: " << slices << " (slice, colour) pairs, " << total
                  << " positions compared with egdb_raw (" << (now() - t0) << " s)\n";
    }
    // rank / unrank round trip on random indices of every slice up to 10 pieces.
    {
        auto fdb = open_test_database(dir, shared_options());
        std::mt19937_64 rng(31);
        std::size_t checked = 0;
        for (int n = 2; n <= 10; ++n) {
            for (const raw::Material& rm : fmt::normalized_slices(n)) {
                const egdb::Material m{rm.bm, rm.bk, rm.wm, rm.wk};
                const std::uint64_t size = egdb::Database::slice_size(m);
                if (size != fmt::slice_size(rm)) fail("slice_size differs from egdb_raw");
                for (int t = 0; t < 2000; ++t) {
                    const std::uint64_t idx = t < 2 ? (t == 0 ? 0 : size - 1) : rng() % size;
                    const raw::Color c = (t & 1) ? raw::Color::White : raw::Color::Black;
                    const dama::Position p = egdb::Database::unrank(m, c, idx);
                    egdb::Rank r;
                    // A symmetric slice with White to move is normalised to Black: skip that colour.
                    const bool symmetric = m.bm == m.wm && m.bk == m.wk;
                    if (symmetric && c == raw::Color::White) continue;
                    if (!fdb->rank(p, r) || r.index != idx || !(r.material == m) || r.color != c || r.reversed) {
                        fail("rank(unrank) round trip, slice " + std::to_string(m.bm) + std::to_string(m.bk) +
                             std::to_string(m.wm) + std::to_string(m.wk) + " index " + std::to_string(idx));
                    }
                    if (fmt::slice_index(fmt::split(egdb::to_raw(p))) != idx) fail("unrank differs from egdb_raw index");
                    // the colour-swapped position ranks to the same place
                    egdb::Rank r2;
                    if (!fdb->rank(dama::color_swap(p), r2) || r2.index != idx || !(r2.material == m) || r2.color != c) {
                        fail("rank of the colour-swapped position differs");
                    }
                    ++checked;
                }
            }
        }
        std::cout << "rank/unrank: " << checked << " round trips on all slices of 2..10 pieces\n";
    }
    (void)dir;
    return 0;
}

// ------------------------------------------------------------ threads
int run_threads(const raw::Database& rdb, const std::string& dir) {
    auto single = open_test_database(dir, shared_options());
    std::size_t n = 400000;
    if (const char* e = std::getenv("DAMA_EGDB_FAST_THREADS_N")) n = std::strtoull(e, nullptr, 10);
    const std::vector<dama::Position> ps = make_positions(rdb, *single, n, 555);
    std::vector<egdb::Value> ref(ps.size());
    for (std::size_t i = 0; i < ps.size(); ++i) ref[i] = single->lookup(ps[i]);
    // spot check against egdb_raw
    for (std::size_t i = 0; i < ps.size(); i += 97) {
        if (ref[i] != raw_value(rdb, ps[i])) fail("threads: single-thread answer differs from egdb_raw " + pos_text(ps[i]));
    }
    // A fresh database: every thread builds checkpoint lines while others read them.
    for (int round = 0; round < 2; ++round) {
        egdb::Options o;
        o.flat_max_pieces = round == 0 ? 0 : 5;
        if (round == 1) o = shared_options();
        if (const char* p = std::getenv("DAMA_EGDB_INDEX_IMAGE")) o.index_image = p;
        auto shared = open_test_database(dir, o);
        const int T = 8;
        std::atomic<std::size_t> bad{0};
        std::vector<std::thread> pool;
        for (int t = 0; t < T; ++t) {
            pool.emplace_back([&, t] {
                std::mt19937_64 rng(1000 + t);
                std::vector<egdb::Value> got(64);
                for (int rep = 0; rep < 3; ++rep) {
                    // each thread visits the positions in its own order, with all entry points
                    std::size_t i = (rng() % ps.size());
                    for (std::size_t step = 0; step < ps.size(); ++step, i = (i + 7919) % ps.size()) {
                        egdb::Value v;
                        switch ((step + t) % 4) {
                            case 0: v = shared->lookup(ps[i]); break;
                            case 1: v = shared->finish(shared->prepare(ps[i])); break;
                            case 2: v = shared->lookup_if_cheap(ps[i]); if (v == egdb::Value::NotCheap) v = ref[i]; break;
                            default: {
                                const std::size_t m = std::min<std::size_t>(64, ps.size() - i);
                                shared->lookup_batch(ps.data() + i, m, got.data());
                                for (std::size_t j = 0; j < m; ++j) {
                                    if (got[j] != ref[i + j]) bad.fetch_add(1);
                                }
                                v = ref[i];
                            }
                        }
                        if (v != ref[i]) bad.fetch_add(1);
                    }
                }
            });
        }
        // concurrently, a cursor on a 6-piece slice
        std::thread cursor_thread([&] {
            egdb::Cursor cur(*shared, egdb::Material{2, 1, 2, 1}, raw::Color::Black, 0, 3000000);
            std::uint64_t k = 0;
            while (cur.next()) {
                if (k++ % 61 == 0 && single->lookup(cur.position()) != cur.value()) bad.fetch_add(1);
            }
        });
        for (std::thread& th : pool) th.join();
        cursor_thread.join();
        if (bad.load() != 0) fail("threads: " + std::to_string(bad.load()) + " answers differ from the single-thread run");
        std::cout << "threads[flat " << o.flat_max_pieces << "]: " << T << " threads x 3 x " << ps.size()
                  << " lookups + cursor; differences " << bad.load() << "\n";
    }
    return 0;
}

// Additional full-database net: every sample has 9 or 10 pieces. Cycle
// through every normalised slice, both orientations and both sides to move.
int run_full(const raw::Database& rdb, const std::string& dir) {
    if (rdb.max_pieces_loaded() != 10) throw std::runtime_error("full test requires 2..10 files");
    auto fdb = open_test_database(dir, shared_options());
    std::vector<raw::Material> slices = fmt::normalized_slices(9);
    const auto ten = fmt::normalized_slices(10);
    slices.insert(slices.end(), ten.begin(), ten.end());
    std::mt19937_64 rng(981027);
    std::size_t n = 5000000;
    if (const char* e = std::getenv("DAMA_EGDB_FAST_DIFF_N")) n = std::max<std::size_t>(n, std::strtoull(e, nullptr, 10));
    std::vector<dama::Position> ps;
    ps.reserve(n);
    for (std::size_t i = 0; i < n; ++i) {
        raw::Material m = slices[i % slices.size()];
        if (rng() & 1) m = {m.wm, m.wk, m.bm, m.bk};
        ps.push_back(random_position(rng, m.bm, m.bk, m.wm, m.wk, rng() & 1));
    }
    std::cout << "full: " << slices.size() << " slices, exactly 9..10 pieces\n";
    check_all_entry_points(rdb, *fdb, ps, "full[9..10]");
    check_all_entry_points(rdb, *fdb, ps, "full[9..10, second pass]");
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    if (argc != 2) {
        std::cerr << "usage: egdb_db_tests diff|cursor|threads\n";
        return 2;
    }
    const char* dir = std::getenv("DAMA_EGDB_DIR");
    if (dir == nullptr || *dir == '\0') {
        std::cout << "SKIPPED: DAMA_EGDB_DIR is not set\n";
        return 77;
    }
    try {
        auto rdb = raw::Database::open(dir);
        std::cout << "database " << dir << ": pieces up to " << rdb->max_pieces_loaded() << ", manifest "
                  << rdb->manifest().sha256_hex << "\n";
        const std::string part = argv[1];
        if (part == "diff") run_diff(*rdb, dir);
        else if (part == "full") run_full(*rdb, dir);
        else if (part == "cursor") run_cursor(*rdb, dir);
        else if (part == "threads") run_threads(*rdb, dir);
        else {
            std::cerr << "unknown part " << part << "\n";
            return 2;
        }
    } catch (const std::exception& e) {
        std::cerr << "exception: " << e.what() << "\n";
        return 1;
    }
    if (g_failures != 0) {
        std::cout << "FAILED: " << g_failures << " failures\n";
        return 1;
    }
    std::cout << "OK\n";
    return 0;
}
