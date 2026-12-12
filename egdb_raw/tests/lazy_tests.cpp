// Database::Loading::OnFirstUse against Loading::Eager on the real files
// (docs/APERTURA_DATABASE.md). Run only when DAMA_EGDB_DIR names the
// directory; otherwise SKIPPED (exit 77).
//
//   egdb_lazy_tests [random positions, default 10000000]
//
// Environment:
//   DAMA_EGDB_DIR            database directory (required)
//   DAMA_EGDB_LAZY_EXH       largest piece count tested exhaustively (default 4)
//   DAMA_EGDB_LAZY_THREADS   threads (default: hardware threads, at most 28)
//
// 1. Opening: the same manifest (text, SHA-256, files) and largest level; the
//    known SHA-256 of the 2-8 piece files (90 files) and of the 2-10 piece
//    files (192 files).
// 2. Coverage of every material 0..7 of each kind, both sides to move, on a
//    fresh OnFirstUse database (coverage calls are first uses).
// 3. Exhaustive: every valid position with at most EXH pieces, both sides to
//    move, on a fresh OnFirstUse database shared by all threads (one material
//    per work item): every answer equal to the Eager one.
// 4. Random: N positions -- 84% stored materials of every level (both
//    orientations, both sides to move; capture positions are not excluded, the
//    readers return the raw value for them as for any other), 5% a side without
//    pieces, 6% materials not covered (more than 5 per side, more pieces than
//    loaded, up to 14), 5% invalid positions (invalid_argument in both) -- on a
//    fresh OnFirstUse database: all threads walk the list in the same order, so
//    that they race on the first use of every file; then every thread walks the
//    first 100 000 positions again. Every answer equal to the Eager one.
// 5. FastReader over an OnFirstUse database == over the Eager one (checkpoints
//    up to 6 pieces, plain block scan above, files read on first use).
// 6. load_all(): afterwards the lazy database answers the same, and (2-8 only)
//    verify_crc / verify_decode give the same reports.
#include "egdb_raw/fast.hpp"
#include "egdb_raw/format.hpp"

#include <algorithm>
#include <atomic>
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

// 0..5 Result, 6 invalid_argument, 7 FormatError, 8 other exception.
template <class F>
int outcome(F f) {
    try {
        return static_cast<int>(f());
    } catch (const std::invalid_argument&) {
        return 6;
    } catch (const FormatError&) {
        return 7;
    } catch (const std::exception&) {
        return 8;
    }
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

// f(p) for every valid position with material m, both sides to move (as tests/fast_tests.cpp).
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
        int i = 0;
        while (i < n && sq[static_cast<std::size_t>(i)] + 1 == (i + 1 < n ? sq[static_cast<std::size_t>(i + 1)] : 32)) ++i;
        if (i == n) break;
        ++sq[static_cast<std::size_t>(i)];
        for (int j = 0; j < i; ++j) sq[static_cast<std::size_t>(j)] = j;
    }
}

template <class F>
void parallel(int threads, F&& f) {
    std::vector<std::thread> th;
    for (int t = 0; t < threads; ++t) th.emplace_back([&, t] { f(t); });
    for (auto& x : th) x.join();
}

std::unique_ptr<Database> lazy_open(const std::string& dir) { return Database::open(dir, 10, Database::Loading::OnFirstUse); }

}  // namespace

int main(int argc, char** argv) {
    const char* dir = std::getenv("DAMA_EGDB_DIR");
    if (dir == nullptr || *dir == '\0') {
        std::cout << "SKIPPED: DAMA_EGDB_DIR is not set\n";
        return 77;
    }
    const long long n_random = argc > 1 ? std::atoll(argv[1]) : 10000000;
    const int exh = env_int("DAMA_EGDB_LAZY_EXH", 4);
    const int T = std::max(1, env_int("DAMA_EGDB_LAZY_THREADS", std::min(28, static_cast<int>(std::thread::hardware_concurrency()))));

    // ---- 1. opening
    auto t0 = std::chrono::steady_clock::now();
    const std::unique_ptr<Database> eager = Database::open(dir);
    const double t_eager = seconds_since(t0);
    t0 = std::chrono::steady_clock::now();
    std::unique_ptr<Database> lazy = lazy_open(dir);
    const double t_lazy = seconds_since(t0);
    const int maxp = eager->max_pieces_loaded();
    std::cout << "database " << dir << ": pieces up to " << maxp << ", " << eager->manifest().files.size()
              << " files; open Eager " << t_eager << " s, OnFirstUse " << t_lazy << " s; " << T << " threads\n";
    CHECK(lazy->max_pieces_loaded() == maxp);
    CHECK(lazy->manifest().text == eager->manifest().text);
    CHECK(lazy->manifest().sha256_hex == eager->manifest().sha256_hex);
    CHECK(lazy->manifest().files.size() == eager->manifest().files.size());
    std::cout << "manifest " << lazy->manifest().sha256_hex << "\n";
    if (maxp == 8) {
        CHECK(lazy->manifest().files.size() == 90);
        CHECK(lazy->manifest().sha256_hex == "7a46c08f8bb16d9b378df4f0ea2f4e7971a309adef5b2c7f20153cb1349d946d");
    }
    if (maxp == 10) {
        CHECK(lazy->manifest().files.size() == 192);
        CHECK(lazy->manifest().sha256_hex == "98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985");
    }

    // ---- 2. coverage, every material
    {
        int diff = 0, n = 0;
        for (int bm = 0; bm <= 7; ++bm)
            for (int bk = 0; bk <= 7; ++bk)
                for (int wm = 0; wm <= 7; ++wm)
                    for (int wk = 0; wk <= 7; ++wk)
                        for (Color c : {Color::Black, Color::White}) {
                            const Material m{bm, bk, wm, wk};
                            ++n;
                            diff += lazy->coverage(m, c) == eager->coverage(m, c) ? 0 : 1;
                        }
        std::cout << "coverage: " << n << " (material, side), " << diff << " differences\n";
        CHECK(diff == 0);
    }

    // ---- 3. exhaustive
    {
        lazy = lazy_open(dir);
        std::vector<Material> ms;
        for (int pieces = 2; pieces <= std::min(exh, maxp); ++pieces)
            for (int nb = 1; nb < pieces; ++nb)
                for (int bk = 0; bk <= nb; ++bk)
                    for (int wk = 0; wk <= pieces - nb; ++wk) {
                        const Material m{nb - bk, bk, pieces - nb - wk, wk};
                        if (nb > 5 || pieces - nb > 5) continue;
                        ms.push_back(m);
                    }
        std::atomic<std::size_t> next{0};
        std::atomic<std::uint64_t> count{0}, diff{0};
        t0 = std::chrono::steady_clock::now();
        parallel(T, [&](int) {
            std::uint64_t c = 0, d = 0;
            for (std::size_t i; (i = next.fetch_add(1)) < ms.size();) {
                for_each_position(ms[i], [&](const Position& p) {
                    ++c;
                    d += outcome([&] { return lazy->lookup(p); }) == outcome([&] { return eager->lookup(p); }) ? 0 : 1;
                });
            }
            count += c;
            diff += d;
        });
        std::cout << "exhaustive up to " << std::min(exh, maxp) << " pieces: " << count << " positions, " << diff
                  << " differences (" << seconds_since(t0) << " s)\n";
        CHECK(diff == 0);
        CHECK(count > 0);
    }

    // ---- 4. random positions, threads racing on first use
    std::vector<Position> ps;
    std::vector<int> want;
    {
        std::mt19937_64 rng(2026);
        std::vector<Material> stored;
        for (int n = 2; n <= maxp; ++n)
            for (const Material& m : normalized_slices(n)) stored.push_back(m);
        ps.reserve(static_cast<std::size_t>(n_random));
        int kinds[4] = {0, 0, 0, 0};
        while (static_cast<long long>(ps.size()) < n_random) {
            const unsigned r = static_cast<unsigned>(rng() % 100);
            const Color c = (rng() & 1) ? Color::White : Color::Black;
            if (r < 84) {
                Material m = stored[rng() % stored.size()];
                if (rng() & 1) m = Material{m.wm, m.wk, m.bm, m.bk};
                ps.push_back(random_position(rng, m, c));
                ++kinds[0];
            } else if (r < 89) {  // one side without pieces
                const int k = 1 + static_cast<int>(rng() % 10);
                const int kings = static_cast<int>(rng() % (k + 1));
                ps.push_back(random_position(rng, (rng() & 1) ? Material{k - kings, kings, 0, 0} : Material{0, 0, k - kings, kings}, c));
                ++kinds[1];
            } else if (r < 95) {  // not covered: more than 5 per side or more pieces than loaded
                Material m;
                do {
                    m = Material{static_cast<int>(rng() % 8), static_cast<int>(rng() % 4), static_cast<int>(rng() % 8),
                                 static_cast<int>(rng() % 4)};
                } while (m.bm + m.bk == 0 || m.wm + m.wk == 0 || m.bm + m.bk + m.wm + m.wk > 14 ||
                         (m.bm + m.bk <= 5 && m.wm + m.wk <= 5 && m.bm + m.bk + m.wm + m.wk <= maxp));
                ps.push_back(random_position(rng, m, c));
                ++kinds[2];
            } else {  // invalid: overlapping colours, a man on its promotion row, or a king without a piece
                Position p = random_position(rng, stored[rng() % stored.size()], c);
                switch (rng() % 3) {
                    case 0: p.white |= p.black & (0u - p.black); break;
                    case 1: p.black |= 1u << (28 + rng() % 4), p.kings &= ~(0xF0000000u); break;
                    default: p.kings |= ~(p.black | p.white) & (0u - (~(p.black | p.white))); break;
                }
                ps.push_back(p);
                ++kinds[3];
            }
        }
        t0 = std::chrono::steady_clock::now();
        want.resize(ps.size());
        std::atomic<std::size_t> next{0};
        parallel(T, [&](int) {
            for (std::size_t i; (i = next.fetch_add(4096)) < ps.size();) {
                for (std::size_t j = i; j < std::min(ps.size(), i + 4096); ++j) want[j] = outcome([&] { return eager->lookup(ps[j]); });
            }
        });
        std::uint64_t by[9] = {};
        for (int w : want) ++by[w];
        std::cout << "random: " << ps.size() << " positions (" << kinds[0] << " stored materials, " << kinds[1] << " a side without pieces, "
                  << kinds[2] << " not covered, " << kinds[3] << " invalid); eager answers: win " << by[0] << " loss " << by[1]
                  << " draw " << by[2] << " unknown " << by[3] << " not_covered " << by[4] << " not_stored " << by[5]
                  << " invalid " << by[6] << " format_error " << by[7] << " other " << by[8] << " (" << seconds_since(t0) << " s)\n";
        CHECK(by[7] == 0 && by[8] == 0 && by[6] > 0 && by[4] > 0);

        lazy = lazy_open(dir);
        std::atomic<std::uint64_t> diff{0};
        t0 = std::chrono::steady_clock::now();
        parallel(T, [&](int t) {  // all threads in the same order: they race on every first use
            std::uint64_t d = 0;
            for (std::size_t j = static_cast<std::size_t>(t); j < ps.size(); j += static_cast<std::size_t>(T)) {
                d += outcome([&] { return lazy->lookup(ps[j]); }) == want[j] ? 0 : 1;
            }
            diff += d;
        });
        const double t1 = seconds_since(t0);
        lazy = lazy_open(dir);
        t0 = std::chrono::steady_clock::now();
        parallel(T, [&](int) {  // every thread the same 100 000 positions in the same order
            std::uint64_t d = 0;
            for (std::size_t j = 0; j < std::min<std::size_t>(ps.size(), 100000); ++j) {
                d += outcome([&] { return lazy->lookup(ps[j]); }) == want[j] ? 0 : 1;
            }
            diff += d;
        });
        std::cout << "random, OnFirstUse with " << T << " threads racing: " << diff << " differences (" << t1 << " s + "
                  << seconds_since(t0) << " s)\n";
        CHECK(diff == 0);
    }

    // ---- 5. FastReader over each
    {
        lazy = lazy_open(dir);
        const int fmax = std::min(6, maxp);
        const FastReader fe(*eager, fmax, T), fl(*lazy, fmax, T);
        std::atomic<std::uint64_t> diff{0};
        const std::size_t n = std::min<std::size_t>(ps.size(), 2000000);
        parallel(T, [&](int t) {
            std::uint64_t d = 0;
            for (std::size_t j = static_cast<std::size_t>(t); j < n; j += static_cast<std::size_t>(T)) {
                d += outcome([&] { return fl.lookup(ps[j]); }) == want[j] ? 0 : 1;
                d += outcome([&] { return fe.lookup(ps[j]); }) == want[j] ? 0 : 1;
            }
            diff += d;
        });
        std::cout << "FastReader (checkpoints up to " << fmax << "): " << n << " positions, " << diff << " differences\n";
        CHECK(diff == 0);
    }

    // ---- 6. load_all, verifications
    {
        lazy = lazy_open(dir);
        t0 = std::chrono::steady_clock::now();
        lazy->load_all();
        std::cout << "load_all: " << seconds_since(t0) << " s\n";
        std::uint64_t diff = 0;
        for (std::size_t j = 0; j < std::min<std::size_t>(ps.size(), 1000000); ++j) {
            diff += outcome([&] { return lazy->lookup(ps[j]); }) == want[j] ? 0 : 1;
        }
        CHECK(diff == 0);
        if (maxp <= 8) {
            const DecodeReport a = eager->verify_decode(), b = lazy_open(dir)->verify_decode();
            CHECK(a.errors == b.errors && a.positions == b.positions && a.codes == b.codes &&
                  a.compressed_subdbs == b.compressed_subdbs && a.single_value_subdbs == b.single_value_subdbs &&
                  a.padded_subdbs == b.padded_subdbs && a.max_padding == b.max_padding && b.ok());
            const CrcReport ca = eager->verify_crc(), cb = lazy_open(dir)->verify_crc();
            CHECK(ca.ok && cb.ok && ca.files.size() == cb.files.size());
            for (std::size_t i = 0; i < ca.files.size() && i < cb.files.size(); ++i) {
                CHECK(ca.files[i].name == cb.files[i].name && ca.files[i].actual == cb.files[i].actual);
            }
            std::cout << "verify_decode, verify_crc: same reports (" << cb.files.size() << " files)\n";
        }
    }
    std::cout << (g_failures == 0 ? "ALL PASSED" : "FAILED") << "\n";
    return g_failures == 0 ? 0 : 1;
}
