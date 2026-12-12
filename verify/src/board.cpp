// Board geometry, piece helpers, initial position and validation.
#include "dama_verify/rules.hpp"

#include <array>
#include <cstdint>
#include <string>

namespace dv {

// The neighbour table of REGOLE.md 2.3 (kNeighbourTable) and neighbour() are
// in rules.hpp (inline, unchanged), so that the generator's inner loop does
// not pay a function call per step.

// REGOLE.md 2.2: r = (n-1) div 4, c = 2*((n-1) mod 4) + (r mod 2).
int square_row(int n) {
    if (n < 1 || n > kSquares) return -1;
    return (n - 1) / 4;
}

int square_col(int n) {
    if (n < 1 || n > kSquares) return -1;
    const int r = (n - 1) / 4;
    return 2 * ((n - 1) % 4) + (r % 2);
}

// REGOLE.md 2.2: dark squares have r + c even; n = 4r + (c div 2) + 1.
int square_at(int r, int c) {
    if (r < 0 || r > 7 || c < 0 || c > 7) return 0;
    if ((r + c) % 2 != 0) return 0;
    return 4 * r + c / 2 + 1;
}

// is_white, is_black, is_king, is_man, belongs_to, opponent: inline in rules.hpp.

// REGOLE.md 2.4 (FID 1.1.2.6, 1.1.3.4).
Position initial_position() {
    Position p;
    for (int n = 1; n <= 12; ++n) p.board[static_cast<std::size_t>(n - 1)] = Piece::BlackMan;
    for (int n = 21; n <= 32; ++n) p.board[static_cast<std::size_t>(n - 1)] = Piece::WhiteMan;
    p.to_move = Side::White;
    return p;
}

// INTERFACCIA_CLI.md 1. (Squares out of range and two pieces on one square
// cannot be represented in Position; the FEN parser rejects them.)
bool validate(const Position& p, std::string* error) {
    auto fail = [&](const std::string& why) {
        if (error != nullptr) *error = why;
        return false;
    };
    if (p.to_move != Side::White && p.to_move != Side::Black) return fail("tratto non valido");
    for (int n = 1; n <= kSquares; ++n) {
        const Piece q = p.board[static_cast<std::size_t>(n - 1)];
        const auto code = static_cast<unsigned>(q);
        if (code > static_cast<unsigned>(Piece::BlackKing)) {
            return fail("codice di pezzo non valido sulla casella " + std::to_string(n));
        }
        // A man on its own promotion row cannot exist: it would have been
        // promoted on arrival (REGOLE.md 2.4 and 3, FID 1.1.4.2).
        if (q == Piece::WhiteMan && n <= 4) {
            return fail("pedina bianca sulla casella " + std::to_string(n) + " (1-4)");
        }
        if (q == Piece::BlackMan && n >= 29) {
            return fail("pedina nera sulla casella " + std::to_string(n) + " (29-32)");
        }
    }
    return true;
}

}  // namespace dv
