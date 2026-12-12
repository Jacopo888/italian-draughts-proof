// Sequential access: unranking (inverse of FORMATO 4.3), the stream decoder
// that expands Tunstall codes run by run (FORMATO 5.3 - 5.5), and Cursor.
#include "internal.hpp"

#include "egdb_raw/format.hpp"
#include "generated/tables.hpp"

#include <algorithm>
#include <stdexcept>

namespace egdb {

using namespace detail;
namespace raw = egdb_raw;

namespace {

inline std::uint32_t low_bits(int k) { return k >= 32 ? 0xFFFFFFFFu : (1u << k) - 1u; }

// men = (wmindex * bmrange + bmindex) * bm0range + mib[bm0] + bm0index (FORMATO 4.3)
inline std::uint64_t bm0_span(const SliceDesc& d, int bm0) {
    const int nbm = d.m.bm;
    return std::uint64_t{d.bmrange[bm0]} * d.bm0range[bm0] * kBinom.c[28 - nbm + bm0][d.m.wm];
}

struct Men {
    int bm0;
    std::uint32_t c_bm0, c_bm, c_wm;
    std::uint64_t end;  // end of the bm0 block
};

Men unrank_men_part(const SliceDesc& d, std::uint64_t men) {
    const int maxb0 = std::min(d.m.bm, 4);
    int bm0 = 0;
    while (bm0 < maxb0 && men < d.mib[bm0]) ++bm0;
    Men r;
    r.bm0 = bm0;
    r.end = d.mib[bm0] + bm0_span(d, bm0);
    const std::uint64_t rel = men - d.mib[bm0];
    r.c_bm0 = colex_unrank(static_cast<std::uint32_t>(rel % d.bm0range[bm0]), bm0);
    const std::uint64_t t = rel / d.bm0range[bm0];
    r.c_bm = colex_unrank(static_cast<std::uint32_t>(t % d.bmrange[bm0]), d.m.bm - bm0);
    r.c_wm = colex_unrank(static_cast<std::uint32_t>(t / d.bmrange[bm0]), d.m.wm);
    return r;
}

inline void men_masks(std::uint32_t c_bm0, std::uint32_t c_bm, std::uint32_t c_wm, std::uint32_t& bm, std::uint32_t& wm) {
    bm = (c_bm << 4) | c_bm0;
    wm = rev32(pdep32(c_wm, ~rev32(bm)));
}

raw::Position unrank_impl(const SliceDesc& d, raw::Color color, std::uint64_t index) {
    if (index >= d.size) throw std::out_of_range("egdb::unrank: index beyond the slice");
    const std::uint32_t c_wk = colex_unrank(static_cast<std::uint32_t>(index % d.wkrange), d.m.wk);
    const std::uint64_t t = index / d.wkrange;
    const std::uint32_t c_bk = colex_unrank(static_cast<std::uint32_t>(t % d.bkrange), d.m.bk);
    const Men mp = unrank_men_part(d, t / d.bkrange);
    std::uint32_t bm, wm;
    men_masks(mp.c_bm0, mp.c_bm, mp.c_wm, bm, wm);
    const std::uint32_t bk = pdep32(c_bk, ~(bm | wm));
    const std::uint32_t wk = pdep32(c_wk, ~(bm | wm | bk));
    raw::Position p;
    p.black = bm | bk;
    p.white = wm | wk;
    p.kings = bk | wk;
    p.to_move = color;
    return p;
}

}  // namespace

const SliceDesc& Database::Impl::desc(const Material& m) const {
    if (m.bm < 0 || m.bk < 0 || m.wm < 0 || m.wk < 0 || m.bm > 5 || m.bk > 5 || m.wm > 5 || m.wk > 5) {
        throw std::invalid_argument("egdb: material outside the database");
    }
    const std::int32_t si = slice_of[((m.bm * 6 + m.bk) * 6 + m.wm) * 6 + m.wk];
    if (si < 0) throw std::invalid_argument("egdb: slice not loaded or not normalised");
    return slices[static_cast<std::size_t>(si)];
}

std::uint64_t Database::slice_size(const Material& m) { return make_slice_desc(m).size; }

raw::Position Database::unrank_raw(const Material& m, raw::Color color, std::uint64_t index) {
    return unrank_impl(make_slice_desc(m), color, index);
}

dama::Position Database::unrank(const Material& m, raw::Color color, std::uint64_t index) {
    return from_raw(unrank_raw(m, color, index));
}

// ------------------------------------------------------------ stream decoder
void Database::Impl::seq_seek(Cursor::Stream& st, const Sub& s, std::uint32_t index) const {
    st.sub = &s;
    st.next = index;
    if (s.kind != kCompressed) return;
    const std::uint32_t k = find_block(s, index);
    const std::uint8_t* p = s.data + std::size_t{k} * kBlock;
    const std::uint32_t begin = k == 0 ? s.startbyte : 0;
    const std::uint32_t end = k + 1 == s.nblocks ? s.last_end : kBlock;
    std::uint32_t i = begin, n = start[s.first + k];
    const Line& line = lines[s.first + k];
    if (__atomic_load_n(&line.state, __ATOMIC_ACQUIRE) != 0) {
        const int seg = find_segment(line, index - n);
        if (seg > 0) {
            i = std::max<std::uint32_t>(static_cast<std::uint32_t>(seg) * kSeg, begin);
            n += __atomic_load_n(&line.cum[seg - 1], __ATOMIC_RELAXED);
        }
    }
    const std::uint16_t* rl = code_tables().rl[meta[s.first + k] & 0xFF];
    for (;;) {
        if (i >= end) throw raw::FormatError("egdb: codes end before the requested index");
        if (n + rl[p[i]] > index) break;
        n += rl[p[i]];
        ++i;
    }
    st.k = k;
    st.i = i;
    st.code_first = n;
}

void Database::Impl::seq_fill(Cursor::Stream& st, std::uint32_t count, std::uint8_t* out) const {
    const Sub& s = *static_cast<const Sub*>(st.sub);
    EGDB_STAT(cursor_values, count);
    if (s.kind == kSingle) {
        std::memset(out, s.single, count);
        st.next += count;
        return;
    }
    if (s.kind == kFlat) {
        for (std::uint32_t j = 0; j < count; ++j) {
            const std::uint32_t x = st.next + j;
            out[j] = static_cast<std::uint8_t>((s.flat[x >> 2] >> ((x & 3) * 2)) & 3);
        }
        st.next += count;
        return;
    }
    const CodeTables& T = code_tables();
    const std::uint8_t* const vr = egdb_raw::tables::kValueRuns;
    std::uint32_t k = st.k, i = st.i, n = st.code_first, next = st.next;
    const std::uint32_t stop = next + count;
    const std::uint32_t output_begin = next;
    const std::uint8_t* p = s.data + std::size_t{k} * kBlock;
    std::uint32_t end = k + 1 == s.nblocks ? s.last_end : kBlock;
    int cat = meta[s.first + k] & 0xFF;
    std::uint8_t real[4];
    auto set_block = [&] {
        p = s.data + std::size_t{k} * kBlock;
        end = k + 1 == s.nblocks ? s.last_end : kBlock;
        const std::uint16_t m = meta[s.first + k];
        cat = m & 0xFF;
        for (int v = 0; v < 3; ++v) real[v] = static_cast<std::uint8_t>((m >> (8 + 2 * v)) & 3);
        real[3] = 0;
    };
    set_block();
    while (next < stop) {
        if (i >= end) {
            ++k;
            if (k >= s.nblocks) throw raw::FormatError("egdb: stream ends before the end of the subslice");
            if (n != start[s.first + k]) throw raw::FormatError("egdb: block does not start where the previous one ends");
            i = 0;
            set_block();
        }
        const int code = p[i];
        const std::uint32_t len = T.rl[cat][code];
        const std::uint32_t code_end = n + len;
        const std::uint32_t b = std::min(code_end, stop);
        const int sv = T.single[cat][code];
        if (sv != 0xFF) {
            std::memset(out + (next - output_begin), real[sv], b - next);
        } else {
            std::size_t off = T.off[cat][code];
            std::uint32_t pos = n;
            while (pos < b) {
                const std::uint32_t rlen = std::uint32_t{vr[off + 1]} | (std::uint32_t{vr[off + 2]} << 8);
                const std::uint32_t lo = std::max(pos, next), hi = std::min(pos + rlen, b);
                if (lo < hi) std::memset(out + (lo - output_begin), real[vr[off]], hi - lo);
                pos += rlen;
                off += 3;
            }
        }
        next = b;
        if (b == code_end) {
            n = code_end;
            ++i;
        }
    }
    st.k = k;
    st.i = i;
    st.code_first = n;
    st.next = next;
}

void Database::Impl::decode_sub(const Sub& s, std::uint32_t begin, std::uint32_t end, std::uint8_t* out) const {
    if (begin >= end) return;
    Cursor::Stream st;
    seq_seek(st, s, begin);
    seq_fill(st, end - begin, out);
}

void Database::decode_values(const Material& m, raw::Color color, std::uint64_t begin, std::uint64_t end,
                             std::uint8_t* out) const {
    const Impl& d = *impl_;
    const SliceDesc& sd = d.desc(m);
    if (sd.sub[static_cast<int>(color)] < 0) throw std::invalid_argument("egdb::decode_values: colour not stored");
    if (end > sd.size || begin > end) throw std::out_of_range("egdb::decode_values: range beyond the slice");
    while (begin < end) {
        const std::uint64_t sub = begin >> 31;
        const std::uint64_t sub_end = std::min(end, (sub + 1) << 31);
        const Sub& s = d.subs[static_cast<std::size_t>(sd.sub[static_cast<int>(color)]) + sub];
        d.decode_sub(s, static_cast<std::uint32_t>(begin & 0x7FFFFFFFu),
                     static_cast<std::uint32_t>(sub_end - (sub << 31)), out);
        out += sub_end - begin;
        begin = sub_end;
    }
}

// ------------------------------------------------------------ Cursor
Cursor::Cursor(const Database& db, const Material& m, raw::Color color, std::uint64_t begin, std::uint64_t end)
    : db_(db), m_(m), color_(color), index_(begin) {
    const SliceDesc& d = db.impl().desc(m);
    if (d.sub[static_cast<int>(color)] < 0) throw std::invalid_argument("egdb::Cursor: colour not stored");
    end_ = std::min(end, d.size);
    values_.resize(kChunk);
    lim_bk_ = std::uint64_t{1} << (32 - m.bm - m.wm);
    lim_wk_ = std::uint64_t{1} << (32 - m.bm - m.wm - m.bk);
}

void Cursor::refill() {
    const Database::Impl& d = db_.impl();
    const SliceDesc& sd = d.desc(m_);
    chunk_begin_ = index_;
    chunk_end_ = std::min<std::uint64_t>(index_ + kChunk, end_);
    std::uint64_t x = chunk_begin_;
    std::uint8_t* out = values_.data();
    while (x < chunk_end_) {
        const std::uint64_t sub = x >> 31;
        const std::uint64_t stop = std::min(chunk_end_, (sub + 1) << 31);
        const Sub& s = d.subs[static_cast<std::size_t>(sd.sub[static_cast<int>(color_)]) + sub];
        const std::uint32_t local = static_cast<std::uint32_t>(x & 0x7FFFFFFFu);
        if (stream_.sub != &s || stream_.next != local) d.seq_seek(stream_, s, local);
        d.seq_fill(stream_, static_cast<std::uint32_t>(stop - x), out);
        out += stop - x;
        x = stop;
    }
}

void Cursor::unrank_men(std::uint64_t men) {
    const SliceDesc& d = db_.impl().desc(m_);
    const Men mp = unrank_men_part(d, men);
    men_ = men;
    men_end_ = mp.end;
    bm0_ = mp.bm0;
    c_bm0_ = mp.c_bm0, c_bm_ = mp.c_bm, c_wm_ = mp.c_wm;
    men_masks(c_bm0_, c_bm_, c_wm_, bm_, wm_);
}

void Cursor::place_kings() {
    bk_ = pdep32(c_bk_, ~(bm_ | wm_));
    free_wk_ = ~(bm_ | wm_ | bk_);
    wk_ = pdep32(c_wk_, free_wk_);
}

void Cursor::unrank_all(std::uint64_t index) {
    const SliceDesc& d = db_.impl().desc(m_);
    c_wk_ = colex_unrank(static_cast<std::uint32_t>(index % d.wkrange), m_.wk);
    const std::uint64_t t = index / d.wkrange;
    c_bk_ = colex_unrank(static_cast<std::uint32_t>(t % d.bkrange), m_.bk);
    unrank_men(t / d.bkrange);
    place_kings();
}

void Cursor::advance() {
    // white kings change fastest, then black kings, then the men (FORMATO 4.3)
    if (m_.wk > 0) {
        c_wk_ = next_combination(c_wk_);
        if (c_wk_ < lim_wk_) {
            wk_ = pdep32(c_wk_, free_wk_);
            return;
        }
        c_wk_ = low_bits(m_.wk);
    }
    if (m_.bk > 0) {
        c_bk_ = next_combination(c_bk_);
        if (c_bk_ < lim_bk_) {
            place_kings();
            return;
        }
        c_bk_ = low_bits(m_.bk);
    }
    ++men_;
    if (men_ == men_end_) {
        unrank_men(men_);
        place_kings();
        return;
    }
    bool carry = true;
    if (bm0_ > 0) {
        c_bm0_ = next_combination(c_bm0_);
        carry = c_bm0_ >= 16;
        if (carry) c_bm0_ = low_bits(bm0_);
    }
    if (carry && m_.bm - bm0_ > 0) {
        c_bm_ = next_combination(c_bm_);
        carry = c_bm_ >= (1u << 24);
        if (carry) c_bm_ = low_bits(m_.bm - bm0_);
    }
    if (carry) {
        if (m_.wm == 0) {  // cannot happen: the bm0 block would have ended
            unrank_men(men_);
            place_kings();
            return;
        }
        c_wm_ = next_combination(c_wm_);
    }
    men_masks(c_bm0_, c_bm_, c_wm_, bm_, wm_);
    place_kings();
}

bool Cursor::next_slow() {
    if (!started_) {
        started_ = true;
        if (index_ >= end_) return false;
        unrank_all(index_);
        refill();
        return true;
    }
    if (index_ + 1 >= end_) {
        index_ = end_;
        return false;
    }
    ++index_;
    if (index_ >= chunk_end_) refill();
    advance();
    return true;
}

dama::Position Cursor::position() const { return from_raw(raw_position()); }

}  // namespace egdb
