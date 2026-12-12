// Move generation: captures (REGOLE.md 4), priorities (REGOLE.md 5),
// moves without capture (REGOLE.md 3), successors and perft.
//
// Structure, deliberately literal:
//   1. complete_capture_sequences: recursive enumeration of every complete
//      capture sequence of every piece of the side to move (the set C);
//   2. keep_legal: selection of the sequences of C not beaten by any other,
//      with the comparator `beats` written rule by rule (R1..R5);
//   3. Generator::successors: conversion to the set of distinct resulting
//      positions (REGOLE.md 5.5); moves without capture only if C is empty.
#include "dama_verify/rules.hpp"

#include <array>
#include <bit>
#include <cstdint>
#include <limits>
#include <string>
#include <vector>

namespace dv {

namespace {

std::size_t idx(int square) { return static_cast<std::size_t>(square - 1); }

// REGOLE.md 2.4 (FID 1.1.2.8, 1.1.4.2): White promotes on 1..4, Black on 29..32.
bool is_promotion_square(Side side, int square) {
    return side == Side::White ? (square >= 1 && square <= 4) : (square >= 29 && square <= 32);
}

// Directions in which a piece may step or jump.
// REGOLE.md 3 and 4.1 (FID 1.1.4.1, 1.1.5.3 a): a man only forwards;
// White forwards = up (SS, SD), Black forwards = down (GS, GD).
// REGOLE.md 3 and 4.1 (FID 1.1.4.8, 1.1.5.3 c): a king in all four directions.
bool may_go(Piece mover, Dir d) {
    switch (mover) {
        case Piece::WhiteMan: return d == Dir::UpLeft || d == Dir::UpRight;
        case Piece::BlackMan: return d == Dir::DownLeft || d == Dir::DownRight;
        case Piece::WhiteKing:
        case Piece::BlackKing: return true;
        case Piece::Empty: return false;
    }
    return false;
}

// Recursive enumeration of the capture sequences of one piece.
//
// Captured pieces are left on the board and only marked in `taken`; they are
// removed when the sequence is turned into a position (apply_capture). This
// follows FID 1.1.5.12 (pieces are removed only at the end) and, as shown in
// REGOLE.md 4.3, gives the same sequences as removing them at once.
class PieceCaptureSearch {
public:
    PieceCaptureSearch(const Position& pos, int origin, std::vector<CaptureSequence>& out)
        : pos_(pos), side_(pos.to_move), origin_(origin), out_(out) {
        cur_.origin = origin;
        cur_.mover = pos.board[idx(origin)];
        cur_.length = 0;
    }

    void run() { extend(origin_); }

private:
    // A landing square must be free (FID 1.1.5.6-1.1.5.9, REGOLE.md 4.1).
    // The origin square is free as soon as the mover leaves it
    // (REGOLE.md 4.2 "Casella di partenza" and 9.2, FID 1.1.6.4).
    // A square still holding a captured piece is not free (FID 1.1.5.12).
    bool is_free(int square) const {
        if (square == origin_) return true;
        return pos_.board[idx(square)] == Piece::Empty;
    }

    // Can the piece standing (virtually) on `from` capture the piece on
    // `over` = d(from), landing on `to` = d(over)? (REGOLE.md 2.3 last line, 4.1)
    bool can_jump(int from, Dir d, int& over, int& to) const {
        if (!may_go(cur_.mover, d)) return false;           // FID 1.1.5.3 a, c
        over = neighbour(from, d);
        if (over == 0) return false;
        to = neighbour(over, d);
        if (to == 0) return false;                          // REGOLE.md 2.3: both on board
        const Piece victim = pos_.board[idx(over)];
        if (!belongs_to(victim, opponent(side_))) return false;  // FID 1.1.6.2-1.1.6.3: never own pieces
        if (taken_[static_cast<std::size_t>(over)]) return false; // FID 1.1.6.4: never twice
        if (is_man(cur_.mover) && is_king(victim)) return false;  // FID 1.1.5.3 b: man takes only men
        if (!is_free(to)) return false;                     // FID 1.1.5.6
        return true;
    }

    void extend(int at) {
        // REGOLE.md 4.4 (FID 1.1.6.5): a man that reaches the opponent's base
        // during a capture stops there; the sequence is complete.
        const bool man_promoted =
            is_man(cur_.mover) && cur_.length > 0 && is_promotion_square(side_, at);

        bool jumped = false;
        if (!man_promoted) {
            for (const Dir d : kAllDirs) {
                int over = 0;
                int to = 0;
                if (!can_jump(at, d, over, to)) continue;
                jumped = true;
                // REGOLE.md 4.2 (FID 1.1.5.7, 1.1.5.9): the capture must go on
                // while a jump is possible, so only leaves are recorded.
                const auto k = static_cast<std::size_t>(cur_.length);
                cur_.landing[k] = static_cast<std::uint8_t>(to);
                cur_.captured[k] = static_cast<std::uint8_t>(over);
                cur_.captured_piece[k] = pos_.board[idx(over)];
                cur_.length += 1;
                taken_[static_cast<std::size_t>(over)] = true;
                extend(to);
                taken_[static_cast<std::size_t>(over)] = false;
                cur_.length -= 1;
            }
        }
        // REGOLE.md 5.1: a sequence is complete when no further jump is
        // allowed (k >= 1 is required, so the empty sequence is not recorded).
        if (!jumped && cur_.length > 0) out_.push_back(cur_);
    }

    const Position& pos_;
    Side side_;
    int origin_;
    std::vector<CaptureSequence>& out_;
    CaptureSequence cur_;
    std::array<bool, kSquares + 1> taken_{};  // squares whose piece is already captured
};

// Moves without capture (REGOLE.md 3), appended to `out`.
void append_quiet_moves(const Position& p, std::vector<Position>& out) {
    for (int from = 1; from <= kSquares; ++from) {
        const Piece mover = p.board[idx(from)];
        if (!belongs_to(mover, p.to_move)) continue;
        for (const Dir d : kAllDirs) {
            if (!may_go(mover, d)) continue;  // FID 1.1.4.1 (man forwards), 1.1.4.8 (king any way)
            const int to = neighbour(from, d);
            if (to == 0) continue;
            if (p.board[idx(to)] != Piece::Empty) continue;  // one step onto a free square
            Position q = p;
            q.board[idx(from)] = Piece::Empty;
            Piece placed = mover;
            // FID 1.1.4.2, 1.1.4.5: a man reaching the opponent's base is promoted.
            if (is_man(mover) && is_promotion_square(p.to_move, to)) {
                placed = (p.to_move == Side::White) ? Piece::WhiteKing : Piece::BlackKing;
            }
            q.board[idx(to)] = placed;
            q.to_move = opponent(p.to_move);
            out.push_back(q);
        }
    }
}

}  // namespace

int CaptureSequence::D() const {
    int d = 0;
    for (int i = 0; i < length; ++i) d += V(i);
    return d;
}

std::string CaptureSequence::notation() const {
    std::string s = std::to_string(origin);
    for (int i = 0; i < length; ++i) {
        s += 'x';
        s += std::to_string(landing[static_cast<std::size_t>(i)]);
    }
    return s;
}

void complete_capture_sequences(const Position& p, std::vector<CaptureSequence>& out) {
    out.clear();
    if (!validate(p)) return;
    // REGOLE.md 5.2 point 2: C contains the sequences of *all* pieces of the
    // side to move (REGOLE.md 5.4, 9.5; FID 1.1.8.1 point 9).
    for (int origin = 1; origin <= kSquares; ++origin) {
        if (!belongs_to(p.board[idx(origin)], p.to_move)) continue;
        PieceCaptureSearch search(p, origin, out);
        search.run();
    }
}

// REGOLE.md 5.2, the comparator, one line per rule.
bool beats(const CaptureSequence& s, const CaptureSequence& t) {
    // R1 (FID 1.1.6.6): more pieces captured wins.
    if (s.N() > t.N()) return true;
    if (s.N() < t.N()) return false;
    // R2 (FID 1.1.6.7): equal N -> capturing with a king wins.
    if (s.Q() > t.Q()) return true;
    if (s.Q() < t.Q()) return false;
    // R3 (FID 1.1.6.8): equal N and Q -> more kings captured wins.
    if (s.D() > t.D()) return true;
    if (s.D() < t.D()) return false;
    // R4 (FID 1.1.6.9): equal N, Q, D -> V compared lexicographically; at the
    // first index where the captured kinds differ, the king wins.
    // (Equal N means V(S) and V(T) have the same length.)
    for (int i = 0; i < s.N(); ++i) {
        if (s.V(i) > t.V(i)) return true;
        if (s.V(i) < t.V(i)) return false;
    }
    // R5 (FID 1.1.6.10): equal keys, neither beats the other.
    return false;
}

// REGOLE.md 5.2 point 3: S is legal iff no sequence of C beats S.
//
// `beats` is "K(S) > K(T)" for the lexicographic order on K = (N, Q, D, V),
// which is a total preorder. The linear scan below therefore ends on a
// sequence `top` with the maximal key (the key of `best` never decreases, and
// any later sequence with a larger key would have replaced it). A sequence S
// is beaten by some sequence iff K(S) < K(top) iff `top` beats S. The selftest
// cross-checks this against the literal quadratic definition.
void keep_legal(std::vector<CaptureSequence>& seqs) {
    if (seqs.empty()) return;
    std::size_t best = 0;
    for (std::size_t i = 1; i < seqs.size(); ++i) {
        if (beats(seqs[i], seqs[best])) best = i;
    }
    const CaptureSequence top = seqs[best];
    std::erase_if(seqs, [&top](const CaptureSequence& s) { return beats(top, s); });
}

// REGOLE.md 5.5: the piece goes from o to tk, p1..pk are removed, a man that
// ends on the opponent's base is promoted (REGOLE.md 4.4), then the turn passes.
Position apply_capture(const Position& p, const CaptureSequence& s) {
    Position q = p;
    if (s.length < 1 || s.length > kMaxJumps) return q;  // defensive; never produced
    q.board[idx(s.origin)] = Piece::Empty;  // first vacate o (tk may equal o, E13)
    for (int i = 0; i < s.length; ++i) q.board[idx(s.captured[static_cast<std::size_t>(i)])] = Piece::Empty;
    const int end = s.landing[static_cast<std::size_t>(s.length - 1)];
    Piece placed = s.mover;
    if (is_man(s.mover) && is_promotion_square(p.to_move, end)) {
        placed = (p.to_move == Side::White) ? Piece::WhiteKing : Piece::BlackKing;
    }
    q.board[idx(end)] = placed;
    q.to_move = opponent(p.to_move);
    return q;
}

bool Generator::successors(const Position& p, std::vector<Position>& out, std::string* error) {
    out.clear();
    if (!validate(p, error)) return false;

    complete_capture_sequences(p, seqs_);
    if (seqs_.empty()) {
        // REGOLE.md 5.2 point 1 (FID 1.1.6.1): moves without capture are legal
        // only when no capture exists. Distinct (from, to) pairs always give
        // distinct positions, so no duplicates arise here.
        append_quiet_moves(p, out);
        return true;
    }

    keep_legal(seqs_);  // priorities apply to sequences, before grouping (REGOLE.md 5.5, 9.3)

    // REGOLE.md 5.5: a move is identified by the position it produces.
    for (const CaptureSequence& s : seqs_) {
        const Position q = apply_capture(p, s);
        bool seen = false;
        for (const Position& r : out) {
            if (r == q) {
                seen = true;
                break;
            }
        }
        if (!seen) out.push_back(q);
    }
    return true;
}

std::vector<Position> successors(const Position& p) {
    Generator g;
    std::vector<Position> out;
    g.successors(p, out);
    return out;
}

// ============================================================ positions as masks
// A second writing, on masks, of two parts of the code above (rules.hpp,
// docs/SCANSIONE.md 1.1). Why each answers exactly like the literal code:
//
//   has_capture(p, side) == !complete_capture_sequences(p with side to move).empty().
//     PieceCaptureSearch::extend at length 0 tries the four directions with
//     can_jump; if one succeeds the recursion goes on and every branch ends in
//     a leaf of length >= 1, which is recorded; if none does, nothing is
//     recorded (the empty sequence never is). For a first jump can_jump checks:
//     a direction allowed to the mover (may_go), both squares on the board, an
//     opponent piece on `over` (not yet taken: taken_ is empty), not a king if
//     the mover is a man, `to` free (it cannot be the origin, two squares back
//     on the same diagonal). The promotion stop (REGOLE 4.4) only concerns
//     later jumps. has_capture checks exactly these conditions, square by
//     square, with the same neighbour table (Geometry below).
//   quiet_moves(p) == append_quiet_moves(p): for every own piece and every
//     allowed direction (may_go), one step onto a free square of the
//     neighbour table, promotion of a man that arrives on its last row, the
//     turn passes. The same loop on masks; distinct (from, to) pairs give
//     distinct positions, as in append_quiet_moves.
//
// The directions are dv::Dir (0 UpLeft, 1 UpRight, 2 DownLeft, 3 DownRight):
// may_go gives White men {0, 1}, Black men {2, 3}, kings {0..3}.
namespace {

std::uint32_t square_bit(int n) { return std::uint32_t{1} << (n - 1); }  // square n -> bit n-1

// For square s + 1 and direction d: `next` = bit of the neighbouring square;
// `over`, `land` = the square jumped over and the landing square of a jump
// (0 when either is off the board). Built from neighbour() (REGOLE.md 2.3).
struct Step {
    std::uint32_t next = 0, over = 0, land = 0;
};
struct Geometry {
    std::array<std::array<Step, 4>, kSquares> step{};
    Geometry() {
        for (int s = 1; s <= kSquares; ++s) {
            for (const Dir d : kAllDirs) {
                const int o = neighbour(s, d);
                const int t = o == 0 ? 0 : neighbour(o, d);
                Step& x = step[idx(s)][static_cast<std::size_t>(d)];
                x.next = o == 0 ? 0 : square_bit(o);
                if (o != 0 && t != 0) {
                    x.over = square_bit(o);
                    x.land = square_bit(t);
                }
            }
        }
    }
};
const Geometry kGeo;

// may_go on masks: a man of White {0, 1}, of Black {2, 3}; a king {0..3}.
int first_dir(bool king, int side) { return king || side == 0 ? 0 : 2; }
int last_dir(bool king, int side) { return king || side == 1 ? 3 : 1; }

// is_promotion_square on masks: White 1..4 (bits 0..3), Black 29..32 (bits 28..31).
constexpr std::uint32_t kPromotionRow[2] = {0x0000000Fu, 0xF0000000u};

// Calls f(q) for every move without capture of the side to move; stops when f returns false.
template <class F>
void each_quiet(const Masks& p, F&& f) {
    const std::uint32_t own = p.side == 0 ? p.w : p.b, empty = ~(p.w | p.b);
    for (std::uint32_t x = own; x != 0; x &= x - 1) {
        const std::uint32_t from = x & (0u - x);
        const int s = std::countr_zero(x);
        const bool king = (p.k & from) != 0;
        for (int d = first_dir(king, p.side); d <= last_dir(king, p.side); ++d) {
            const std::uint32_t to = kGeo.step[static_cast<std::size_t>(s)][static_cast<std::size_t>(d)].next;
            if ((empty & to) == 0) continue;  // one step onto a free square (to == 0: off the board)
            Masks q = p;
            if (p.side == 0) q.w = (q.w & ~from) | to;
            else q.b = (q.b & ~from) | to;
            q.k &= ~from;
            // FID 1.1.4.2: a man reaching the last row is promoted; a king stays a king.
            if (king || (to & kPromotionRow[p.side]) != 0) q.k |= to;
            q.side = 1 - p.side;
            if (!f(q)) return;
        }
    }
}

}  // namespace

Masks to_masks(const Position& p) {
    Masks r;
    for (int n = 1; n <= kSquares; ++n) {
        const Piece q = p.board[idx(n)];
        if (is_white(q)) r.w |= square_bit(n);
        if (is_black(q)) r.b |= square_bit(n);
        if (is_king(q)) r.k |= square_bit(n);
    }
    r.side = p.to_move == Side::White ? 0 : 1;
    return r;
}

Position to_position(const Masks& m) {
    Position p;
    for (int n = 1; n <= kSquares; ++n) {
        Piece q = Piece::Empty;
        if (m.w & square_bit(n)) q = (m.k & square_bit(n)) ? Piece::WhiteKing : Piece::WhiteMan;
        if (m.b & square_bit(n)) q = (m.k & square_bit(n)) ? Piece::BlackKing : Piece::BlackMan;
        p.board[idx(n)] = q;
    }
    p.to_move = m.side == 0 ? Side::White : Side::Black;
    return p;
}

bool masks_valid(const Masks& m) {
    const std::uint32_t men = ~m.k;
    return (m.w & men & kPromotionRow[0]) == 0 && (m.b & men & kPromotionRow[1]) == 0;
}

bool has_capture(const Masks& p, int side) {
    const std::uint32_t own = side == 0 ? p.w : p.b, opp = side == 0 ? p.b : p.w, empty = ~(p.w | p.b);
    for (std::uint32_t x = own; x != 0; x &= x - 1) {
        const int s = std::countr_zero(x);
        const bool king = (p.k >> s) & 1u;
        // an opponent piece (never an own piece); a man captures only men (FID 1.1.5.3 b)
        const std::uint32_t victims = king ? opp : opp & ~p.k;
        for (int d = first_dir(king, side); d <= last_dir(king, side); ++d) {
            const Step& st = kGeo.step[static_cast<std::size_t>(s)][static_cast<std::size_t>(d)];
            // both squares on the board (over, land != 0), the landing square free (FID 1.1.5.6)
            if ((victims & st.over) != 0 && (empty & st.land) != 0) return true;
        }
    }
    return false;
}

bool has_quiet_move(const Masks& p) {
    bool any = false;
    each_quiet(p, [&](const Masks&) {
        any = true;
        return false;
    });
    return any;
}

void quiet_moves(const Masks& p, std::vector<Masks>& out) {
    out.clear();
    each_quiet(p, [&](const Masks& q) {
        out.push_back(q);
        return true;
    });
}

// Square n -> 33 - n is bit i -> bit 31 - i.
Masks mirror(const Masks& p) {
    auto rev = [](std::uint32_t x) {
        std::uint32_t r = 0;
        for (int i = 0; i < 32; ++i) r |= ((x >> i) & 1u) << (31 - i);
        return r;
    };
    return Masks{rev(p.b), rev(p.w), rev(p.k), 1 - p.side};
}

Position mirror(const Position& p) {
    Position q;
    for (int n = 1; n <= kSquares; ++n) {
        Piece x = p.board[idx(n)];
        switch (x) {
            case Piece::WhiteMan: x = Piece::BlackMan; break;
            case Piece::WhiteKing: x = Piece::BlackKing; break;
            case Piece::BlackMan: x = Piece::WhiteMan; break;
            case Piece::BlackKing: x = Piece::WhiteKing; break;
            case Piece::Empty: break;
        }
        q.board[idx(kSquares + 1 - n)] = x;
    }
    q.to_move = opponent(p.to_move);
    return q;
}

namespace {

// Returns false on 64-bit overflow.
bool perft_rec(Generator& g, std::vector<std::vector<Position>>& levels, const Position& p,
               int depth, std::uint64_t& count) {
    if (depth == 0) {
        count = 1;
        return true;
    }
    std::vector<Position>& succ = levels[static_cast<std::size_t>(depth - 1)];
    g.successors(p, succ);  // p is valid: it is the root or a generated successor
    if (depth == 1) {
        count = succ.size();
        return true;
    }
    std::uint64_t total = 0;
    for (const Position& q : succ) {
        std::uint64_t sub = 0;
        if (!perft_rec(g, levels, q, depth - 1, sub)) return false;
        if (sub > std::numeric_limits<std::uint64_t>::max() - total) return false;
        total += sub;
    }
    count = total;
    return true;
}

}  // namespace

bool perft(const Position& p, int depth, std::uint64_t& count, std::string* error) {
    if (!validate(p, error)) return false;
    if (depth < 0) {
        if (error != nullptr) *error = "profondita negativa";
        return false;
    }
    Generator g;
    std::vector<std::vector<Position>> levels(static_cast<std::size_t>(depth));
    if (!perft_rec(g, levels, p, depth, count)) {
        if (error != nullptr) *error = "conteggio oltre 2^64";
        return false;
    }
    return true;
}

}  // namespace dv
