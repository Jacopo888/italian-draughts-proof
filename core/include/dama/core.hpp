// dama/core.hpp - public API of the fast Italian draughts move generator.
//
// Rules: docs/REGOLE.md (normative). CLI/FEN: docs/INTERFACCIA_CLI.md.
//
// ---------------------------------------------------------------------------
// Bit mapping
// ---------------------------------------------------------------------------
// Square n (FID numbering 1..32) is bit (n-1) of a 32-bit mask.
// Row r = (n-1)/4 counted from the top (Black's side, r=0) to the bottom
// (White's side, r=7); column c = 2*((n-1)%4) + (r%2), left to right as
// seen by White. So bits 0..3 are squares 1..4 (Black's base row, where
// White promotes) and bits 28..31 are squares 29..32 (White's base row,
// where Black promotes).
//
//          c=0  c=1  c=2  c=3  c=4  c=5  c=6  c=7
//   r=0     0    .    1    .    2    .    3    .      (squares 1..4)
//   r=1     .    4    .    5    .    6    .    7      (squares 5..8)
//   r=2     8    .    9    .   10    .   11    .
//   r=3     .   12    .   13    .   14    .   15
//   r=4    16    .   17    .   18    .   19    .
//   r=5     .   20    .   21    .   22    .   23
//   r=6    24    .   25    .   26    .   27    .
//   r=7     .   28    .   29    .   30    .   31      (squares 29..32)
//
// The 180-degree rotation maps square n to 33-n, i.e. bit i to bit 31-i:
// it is exactly a 32-bit bit reversal.
// ---------------------------------------------------------------------------
#pragma once

#include <cstdint>
#include <string>
#include <string_view>

namespace dama {

using Bitboard = std::uint32_t;

enum Color : std::uint32_t { WHITE = 0, BLACK = 1 };

// A position: masks of ALL white pieces, ALL black pieces, kings of both
// colours, and the side to move. Nothing else (no counters, no history).
// Invariants of a valid position: white & black == 0, kings within
// white|black, no white man on squares 1..4, no black man on 29..32.
struct Position {
    Bitboard white;
    Bitboard black;
    Bitboard kings;
    std::uint32_t side;  // WHITE or BLACK

    friend bool operator==(const Position&, const Position&) = default;
};

// Fixed-capacity successor list (no heap allocation). The capacity is far
// above anything reachable with <= 12 pieces per side; if an exotic
// position (from a FEN) ever exceeded it, generation throws
// std::length_error instead of silently truncating.
inline constexpr int MAX_SUCCESSORS = 256;

struct SuccessorList {
    Position pos[MAX_SUCCESSORS];
    int size;

    const Position* begin() const { return pos; }
    const Position* end() const { return pos + size; }
};

// Initial position, White to move.
Position initial_position();

// Structural validity as defined by INTERFACCIA_CLI.md section 1.
bool is_valid(const Position& p);

// All legal successor positions (REGOLE.md section 5), each exactly once
// (a move is identified by the position it produces, REGOLE.md 5.5).
// Order is unspecified. Returns out.size.
int generate_successors(const Position& p, SuccessorList& out);

// Number of distinct legal successors (== generate_successors(p).size),
// computed without building the list when no capture is available.
int count_successors(const Position& p);

// True iff the side to move has at least one capture (so captures are
// mandatory).
bool has_capture(const Position& p);

// True iff at least one legal successor exists. Does not enumerate capture
// sequences or count moves. Prefer this to count_successors(p) != 0.
bool has_legal_move(const Position& p);

// True iff White or Black could capture, regardless of p.side. Useful for
// the quiet-position precondition of an endgame database lookup.
bool has_capture_either_side(const Position& p);

// Colour-swap transform T: swap colours, rotate the board 180 degrees,
// swap the side to move. T is an involution and commutes with move
// generation: succ(T(p)) == T(succ(p)) as sets.
Position color_swap(const Position& p);

// Number of paths of exactly `depth` edges in the successor graph.
std::uint64_t perft(const Position& p, int depth);

// FEN (INTERFACCIA_CLI.md section 1). parse_fen is tolerant on input
// (any piece order, trailing '.', [FEN "..."] wrapper, surrounding spaces)
// and validates the result; on failure it returns false and, if `error`
// is non-null, stores a short reason. to_fen prints the canonical form.
bool parse_fen(std::string_view text, Position& out, std::string* error = nullptr);
std::string to_fen(const Position& p);

}  // namespace dama
