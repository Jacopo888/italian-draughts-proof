// Internal board geometry shared by the generator and the self-tests.
#pragma once

#include <cstdint>

#include "dama/core.hpp"

namespace dama::geo {

// Directions as in REGOLE.md 2.3: "up" = towards row 0 (Black's side).
enum Dir : int { UL = 0, UR = 1, DL = 2, DR = 3 };  // SS, SD, GS, GD
inline constexpr int opposite(int d) { return 3 - d; }

inline constexpr int row_of(int sq) { return sq / 4; }                         // sq = bit index 0..31
inline constexpr int col_of(int sq) { return 2 * (sq % 4) + (row_of(sq) % 2); }
inline constexpr int sq_at(int r, int c) { return 4 * r + c / 2; }           // dark squares only

inline constexpr int DR_[4] = {-1, -1, +1, +1};
inline constexpr int DC_[4] = {-1, +1, -1, +1};

struct Tables {
    std::int8_t nb[32][4];    // neighbour bit index or -1
    std::int8_t land[32][4];  // landing square of a jump (neighbour of neighbour) or -1
};

constexpr Tables make_tables() {
    Tables t{};
    for (int s = 0; s < 32; ++s) {
        for (int d = 0; d < 4; ++d) {
            int r = row_of(s), c = col_of(s);
            int r1 = r + DR_[d], c1 = c + DC_[d];
            int r2 = r + 2 * DR_[d], c2 = c + 2 * DC_[d];
            t.nb[s][d] = (r1 >= 0 && r1 < 8 && c1 >= 0 && c1 < 8) ? static_cast<std::int8_t>(sq_at(r1, c1)) : -1;
            t.land[s][d] = (r2 >= 0 && r2 < 8 && c2 >= 0 && c2 < 8) ? static_cast<std::int8_t>(sq_at(r2, c2)) : -1;
        }
    }
    return t;
}

inline constexpr Tables T = make_tables();

// Bitboard shifts: move every bit of s one step in direction d; bits that
// would leave the board are dropped.
// Even rows (r = 0,2,4,6) occupy columns 0,2,4,6; odd rows columns 1,3,5,7.
inline constexpr Bitboard EVEN_ROWS = 0x0F0F0F0Fu;
inline constexpr Bitboard ODD_ROWS = 0xF0F0F0F0u;
inline constexpr Bitboard LEFT_EDGE = 0x01010101u;   // column 0 (even rows)
inline constexpr Bitboard RIGHT_EDGE = 0x80808080u;  // column 7 (odd rows)

inline constexpr Bitboard sh_ul(Bitboard s) { return ((s & EVEN_ROWS & ~LEFT_EDGE) >> 5) | ((s & ODD_ROWS) >> 4); }
inline constexpr Bitboard sh_ur(Bitboard s) { return ((s & EVEN_ROWS) >> 4) | ((s & ODD_ROWS & ~RIGHT_EDGE) >> 3); }
inline constexpr Bitboard sh_dl(Bitboard s) { return ((s & EVEN_ROWS & ~LEFT_EDGE) << 3) | ((s & ODD_ROWS) << 4); }
inline constexpr Bitboard sh_dr(Bitboard s) { return ((s & EVEN_ROWS) << 4) | ((s & ODD_ROWS & ~RIGHT_EDGE) << 5); }

inline constexpr Bitboard shift(int d, Bitboard s) {
    switch (d) {
        case UL: return sh_ul(s);
        case UR: return sh_ur(s);
        case DL: return sh_dl(s);
        default: return sh_dr(s);
    }
}

// Promotion rows: White promotes on squares 1..4, Black on 29..32.
inline constexpr Bitboard PROMO_WHITE = 0x0000000Fu;
inline constexpr Bitboard PROMO_BLACK = 0xF0000000u;

}  // namespace dama::geo
