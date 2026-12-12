// Audit 3: FastReader (the reader of the coherence scan's fast engine) against
// Database::lookup (the reader of the certificate checker), on the database
// directory given, for every slice of 2..8 pieces with 1..5 pieces per colour,
// both sides to move. For each (slice, side): S random valid positions compared
// with the flat slice kept (the scan keeps the slice itself flat), then S more
// with it dropped (checkpoint path). Prints one line per slice and a total.
//
//   diff_fast <dir> <samples per slice and side> <threads> [max pieces, default 8]
#include "egdb_raw/fast.hpp"
#include "egdb_raw/format.hpp"

#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <iostream>
#include <mutex>
#include <random>
#include <thread>
#include <vector>

using namespace egdb_raw;

static Position random_position(std::mt19937_64& rng, int wm, int wk, int bm, int bk, Color c) {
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
    // egdb bits: squares 1..4 = bits 0..3 (white men may not stand there), 29..32 = bits 28..31 (black men).
    place(bm, 0x0FFFFFFFu, p.black, false);
    place(wm, 0xFFFFFFF0u, p.white, false);
    place(bk, 0xFFFFFFFFu, p.black, true);
    place(wk, 0xFFFFFFFFu, p.white, true);
    p.to_move = c;
    return p;
}

int main(int argc, char** argv) {
    if (argc != 4 && argc != 5) {
        std::cerr << "uso: diff_fast <dir> <campioni> <thread>\n";
        return 2;
    }
    const std::string dir = argv[1];
    const std::uint64_t S = std::strtoull(argv[2], nullptr, 10);
    const int T = std::atoi(argv[3]);
    const int NMAX = argc == 5 ? std::atoi(argv[4]) : 8;
#ifdef A3_OLD
    auto db = Database::open(dir, 10);  // egdb_raw of commit 0cc0683 (the scan's executable)
    std::cout << "egdb_raw 0cc0683" << std::endl;
#else
    auto db = Database::open(dir, 10, Database::Loading::OnFirstUse);  // as cert::open_kingsrow2
    std::cout << "egdb_raw current" << std::endl;
#endif
    std::cout << "manifest " << db->manifest().sha256_hex << " max " << db->max_pieces_loaded() << std::endl;
    auto t0 = std::chrono::steady_clock::now();
    FastReader fr(*db, 8, T);
    std::cout << "fastreader built " << std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count() << " s"
              << std::endl;
    std::uint64_t total = 0, bad_total = 0, counts[7] = {};
    int slices = 0;
    for (int n = 2; n <= NMAX; ++n) {
        for (int w = 1; w <= 5; ++w) {
            const int b = n - w;
            if (b < 1 || b > 5) continue;
            for (int wk = 0; wk <= w; ++wk) {
                for (int bk = 0; bk <= b; ++bk) {
                    const int wm = w - wk, bm = b - bk;
                    ++slices;
                    for (int side = 0; side < 2; ++side) {
                        const Color c = side == 0 ? Color::White : Color::Black;
                        Locus at;
                        Result early;
                        std::mt19937_64 r0(12345 + n * 1000003 + wm * 7919 + wk * 104729 + bm * 13 + bk * 31 + side);
                        const Position p0 = random_position(r0, wm, wk, bm, bk, c);
                        const bool stored = fr.locate(p0, at, early);
                        if (!stored) {
                            std::cout << "slice " << wm << wk << bm << bk << " side " << side << " not stored: "
                                      << result_name(early) << std::endl;
                            ++bad_total;
                            continue;
                        }
                        for (int pass = 0; pass < 2; ++pass) {
                            const bool flat = pass == 0;
                            if (flat) fr.keep_flat(at.material, at.color, T);
                            std::atomic<std::uint64_t> bad{0}, dig_l{0}, dig_f{0};
                            std::atomic<std::uint64_t> hist[7];
                            for (auto& h : hist) h = 0;
                            std::mutex mu;
                            std::vector<std::thread> th;
                            for (int t = 0; t < T; ++t) {
                                th.emplace_back([&, t] {
                                    std::mt19937_64 rng(987654321ull * (t + 1) + slices * 7 + side * 3 + pass);
                                    const std::uint64_t mine = S / T + (static_cast<std::uint64_t>(t) < S % T ? 1 : 0);
                                    std::uint64_t sl = 0, sf = 0;  // order-independent digests of (position, value)
                                    auto mix = [](std::uint64_t x) {
                                        x ^= x >> 30; x *= 0xbf58476d1ce4e5b9ull; x ^= x >> 27; x *= 0x94d049bb133111ebull; return x ^ (x >> 31);
                                    };
                                    for (std::uint64_t i = 0; i < mine; ++i) {
                                        const Position p = random_position(rng, wm, wk, bm, bk, c);
                                        const Result a = db->lookup(p);
                                        const Result f = fr.lookup(p);
                                        ++hist[static_cast<int>(a)];
                                        const std::uint64_t h = mix((std::uint64_t{p.black} << 32 | p.white) ^ mix(p.kings * 2 + static_cast<int>(p.to_move)));
                                        sl += mix(h + static_cast<int>(a));
                                        sf += mix(h + static_cast<int>(f));
                                        if (a != f) {
                                            if (++bad <= 5) {
                                                std::lock_guard<std::mutex> l(mu);
                                                std::printf("MISMATCH %d%d%d%d side %d flat %d b=%08x w=%08x k=%08x lookup %s fast %s\n", wm,
                                                            wk, bm, bk, side, flat ? 1 : 0, p.black, p.white, p.kings,
                                                            result_name(a), result_name(f));
                                            }
                                        }
                                    }
                                    dig_l += sl;
                                    dig_f += sf;
                                });
                            }
                            for (auto& x : th) x.join();
                            if (flat) fr.drop_flat(at.material, at.color);
                            total += S;
                            bad_total += bad;
                            for (int h = 0; h < 7; ++h) counts[h] += hist[h];
                            std::printf("slice %d%d%d%d n %d side %d path %s samples %llu mismatches %llu (W %llu L %llu D %llu U %llu) digest_lookup %016llx digest_fast %016llx\n", wm, wk,
                                        bm, bk, n, side, flat ? "flat" : "checkpoint", (unsigned long long)S,
                                        (unsigned long long)bad.load(), (unsigned long long)hist[0].load(),
                                        (unsigned long long)hist[1].load(), (unsigned long long)hist[2].load(),
                                        (unsigned long long)hist[3].load(), (unsigned long long)dig_l.load(),
                                        (unsigned long long)dig_f.load());
                            std::fflush(stdout);
                        }
                    }
                }
            }
        }
    }
    std::printf("TOTAL slices %d comparisons %llu mismatches %llu unknown %llu notcovered %llu notstored %llu seconds %.0f\n", slices,
                (unsigned long long)total, (unsigned long long)bad_total, (unsigned long long)counts[3],
                (unsigned long long)counts[4], (unsigned long long)counts[5],
                std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count());
    return bad_total == 0 ? 0 : 1;
}
