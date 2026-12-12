// Deterministic inputs shared by the benchmark and the old/new differential.
#pragma once
#include <algorithm>
#include <array>
#include <bit>
#include <cstdint>
#include <tuple>
#include "dama/core.hpp"

namespace corpus {
struct Rng {
    std::uint64_t state = 0x6a09e667f3bcc909ULL;
    std::uint64_t next() {
        state ^= state << 13;
        state ^= state >> 7;
        state ^= state << 17;
        return state;
    }
    unsigned below(unsigned n) { return static_cast<unsigned>(next() % n); }
};
inline bool less(const dama::Position& a, const dama::Position& b) {
    return std::tie(a.white, a.black, a.kings, a.side) < std::tie(b.white, b.black, b.kings, b.side);
}
inline dama::Position random(Rng& rng, unsigned nw, unsigned nb, unsigned king_percent) {
    std::array<unsigned, 32> squares;
    for (unsigned i = 0; i < 32; ++i) squares[i] = i;
    dama::Position p{0, 0, 0, rng.below(2)};
    for (unsigned i = 0; i < nw + nb; ++i) {
        std::swap(squares[i], squares[i + rng.below(32 - i)]);
        const auto b = std::uint32_t{1} << squares[i];
        (i < nw ? p.white : p.black) |= b;
        const bool promotion = i < nw ? squares[i] < 4 : squares[i] >= 28;
        if (rng.below(100) < king_percent || promotion) p.kings |= b;
    }
    return p;
}
inline std::uint64_t checksum(const dama::Position& p) {
    return (std::uint64_t(p.white) * 0x9e3779b1u) ^ (std::uint64_t(p.black) << 17) ^
           (std::uint64_t(p.kings) * 0x85ebca77u) ^ p.side;
}
} // namespace corpus
