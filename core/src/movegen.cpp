// Fast legal-successor generation (REGOLE.md sections 3, 4, 5).
#include <bit>
#include <stdexcept>
#if defined(__BMI2__)
#include <immintrin.h>
#endif

#include "dama/core.hpp"
#include "geometry.hpp"

namespace dama {

using namespace geo;

namespace {

#include "movegen_kernels.hpp"

void generate_captures(const Position& p, SuccessorList& out, Bitboard pieces) {
    capture_into(p, out, pieces);
}

template<Color Side, int Dir, bool King>
inline void quiet_direction(const Position& p, SuccessorList& out, Bitboard movers, Bitboard empty, int& n) {
    Bitboard t = shift(Dir, movers) & empty;
    while (t) {
        const int to = std::countr_zero(t);
        t &= t - 1;
        const Bitboard delta = M.step[Dir][to];
        Bitboard k;
        if constexpr (King) k = p.kings ^ delta;
        else {
            constexpr Bitboard promo = Side == WHITE ? PROMO_WHITE : PROMO_BLACK;
            k = p.kings | ((Bitboard(1) << to) & promo);
        }
        if constexpr (Side == WHITE)
            out.pos[n++] = Position{p.white ^ delta, p.black, k, BLACK};
        else
            out.pos[n++] = Position{p.white, p.black ^ delta, k, WHITE};
    }
}

template<Color Side>
void generate_quiet(const Position& p, SuccessorList& out) {
    const Bitboard own = Side == WHITE ? p.white : p.black, opp = Side == WHITE ? p.black : p.white;
    const Bitboard empty = ~(own | opp);
    const Bitboard men = own & ~p.kings, kings = own & p.kings;
    int n = 0;
    // At most four moves per board square, even for exotic FEN material.
    static_assert(MAX_SUCCESSORS >= 4 * 32);
    constexpr int fwd = Side == WHITE ? UL : DL;
    quiet_direction<Side, fwd, false>(p, out, men, empty, n);
    quiet_direction<Side, fwd + 1, false>(p, out, men, empty, n);
    if (kings) {
        quiet_direction<Side, UL, true>(p, out, kings, empty, n);
        quiet_direction<Side, UR, true>(p, out, kings, empty, n);
        quiet_direction<Side, DL, true>(p, out, kings, empty, n);
        quiet_direction<Side, DR, true>(p, out, kings, empty, n);
    }
    out.size = n;
}

}  // namespace

Position initial_position() { return Position{0xFFF00000u, 0x00000FFFu, 0u, WHITE}; }

bool is_valid(const Position& p) {
    if (p.side > 1) return false;
    if (p.white & p.black) return false;
    if (p.kings & ~(p.white | p.black)) return false;
    if (p.white & ~p.kings & PROMO_WHITE) return false;
    if (p.black & ~p.kings & PROMO_BLACK) return false;
    return true;
}

bool has_capture(const Position& p) { return capturers(p) != 0; }

bool has_capture_either_side(const Position& p) {
    const Bitboard empty = ~(p.white | p.black);
    return capturers(p.white, p.black, p.kings, empty, true) != 0 ||
           capturers(p.black, p.white, p.kings, empty, false) != 0;
}

bool has_legal_move(const Position& p) {
    const Bitboard own = own_of(p), kings = own & p.kings;
    const Bitboard empty = ~(p.white | p.black);
    Bitboard steps;
    if (p.side == WHITE)
        steps = sh_ul(own) | sh_ur(own) | sh_dl(kings) | sh_dr(kings);
    else
        steps = sh_dl(own) | sh_dr(own) | sh_ul(kings) | sh_ur(kings);
    // If a quiet step exists, either it is legal or a mandatory capture is
    // available instead. In either case there is at least one legal move.
    return (steps & empty) != 0 || capturers(p) != 0;
}

int generate_successors(const Position& p, SuccessorList& out) {
    if (const Bitboard cap = capturers(p))
        generate_captures(p, out, cap);
    else if (p.side == WHITE)
        generate_quiet<WHITE>(p, out);
    else
        generate_quiet<BLACK>(p, out);
    return out.size;
}

int count_successors(const Position& p) {
    if (const Bitboard cap = capturers(p)) {
        SuccessorList l;
        generate_captures(p, l, cap);
        return l.size;
    }
    // No capture: every (piece, direction) step to an empty square gives a
    // distinct position, so counting target bits is enough.
    const Bitboard own = own_of(p), opp = opp_of(p);
    const Bitboard empty = ~(own | opp);
    const Bitboard kings = own & p.kings;
    int n;
    if (p.side == WHITE)
        n = std::popcount(sh_ul(own) & empty) + std::popcount(sh_ur(own) & empty) +
            std::popcount(sh_dl(kings) & empty) + std::popcount(sh_dr(kings) & empty);
    else
        n = std::popcount(sh_dl(own) & empty) + std::popcount(sh_dr(own) & empty) +
            std::popcount(sh_ul(kings) & empty) + std::popcount(sh_ur(kings) & empty);
    return n;
}

namespace {
inline Bitboard reverse32(Bitboard x) {
    x = ((x >> 1) & 0x55555555u) | ((x & 0x55555555u) << 1);
    x = ((x >> 2) & 0x33333333u) | ((x & 0x33333333u) << 2);
    x = ((x >> 4) & 0x0F0F0F0Fu) | ((x & 0x0F0F0F0Fu) << 4);
    x = ((x >> 8) & 0x00FF00FFu) | ((x & 0x00FF00FFu) << 8);
    return (x >> 16) | (x << 16);
}
}  // namespace

Position color_swap(const Position& p) {
    return Position{reverse32(p.black), reverse32(p.white), reverse32(p.kings), p.side ^ 1u};
}

std::uint64_t perft(const Position& p, int depth) {
    if (depth <= 0) return 1;
    if (depth == 1) return static_cast<std::uint64_t>(count_successors(p));
    SuccessorList l;
    generate_successors(p, l);
    std::uint64_t total = 0;
    for (int i = 0; i < l.size; ++i) total += perft(l.pos[i], depth - 1);
    return total;
}

}  // namespace dama
