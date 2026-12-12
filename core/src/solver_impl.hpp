// Included inside movegen.cpp's anonymous namespace to share capture kernels.
constexpr std::uint64_t mix64(std::uint64_t x) {
    x ^= x >> 30; x *= 0xbf58476d1ce4e5b9ULL;
    x ^= x >> 27; x *= 0x94d049bb133111ebULL;
    return x ^ (x >> 31);
}
struct SolverTables {
    std::uint64_t plane[3][32]{};
    std::uint64_t side{};
    std::uint64_t step_hash[2][2][4][32]{};
};
constexpr SolverTables make_solver_tables() {
    SolverTables t{};
    std::uint64_t seed = 0x243f6a8885a308d3ULL;
    for (auto& plane : t.plane) for (auto& h : plane)
        h = mix64(seed += 0x9e3779b97f4a7c15ULL);
    t.side = mix64(seed += 0x9e3779b97f4a7c15ULL);
    for (int c = 0; c < 2; ++c) for (int k = 0; k < 2; ++k)
        for (int d = 0; d < 4; ++d) for (int to = 0; to < 32; ++to) {
            const int from = T.nb[to][opposite(d)];
            if (from < 0) continue;
            auto h = t.side ^ t.plane[c][from] ^ t.plane[c][to];
            if (k) h ^= t.plane[2][from] ^ t.plane[2][to];
            else if ((Bitboard(1) << to) & (c == WHITE ? PROMO_WHITE : PROMO_BLACK))
                h ^= t.plane[2][to];
            t.step_hash[c][k][d][to] = h;
        }
    return t;
}
inline constexpr auto S = make_solver_tables();
inline std::uint64_t plane_hash(Bitboard bits, unsigned plane) {
    std::uint64_t h = 0;
    while (bits) {
        const int i = std::countr_zero(bits);
        bits &= bits - 1;
        h ^= S.plane[plane][i];
    }
    return h;
}
inline std::uint64_t incremental_hash(const Position& p) {
    return plane_hash(p.white, 0) ^ plane_hash(p.black, 1) ^
        plane_hash(p.kings, 2) ^ (p.side == BLACK ? S.side : 0);
}
inline std::uint32_t child_flags(const Position& p) {
    const Bitboard empty = ~(p.white | p.black);
    const bool wc = capturers(p.white, p.black, p.kings, empty, true) != 0;
    const bool bc = capturers(p.black, p.white, p.kings, empty, false) != 0;
    const bool cap = p.side == WHITE ? wc : bc;
    const Bitboard own = p.side == WHITE ? p.white : p.black;
    const Bitboard kings = own & p.kings;
    const Bitboard steps = p.side == WHITE ? sh_ul(own) | sh_ur(own) | sh_dl(kings) | sh_dr(kings) :
        sh_dl(own) | sh_dr(own) | sh_ul(kings) | sh_ur(kings);
    return FactsValid | (cap ? CaptureToMove : 0u) |
        ((p.side == WHITE ? bc : wc) ? CaptureOther : 0u) |
        ((!cap && !(steps & empty)) ? NoLegalMove : 0u);
}
struct SolverCaptureSink {
    SolverSuccessorList& list;
    std::uint32_t material, side;
    void clear() { list.size = 0; }
    void insert(const Position& r, std::uint64_t priority, bool promotes) {
        int i = 0;
        while (i < list.size && solver_key_less(list.child[i].key, r)) ++i;
        if (i < list.size && list.child[i].key == r) return;
        if (list.size >= MAX_SUCCESSORS) overflow();
        for (int j = list.size; j > i; --j) {
            list.child[j].key = list.child[j-1].key;
            list.child[j].material = list.child[j-1].material;
        }
        list.child[i].key = r;
        const unsigned n = (priority >> 45) & 63, k = (priority >> 38) & 63;
        const std::uint32_t removed = (n-k) + (k << 8);
        list.child[i].material = material - (side == WHITE ? removed << 16 : removed) +
            (promotes ? (side == WHITE ? 255u : 0x00ff0000u) : 0u);
        ++list.size;
    }
};

template<bool Legacy, bool Facts, Color Side>
void solver_quiet(const Position& p, const SolverContext& context, SolverSuccessorList& out) {
    const Bitboard own = Side == WHITE ? p.white : p.black;
    const Bitboard empty = ~(p.white | p.black);
    const Bitboard up = Side == WHITE ? own : own & p.kings;
    const Bitboard down = Side == BLACK ? own : own & p.kings;
    const auto legacy_inner = Legacy ? mix64(std::uint64_t(p.kings) * 2 + (Side ^ 1u) +
                                             0x9e3779b97f4a7c15ULL) : 0;
    int n = 0;
    const Bitboard base_white = p.white, base_black = p.black, base_kings = p.kings;
    const auto base_material = context.material;
    const auto base_hash = context.hash;
    auto emit = [&](int dir, int from, int to) {
        const Bitboard from_bit = Bitboard(1) << from, to_bit = Bitboard(1) << to;
        const Bitboard delta = from_bit | to_bit;
        const bool king = (base_kings & from_bit) != 0;
        constexpr Bitboard promo = Side == WHITE ? PROMO_WHITE : PROMO_BLACK;
        const bool promotes = !king && (to_bit & promo);
        auto& r = out.child[n++];
        r.key = Position{base_white ^ (Side == WHITE ? delta : 0u),
            base_black ^ (Side == BLACK ? delta : 0u),
            king ? base_kings ^ delta : base_kings | (to_bit & promo), Side ^ 1u};
        r.material = base_material + (promotes ? (Side == WHITE ? 255u : 0x00ff0000u) : 0u);
        if constexpr (Legacy) {
            const auto inner = r.key.kings == base_kings ? legacy_inner :
                mix64(std::uint64_t(r.key.kings) * 2 + r.key.side + 0x9e3779b97f4a7c15ULL);
            r.hash = mix64((std::uint64_t(r.key.white) | (std::uint64_t(r.key.black) << 32)) ^ inner);
        } else r.hash = base_hash ^ S.step_hash[Side][king][dir][to];
        r.flags = Facts ? child_flags(r.key) : 0;
    };
#if defined(__BMI2__) && defined(DAMA_ORDER_PDEP)
    // Interleave two directional move masks into sorted move ordinals.
    constexpr std::uint64_t even = 0x5555555555555555ULL, odd = ~even;
    std::uint64_t moves = _pdep_u64(up & sh_dr(empty), odd) |
                          _pdep_u64(up & sh_dl(empty), even);
    while (moves) {
        const int rank = 63 - std::countl_zero(moves);
        moves ^= std::uint64_t(1) << rank;
        const int from = rank >> 1, dir = 1 ^ (rank & 1);
        emit(dir, from, T.nb[from][dir]);
    }
    moves = _pdep_u64(sh_dl(down) & empty, even) | _pdep_u64(sh_dr(down) & empty, odd);
    while (moves) {
        const int rank = std::countr_zero(moves);
        moves &= moves - 1;
        const int to = rank >> 1, dir = DL + (rank & 1);
        emit(dir, T.nb[to][opposite(dir)], to);
    }
#else
    // Decreasing moves precede the parent: greatest removed bit first,
    // then smallest added bit. Destinations cannot be occupied origins.
    Bitboard froms = up & (sh_dr(empty) | sh_dl(empty));
    while (froms) {
        const int from = 31 - std::countl_zero(froms);
        froms ^= Bitboard(1) << from;
        const int l = T.nb[from][UL], r = T.nb[from][UR];
        if (l >= 0 && (empty & (Bitboard(1) << l))) emit(UL, from, l);
        if (r >= 0 && (empty & (Bitboard(1) << r))) emit(UR, from, r);
    }
    // Increasing moves follow the parent: smallest added bit first,
    // then greatest removed bit. This also handles backward king moves.
    Bitboard tos = (sh_dl(down) | sh_dr(down)) & empty;
    while (tos) {
        const int to = std::countr_zero(tos);
        tos &= tos - 1;
        const int r = T.nb[to][UR], l = T.nb[to][UL];
        if (r >= 0 && (down & (Bitboard(1) << r))) emit(DL, r, to);
        if (l >= 0 && (down & (Bitboard(1) << l))) emit(DR, l, to);
    }
#endif
    out.size = n;
}

template<bool Legacy, bool Facts>
int solver_generate(const Position& p, const SolverContext& context, SolverSuccessorList& out) {
    if (const auto cap = capturers(p)) {
        SolverCaptureSink sink{out, context.material, p.side};
        capture_into(p, sink, cap);
        // Priorities can invalidate previous leaves: compute metadata only
        // after the best priority is known, directly in the output buffer.
        for (int i = 0; i < out.size; ++i) {
            auto& r = out.child[i];
            if constexpr (Legacy) r.hash = solver_legacy_hash(r.key);
            else r.hash = context.hash ^ S.side ^ plane_hash(p.white ^ r.key.white, 0) ^
                plane_hash(p.black ^ r.key.black, 1) ^ plane_hash(p.kings ^ r.key.kings, 2);
            r.flags = Facts ? child_flags(r.key) : 0;
        }
    } else if (p.side == WHITE) solver_quiet<Legacy, Facts, WHITE>(p, context, out);
    else solver_quiet<Legacy, Facts, BLACK>(p, context, out);
    return out.size;
}
