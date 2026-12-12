// dama_verify -- independent, trusted move generator for Italian draughts.
//
// Public API. The only normative source for the rules is docs/REGOLE.md
// (FID Regolamento Tecnico 2025, chapter 1.1). Every rule implemented in
// src/*.cpp cites the REGOLE.md section and the FID article it follows.
//
// Conventions:
//   * squares are numbered 1..32 exactly as in REGOLE.md 2.1/2.2;
//     Position::board[n - 1] holds the piece standing on square n;
//   * White moves "up" (towards row 0, squares 1..4), Black moves "down".
#pragma once

#include <array>
#include <cstdint>
#include <iosfwd>
#include <string>
#include <string_view>
#include <vector>

namespace dv {

inline constexpr int kSquares = 32;

enum class Piece : std::uint8_t {
    Empty = 0,
    WhiteMan = 1,   // "pedina bianca"
    WhiteKing = 2,  // "dama bianca"
    BlackMan = 3,   // "pedina nera"
    BlackKing = 4,  // "dama nera"
};

enum class Side : std::uint8_t { White = 0, Black = 1 };

struct Position {
    std::array<Piece, kSquares> board{};  // board[n - 1] = piece on square n
    Side to_move = Side::White;
    friend bool operator==(const Position&, const Position&) = default;
};

// ---------------------------------------------------------------- board.cpp
// Diagonal directions, named as in REGOLE.md 2.3 ("su" = towards row 0).
enum class Dir : std::uint8_t {
    UpLeft = 0,     // SS
    UpRight = 1,    // SD
    DownLeft = 2,   // GS
    DownRight = 3,  // GD
};
inline constexpr std::array<Dir, 4> kAllDirs = {Dir::UpLeft, Dir::UpRight, Dir::DownLeft,
                                                Dir::DownRight};

namespace detail {
// REGOLE.md 2.3, copied literally from the table (columns SS, SD, GS, GD;
// 0 = "–", off the board). Row index = square number; row 0 is unused.
// The selftest checks this table against the coordinate formulas of 2.2.
// (Moved here from board.cpp, unchanged, so that neighbour() is inline.)
inline constexpr std::array<std::array<std::uint8_t, 4>, kSquares + 1> kNeighbourTable = {{
    {0, 0, 0, 0},      // (unused)
    {0, 0, 0, 5},      // 1
    {0, 0, 5, 6},      // 2
    {0, 0, 6, 7},      // 3
    {0, 0, 7, 8},      // 4
    {1, 2, 9, 10},     // 5
    {2, 3, 10, 11},    // 6
    {3, 4, 11, 12},    // 7
    {4, 0, 12, 0},     // 8
    {0, 5, 0, 13},     // 9
    {5, 6, 13, 14},    // 10
    {6, 7, 14, 15},    // 11
    {7, 8, 15, 16},    // 12
    {9, 10, 17, 18},   // 13
    {10, 11, 18, 19},  // 14
    {11, 12, 19, 20},  // 15
    {12, 0, 20, 0},    // 16
    {0, 13, 0, 21},    // 17
    {13, 14, 21, 22},  // 18
    {14, 15, 22, 23},  // 19
    {15, 16, 23, 24},  // 20
    {17, 18, 25, 26},  // 21
    {18, 19, 26, 27},  // 22
    {19, 20, 27, 28},  // 23
    {20, 0, 28, 0},    // 24
    {0, 21, 0, 29},    // 25
    {21, 22, 29, 30},  // 26
    {22, 23, 30, 31},  // 27
    {23, 24, 31, 32},  // 28
    {25, 26, 0, 0},    // 29
    {26, 27, 0, 0},    // 30
    {27, 28, 0, 0},    // 31
    {28, 0, 0, 0},     // 32
}};
}  // namespace detail

// Neighbour of square n (1..32) in direction d, from the literal table of
// REGOLE.md 2.3; 0 means "off the board". Returns 0 for n outside 1..32.
inline int neighbour(int n, Dir d) {
    if (n < 1 || n > kSquares) return 0;
    const auto di = static_cast<std::size_t>(d);
    if (di > 3) return 0;
    return detail::kNeighbourTable[static_cast<std::size_t>(n)][di];
}

// Coordinates of REGOLE.md 2.2 (row 0 = Black's side, column 0 = left as seen
// by White). square_row/square_col require n in 1..32 (return -1 otherwise);
// square_at returns 0 if (r, c) is off the board or a light square.
int square_row(int n);
int square_col(int n);
int square_at(int r, int c);

// Helpers on pieces. Defined here (inline) so that the generator's inner
// loops do not pay a function call for each of them; the definitions were in
// board.cpp and are unchanged.
inline bool is_white(Piece p) { return p == Piece::WhiteMan || p == Piece::WhiteKing; }
inline bool is_black(Piece p) { return p == Piece::BlackMan || p == Piece::BlackKing; }
inline bool is_king(Piece p) { return p == Piece::WhiteKing || p == Piece::BlackKing; }
inline bool is_man(Piece p) { return p == Piece::WhiteMan || p == Piece::BlackMan; }
inline bool belongs_to(Piece p, Side s) { return s == Side::White ? is_white(p) : is_black(p); }
inline Side opponent(Side s) { return s == Side::White ? Side::Black : Side::White; }

// The initial position (REGOLE.md 2.4): Black men on 1..12, White men on
// 21..32, White to move.
Position initial_position();

// Validation (INTERFACCIA_CLI.md 1): every square holds a known piece code,
// to_move is White or Black, no white man on 1..4, no black man on 29..32.
// Returns true if valid; otherwise false and, if error != nullptr, a reason.
bool validate(const Position& p, std::string* error = nullptr);

// ------------------------------------------------------------------ fen.cpp
// Parses a FEN as in INTERFACCIA_CLI.md 1 (accepts surrounding spaces, one
// final dot, the [FEN "..."] wrapper, pieces in any order, empty lists).
// On success writes `out` (which is then valid) and returns true. On failure
// returns false, leaves `out` unspecified and writes a reason to *error.
bool parse_fen(std::string_view text, Position& out, std::string* error = nullptr);

// Canonical FEN (INTERFACCIA_CLI.md 1). Precondition: validate(p).
// For an invalid position it returns the string "INVALID".
std::string to_fen(const Position& p);

// -------------------------------------------------------------- movegen.cpp
// A complete capture sequence S (REGOLE.md 5.1).
inline constexpr int kMaxJumps = 32;  // every jump captures a distinct piece
struct CaptureSequence {
    int origin = 0;                              // o
    Piece mover = Piece::Empty;                  // the capturing piece, as it stood on o
    int length = 0;                              // k = N(S)
    std::array<std::uint8_t, kMaxJumps> landing{};   // t1..tk (squares)
    std::array<std::uint8_t, kMaxJumps> captured{};  // p1..pk (squares)
    std::array<Piece, kMaxJumps> captured_piece{};   // kind of p1..pk

    // The key K(S) = (N, Q, D, V) of REGOLE.md 5.1.
    int N() const { return length; }
    int Q() const { return is_king(mover) ? 1 : 0; }
    int D() const;
    int V(int i) const { return is_king(captured_piece[static_cast<std::size_t>(i)]) ? 1 : 0; }

    // Extended notation "o x t1 x ... x tk", e.g. "30x21x14x5".
    std::string notation() const;
};

// All complete capture sequences of all pieces of the side to move
// (the set C of REGOLE.md 5.2). Precondition: validate(p). `out` is cleared.
void complete_capture_sequences(const Position& p, std::vector<CaptureSequence>& out);

// "S beats T" exactly as the comparator of REGOLE.md 5.2 (R1..R5).
bool beats(const CaptureSequence& s, const CaptureSequence& t);

// Keeps, in place, only the legal sequences: those beaten by no other
// sequence of the vector (REGOLE.md 5.2 point 3).
void keep_legal(std::vector<CaptureSequence>& seqs);

// Position produced by a capture sequence (REGOLE.md 5.5).
Position apply_capture(const Position& p, const CaptureSequence& s);

// Successor generator. It owns scratch buffers that are reused between calls,
// so after warm-up no heap allocation happens per call or per move.
class Generator {
public:
    // Fills `out` with the distinct legal successor positions of p
    // (REGOLE.md 3, 4, 5; one entry per distinct resulting position, 5.5),
    // in unspecified order. Returns false (and an error) if p is invalid.
    bool successors(const Position& p, std::vector<Position>& out, std::string* error = nullptr);

private:
    std::vector<CaptureSequence> seqs_;
};

// Convenience wrapper (allocates). Returns an empty list for invalid input.
std::vector<Position> successors(const Position& p);

// ------------------------------------------------- movegen.cpp: positions as masks
// The same position as three 32-bit masks and the side to move: bit n-1 =
// square n (the masks of the 13-byte key of CERTIFICATI 5.5.2). Used by the
// consistency scan (docs/SCANSIONE.md 1.1): for a position WITHOUT a capture
// its successors are quiet_moves(), for a position with a capture they are
// Generator::successors. The functions below are a second writing of
// REGOLE.md 3 and of the first jump of REGOLE.md 4.1 on masks, next to the
// literal one; equal to it by the argument in movegen.cpp, by exhaustive and
// random tests (tests/movegen_tests.cpp) and by scripts/confronta.py against
// core/ and ref/ (command `maschere`).
struct Masks {
    std::uint32_t w = 0, b = 0, k = 0;  // white pieces, black pieces, kings
    int side = 0;                        // 0 = White to move, 1 = Black to move
    friend bool operator==(const Masks&, const Masks&) = default;
};
Masks to_masks(const Position& p);
Position to_position(const Masks& m);
// validate() for a position made of known piece codes (masks disjoint, kings
// on occupied squares): no white man on 1..4, no black man on 29..32.
bool masks_valid(const Masks& m);
// REGOLE.md 4.1: `side` has a first jump. Equal to
// !complete_capture_sequences(p with `side` to move).empty().
bool has_capture(const Masks& p, int side);
// REGOLE.md 3: moves without capture of the side to move (one step onto a
// free square, men forwards only, promotion on the last row). When p has no
// capture they are exactly Generator::successors(p), each once.
bool has_quiet_move(const Masks& p);
void quiet_moves(const Masks& p, std::vector<Masks>& out);
// T of DESIGN.md 4.3: rotation by 180 degrees (square n -> 33 - n) with the
// colours and the side to move exchanged. T(T(p)) = p.
Masks mirror(const Masks& p);
Position mirror(const Position& p);

// Number of paths of exactly `depth` edges in the graph of distinct
// successors (INTERFACCIA_CLI.md 2). Returns false if p is invalid, depth < 0
// or the count overflows 64 bits.
bool perft(const Position& p, int depth, std::uint64_t& count, std::string* error = nullptr);

// ------------------------------------------------------------- selftest.cpp
// Runs the internal test suite; writes a report to `log`. Returns the number
// of failed checks (0 = all passed).
int run_selftest(std::ostream& log);

}  // namespace dv
