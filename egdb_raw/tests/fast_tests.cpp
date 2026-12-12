// Tests of the fast paths (fast.hpp) against Database::lookup(), on the real
// files. Run only when DAMA_EGDB_DIR names the directory; otherwise SKIPPED
// (exit 77).
//
//   egdb_fast_tests [random positions, default 5000000]
//
// Environment:
//   DAMA_EGDB_DIR          database directory (required)
//   DAMA_EGDB_FAST_MAXP    largest piece count used (checkpoints, random
//                          positions); default: every level loaded
//   DAMA_EGDB_FAST_FLAT    largest piece count kept flat; default min(6, MAXP)
//   DAMA_EGDB_FAST_EXH     largest piece count tested exhaustively; default 4
//
// 1. Exhaustive: every valid position of every material with at most EXH
//    pieces (both sides to move): plain lookup == checkpoint lookup == flat lookup.
// 2. Random: N positions, uniform over the stored slices with at most MAXP
//    pieces, random orientation and side to move: the same three answers
//    (flat only where kept flat); invalid positions throw in all paths.
// 3. Every value of every flat slice is reached by some position of test 1
//    (for slices with at most EXH pieces): the flat decoding is compared
//    index by index, not only on the sampled positions.
// 4. Threads: 8 threads repeat the random lookups and agree.
// 5. Colour symmetry (docs/SCANSIONE.md 1.7): in 1 and 2, lookup(T p) == lookup(p)
//    for the plain and the checkpoint lookup, T = rotation + colour exchange.
#include "egdb_raw/fast.hpp"
#include "egdb_raw/format.hpp"

#include <algorithm>
#include <chrono>
#include <cstdlib>
#include <iostream>
#include <random>
#include <string>
#include <thread>
#include <vector>

using namespace egdb_raw;
using namespace egdb_raw::format;

namespace {

int g_failures = 0;
#define CHECK(cond)                                                                    \
    do {                                                                               \
        if (!(cond)) {                                                                 \
            ++g_failures;                                                              \
            std::cerr << __FILE__ << ":" << __LINE__ << ": CHECK failed: " #cond "\n"; \
        }                                                                              \
    } while (0)

int env_int(const char* name, int fallback) {
    const char* v = std::getenv(name);
    return v && *v ? std::atoi(v) : fallback;
}

double seconds_since(std::chrono::steady_clock::time_point t0) {
    return std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
}

Position random_position(std::mt19937_64& rng, const Material& m, Color to_move) {
    Position p;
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
    place(m.bm, 0x0FFFFFFFu, p.black, false);
    place(m.wm, 0xFFFFFFF0u, p.white, false);
    place(m.bk, 0xFFFFFFFFu, p.black, true);
    place(m.wk, 0xFFFFFFFFu, p.white, true);
    p.to_move = to_move;
    return p;
}

// Calls f(p) for every valid position with material m (both sides to move):
// every set of occupied bits x every arrangement of the piece kinds on it.
template <class F>
void for_each_position(const Material& m, F&& f) {
    const int n = m.bm + m.bk + m.wm + m.wk;
    std::vector<int> kinds;  // 0 bm, 1 bk, 2 wm, 3 wk
    for (int i = 0; i < m.bm; ++i) kinds.push_back(0);
    for (int i = 0; i < m.bk; ++i) kinds.push_back(1);
    for (int i = 0; i < m.wm; ++i) kinds.push_back(2);
    for (int i = 0; i < m.wk; ++i) kinds.push_back(3);
    std::vector<int> sq(static_cast<std::size_t>(n));
    for (int i = 0; i < n; ++i) sq[static_cast<std::size_t>(i)] = i;
    for (;;) {
        std::vector<int> w = kinds;
        do {
            Position p;
            for (int i = 0; i < n; ++i) {
                const std::uint32_t b = 1u << sq[static_cast<std::size_t>(i)];
                const int k = w[static_cast<std::size_t>(i)];
                (k < 2 ? p.black : p.white) |= b;
                if (k == 1 || k == 3) p.kings |= b;
            }
            if (!is_valid(p)) continue;
            for (Color c : {Color::Black, Color::White}) {
                p.to_move = c;
                f(p);
            }
        } while (std::next_permutation(w.begin(), w.end()));
        // next combination (colex)
        int i = 0;
        while (i < n && sq[static_cast<std::size_t>(i)] + 1 == (i + 1 < n ? sq[static_cast<std::size_t>(i + 1)] : 32)) ++i;
        if (i == n) break;
        ++sq[static_cast<std::size_t>(i)];
        for (int j = 0; j < i; ++j) sq[static_cast<std::size_t>(j)] = j;
    }
}

// The colour symmetry T of DESIGN.md 4.3 (docs/SCANSIONE.md 1.7): rotation by
// 180 degrees (bit i -> bit 31 - i in this bit order too, FORMATO 3.1) with
// the colours and the side to move exchanged.
Position mirror(const Position& p) {
    Position q;
    q.black = rev32(p.white);
    q.white = rev32(p.black);
    q.kings = rev32(p.kings);
    q.to_move = p.to_move == Color::Black ? Color::White : Color::Black;
    return q;
}

}  // namespace

int main(int argc, char** argv) {
    const char* dir = std::getenv("DAMA_EGDB_DIR");
    if (dir == nullptr || *dir == '\0') {
        std::cout << "SKIPPED: DAMA_EGDB_DIR is not set\n";
        return 77;
    }
    const long long n_random = argc > 1 ? std::atoll(argv[1]) : 5000000;
    auto t0 = std::chrono::steady_clock::now();
    std::unique_ptr<Database> db = Database::open(dir);
    const int maxp = std::min(env_int("DAMA_EGDB_FAST_MAXP", db->max_pieces_loaded()), db->max_pieces_loaded());
    const int flatp = std::min(env_int("DAMA_EGDB_FAST_FLAT", 6), maxp);
    const int exh = std::min(env_int("DAMA_EGDB_FAST_EXH", 4), maxp);
    const int threads = static_cast<int>(std::max(1u, std::min(4u, std::thread::hardware_concurrency())));
    std::cout << "database " << dir << ", manifest " << db->manifest().sha256_hex << "; checkpoints up to " << maxp
              << " pieces, flat up to " << flatp << ", exhaustive up to " << exh << "\n";

    // Two readers: checkpoints only, and checkpoints + flat slices.
    FastReader cp(*db, maxp, threads);
    FastReader fl(*db, maxp, threads);
    std::uint64_t flat_bytes = 0;
    for (int n = 2; n <= flatp; ++n) {
        for (const Material& m : normalized_slices(n)) {
            for (Color c : {Color::Black, Color::White}) {
                if (db->coverage(Material{m.bm, m.bk, m.wm, m.wk}, c) != Coverage::Stored) continue;
                // coverage() takes an unnormalised material; m is normalised and stored for c iff
                // lookup reads (m, c) for positions of m with c to move that need no reversal.
                if (needs_reversal(m, c)) continue;
                flat_bytes += fl.keep_flat(m, c, threads);
            }
        }
    }
    std::cout << "built in " << seconds_since(t0) << " s: checkpoints " << cp.checkpoint_bytes() << " bytes, flat slices "
              << flat_bytes << " bytes\n";

    // 1 + 3. Exhaustive.
    {
        t0 = std::chrono::steady_clock::now();
        std::uint64_t tested = 0, wrong_cp = 0, wrong_fl = 0, flat_hits = 0, wrong_sym = 0;
        // For test 3: which indices of each flat slice were reached.
        std::vector<std::vector<bool>> seen;
        std::vector<std::pair<Material, Color>> seen_key;
        auto seen_of = [&](const Locus& at) -> std::vector<bool>& {
            for (std::size_t i = 0; i < seen_key.size(); ++i) {
                if (seen_key[i].first == at.material && seen_key[i].second == at.color) return seen[i];
            }
            seen_key.emplace_back(at.material, at.color);
            seen.emplace_back(slice_size(at.material), false);
            return seen.back();
        };
        for (int n = 2; n <= exh; ++n) {
            for (int nb = 1; nb <= 5; ++nb) {
                const int nw = n - nb;
                if (nw < 1 || nw > 5) continue;
                for (int bk = 0; bk <= nb; ++bk) {
                    for (int wk = 0; wk <= nw; ++wk) {
                        const Material m{nb - bk, bk, nw - wk, wk};
                        for_each_position(m, [&](const Position& p) {
                            const Result r = db->lookup(p);
                            ++tested;
                            if (cp.lookup(p) != r) ++wrong_cp;
                            if (fl.lookup(p) != r) ++wrong_fl;
                            // T-symmetry: lookup(T p) == lookup(p), the value being for the side to move.
                            if (db->lookup(mirror(p)) != r || cp.lookup(mirror(p)) != r) ++wrong_sym;
                            Locus at;
                            Result early;
                            if (fl.locate(p, at, early) && n <= flatp) {
                                ++flat_hits;
                                if (fl.flat_value(at.material, at.color, at.index) != r) ++wrong_fl;
                                seen_of(at)[at.index] = true;
                            }
                        });
                    }
                }
            }
        }
        std::uint64_t unseen = 0;
        for (const auto& v : seen) unseen += static_cast<std::uint64_t>(std::count(v.begin(), v.end(), false));
        std::cout << "exhaustive: " << tested << " positions, " << wrong_cp << " checkpoint differences, " << wrong_fl
                  << " flat differences, " << wrong_sym << " colour-symmetry differences, " << flat_hits << " flat reads over "
                  << seen.size() << " (slice, colour), " << unseen << " indices never reached, " << seconds_since(t0) << " s\n";
        CHECK(tested > 0 && wrong_cp == 0 && wrong_fl == 0 && wrong_sym == 0);
        // Every index of every stored (slice, colour) with <= exh pieces is reached exactly by the
        // positions of the unnormalised materials (FORMATO 3.3: normalisation is a bijection).
        CHECK(unseen == 0);
        // Valid positions of 2, 3, 4 pieces, both sides to move (docs/RISULTATI_SCANSIONE.md).
        if (exh == 4) CHECK(tested == 6976ull + 392064ull + 12418632ull);
    }

    // 2. Random positions.
    std::vector<Position> sample;
    std::vector<Result> sample_ref;
    {
        t0 = std::chrono::steady_clock::now();
        std::mt19937_64 rng(20261113);
        std::vector<Material> slices;
        for (int n = 2; n <= maxp; ++n)
            for (const Material& m : normalized_slices(n)) slices.push_back(m);
        std::uint64_t wrong_cp = 0, wrong_fl = 0, invalid_ok = 0, invalid = 0, wrong_sym = 0;
        for (long long i = 0; i < n_random; ++i) {
            const Material m = slices[rng() % slices.size()];
            const Material twin{m.wm, m.wk, m.bm, m.bk};
            const Position p = random_position(rng, (rng() & 1) ? m : twin, (rng() & 1) ? Color::White : Color::Black);
            const Result r = db->lookup(p);
            if (cp.lookup(p) != r) ++wrong_cp;
            if (fl.lookup(p) != r) ++wrong_fl;
            if (db->lookup(mirror(p)) != r || cp.lookup(mirror(p)) != r) ++wrong_sym;
            if (sample.size() < 200000) {
                sample.push_back(p);
                sample_ref.push_back(r);
            }
            if (i % 1000 == 0) {  // an invalid position: a white man on square 1..4
                Position q = p;
                const std::uint32_t free = ~(q.black | q.white) & 0xFu;
                if (free != 0) {
                    const std::uint32_t b = free & (0u - free);
                    q.white |= b;
                    q.kings &= ~b;
                    ++invalid;
                    int throws = 0;
                    try { (void)db->lookup(q); } catch (const std::invalid_argument&) { ++throws; }
                    try { (void)cp.lookup(q); } catch (const std::invalid_argument&) { ++throws; }
                    try { (void)fl.lookup(q); } catch (const std::invalid_argument&) { ++throws; }
                    if (throws == 3) ++invalid_ok;
                }
            }
        }
        std::cout << "random: " << n_random << " positions over " << slices.size() << " slices, " << wrong_cp
                  << " checkpoint differences, " << wrong_fl << " flat differences, " << wrong_sym
                  << " colour-symmetry differences; invalid " << invalid_ok << "/" << invalid << " refused by all, "
                  << seconds_since(t0) << " s\n";
        CHECK(wrong_cp == 0 && wrong_fl == 0 && invalid_ok == invalid && wrong_sym == 0);
    }

    // 4. Threads.
    {
        std::vector<int> diffs(8, 0);
        std::vector<std::thread> th;
        for (int t = 0; t < 8; ++t) {
            th.emplace_back([&, t] {
                for (std::size_t i = 0; i < sample.size(); ++i) {
                    const std::size_t j = (i * 7919 + static_cast<std::size_t>(t) * 104729) % sample.size();
                    const FastReader& r = (t & 1) ? fl : cp;
                    if (r.lookup(sample[j]) != sample_ref[j]) ++diffs[static_cast<std::size_t>(t)];
                }
            });
        }
        for (auto& x : th) x.join();
        int total = 0;
        for (int d : diffs) total += d;
        std::cout << "threads: 8 x " << sample.size() << " lookups, " << total << " differences\n";
        CHECK(total == 0);
    }

    std::cout << (g_failures == 0 ? "ALL PASSED" : "FAILED") << "\n";
    return g_failures == 0 ? 0 : 1;
}
