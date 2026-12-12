// Shared internal kernels; included inside an anonymous namespace.
#pragma once
inline Bitboard own_of(const Position& p) { return p.side == WHITE ? p.white : p.black; }
inline Bitboard opp_of(const Position& p) { return p.side == WHITE ? p.black : p.white; }

inline Position make_pos(const Position& p, Bitboard own, Bitboard opp, Bitboard kings) {
    Position r;
    if (p.side == WHITE) {
        r.white = own;
        r.black = opp;
        r.side = BLACK;
    } else {
        r.white = opp;
        r.black = own;
        r.side = WHITE;
    }
    r.kings = kings;
    return r;
}

[[noreturn]] void overflow() { throw std::length_error("dama: successor list capacity exceeded"); }

struct MoveMasks {
    Bitboard jump_from[4]{};
    Bitboard step[4][32]{}; // origin XOR destination, indexed by destination
    Bitboard mid[32][4]{};
    Bitboard land[32][4]{};
#if defined(__BMI2__) && !defined(DAMA_NO_PEXT)
    // Midpoints and destinations have the same increasing bit order
    // (UL, UR, DL, DR). PEXT packs both into matching choice bits.
    Bitboard all_mid[32]{}, all_land[32]{};
    Bitboard compact_mid[32][4]{};
    std::int8_t compact_to[32][4]{};
#endif
};
constexpr MoveMasks make_masks() {
    MoveMasks m{};
    for (int s = 0; s < 32; ++s) for (int d = 0; d < 4; ++d) {
        if (T.land[s][d] >= 0) {
            m.jump_from[d] |= Bitboard(1) << s;
            m.mid[s][d] = Bitboard(1) << T.nb[s][d];
            m.land[s][d] = Bitboard(1) << T.land[s][d];
#if defined(__BMI2__) && !defined(DAMA_NO_PEXT)
            const int index = std::popcount(m.all_mid[s]);
            m.compact_mid[s][index] = m.mid[s][d];
            m.compact_to[s][index] = T.land[s][d];
            m.all_mid[s] |= m.mid[s][d];
            m.all_land[s] |= m.land[s][d];
#endif
        }
        if (T.nb[s][opposite(d)] >= 0)
            m.step[d][s] = (Bitboard(1) << s) | (Bitboard(1) << T.nb[s][opposite(d)]);
    }
    return m;
}
inline constexpr auto M = make_masks();

inline Bitboard jump_up(Bitboard opp, Bitboard empty) {
    return (sh_dr(opp) & (empty << 9) & M.jump_from[UL]) |
           (sh_dl(opp) & (empty << 7) & M.jump_from[UR]);
}
inline Bitboard jump_down(Bitboard opp, Bitboard empty) {
    return (sh_ur(opp) & (empty >> 7) & M.jump_from[DL]) |
           (sh_ul(opp) & (empty >> 9) & M.jump_from[DR]);
}

// Priority key K(S) = (N, Q, D, V) packed into one integer so that the
// lexicographic order of REGOLE.md 5.2 equals integer order:
//   bits 45..50 N (pieces captured), bit 44 Q (capturer is a king),
//   bits 38..43 D (kings captured), bits 0..31 V with v1 at bit 31,
//   v2 at bit 30, ... (left-aligned, so for equal N the lexicographic
//   order of V equals integer order).
inline constexpr std::uint64_t CAPTURE_UNIT = std::uint64_t(1) << 45;
inline constexpr std::uint64_t KING_UNIT = std::uint64_t(1) << 38;

template<class Sink>
struct CaptureAccess {
    static void clear(Sink& out) { out.clear(); }
    static void insert(Sink& out, const Position& r, std::uint64_t priority, bool promotes) {
        out.insert(r, priority, promotes);
    }
};
template<>
struct CaptureAccess<SuccessorList> {
    static void clear(SuccessorList& list) { list.size = 0; }
    static void insert(SuccessorList& list, const Position& r, std::uint64_t, bool) {
        for (int i = 0; i < list.size; ++i)
            if (list.pos[i] == r) return;
        if (list.size >= MAX_SUCCESSORS) overflow();
        list.pos[list.size++] = r;
    }
};

template<class Sink>
struct CaptureGen {
    const Position* base;
    Sink* out;
    std::uint64_t best;  // best key found so far (0 = none)

    Bitboard own, opp;
    Bitboard promo;
    // Per-capturer state:
    Bitboard jumpable;  // opponent pieces this capturer may jump
    Bitboard empty;     // empty squares; the capturer's origin counts as empty
    bool king;
    int origin;

    [[gnu::noinline]] void complete(int sq, Bitboard captured, std::uint64_t key) {
        if (key < best) return;
        if (key > best) {
            best = key;
            CaptureAccess<Sink>::clear(*out);
        }
        const Bitboard ob = Bitboard(1) << origin, lb = Bitboard(1) << sq;
        Bitboard kings = base->kings & ~captured & ~ob;
        if (king || (lb & promo)) kings |= lb;
        const Position r = make_pos(*base, (own & ~ob) | lb, opp & ~captured, kings);
        CaptureAccess<Sink>::insert(*out, r, key, !king && (lb & promo));
    }

    // Captured pieces stay on the board until the capture is complete
    // (REGOLE 4.3): they block landing and cannot be jumped twice.
    // Bound recursive inlining: GCC otherwise duplicates the DFS and the
    // completion code into a much larger instruction working set.
    template<bool King, int Forward>
    [[gnu::noinline]] void dfs(int sq, Bitboard captured, std::uint64_t key, std::uint32_t next_king) {
        const Bitboard available = jumpable & ~captured;
#if defined(__BMI2__) && !defined(DAMA_NO_PEXT)
        if constexpr (King) {
            unsigned choices = _pext_u32(available, M.all_mid[sq]) & _pext_u32(empty, M.all_land[sq]);
            if (!choices) { complete(sq, captured, key); return; }
            do {
                const unsigned i = std::countr_zero(choices);
                choices &= choices - 1;
                const Bitboard mb = M.compact_mid[sq][i];
                std::uint64_t nk = key + CAPTURE_UNIT;
                if (base->kings & mb) nk += KING_UNIT + next_king;
                dfs<true, UL>(M.compact_to[sq][i], captured | mb, nk, next_king >> 1);
            } while (choices);
            return;
        }
#endif
        auto visit = [&]<int Dir>() {
            const Bitboard mb = M.mid[sq][Dir], lb = M.land[sq][Dir];
            if (!(available & mb) || !(empty & lb)) return false;
            const int land = T.land[sq][Dir];
            std::uint64_t nk = key + CAPTURE_UNIT;
            if constexpr (King) {
                if (base->kings & mb) nk += KING_UNIT + next_king;
                dfs<true, UL>(land, captured | mb, nk, next_king >> 1);
            } else {
                if (lb & promo) complete(land, captured | mb, nk);
                else dfs<false, Forward>(land, captured | mb, nk, 0);
            }
            return true;
        };
        bool any;
        if constexpr (King) {
            any = visit.template operator()<UL>();
            any |= visit.template operator()<UR>();
            any |= visit.template operator()<DL>();
            any |= visit.template operator()<DR>();
        } else {
            any = visit.template operator()<Forward>();
            any |= visit.template operator()<Forward + 1>();
        }
        if (!any) complete(sq, captured, key);
    }
};

// Mask of the side-to-move pieces that have at least one capturing jump
// (0 = no capture available). A two-step jump changes its bit index by
// +/-7 or +/-9 on either row parity. The masks exclude edge wraparound.
inline Bitboard capturers(Bitboard own, Bitboard opp, Bitboard all_kings, Bitboard empty, bool white) {
    const Bitboard men = own & ~all_kings, kings = own & all_kings;
    const Bitboard oppMen = opp & ~all_kings;
    Bitboard r;
    if (white) {
        r = men & jump_up(oppMen, empty);
    } else {
        r = men & jump_down(oppMen, empty);
    }
    if (kings) {
        r |= kings & (jump_up(opp, empty) | jump_down(opp, empty));
    }
    return r;
}

inline Bitboard capturers(const Position& p) {
    return capturers(own_of(p), opp_of(p), p.kings, ~(p.white | p.black), p.side == WHITE);
}

template<class Sink>
void capture_into(const Position& p, Sink& out, Bitboard pieces) {
    CaptureGen<Sink> g;
    g.base = &p;
    g.out = &out;
    g.best = 0;
    g.own = own_of(p);
    g.opp = opp_of(p);
    g.promo = p.side == WHITE ? PROMO_WHITE : PROMO_BLACK;
    CaptureAccess<Sink>::clear(out);
    const Bitboard occ = g.own | g.opp;
    while (pieces) {
        const int s = std::countr_zero(pieces);
        pieces &= pieces - 1;
        const Bitboard sb = Bitboard(1) << s;
        g.king = (p.kings & sb) != 0;
        g.origin = s;
        g.empty = ~occ | sb;  // the origin is free once the piece leaves it (REGOLE 4.2)
        if (g.king) {
            g.jumpable = g.opp;
            g.template dfs<true, UL>(s, 0, std::uint64_t(1) << 44, std::uint32_t(1) << 31);
        } else {
            g.jumpable = g.opp & ~p.kings;  // a man never captures a king
            if (p.side == WHITE) {
                g.template dfs<false, UL>(s, 0, 0, 0);
            } else {
                g.template dfs<false, DL>(s, 0, 0, 0);
            }
        }
    }
}

