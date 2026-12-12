// Internal tests, run by `dama_core selftest` and by CTest.
//
// Contents:
//  1. board geometry against the neighbour table of REGOLE.md 2.3;
//  2. bitboard shifts against the geometry;
//  3. worked examples E1..E16 of REGOLE.md 8 (complete legal-move lists,
//     converted to positions by a small notation helper used only here);
//  4. FEN round-trips, tolerant input, invalid-FEN rejection;
//  5. on thousands of pseudo-random positions (fixed seed):
//       - fast generator == slow coordinate-based reference generator
//         (written separately below, literal application of REGOLE 5.2),
//       - no duplicate successors,
//       - count_successors == generate_successors size,
//       - has_capture == "reference finds a capture",
//       - T-symmetry: succ(T(p)) == T(succ(p)) as sets, T(T(p)) == p,
//       - FEN round-trip;
//  6. perft(p, d) == perft(T(p), d) on a few positions.
#include "selftest.hpp"

#include <algorithm>
#include <array>
#include <cstdint>
#include <set>
#include <sstream>
#include <string>
#include <tuple>
#include <vector>

#include "dama/core.hpp"
#include "geometry.hpp"

namespace dama {

namespace {

struct Ctx {
    std::ostream& log;
    int failures = 0;
    int checks = 0;
    void check(bool ok, const std::string& what) {
        ++checks;
        if (!ok) {
            ++failures;
            if (failures <= 50) log << "FAIL: " << what << "\n";
        }
    }
};

// --------------------------------------------------------------------------
// Slow reference generator, coordinate based, independent of bitboards.
// --------------------------------------------------------------------------
namespace slowref {

using Board = std::array<std::array<int, 8>, 8>;  // 0 empty, +1/+2 white man/king, -1/-2 black man/king

void sq_to_rc(int n, int& r, int& c) {  // n = 1..32
    r = (n - 1) / 4;
    c = 2 * ((n - 1) % 4) + (r % 2);
}
int rc_to_sq(int r, int c) { return 4 * r + c / 2 + 1; }

Board to_board(const Position& p) {
    Board b{};
    for (int n = 1; n <= 32; ++n) {
        int r, c;
        sq_to_rc(n, r, c);
        const Bitboard bit = Bitboard(1) << (n - 1);
        const int k = (p.kings & bit) ? 2 : 1;
        if (p.white & bit) b[r][c] = k;
        if (p.black & bit) b[r][c] = -k;
    }
    return b;
}

Position from_board(const Board& b, std::uint32_t side) {
    Position p{0, 0, 0, side};
    for (int r = 0; r < 8; ++r)
        for (int c = 0; c < 8; ++c) {
            if (b[r][c] == 0) continue;
            const Bitboard bit = Bitboard(1) << (rc_to_sq(r, c) - 1);
            if (b[r][c] > 0) p.white |= bit;
            else p.black |= bit;
            if (b[r][c] == 2 || b[r][c] == -2) p.kings |= bit;
        }
    return p;
}

struct Seq {
    int n, q, d;
    std::vector<int> v;
    Position result;
};

struct Gen {
    Board b;  // capturer removed from its origin; captured pieces stay
    int colour;
    bool king;
    int pr, pc;  // capturer's original kind is `king`
    std::vector<Seq>* out;
    std::vector<std::pair<int, int>> caps;
    std::vector<int> types;
    bool taken[8][8] = {};

    void finish(int r, int c) {
        Board res = b;
        for (auto [cr, cc] : caps) res[cr][cc] = 0;
        const int promoRow = colour > 0 ? 0 : 7;
        const bool k = king || r == promoRow;
        res[r][c] = colour * (k ? 2 : 1);
        Seq s;
        s.n = static_cast<int>(caps.size());
        s.q = king ? 1 : 0;
        s.d = static_cast<int>(std::count(types.begin(), types.end(), 1));
        s.v = types;
        s.result = from_board(res, colour > 0 ? BLACK : WHITE);
        out->push_back(s);
    }

    void rec(int r, int c) {
        static const int DR[4] = {-1, -1, 1, 1}, DC[4] = {-1, 1, -1, 1};
        bool any = false;
        for (int d = 0; d < 4; ++d) {
            if (!king && DR[d] != (colour > 0 ? -1 : 1)) continue;  // men capture forward only
            const int mr = r + DR[d], mc = c + DC[d], lr = r + 2 * DR[d], lc = c + 2 * DC[d];
            if (lr < 0 || lr > 7 || lc < 0 || lc > 7) continue;
            const int m = b[mr][mc];
            if (m == 0 || (m > 0) == (colour > 0)) continue;  // must be an opponent piece
            if (taken[mr][mc]) continue;                     // never jump the same piece twice
            const bool mk = (m == 2 || m == -2);
            if (!king && mk) continue;  // a man cannot capture a king
            if (b[lr][lc] != 0) continue;
            any = true;
            taken[mr][mc] = true;
            caps.push_back({mr, mc});
            types.push_back(mk ? 1 : 0);
            const int promoRow = colour > 0 ? 0 : 7;
            if (!king && lr == promoRow)
                finish(lr, lc);
            else
                rec(lr, lc);
            types.pop_back();
            caps.pop_back();
            taken[mr][mc] = false;
        }
        if (!any && !caps.empty()) finish(r, c);
    }
};

// Returns the set of legal successor positions, and whether a capture exists.
std::vector<Position> successors(const Position& p, bool* captureExists = nullptr) {
    const Board b = to_board(p);
    const int colour = p.side == WHITE ? 1 : -1;
    std::vector<Seq> seqs;
    for (int r = 0; r < 8; ++r)
        for (int c = 0; c < 8; ++c) {
            if (b[r][c] * colour <= 0) continue;
            Gen g;
            g.b = b;
            g.b[r][c] = 0;  // origin is free during the capture
            g.colour = colour;
            g.king = (b[r][c] == 2 || b[r][c] == -2);
            g.pr = r;
            g.pc = c;
            g.out = &seqs;
            g.rec(r, c);
        }
    std::vector<Position> res;
    if (captureExists) *captureExists = !seqs.empty();
    if (!seqs.empty()) {
        // Literal comparator of REGOLE 5.2: keep sequences not beaten by any other.
        auto key = [](const Seq& s) { return std::tie(s.n, s.q, s.d, s.v); };
        const Seq* best = &seqs[0];
        for (const Seq& s : seqs)
            if (key(*best) < key(s)) best = &s;
        for (const Seq& s : seqs)
            if (!(key(s) < key(*best)) && !(key(*best) < key(s))) res.push_back(s.result);
    } else {
        for (int r = 0; r < 8; ++r)
            for (int c = 0; c < 8; ++c) {
                const int v = b[r][c] * colour;
                if (v <= 0) continue;
                for (int dr : {-1, 1})
                    for (int dc : {-1, 1}) {
                        if (v == 1 && dr != (colour > 0 ? -1 : 1)) continue;
                        const int tr = r + dr, tc = c + dc;
                        if (tr < 0 || tr > 7 || tc < 0 || tc > 7 || b[tr][tc] != 0) continue;
                        Board nb = b;
                        nb[r][c] = 0;
                        const bool k = v == 2 || tr == (colour > 0 ? 0 : 7);
                        nb[tr][tc] = colour * (k ? 2 : 1);
                        res.push_back(from_board(nb, p.side ^ 1u));
                    }
            }
    }
    return res;
}

}  // namespace slowref

using PosSet = std::set<std::tuple<Bitboard, Bitboard, Bitboard, std::uint32_t>>;

PosSet to_set(const std::vector<Position>& v) {
    PosSet s;
    for (const Position& p : v) s.insert({p.white, p.black, p.kings, p.side});
    return s;
}

std::vector<Position> fast_succ(const Position& p) {
    SuccessorList l;
    generate_successors(p, l);
    return std::vector<Position>(l.begin(), l.end());
}

std::string set_str(const PosSet& s) {
    std::vector<std::string> v;
    for (auto& [w, b, k, side] : s) v.push_back(to_fen(Position{w, b, k, side}));
    std::sort(v.begin(), v.end());
    std::string out = "{";
    for (std::size_t i = 0; i < v.size(); ++i) out += (i ? " " : "") + v[i];
    return out + "}";
}

// --------------------------------------------------------------------------
// Notation helper (tests only): applies "a-b" or "a x b x c ..." (FID
// notation, extended form for captures) to p. Returns false if the move
// is geometrically malformed.
// --------------------------------------------------------------------------
bool apply_notation(const Position& p, const std::string& mv, Position& out) {
    std::vector<int> sq;
    bool capture = mv.find('x') != std::string::npos;
    {
        std::string tok;
        for (char ch : mv + (capture ? "x" : "-")) {
            if (ch == 'x' || ch == '-') {
                if (tok.empty()) return false;
                sq.push_back(std::stoi(tok));
                tok.clear();
            } else if (ch != ' ') {
                tok += ch;
            }
        }
    }
    if (sq.size() < 2) return false;
    slowref::Board b = slowref::to_board(p);
    const int colour = p.side == WHITE ? 1 : -1;
    int r, c;
    slowref::sq_to_rc(sq[0], r, c);
    const int piece = b[r][c];
    if (piece * colour <= 0) return false;
    b[r][c] = 0;
    for (std::size_t i = 1; i < sq.size(); ++i) {
        int r2, c2;
        slowref::sq_to_rc(sq[i], r2, c2);
        const int dr = r2 - r, dc = c2 - c;
        if (capture) {
            if ((dr != 2 && dr != -2) || (dc != 2 && dc != -2)) return false;
            const int mr = r + dr / 2, mc = c + dc / 2;
            if (b[mr][mc] * colour >= 0) return false;  // must jump an opponent piece
            b[mr][mc] = 0;
        } else {
            if ((dr != 1 && dr != -1) || (dc != 1 && dc != -1) || sq.size() != 2) return false;
        }
        r = r2;
        c = c2;
    }
    if (b[r][c] != 0) return false;
    const bool king = piece == 2 || piece == -2 || r == (colour > 0 ? 0 : 7);
    b[r][c] = colour * (king ? 2 : 1);
    out = slowref::from_board(b, p.side ^ 1u);
    return true;
}

// --------------------------------------------------------------------------
// 1-2. Geometry
// --------------------------------------------------------------------------
void test_geometry(Ctx& t) {
    // REGOLE.md 2.3: n -> SS, SD, GS, GD (0 = off board).
    static const int TABLE[32][4] = {
        {0, 0, 0, 5},     {0, 0, 5, 6},     {0, 0, 6, 7},     {0, 0, 7, 8},     {1, 2, 9, 10},    {2, 3, 10, 11},
        {3, 4, 11, 12},   {4, 0, 12, 0},    {0, 5, 0, 13},    {5, 6, 13, 14},   {6, 7, 14, 15},   {7, 8, 15, 16},
        {9, 10, 17, 18},  {10, 11, 18, 19}, {11, 12, 19, 20}, {12, 0, 20, 0},   {0, 13, 0, 21},   {13, 14, 21, 22},
        {14, 15, 22, 23}, {15, 16, 23, 24}, {17, 18, 25, 26}, {18, 19, 26, 27}, {19, 20, 27, 28}, {20, 0, 28, 0},
        {0, 21, 0, 29},   {21, 22, 29, 30}, {22, 23, 30, 31}, {23, 24, 31, 32}, {25, 26, 0, 0},   {26, 27, 0, 0},
        {27, 28, 0, 0},   {28, 0, 0, 0}};
    for (int s = 0; s < 32; ++s)
        for (int d = 0; d < 4; ++d) {
            const int expect = TABLE[s][d] - 1;  // bit index or -1
            t.check(geo::T.nb[s][d] == expect, "neighbour table square " + std::to_string(s + 1) + " dir " + std::to_string(d));
            const Bitboard sh = geo::shift(d, Bitboard(1) << s);
            t.check(sh == (expect >= 0 ? Bitboard(1) << expect : 0u),
                    "bitboard shift square " + std::to_string(s + 1) + " dir " + std::to_string(d));
            const int land = geo::T.land[s][d];
            const int expectLand = expect >= 0 ? geo::T.nb[expect][d] : -1;
            t.check(land == expectLand, "jump landing square " + std::to_string(s + 1));
        }
    // Rotation: square n <-> 33-n.
    for (int s = 0; s < 32; ++s) {
        const Position p{Bitboard(1) << s, 0, 0, WHITE};
        t.check(color_swap(p).black == (Bitboard(1) << (31 - s)), "T maps square n to 33-n");
    }
}

// --------------------------------------------------------------------------
// 3. Worked examples of REGOLE.md section 8.
// --------------------------------------------------------------------------
struct Example {
    const char* name;
    const char* fen;
    std::vector<std::string> moves;    // complete list of legal moves (notation)
    std::vector<std::string> results;  // expected successor positions given explicitly
};

void test_examples(Ctx& t) {
    const std::vector<Example> ex = {
        {"E1", "W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12",
         {"21-17", "21-18", "22-18", "22-19", "23-19", "23-20", "24-20"}, {}},
        {"E2", "W:W7,K14,28:B1", {"7-3", "7-4", "14-10", "14-11", "14-18", "14-19", "28-23", "28-24"}, {}},
        {"E3", "W:W29:B10,18,19,26", {"29x22x13x6"}, {}},
        {"E4", "W:WK21,31:B10,18,27", {"31x22x13x6"}, {}},
        {"E5", "W:WK23,31:B19,26,27", {"23x30x21"}, {}},
        {"E6", "W:WK23:B19,K28", {"23x32"}, {}},
        {"E7", "W:WK30:B10,12,18,K20,K26,27", {"30x21x14x5"}, {}},
        {"E8", "W:WK30:B10,K12,K18,20,K26,K27", {"30x21x14x5"}, {}},
        {"E9", "W:WK30:BK10,12,K18,20,26,K27", {"30x21x14x5"}, {}},
        {"E10", "W:WK31:B18,20,K27,K28", {"31x22x13", "31x24x15"}, {}},
        {"E11a", "W:W22:BK18", {"22-19"}, {}},
        {"E11b", "B:W22:BK18", {"18x27"}, {}},
        {"E12", "W:W10:B6,7", {"10x3"}, {"B:WK3:B7"}},
        {"E13", "W:WK27:B1,14,15,22,K23", {"27x20x11x18x27", "27x18x11x20x27"}, {"B:WK27:B1"}},
        {"E14", "W:WK22:B4,10,11,18,19,26", {"22x13x6x15x22x29", "22x15x6x13x22x29"}, {"B:WK29:B4"}},
        {"E15a", "W:W30:BK26,K27", {}, {}},
        {"E15b", "W:W29:B22,25,26", {}, {}},
        {"E16", "B:W14,15,23:B11", {"11x20x27"}, {}},
    };
    for (const Example& e : ex) {
        Position p;
        std::string err;
        if (!parse_fen(e.fen, p, &err)) {
            t.check(false, std::string(e.name) + ": FEN rejected: " + err);
            continue;
        }
        t.check(to_fen(p) == e.fen, std::string(e.name) + ": FEN is canonical");
        std::vector<Position> expect;
        for (const std::string& m : e.moves) {
            Position q;
            const bool ok = apply_notation(p, m, q);
            t.check(ok, std::string(e.name) + ": test move " + m + " applies");
            if (ok) expect.push_back(q);
        }
        PosSet ex1 = to_set(expect);
        for (const std::string& f : e.results) {
            Position q;
            t.check(parse_fen(f, q), std::string(e.name) + ": result FEN parses");
            t.check(ex1.count({q.white, q.black, q.kings, q.side}) == 1,
                    std::string(e.name) + ": stated result " + f + " matches stated move");
        }
        const PosSet got = to_set(fast_succ(p));
        t.check(got == ex1, std::string(e.name) + ": legal moves; expected " + set_str(ex1) + " got " + set_str(got));
        t.check(to_set(slowref::successors(p)) == ex1, std::string(e.name) + ": reference generator agrees");
        t.check(count_successors(p) == static_cast<int>(ex1.size()), std::string(e.name) + ": count_successors");
        // Symmetric version of every example.
        const Position tp = color_swap(p);
        PosSet tex;
        for (const Position& q : expect) {
            const Position tq = color_swap(q);
            tex.insert({tq.white, tq.black, tq.kings, tq.side});
        }
        t.check(to_set(fast_succ(tp)) == tex, std::string(e.name) + ": colour-swapped example");
    }
}

// --------------------------------------------------------------------------
// 4. FEN
// --------------------------------------------------------------------------
void test_fen(Ctx& t) {
    const Position init = initial_position();
    t.check(to_fen(init) == "W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12", "initial FEN");
    struct Tol {
        const char* in;
        const char* canon;
    };
    const Tol ok[] = {
        {"W:W7,K14,28:B1", "W:W7,K14,28:B1"},
        {"W:W28,K14,7:B1", "W:W7,K14,28:B1"},
        {"W:W7,K14,28:B1.", "W:W7,K14,28:B1"},
        {"[FEN \"W:W7,K14,28:B1\"]", "W:W7,K14,28:B1"},
        {"[FEN \"B:WK32:BK1.\"]", "B:WK32:BK1"},
        {"  W:W7,K14,28:B1  ", "W:W7,K14,28:B1"},
        {"\tW:W7,K14,28:B1\r\n", "W:W7,K14,28:B1"},
        {" [FEN \"W:W7,K14,28:B1.\"] ", "W:W7,K14,28:B1"},
        {"W:W:B.", "W:W:B"},
        {"W:W:B1", "W:W:B1"},
        {"B:W5:B", "B:W5:B"},
        {"W:W:B", "W:W:B"},
        {"W:WK1,K2,K3,K4:BK29,K30,K31,K32", "W:WK1,K2,K3,K4:BK29,K30,K31,K32"},
        {"B:W29,30:B4,3", "B:W29,30:B3,4"},
    };
    for (const Tol& c : ok) {
        Position p;
        std::string err;
        const bool parsed = parse_fen(c.in, p, &err);
        t.check(parsed, std::string("FEN accepted: '") + c.in + "' (" + err + ")");
        if (parsed) t.check(to_fen(p) == c.canon, std::string("FEN canonical form of '") + c.in + "'");
    }
    const char* bad[] = {
        "",
        "   ",
        "X:W1:B2",
        "w:W5:B6",
        "W:W0:B6",
        "W:W33:B6",
        "W:W5:B5",
        "W:W5,5:B6",
        "W:WK5,5:B",
        "W:W1:B6",    // white man on 1-4
        "W:W4:B6",
        "W:W5:B29",   // black man on 29-32
        "W:W5:B32",
        "W:W5,:B6",
        "W:W,5:B6",
        "W:WK:B6",
        "W:W5",
        "W:B6:W5",
        "W:W5:B6:",
        "W:W5:B6 x",
        "W:W5:B6..",
        "WW5:B6",
        "W:W5;B6",
        "W:W5:B6,,7",
        "W:Wk5:B6",
        "W:W5 6:B7",
        "[FEN \"W:W5:B6\"",
        "[FEN W:W5:B6]",
        "W:W100:B6",
        "W:W-5:B6",
        // Tightened in INTERFACCIA_CLI.md 1: no inner spaces, no leading zeros.
        "W :W5:B6",
        "W: W5:B6",
        "W:W 5:B6",
        "W:W5 :B6",
        "W:W5: B6",
        "W:W5, 7:B6",
        "W:W5 ,7:B6",
        "W:WK 5:B6",
        "W:W5:B6 .",
        "W:W05:B6",
        "W:WK05:B6",
        "W:W5:B06",
        "W:W00:B6",
        // The wrapper is exactly [FEN "..."], the dot goes inside it.
        "[FEN \"W:W5:B6\"].",
        "[FEN  \"W:W5:B6\"]",
        "[FEN\"W:W5:B6\"]",
        "[FEN \" W:W5:B6\"]",
        "[FEN \"W:W5:B6 \"]",
        "[FEN \"W:W5:B6\" ]",
        "[ FEN \"W:W5:B6\"]",
        "[fen \"W:W5:B6\"]",
        "[FEN \"\"]",
    };
    for (const char* b : bad) {
        Position p;
        t.check(!parse_fen(b, p), std::string("FEN rejected: '") + b + "'");
    }
    // Validity after parse.
    Position p;
    t.check(parse_fen("W:WK1:BK32", p) && is_valid(p), "kings on promotion rows are valid");
}

// --------------------------------------------------------------------------
// 5. Random positions
// --------------------------------------------------------------------------
struct Rng {
    std::uint64_t s;
    std::uint64_t next() {
        s ^= s << 13;
        s ^= s >> 7;
        s ^= s << 17;
        return s;
    }
    int below(int n) { return static_cast<int>(next() % static_cast<std::uint64_t>(n)); }
};

Position random_placement(Rng& rng, int maxPerSide, int kingPercent) {
    Position p{0, 0, 0, static_cast<std::uint32_t>(rng.below(2))};
    const int nw = rng.below(maxPerSide + 1), nb = rng.below(maxPerSide + 1);
    for (int colour = 0; colour < 2; ++colour) {
        const int n = colour == 0 ? nw : nb;
        for (int i = 0; i < n; ++i) {
            const Bitboard occ = p.white | p.black;
            if (occ == 0xFFFFFFFFu) break;
            int s;
            do s = rng.below(32);
            while (occ & (Bitboard(1) << s));
            const Bitboard b = Bitboard(1) << s;
            bool king = rng.below(100) < kingPercent;
            if (colour == 0 && (b & geo::PROMO_WHITE)) king = true;
            if (colour == 1 && (b & geo::PROMO_BLACK)) king = true;
            (colour == 0 ? p.white : p.black) |= b;
            if (king) p.kings |= b;
        }
    }
    return p;
}

void check_position(Ctx& t, const Position& p, int& captureCount) {
    const std::string f = to_fen(p);
    t.check(is_valid(p), "random position valid: " + f);
    // FEN round trip
    Position q;
    t.check(parse_fen(f, q) && q == p, "FEN round trip " + f);
    // Fast vs reference
    const std::vector<Position> fs = fast_succ(p);
    bool refCap = false;
    const PosSet fset = to_set(fs), rset = to_set(slowref::successors(p, &refCap));
    t.check(fset.size() == fs.size(), "no duplicate successors " + f);
    t.check(fset == rset, "fast == reference for " + f + "; fast " + set_str(fset) + " ref " + set_str(rset));
    t.check(has_capture(p) == refCap, "has_capture for " + f);
    t.check(has_legal_move(p) == !rset.empty(), "has_legal_move for " + f);
    Position opposite_side = p;
    opposite_side.side ^= 1u;
    bool opposite_capture = false;
    slowref::successors(opposite_side, &opposite_capture);
    t.check(has_capture_either_side(p) == (refCap || opposite_capture), "has_capture_either_side for " + f);
    t.check(count_successors(p) == static_cast<int>(fs.size()), "count_successors for " + f);
    if (refCap) ++captureCount;
    for (const Position& s : fs) t.check(is_valid(s), "successor valid: " + to_fen(s) + " from " + f);
    // T symmetry
    const Position tp = color_swap(p);
    t.check(color_swap(tp) == p, "T is an involution " + f);
    t.check(is_valid(tp), "T(p) valid " + f);
    PosSet tset;
    for (const Position& s : fs) {
        const Position ts = color_swap(s);
        tset.insert({ts.white, ts.black, ts.kings, ts.side});
    }
    t.check(to_set(fast_succ(tp)) == tset, "succ(T(p)) == T(succ(p)) for " + f);
}

void test_random(Ctx& t) {
    Rng rng{0x9E3779B97F4A7C15ull};
    int positions = 0, captures = 0;
    // (a) random placements: normal density, high king density, crowded boards.
    for (int i = 0; i < 2000; ++i) check_position(t, random_placement(rng, 12, 25), captures), ++positions;
    for (int i = 0; i < 1000; ++i) check_position(t, random_placement(rng, 12, 70), captures), ++positions;
    for (int i = 0; i < 500; ++i) check_position(t, random_placement(rng, 16, 50), captures), ++positions;
    // (b) positions from random games starting at the initial position.
    for (int g = 0; g < 60; ++g) {
        Position p = initial_position();
        for (int ply = 0; ply < 150; ++ply) {
            check_position(t, p, captures);
            ++positions;
            SuccessorList l;
            if (generate_successors(p, l) == 0) break;
            p = l.pos[rng.below(l.size)];
        }
    }
    t.log << "  random positions checked: " << positions << " (with captures: " << captures << ")\n";
}

// --------------------------------------------------------------------------
// 6. perft symmetry and small known values
// --------------------------------------------------------------------------
void test_perft(Ctx& t) {
    const Position init = initial_position();
    t.check(perft(init, 0) == 1, "perft depth 0");
    t.check(perft(init, 1) == 7, "perft(initial,1) == 7 (E1)");
    Position e15;
    parse_fen("W:W30:BK26,K27", e15);
    t.check(perft(e15, 0) == 1 && perft(e15, 1) == 0 && perft(e15, 3) == 0, "perft of a position without moves");
    const char* fens[] = {"W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12",
                          "W:WK30:B10,K12,K18,20,K26,K27", "W:WK22:B4,10,11,18,19,26", "B:W14,15,23:B11",
                          "W:WK27:B1,14,15,22,K23"};
    for (const char* f : fens) {
        Position p;
        parse_fen(f, p);
        for (int d = 1; d <= 5; ++d)
            t.check(perft(p, d) == perft(color_swap(p), d), std::string("perft symmetric ") + f + " d" + std::to_string(d));
    }
}

}  // namespace

int run_selftest(std::ostream& log) {
    Ctx t{log};
    struct Section {
        const char* name;
        void (*fn)(Ctx&);
    };
    const Section sections[] = {{"geometry", test_geometry}, {"examples E1-E16", test_examples}, {"FEN", test_fen},
                                {"random positions", test_random}, {"perft", test_perft}};
    for (const Section& s : sections) {
        const int before = t.failures, cbefore = t.checks;
        s.fn(t);
        log << (t.failures == before ? "ok   " : "FAIL ") << s.name << " (" << (t.checks - cbefore) << " checks, "
            << (t.failures - before) << " failures)\n";
    }
    log << (t.failures == 0 ? "selftest: all " : "selftest: FAILED ") << t.checks << " checks, " << t.failures
        << " failures\n";
    return t.failures;
}

}  // namespace dama
