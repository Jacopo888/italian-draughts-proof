// The lookup path of egdb::Database: position -> slice/subslice/index
// (FORMATO 3, 4) -> block (bucket table) -> segment (checkpoint line) ->
// code (scan of at most one 256-byte segment) -> value (FORMATO 5.3 - 5.5).
#include "internal.hpp"

#include "egdb_raw/format.hpp"

#include <algorithm>

namespace egdb {

using namespace detail;
namespace raw = egdb_raw;

// ------------------------------------------------------------ misc public functions
namespace {
thread_local Stats g_stats;
}
bool stats_enabled() { return EGDB_STATS != 0; }
Stats& thread_stats() { return g_stats; }
const char* build_variant() {
#if defined(__BMI2__) && defined(__AVX2__)
    return EGDB_STATS ? "native+stats" : "native";
#else
    return EGDB_STATS ? "portable+stats" : "portable";
#endif
}

const char* value_name(Value v) {
    switch (v) {
        case Value::Unknown: return "UNKNOWN";
        case Value::Win: return "WIN";
        case Value::Loss: return "LOSS";
        case Value::Draw: return "DRAW";
        case Value::NotCovered: return "NOT_COVERED";
        case Value::NotStored: return "NOT_STORED";
        case Value::Invalid: return "INVALID";
        case Value::NotCheap: return "NOT_CHEAP";
        case Value::Excluded: return "EXCLUDED";
    }
    return "?";
}

Value from_raw(raw::Result r) {
    switch (r) {
        case raw::Result::Win: return Value::Win;
        case raw::Result::Loss: return Value::Loss;
        case raw::Result::Draw: return Value::Draw;
        case raw::Result::Unknown: return Value::Unknown;
        case raw::Result::NotCovered: return Value::NotCovered;
        case raw::Result::NotStored: return Value::NotStored;
    }
    return Value::Invalid;
}

raw::Position to_raw(const dama::Position& p) {
    raw::Position r;
    r.black = core_to_egdb_mask(p.black);
    r.white = core_to_egdb_mask(p.white);
    r.kings = core_to_egdb_mask(p.kings);
    r.to_move = p.side == dama::BLACK ? raw::Color::Black : raw::Color::White;
    return r;
}

dama::Position from_raw(const raw::Position& p) {
    dama::Position r;
    r.black = egdb_to_core_mask(p.black);
    r.white = egdb_to_core_mask(p.white);
    r.kings = egdb_to_core_mask(p.kings);
    r.side = p.to_move == raw::Color::Black ? dama::BLACK : dama::WHITE;
    return r;
}

// ------------------------------------------------------------ index (FORMATO 4.3)
namespace {

constexpr Located final_value(Value v) { return Located{nullptr, 0, v}; }

}  // namespace

namespace {
template<bool CoreLayout>
Located locate_masks(const Database::Impl& db, std::uint32_t B, std::uint32_t W, std::uint32_t K, int color) {
    if (EGDB_UNLIKELY(((B & W) | (K & ~(B | W)) | (B & ~K & 0xF0000000u) | (W & ~K & 0x0000000Fu)) != 0)) {
        return final_value(Value::Invalid);
    }
    std::uint32_t bm = B & ~K, bk = B & K, wm = W & ~K, wk = W & K;
    const int nbm = std::popcount(bm), nbk = std::popcount(bk), nwm = std::popcount(wm), nwk = std::popcount(wk);
    const int nb = nbm + nbk, nw = nwm + nwk;
    // FORMATO 3.2 early returns, in the order of egdb_raw.
    if (EGDB_UNLIKELY(nb == 0)) return final_value(color == 0 ? Value::Loss : Value::Win);
    if (EGDB_UNLIKELY(nw == 0)) return final_value(color == 1 ? Value::Loss : Value::Win);
    if (EGDB_UNLIKELY(nb > 5 || nw > 5)) return final_value(Value::NotCovered);
    const MatEntry& e = db.mat[mat_key(nbm, nbk, nwm, nwk, color)];
    if (EGDB_UNLIKELY(e.status != kStatusStored)) {
        return final_value(e.status == kStatusNotStored ? Value::NotStored : Value::NotCovered);
    }
    const SliceDesc& d = db.slices[static_cast<std::size_t>(e.slice)];
    // FORMATO 3.3: if reversed, rotate 180 degrees and swap colours. Branchless:
    // both orientations are computed and selected (the branch on `reversed`
    // is unpredictable for random positions).
    const auto reversed = [](std::uint32_t x) {
        if constexpr (CoreLayout)
            return __builtin_bswap32(((x >> 4) & 0x0F0F0F0Fu) | ((x & 0x0F0F0F0Fu) << 4));
        else return rev32(x);
    };
    const std::uint32_t rB = reversed(B), rW = reversed(W), rK = reversed(K);
    if constexpr (CoreLayout) {
        B = core_to_egdb_mask(B), W = core_to_egdb_mask(W), K = core_to_egdb_mask(K);
    }
    const bool rv = e.reversed != 0;
    const std::uint32_t NB = rv ? rW : B, NW = rv ? rB : W, NK = rv ? rK : K;  // normalised
    const std::uint32_t QB = rv ? W : rB, QW = rv ? B : rW, QK = rv ? K : rK;  // rev32 of the normalised
    bm = NB & ~NK, bk = NB & NK, wm = NW & ~NK, wk = NW & NK;
    const std::uint32_t rbm = QB & ~QK, rwm = QW & ~QK;
    const std::uint64_t idx = slice_index(d, bm, bk, wm, wk, rbm, rwm);
    if (EGDB_UNLIKELY(idx >= d.size)) return final_value(Value::Invalid);  // cannot happen for a valid position
    const Sub& s = db.subs[static_cast<std::size_t>(d.sub[e.color]) + (idx >> 31)];
    return Located{&s, static_cast<std::uint32_t>(idx & 0x7FFFFFFFu), Value::Unknown};
}

}  // namespace

Located Database::Impl::locate(std::uint32_t B, std::uint32_t W, std::uint32_t K, int color) const {
    return locate_masks<false>(*this, B, W, K, color);
}

// ------------------------------------------------------------ inside a subslice (FORMATO 5.3)
std::uint32_t Database::Impl::find_block(const Sub& s, std::uint32_t index) const {
    const std::uint32_t* st = start + s.first;
    if (EGDB_UNLIKELY(!use_buckets)) {  // experiment: binary search as in egdb_raw
        return static_cast<std::uint32_t>(std::upper_bound(st, st + s.nblocks, index) - st) - 1;
    }
    std::uint32_t k = s.bucket[index >> s.bucket_shift];
    while (k + 1 < s.nblocks && st[k + 1] <= index) ++k;
    return k;
}

void Database::Impl::build_line(const Sub& s, std::uint32_t k) const {
    Line& line = lines[s.first + k];
    const std::uint8_t* p = s.data + std::size_t{k} * kBlock;
    const std::uint32_t begin = k == 0 ? s.startbyte : 0;
    const std::uint32_t end = k + 1 == s.nblocks ? s.last_end : kBlock;
    const std::uint16_t* rl = tables->rl[meta[s.first + k] & 0xFF];
    std::uint32_t n = 0, i = begin;
    for (int j = 0; j < kSegs - 1; ++j) {
        const std::uint32_t bound = std::min<std::uint32_t>((j + 1) * kSeg, end);
        for (; i < bound; ++i) n += rl[p[i]];
        __atomic_store_n(&line.cum[j], n, __ATOMIC_RELAXED);
    }
    for (; i < end; ++i) n += rl[p[i]];
    const std::uint32_t first = start[s.first + k];
    const bool last = k + 1 == s.nblocks;
    const std::uint32_t span = (last ? s.positions : start[s.first + k + 1]) - first;
    if (last ? n < span : n != span) {
        throw raw::FormatError("egdb: codes of block " + std::to_string(k) + " sum to " + std::to_string(n) + ", expected " +
                               std::to_string(span));
    }
    // Publish the decoding metadata in the same cache line as the checkpoints.
    __atomic_store_n(&line.state, (std::uint32_t{meta[s.first + k]} << 1) | 1u, __ATOMIC_RELEASE);
    EGDB_STAT(checkpoint_builds, 1);
    EGDB_STAT(bytes_scanned, end - begin);
}

int Database::Impl::find_segment(const Line& line, std::uint32_t r) const {
    auto cum = [&](int j) { return __atomic_load_n(&line.cum[j], __ATOMIC_RELAXED); };
    int j = 0;
    for (int step = kSegs / 2; step >= 1; step /= 2) j += cum(j + step - 1) <= r ? step : 0;  // branchless
    return j;
}

Value Database::Impl::decode_in_block(const Sub& s, std::uint32_t k, std::uint32_t r, int seg) const {
    const Line& line = lines[s.first + k];
    const std::uint8_t* p = s.data + std::size_t{k} * kBlock;
    const std::uint32_t begin = k == 0 ? s.startbyte : 0;
    const std::uint32_t end = k + 1 == s.nblocks ? s.last_end : kBlock;
    // seg < 0: no checkpoints, scan from the start of the block (experiment)
    std::uint32_t i = seg < 0 ? begin : std::max<std::uint32_t>(static_cast<std::uint32_t>(seg) * kSeg, begin);
    std::uint32_t n = seg <= 0 ? 0 : __atomic_load_n(&line.cum[seg - 1], __ATOMIC_RELAXED);
    const std::uint32_t seg_end = seg < 0 ? end : std::min<std::uint32_t>(seg == kSegs - 1 ? kBlock : (seg + 1) * kSeg, end);
    const std::uint16_t m = EGDB_LINE_META && seg >= 0
        ? static_cast<std::uint16_t>(__atomic_load_n(&line.state, __ATOMIC_RELAXED) >> 1)
        : meta[s.first + k];
    const int cat = m & 0xFF;
    const CodeTables& T = *tables;
    const std::uint16_t* rl = T.rl[cat];
#if EGDB_STATS
    const std::uint32_t i0 = i;
#endif
#if EGDB_SCAN8
    // 8 code bytes per step: one 64-bit load, 8 independent table loads, one
    // compare; on overshoot the first half is tried before the byte loop.
    while (i + 8 <= seg_end) {
        std::uint64_t w;
        std::memcpy(&w, p + i, 8);
        const std::uint32_t a0 = std::uint32_t{rl[w & 0xFF]} + rl[(w >> 8) & 0xFF];
        const std::uint32_t a1 = std::uint32_t{rl[(w >> 16) & 0xFF]} + rl[(w >> 24) & 0xFF];
        const std::uint32_t a2 = std::uint32_t{rl[(w >> 32) & 0xFF]} + rl[(w >> 40) & 0xFF];
        const std::uint32_t a3 = std::uint32_t{rl[(w >> 48) & 0xFF]} + rl[w >> 56];
        const std::uint32_t s4 = a0 + a1, s8 = s4 + a2 + a3;
        if (n + s8 > r) {
#if EGDB_SCAN_PAIR
            // Reuse the pair sums already loaded, selecting without branches.
            std::uint32_t mask = 0u - (n + s4 <= r);
            n += s4 & mask;
            i += 4u & mask;
            const std::uint32_t pair = (a2 & mask) | (a0 & ~mask);
            mask = 0u - (n + pair <= r);
            n += pair & mask;
            i += 2u & mask;
#else
            if (n + s4 <= r) {
                n += s4;
                i += 4;
            }
#endif
            break;
        }
        n += s8;
        i += 8;
    }
#else
    while (i + 4 <= seg_end) {
        const std::uint32_t a = std::uint32_t{rl[p[i]]} + rl[p[i + 1]] + rl[p[i + 2]] + rl[p[i + 3]];
        if (n + a > r) break;
        n += a;
        i += 4;
    }
#endif
    for (;;) {
        if (EGDB_UNLIKELY(i >= seg_end)) throw raw::FormatError("egdb: codes end before the requested index");
        const std::uint32_t l = rl[p[i]];
        if (n + l > r) break;
        n += l;
        ++i;
    }
    EGDB_STAT(bytes_scanned, i + 1 - i0);
    const int code = p[i];
    int v = T.single[cat][code];
    if (v == 0xFF) v = multi_run_value(cat, code, r - n);
    return static_cast<Value>((m >> (8 + 2 * v)) & 3);  // FORMATO 5.5
}

Value Database::Impl::value_in_sub(const Sub& s, std::uint32_t index, bool cheap_only) const {
    switch (s.kind) {
        case kSingle: EGDB_STAT(single_value, 1); return static_cast<Value>(s.single);
        case kFlat: EGDB_STAT(flat_hits, 1); return static_cast<Value>((s.flat[index >> 2] >> ((index & 3) * 2)) & 3);
        default: break;
    }
    // The direct interval has a bounded output span, not a bounded number of
    // code bytes. Keep the 256-byte checkpoint path for conditional probes.
    if (s.direct() && !cheap_only) return decode_direct(s, index, s.direct()[index >> s.direct_shift]);
    const std::uint32_t k = find_block(s, index);
    if (EGDB_UNLIKELY(!use_checkpoints)) {
        EGDB_STAT(block_lookups, 1);
        return decode_in_block(s, k, index - start[s.first + k], -1);
    }
    const Line& line = lines[s.first + k];
    if (__atomic_load_n(&line.state, __ATOMIC_ACQUIRE) == 0) {
        if (cheap_only) {
            EGDB_STAT(not_cheap, 1);
            return Value::NotCheap;
        }
        build_line(s, k);
    } else {
        EGDB_STAT(checkpoint_hits, 1);
    }
    EGDB_STAT(block_lookups, 1);
    const std::uint32_t r = index - start[s.first + k];
    return decode_in_block(s, k, r, find_segment(line, r));
}

Value Database::Impl::decode_direct(const Sub& s, std::uint32_t index, std::uint64_t entry) const {
    std::uint64_t offset = static_cast<std::uint32_t>(entry);
#if EGDB_STATS
    const auto original_offset = offset;
#endif
    std::uint32_t r = (index & ((1u << s.direct_shift) - 1)) + static_cast<std::uint16_t>(entry >> 32);
    std::uint16_t m = static_cast<std::uint16_t>(entry >> 48);
    const std::uint64_t stream_end = std::uint64_t{s.nblocks - 1} * kBlock + s.last_end;
    EGDB_STAT(block_lookups, 1);
    for (;;) {
        const auto* rl = tables->rl[m & 255];
        const std::uint64_t end = std::min(stream_end, (offset / kBlock + 1) * kBlock);
        // Eight independent L1 length loads. Never read across a block, since
        // its neighbour may use a different Tunstall catalog/permutation.
        while (offset + 8 <= end) {
            std::uint64_t w;
            std::memcpy(&w, s.data + offset, 8);
            const std::uint32_t a0 = std::uint32_t{rl[w & 255]} + rl[(w >> 8) & 255];
            const std::uint32_t a1 = std::uint32_t{rl[(w >> 16) & 255]} + rl[(w >> 24) & 255];
            const std::uint32_t a2 = std::uint32_t{rl[(w >> 32) & 255]} + rl[(w >> 40) & 255];
            const std::uint32_t a3 = std::uint32_t{rl[(w >> 48) & 255]} + rl[w >> 56];
            const std::uint32_t half = a0 + a1, sum = half + a2 + a3;
            if (sum > r) {
                std::uint32_t mask = 0u - (half <= r);
                r -= half & mask; offset += 4u & mask;
                const std::uint32_t pair = (a2 & mask) | (a0 & ~mask);
                mask = 0u - (pair <= r);
                r -= pair & mask; offset += 2u & mask;
                break;
            }
            r -= sum; offset += 8;
        }
        while (offset < end) {
            const unsigned code = s.data[offset];
            if (rl[code] > r) {
                EGDB_STAT(bytes_scanned, offset - original_offset + 1);
                int v = tables->single[m & 255][code];
                if (v == 255) v = multi_run_value(m & 255, code, r);
                return static_cast<Value>((m >> (8 + 2 * v)) & 3);
            }
            r -= rl[code]; ++offset;
        }
        if (EGDB_UNLIKELY(offset >= stream_end)) throw raw::FormatError("egdb: direct index exceeds stream");
        m = meta[s.first + offset / kBlock];
    }
}

// ------------------------------------------------------------ public lookups
namespace {
inline Located locate_core(const Database::Impl& d, const dama::Position& p) {
#if EGDB_FUSED_LAYOUT
    return locate_masks<true>(d, p.black, p.white, p.kings, p.side == dama::BLACK ? 0 : 1);
#else
    return d.locate(core_to_egdb_mask(p.black), core_to_egdb_mask(p.white), core_to_egdb_mask(p.kings),
                    p.side == dama::BLACK ? 0 : 1);
#endif
}
}  // namespace

Value Database::lookup(const dama::Position& p) const {
    EGDB_STAT(lookups, 1);
    const Located l = locate_core(*impl_, p);
    if (l.sub == nullptr) {
        EGDB_STAT(early, 1);
        return l.v;
    }
    return impl_->value_in_sub(*l.sub, l.index, false);
}

Value Database::lookup(const raw::Position& p) const {
    EGDB_STAT(lookups, 1);
    if (p.to_move != raw::Color::Black && p.to_move != raw::Color::White) return Value::Invalid;
    const Located l = impl_->locate(p.black, p.white, p.kings, static_cast<int>(p.to_move));
    if (l.sub == nullptr) {
        EGDB_STAT(early, 1);
        return l.v;
    }
    return impl_->value_in_sub(*l.sub, l.index, false);
}

Value Database::lookup_if_cheap(const dama::Position& p) const {
    EGDB_STAT(lookups, 1);
    const Located l = locate_core(*impl_, p);
    if (l.sub == nullptr) {
        EGDB_STAT(early, 1);
        return l.v;
    }
    return impl_->value_in_sub(*l.sub, l.index, true);
}

Value Database::lookup_checked(const dama::Position& p) const {
    const Value v = lookup(p);
    if (static_cast<int>(v) <= static_cast<int>(Value::Draw)) {
        dama::Position q = p;
        q.side = p.side == dama::BLACK ? dama::WHITE : dama::BLACK;
        if (dama::has_capture(p) || dama::has_capture(q)) return Value::Excluded;
    }
    return v;
}

Probe Database::prepare(const dama::Position& p) const {
    const Located l = locate_core(*impl_, p);
    Probe pr;
    pr.sub = l.sub;
    pr.index = l.index;
    pr.value = l.v;
    if (l.sub != nullptr) {
        const Sub& s = *l.sub;
        if (s.kind == kCompressed) {
            if (s.direct()) __builtin_prefetch(&s.direct()[l.index >> s.direct_shift]);
            else __builtin_prefetch(&s.bucket[l.index >> s.bucket_shift]);
        } else if (s.kind == kFlat) {
            __builtin_prefetch(&s.flat[l.index >> 2]);
        }
    }
    return pr;
}

Value Database::finish(const Probe& pr) const {
    EGDB_STAT(lookups, 1);
    if (pr.sub == nullptr) {
        EGDB_STAT(early, 1);
        return pr.value;
    }
    return impl_->value_in_sub(*static_cast<const Sub*>(pr.sub), pr.index, false);
}

void Database::lookup_batch(const dama::Position* ps, std::size_t n, Value* out) const {
    const Impl& d = *impl_;
    if (d.use_direct) {
        constexpr std::size_t G = EGDB_BATCH_GROUP;
        Located loc[G];
        std::uint64_t entries[G];
        for (std::size_t base = 0; base < n; base += G) {
            const std::size_t m = std::min(G, n - base);
            for (std::size_t i = 0; i < m; ++i) {
                loc[i] = locate_core(d, ps[base + i]);
                const Sub* s = loc[i].sub;
                if (!s) continue;
                if (s->kind == kCompressed) __builtin_prefetch(s->direct() + (loc[i].index >> s->direct_shift));
                else if (s->kind == kFlat) __builtin_prefetch(s->flat + (loc[i].index >> 2));
            }
            for (std::size_t i = 0; i < m; ++i) {
                const Sub* s = loc[i].sub;
                if (!s || s->kind != kCompressed) continue;
                entries[i] = s->direct()[loc[i].index >> s->direct_shift];
                const auto offset = static_cast<std::uint32_t>(entries[i]);
                __builtin_prefetch(s->data + offset);
                const auto end = std::uint64_t{s->nblocks - 1} * kBlock + s->last_end;
                if (d.options.direct_prefetch_lines == 2 && std::uint64_t{offset} + 64 < end)
                    __builtin_prefetch(s->data + offset + 64);
            }
            for (std::size_t i = 0; i < m; ++i) {
                EGDB_STAT(lookups, 1);
                const Sub* s = loc[i].sub;
                if (!s) {
                    EGDB_STAT(early, 1);
                    out[base + i] = loc[i].v;
                } else if (s->kind == kCompressed) {
                    out[base + i] = d.decode_direct(*s, loc[i].index, entries[i]);
                } else {
                    out[base + i] = d.value_in_sub(*s, loc[i].index, false);
                }
            }
        }
        return;
    }
    if (EGDB_UNLIKELY(!d.use_checkpoints || !d.use_buckets)) {  // experiments: plain loop
        for (std::size_t i = 0; i < n; ++i) out[i] = lookup(ps[i]);
        return;
    }
    constexpr std::size_t G = EGDB_BATCH_GROUP;
    static_assert(G > 0);
    Located loc[G];
    std::uint32_t blk[G];
    std::int8_t seg[G];
    for (std::size_t base = 0; base < n; base += G) {
        const std::size_t m = std::min(G, n - base);
        // Stage 1: index; prefetch the bucket (or the flat byte).
        for (std::size_t i = 0; i < m; ++i) {
            loc[i] = locate_core(d, ps[base + i]);
            const Sub* s = loc[i].sub;
            if (s == nullptr) continue;
            if (s->kind == kCompressed) {
                __builtin_prefetch(&s->bucket[loc[i].index >> s->bucket_shift]);
            } else if (s->kind == kFlat) {
                __builtin_prefetch(&s->flat[loc[i].index >> 2]);
            }
        }
        // Stage 2: bucket -> block; prefetch its start and checkpoint line.
        for (std::size_t i = 0; i < m; ++i) {
            const Sub* s = loc[i].sub;
            if (s == nullptr || s->kind != kCompressed) continue;
            const std::uint32_t k = s->bucket[loc[i].index >> s->bucket_shift];
            blk[i] = k;
            __builtin_prefetch(&d.start[s->first + k]);
            __builtin_prefetch(&d.lines[s->first + k]);
        }
        // Stage 3: exact block, segment; prefetch the segment's bytes.
        for (std::size_t i = 0; i < m; ++i) {
            const Sub* s = loc[i].sub;
            if (s == nullptr || s->kind != kCompressed) continue;
            std::uint32_t k = blk[i];
            const std::uint32_t* st = d.start + s->first;
            while (k + 1 < s->nblocks && st[k + 1] <= loc[i].index) ++k;
            blk[i] = k;
            const Line& line = d.lines[s->first + k];
            if (__atomic_load_n(&line.state, __ATOMIC_ACQUIRE) == 0) {
                seg[i] = -1;
                continue;
            }
            const int j = d.find_segment(line, loc[i].index - st[k]);
            seg[i] = static_cast<std::int8_t>(j);
            const std::uint8_t* p = s->data + std::size_t{k} * kBlock + std::size_t(j) * kSeg;
            __builtin_prefetch(p);
            if constexpr (kSeg > 64) __builtin_prefetch(p + 64);
#if EGDB_PREFETCH4
            if constexpr (kSeg > 128) __builtin_prefetch(p + 128);
            if constexpr (kSeg > 192) __builtin_prefetch(p + 192);
#endif
        }
        // Stage 4: decode.
        for (std::size_t i = 0; i < m; ++i) {
            EGDB_STAT(lookups, 1);
            const Sub* s = loc[i].sub;
            if (s == nullptr) {
                EGDB_STAT(early, 1);
                out[base + i] = loc[i].v;
                continue;
            }
            if (s->kind != kCompressed) {
                out[base + i] = d.value_in_sub(*s, loc[i].index, false);
                continue;
            }
            const std::uint32_t k = blk[i];
            const std::uint32_t r = loc[i].index - d.start[s->first + k];
            int j = seg[i];
            if (j < 0) {
                // Another thread may have built it meanwhile; building again is harmless.
                if (__atomic_load_n(&d.lines[s->first + k].state, __ATOMIC_ACQUIRE) == 0) {
                    d.build_line(*s, k);
                }
                j = d.find_segment(d.lines[s->first + k], r);
            } else {
                EGDB_STAT(checkpoint_hits, 1);
            }
            EGDB_STAT(block_lookups, 1);
            out[base + i] = d.decode_in_block(*s, k, r, j);
        }
    }
}

// ------------------------------------------------------------ ranking
bool Database::rank(const dama::Position& p, Rank& out) const {
    const Impl& d = *impl_;
    const std::uint32_t B = core_to_egdb_mask(p.black), W = core_to_egdb_mask(p.white), K = core_to_egdb_mask(p.kings);
    if (((B & W) | (K & ~(B | W)) | (B & ~K & 0xF0000000u) | (W & ~K & 0x0000000Fu)) != 0) return false;
    std::uint32_t bm = B & ~K, bk = B & K, wm = W & ~K, wk = W & K;
    raw::Material m{std::popcount(bm), std::popcount(bk), std::popcount(wm), std::popcount(wk)};
    const int nb = m.bm + m.bk, nw = m.wm + m.wk;
    if (nb == 0 || nw == 0 || nb > 5 || nw > 5) return false;
    const raw::Color c = p.side == dama::BLACK ? raw::Color::Black : raw::Color::White;
    raw::Color nc;
    const raw::Material nm = raw::format::normalized_material(m, c, &nc);
    const bool reversed = raw::format::needs_reversal(m, c);
    std::uint32_t rbm, rwm;
    if (reversed) {
        const std::uint32_t a = rev32(wm), b = rev32(wk), e = rev32(bm), f = rev32(bk);
        rbm = wm, rwm = bm;
        bm = a, bk = b, wm = e, wk = f;
    } else {
        rbm = rev32(bm), rwm = rev32(wm);
    }
    SliceDesc tmp;
    const SliceDesc* desc = nullptr;
    const int key = ((nm.bm * 6 + nm.bk) * 6 + nm.wm) * 6 + nm.wk;
    if (d.slice_of[key] >= 0) {
        desc = &d.slices[static_cast<std::size_t>(d.slice_of[key])];
    } else {  // a slice beyond the loaded files: compute its descriptor
        tmp = make_slice_desc(Material{nm.bm, nm.bk, nm.wm, nm.wk});
        desc = &tmp;
    }
    out.material = Material{nm.bm, nm.bk, nm.wm, nm.wk};
    out.color = nc;
    out.reversed = reversed;
    out.index = slice_index(*desc, bm, bk, wm, wk, rbm, rwm);
    return true;
}

bool Database::stored(const Material& m, raw::Color color) const {
    if (m.bm < 0 || m.bk < 0 || m.wm < 0 || m.wk < 0 || m.bm > 5 || m.bk > 5 || m.wm > 5 || m.wk > 5) return false;
    const std::int32_t si = impl_->slice_of[((m.bm * 6 + m.bk) * 6 + m.wm) * 6 + m.wk];
    return si >= 0 && impl_->slices[static_cast<std::size_t>(si)].sub[static_cast<int>(color)] >= 0;
}

}  // namespace egdb
