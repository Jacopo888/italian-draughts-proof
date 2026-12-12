// The functions on masks of movegen.cpp against the literal generator, and
// the colour symmetry T (rotation by 180 degrees with the colours exchanged)
// of both (docs/SCANSIONE.md 1.1, 1.7; DESIGN.md 4.3).
//
//   verify_movegen_tests          every position (both sides to move) of every
//                                 material with 1..4 pieces, and random positions
//                                 with 2..24 pieces (DAMA_MOVEGEN_RANDOM, default 2 000 000)
//   verify_movegen_tests cinque   the same, also every position with 5 pieces
//
// For every valid position p, with m = to_masks(p):
//   masks:     to_position(m) == p; masks_valid(m) == validate(p) (also on invalid p);
//              has_capture(m, s) == !complete_capture_sequences(p with s to move).empty(), s = W, B;
//              if the side to move has no capture: quiet_moves(m) == Generator::successors(p)
//              as sets, without repetitions, and has_quiet_move(m) == !successors(p).empty();
//   symmetry:  mirror(mirror(p)) == p, to_masks(mirror(p)) == mirror(m);
//              Generator::successors(mirror(p)) == mirror(Generator::successors(p)) as sets;
//              has_capture(mirror(m), 1 - s) == has_capture(m, s);
//              quiet_moves(mirror(m)) == mirror(quiet_moves(m)) as sets.
#include "dama_verify/rules.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <cstdlib>
#include <iostream>
#include <mutex>
#include <random>
#include <string>
#include <thread>
#include <vector>

using namespace dv;

namespace {

using Key = std::array<std::uint32_t, 4>;
Key key(const Masks& m) { return Key{m.w, m.b, m.k, static_cast<std::uint32_t>(m.side)}; }

struct Counts {
    std::uint64_t positions = 0, invalid = 0, quiet = 0, capture = 0, bad = 0;
    void add(const Counts& o) {
        positions += o.positions;
        invalid += o.invalid;
        quiet += o.quiet;
        capture += o.capture;
        bad += o.bad;
    }
};

std::mutex g_print;

void check(const Position& p, Counts& c, Generator& gen, std::vector<Position>& a, std::vector<Position>& b,
           std::vector<CaptureSequence>& seqs, std::vector<Masks>& q1, std::vector<Masks>& q2) {
    const Masks m = to_masks(p);
    std::uint64_t bad = 0;
    bad += to_position(m) == p ? 0 : 1;
    bad += masks_valid(m) == validate(p) ? 0 : 1;
    if (!validate(p)) {
        ++c.invalid;
        c.bad += bad;
        return;
    }
    ++c.positions;
    // has_capture == complete capture sequences exist, for both sides
    bool cap[2];
    for (int s = 0; s < 2; ++s) {
        Position x = p;
        x.to_move = s == 0 ? Side::White : Side::Black;
        complete_capture_sequences(x, seqs);
        cap[s] = !seqs.empty();
        bad += has_capture(m, s) == cap[s] ? 0 : 1;
    }
    gen.successors(p, a);
    std::vector<Key> ka, kb;
    for (const Position& x : a) ka.push_back(key(to_masks(x)));
    std::sort(ka.begin(), ka.end());
    bad += std::adjacent_find(ka.begin(), ka.end()) == ka.end() ? 0 : 1;
    quiet_moves(m, q1);
    if (!cap[m.side]) {
        ++c.quiet;
        for (const Masks& x : q1) kb.push_back(key(x));
        std::sort(kb.begin(), kb.end());
        bad += kb == ka ? 0 : 1;
        bad += std::adjacent_find(kb.begin(), kb.end()) == kb.end() ? 0 : 1;
        bad += has_quiet_move(m) == !a.empty() ? 0 : 1;
    } else {
        ++c.capture;
    }
    // T-symmetry
    const Position t = mirror(p);
    const Masks mt = mirror(m);
    bad += mirror(t) == p ? 0 : 1;
    bad += to_masks(t) == mt ? 0 : 1;
    bad += mirror(mt) == m ? 0 : 1;
    gen.successors(t, b);
    std::vector<Key> kt, km;
    for (const Position& x : b) kt.push_back(key(to_masks(x)));
    for (const Position& x : a) km.push_back(key(to_masks(mirror(x))));
    std::sort(kt.begin(), kt.end());
    std::sort(km.begin(), km.end());
    bad += kt == km ? 0 : 1;
    for (int s = 0; s < 2; ++s) bad += has_capture(mt, 1 - s) == has_capture(m, s) ? 0 : 1;
    quiet_moves(mt, q2);
    kt.clear();
    km.clear();
    for (const Masks& x : q2) kt.push_back(key(x));
    for (const Masks& x : q1) km.push_back(key(mirror(x)));
    std::sort(kt.begin(), kt.end());
    std::sort(km.begin(), km.end());
    bad += kt == km ? 0 : 1;
    if (bad != 0 && c.bad < 5) {
        std::lock_guard<std::mutex> g(g_print);
        std::cerr << "differenza in " << to_fen(p) << "\n";
    }
    c.bad += bad;
}

// Every placement of n pieces of any kinds on any squares, both sides to move.
Counts exhaustive(int n, int threads) {
    // the colex-ordered n-subsets of the 32 squares, split among the threads by the first subset index
    std::vector<std::array<int, 5>> sets;
    std::array<int, 5> s{};
    for (int i = 0; i < n; ++i) s[static_cast<std::size_t>(i)] = i;
    for (;;) {
        sets.push_back(s);
        int i = 0;
        while (i < n && s[static_cast<std::size_t>(i)] + 1 == (i + 1 < n ? s[static_cast<std::size_t>(i + 1)] : 32)) ++i;
        if (i == n) break;
        ++s[static_cast<std::size_t>(i)];
        for (int j = 0; j < i; ++j) s[static_cast<std::size_t>(j)] = j;
    }
    std::atomic<std::size_t> next{0};
    std::vector<Counts> per(static_cast<std::size_t>(threads));
    auto work = [&](int t) {
        Generator gen;
        std::vector<Position> a, b;
        std::vector<CaptureSequence> seqs;
        std::vector<Masks> q1, q2;
        Counts& c = per[static_cast<std::size_t>(t)];
        for (std::size_t i; (i = next.fetch_add(1)) < sets.size();) {
            int kinds = 1;
            for (int j = 0; j < n; ++j) kinds *= 4;
            for (int code = 0; code < kinds; ++code) {
                Position p;
                int x = code;
                for (int j = 0; j < n; ++j, x /= 4) p.board[static_cast<std::size_t>(sets[i][static_cast<std::size_t>(j)])] = static_cast<Piece>(1 + x % 4);
                for (int side = 0; side < 2; ++side) {
                    p.to_move = side == 0 ? Side::White : Side::Black;
                    check(p, c, gen, a, b, seqs, q1, q2);
                }
            }
        }
    };
    std::vector<std::thread> th;
    for (int t = 0; t < threads; ++t) th.emplace_back(work, t);
    for (auto& t : th) t.join();
    Counts all;
    for (const Counts& c : per) all.add(c);
    return all;
}

Counts random_positions(std::uint64_t count, int threads) {
    std::vector<Counts> per(static_cast<std::size_t>(threads));
    auto work = [&](int t) {
        std::mt19937_64 rng(20261113u + static_cast<std::uint64_t>(t));
        Generator gen;
        std::vector<Position> a, b;
        std::vector<CaptureSequence> seqs;
        std::vector<Masks> q1, q2;
        Counts& c = per[static_cast<std::size_t>(t)];
        for (std::uint64_t i = static_cast<std::uint64_t>(t); i < count; i += static_cast<std::uint64_t>(threads)) {
            Position p;
            const int pieces = 2 + static_cast<int>(rng() % 23);
            const int king_share = static_cast<int>(rng() % 5);  // 0: no kings ... 4: all kings
            for (int k = 0; k < pieces; ++k) {
                const int sq = static_cast<int>(rng() % 32);
                const bool white = rng() & 1;
                const bool king = static_cast<int>(rng() % 4) < king_share;
                Piece q = white ? (king ? Piece::WhiteKing : Piece::WhiteMan) : (king ? Piece::BlackKing : Piece::BlackMan);
                if (q == Piece::WhiteMan && sq < 4) q = Piece::WhiteKing;
                if (q == Piece::BlackMan && sq >= 28) q = Piece::BlackKing;
                p.board[static_cast<std::size_t>(sq)] = q;
            }
            p.to_move = (rng() & 1) ? Side::White : Side::Black;
            check(p, c, gen, a, b, seqs, q1, q2);
        }
    };
    std::vector<std::thread> th;
    for (int t = 0; t < threads; ++t) th.emplace_back(work, t);
    for (auto& t : th) t.join();
    Counts all;
    for (const Counts& c : per) all.add(c);
    return all;
}

}  // namespace

int main(int argc, char** argv) {
    const bool five = argc > 1 && std::string(argv[1]) == "cinque";
    const char* env = std::getenv("DAMA_MOVEGEN_RANDOM");
    const std::uint64_t random = env && *env ? std::strtoull(env, nullptr, 10) : 2'000'000;
    const char* tenv = std::getenv("DAMA_SCAN_TEST_THREADS");
    const int threads = std::max(1, tenv && *tenv ? std::atoi(tenv) : 3);
    std::uint64_t bad = 0;
    // The basis of the reading argument of SCANSIONE 1.7 (S1): the literal
    // neighbour table of REGOLE.md 2.3 is symmetric under the rotation:
    // neighbour(33 - n, opposite(d)) = 33 - neighbour(n, d) (0 stays 0), with
    // opposite: UpLeft <-> DownRight, UpRight <-> DownLeft. Checked on all 128 entries.
    {
        const Dir opposite[4] = {Dir::DownRight, Dir::DownLeft, Dir::UpRight, Dir::UpLeft};
        int wrong = 0;
        for (int n = 1; n <= kSquares; ++n) {
            for (const Dir d : kAllDirs) {
                const int a = neighbour(n, d), b = neighbour(kSquares + 1 - n, opposite[static_cast<int>(d)]);
                wrong += (a == 0 ? b == 0 : b == kSquares + 1 - a) ? 0 : 1;
            }
        }
        std::cout << "tabella dei vicini: " << wrong << " voci non simmetriche su 128\n";
        bad += static_cast<std::uint64_t>(wrong);
    }
    for (int n = 1; n <= (five ? 5 : 4); ++n) {
        const Counts c = exhaustive(n, threads);
        std::cout << "pezzi " << n << ": " << c.positions << " posizioni valide (" << c.quiet << " senza presa al tratto, "
                  << c.capture << " con presa), " << c.invalid << " non valide, " << c.bad << " differenze\n"
                  << std::flush;
        bad += c.bad;
    }
    const Counts r = random_positions(random, threads);
    std::cout << "casuali: " << r.positions << " posizioni valide (" << r.quiet << " senza presa al tratto, " << r.capture
              << " con presa), " << r.invalid << " non valide, " << r.bad << " differenze\n";
    bad += r.bad;
    std::cout << (bad == 0 ? "movegen tests: OK\n" : "movegen tests: FAILED\n");
    return bad == 0 ? 0 : 1;
}
