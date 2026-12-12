// FORMATO_EGDB.md 2.1 (file names), 3.1-3.3 (bitboards, normalisation),
// 4.1-4.4 (index function and subslices).
#include "egdb_raw/format.hpp"

#include <algorithm>
#include <bit>
#include <stdexcept>
#include <string>

namespace egdb_raw {

bool is_valid(const Position& p, std::string* why) {
    auto bad = [&](const char* m) {
        if (why) *why = m;
        return false;
    };
    if ((p.black & p.white) != 0) return bad("a square holds both a black and a white piece");
    if ((p.kings & ~(p.black | p.white)) != 0) return bad("a king bit is set on an empty square");
    if (p.to_move != Color::Black && p.to_move != Color::White) return bad("side to move is neither black nor white");
    const std::uint32_t men = ~p.kings;
    if ((p.black & men & 0xF0000000u) != 0) return bad("black man on squares 29..32");
    if ((p.white & men & 0x0000000Fu) != 0) return bad("white man on squares 1..4");
    return true;
}

const char* result_name(Result r) {
    switch (r) {
        case Result::Win: return "WIN";
        case Result::Loss: return "LOSS";
        case Result::Draw: return "DRAW";
        case Result::Unknown: return "UNKNOWN";
        case Result::NotCovered: return "NOT_COVERED";
        case Result::NotStored: return "NOT_STORED";
    }
    return "?";
}

namespace format {

// ------------------------------------------------------------ 3.1 / 3.3
Pieces split(const Position& p) {
    return Pieces{p.black & ~p.kings, p.black & p.kings, p.white & ~p.kings, p.white & p.kings};
}

Material count(const Pieces& p) {
    return Material{std::popcount(p.bm), std::popcount(p.bk), std::popcount(p.wm), std::popcount(p.wk)};
}

std::uint32_t rev32(std::uint32_t x) {
    std::uint32_t r = 0;
    for (int i = 0; i < 32; ++i) {
        if ((x >> i) & 1u) r |= 1u << (31 - i);
    }
    return r;
}

bool needs_reversal(const Material& m, Color to_move) {
    const int nb = m.bm + m.bk, nw = m.wm + m.wk;
    if (nw > nb) return true;
    if (nw < nb) return false;
    if (m.wk > m.bk) return true;
    return m.bm == m.wm && m.bk == m.wk && to_move == Color::White;
}

Normalized normalize(const Pieces& p, Color to_move) {
    Normalized n;
    n.material = count(p);
    n.pieces = p;
    n.to_move = to_move;
    if (needs_reversal(n.material, to_move)) {
        n.pieces = Pieces{rev32(p.wm), rev32(p.wk), rev32(p.bm), rev32(p.bk)};
        n.material = Material{n.material.wm, n.material.wk, n.material.bm, n.material.bk};
        n.to_move = to_move == Color::Black ? Color::White : Color::Black;
        n.reversed = true;
    }
    return n;
}

Material normalized_material(const Material& m, Color to_move, Color* out_to_move) {
    if (needs_reversal(m, to_move)) {
        if (out_to_move) *out_to_move = to_move == Color::Black ? Color::White : Color::Black;
        return Material{m.wm, m.wk, m.bm, m.bk};
    }
    if (out_to_move) *out_to_move = to_move;
    return m;
}

// ------------------------------------------------------------ 4.1 tables
namespace {

struct Tables {
    std::uint64_t bicoef[33][8] = {};
    std::uint64_t mib[8][8][5] = {};
    Tables() {
        for (int n = 0; n <= 32; ++n) {
            bicoef[n][0] = 1;
            for (int k = 1; k <= 7 && k <= n; ++k) {
                // C(n, k) by the exact recurrence on the previous row.
                bicoef[n][k] = bicoef[n - 1][k - 1] + (k <= n - 1 ? bicoef[n - 1][k] : 0);
            }
        }
        for (int bm = 0; bm < 8; ++bm) {
            for (int wm = 0; wm < 8; ++wm) {
                std::uint64_t base = 0;
                for (int bm0 = std::min(bm, 4); bm0 >= 0; --bm0) {
                    mib[bm][wm][bm0] = base;
                    base += bicoef[24][bm - bm0] * bicoef[28 - bm + bm0][wm] * bicoef[4][bm0];
                }
            }
        }
    }
};
const Tables& tables() {
    static const Tables t;  // immutable after construction (thread-safe static init)
    return t;
}

}  // namespace

std::uint64_t bicoef(int n, int k) {
    if (n < 0 || n > 32 || k < 0 || k > 7) {
        throw std::out_of_range("bicoef(" + std::to_string(n) + "," + std::to_string(k) + ") outside the table");
    }
    return tables().bicoef[n][k];
}

std::uint64_t man_index_base(int nbm, int nwm, int bm0) {
    if (nbm < 0 || nbm > 7 || nwm < 0 || nwm > 7 || bm0 < 0 || bm0 > std::min(nbm, 4)) {
        throw std::out_of_range("man_index_base outside the table");
    }
    return tables().mib[nbm][nwm][bm0];
}

// ------------------------------------------------------------ 4.2
std::uint64_t rank_fwd(std::uint32_t bb, std::uint32_t interf) {
    std::uint64_t idx = 0;
    int piece = 1;
    while (bb != 0) {
        const int b = std::countr_zero(bb);
        bb &= bb - 1;
        const std::uint32_t below = b == 0 ? 0u : (0xFFFFFFFFu >> (32 - b));  // (1 << b) - 1
        const int sq0 = b - std::popcount(interf & below);
        idx += bicoef(sq0, piece);
        ++piece;
    }
    return idx;
}

std::uint64_t rank_off(std::uint32_t bb, int offset) {
    std::uint64_t idx = 0;
    int piece = 1;
    while (bb != 0) {
        const int b = std::countr_zero(bb);
        bb &= bb - 1;
        idx += bicoef(b - offset, piece);
        ++piece;
    }
    return idx;
}

std::uint64_t rank_rev(std::uint32_t bb, std::uint32_t interf) {
    std::uint64_t idx = 0;
    int piece = 1;
    while (bb != 0) {
        const int b = 31 - std::countl_zero(bb);
        bb ^= 1u << b;
        const int sq0 = 31 - b - std::popcount(interf & (0xFFFFFFFFu << b));
        idx += bicoef(sq0, piece);
        ++piece;
    }
    return idx;
}

// ------------------------------------------------------------ 4.3 / 4.4
std::uint64_t slice_size(const Material& m) {
    if (m.bm < 0 || m.bk < 0 || m.wm < 0 || m.wk < 0 || m.bm > 7 || m.bk > 7 || m.wm > 7 || m.wk > 7 ||
        m.bm + m.wm > 32 || m.bm + m.wm + m.bk > 32) {
        throw std::invalid_argument("slice_size: material outside the tables");
    }
    const std::uint64_t men = man_index_base(m.bm, m.wm, 0) + bicoef(24, m.bm) * bicoef(28 - m.bm, m.wm);
    return men * bicoef(32 - m.bm - m.wm, m.bk) * bicoef(32 - m.bm - m.wm - m.bk, m.wk);
}

std::uint64_t num_subslices(const Material& m) {
    const std::uint64_t s = slice_size(m);
    return s <= kSubslice ? 1 : (s + kSubslice - 1) / kSubslice;
}

std::uint64_t slice_index(const Pieces& p) {
    const std::uint32_t all[4] = {p.bm, p.bk, p.wm, p.wk};
    for (int i = 0; i < 4; ++i) {
        for (int j = i + 1; j < 4; ++j) {
            if ((all[i] & all[j]) != 0) throw std::invalid_argument("slice_index: overlapping masks");
        }
    }
    if ((p.bm & 0xF0000000u) != 0) throw std::invalid_argument("slice_index: black man on bits 28..31");
    if ((p.wm & 0x0000000Fu) != 0) throw std::invalid_argument("slice_index: white man on bits 0..3");
    const Material m = count(p);
    if (m.bm > 7 || m.bk > 7 || m.wm > 7 || m.wk > 7) throw std::invalid_argument("slice_index: too many pieces");

    const std::uint32_t bm0_mask = p.bm & 0xFu;
    const int bm0 = std::popcount(bm0_mask);
    const std::uint64_t bmindex = rank_off(p.bm ^ bm0_mask, 4);
    const std::uint64_t bm0index = rank_off(bm0_mask, 0);
    const std::uint64_t wmindex = rank_rev(p.wm, p.bm);
    const std::uint64_t bkindex = rank_fwd(p.bk, p.bm | p.wm);
    const std::uint64_t wkindex = rank_fwd(p.wk, p.bm | p.wm | p.bk);

    const std::uint64_t bmrange = bicoef(24, m.bm - bm0);
    const std::uint64_t bm0range = bicoef(4, bm0);
    const std::uint64_t bkrange = bicoef(32 - m.bm - m.wm, m.bk);
    const std::uint64_t wkrange = bicoef(32 - m.bm - m.wm - m.bk, m.wk);

    const std::uint64_t men = (wmindex * bmrange + bmindex) * bm0range + man_index_base(m.bm, m.wm, bm0) + bm0index;
    return (men * bkrange + bkindex) * wkrange + wkindex;
}

// ------------------------------------------------------------ fast variants (fast.hpp)
// Additive; the functions above are unchanged and remain the reference.

// rev32 with the classic swap network: swap adjacent bits, then pairs,
// nibbles, bytes, half-words. Each step moves disjoint groups of bits, so the
// map is linear over GF(2), like rev32; two linear maps that agree on the 32
// single-bit inputs agree everywhere (tests/unit_tests.cpp checks those 32
// inputs and random ones).
std::uint32_t rev32_fast(std::uint32_t x) {
    x = ((x >> 1) & 0x55555555u) | ((x & 0x55555555u) << 1);
    x = ((x >> 2) & 0x33333333u) | ((x & 0x33333333u) << 2);
    x = ((x >> 4) & 0x0F0F0F0Fu) | ((x & 0x0F0F0F0Fu) << 4);
    x = ((x >> 8) & 0x00FF00FFu) | ((x & 0x00FF00FFu) << 8);
    return (x >> 16) | (x << 16);
}

// slice_index without the argument checks and with direct table access: the
// same formulas as rank_off / rank_rev / rank_fwd and slice_index above.
// Precondition: the arguments slice_index accepts (it would not throw).
std::uint64_t slice_index_fast(const Pieces& p) {
    const Tables& t = tables();
    auto off = [&](std::uint32_t bb, int offset) {  // rank_off
        std::uint64_t idx = 0;
        for (int piece = 1; bb != 0; ++piece, bb &= bb - 1) idx += t.bicoef[std::countr_zero(bb) - offset][piece];
        return idx;
    };
    auto fwd = [&](std::uint32_t bb, std::uint32_t interf) {  // rank_fwd
        std::uint64_t idx = 0;
        for (int piece = 1; bb != 0; ++piece, bb &= bb - 1) {
            const int b = std::countr_zero(bb);
            const std::uint32_t below = (std::uint32_t{1} << b) - 1u;  // b <= 31
            idx += t.bicoef[b - std::popcount(interf & below)][piece];
        }
        return idx;
    };
    auto rev = [&](std::uint32_t bb, std::uint32_t interf) {  // rank_rev
        std::uint64_t idx = 0;
        for (int piece = 1; bb != 0; ++piece) {
            const int b = 31 - std::countl_zero(bb);
            bb ^= std::uint32_t{1} << b;
            idx += t.bicoef[31 - b - std::popcount(interf & (0xFFFFFFFFu << b))][piece];
        }
        return idx;
    };
    const int nbm = std::popcount(p.bm), nbk = std::popcount(p.bk), nwm = std::popcount(p.wm), nwk = std::popcount(p.wk);
    const std::uint32_t bm0_mask = p.bm & 0xFu;
    const int bm0 = std::popcount(bm0_mask);
    const std::uint64_t bmindex = off(p.bm ^ bm0_mask, 4);
    const std::uint64_t bm0index = off(bm0_mask, 0);
    const std::uint64_t wmindex = rev(p.wm, p.bm);
    const std::uint64_t bkindex = fwd(p.bk, p.bm | p.wm);
    const std::uint64_t wkindex = fwd(p.wk, p.bm | p.wm | p.bk);
    const std::uint64_t bmrange = t.bicoef[24][nbm - bm0];
    const std::uint64_t bm0range = t.bicoef[4][bm0];
    const std::uint64_t bkrange = t.bicoef[32 - nbm - nwm][nbk];
    const std::uint64_t wkrange = t.bicoef[32 - nbm - nwm - nbk][nwk];
    const std::uint64_t men = (wmindex * bmrange + bmindex) * bm0range + t.mib[nbm][nwm][bm0] + bm0index;
    return (men * bkrange + bkindex) * wkrange + wkindex;
}

// ------------------------------------------------------------ 2.1
std::string slice_file_prefix(const Material& m) {
    const int n = m.bm + m.bk + m.wm + m.wk;
    std::string s = "db" + std::to_string(n);
    if (n > kSamePiecesOneFile) {
        s += '-';
        for (int v : {m.bm, m.bk, m.wm, m.wk}) s += static_cast<char>('0' + v);
    }
    return s;
}

std::vector<Material> normalized_slices(int n) {
    std::vector<Material> out;
    for (int nb = kMaxPerSide; nb >= 1; --nb) {
        const int nw = n - nb;
        if (nw < 1 || nw > nb) continue;
        for (int bm = 0; bm <= nb; ++bm) {
            for (int wm = 0; wm <= nw; ++wm) {
                const Material m{bm, nb - bm, wm, nw - wm};
                if (nb == nw && m.wk > m.bk) continue;
                out.push_back(m);
            }
        }
    }
    return out;
}

std::vector<std::string> file_prefixes(int n) {
    std::vector<std::string> out;
    for (const Material& m : normalized_slices(n)) out.push_back(slice_file_prefix(m));
    std::sort(out.begin(), out.end());
    out.erase(std::unique(out.begin(), out.end()), out.end());
    return out;
}

}  // namespace format
}  // namespace egdb_raw
