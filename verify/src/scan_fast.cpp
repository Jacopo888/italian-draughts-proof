// Fast engine of the consistency scan (docs/SCANSIONE_VELOCE.md, scan_fast.hpp).
//
// What is here, and why each piece answers like the reference:
//   1. 13-byte key <-> masks: plain conversions;
//   2. classify: the order of scan_core.cpp classify + DamaInstance::leaf, with
//      dv::has_capture / dv::has_quiet_move of movegen.cpp (SCANSIONE 1.1);
//   3. values: the same copre/valore (tabulated copre; valore through
//      egdb_raw::FastReader with the adapter's mapping);
//   4. memories (exact, may forget): solved nodes (SharedSolved, WindowSolved)
//      and classifications of a window (WindowClassified);
//   5. MenKings: the enumeration and index of SCANSIONE 4.2 (by configuration
//      of the men);
//   6. scan_unit: one unit = a range of MenKings indices, one pass.
// The safety and diagnostic computations are Solver<G> (scan_solver.hpp),
// the code of scan_core.cpp's Expander and check_leaf on masks. The
// composition of units is in scan_units.cpp.
#include "dama_verify/scan_fast.hpp"

#include "egdb_raw/fast.hpp"
#include "egdb_raw/format.hpp"

#include <algorithm>
#include <array>
#include <bit>
#include <chrono>
#include <mutex>
#include <ostream>
#include <thread>

namespace dv::scan::fast {

// ------------------------------------------------------------ keys
Bits from_key(const NodeKey& k) {
    if (k.size() != 13 || static_cast<unsigned char>(k[0]) > 1) throw ScanFailure("chiave non valida");
    auto u32 = [&](std::size_t at) {
        auto b = [&](std::size_t i) { return std::uint32_t{static_cast<unsigned char>(k[i])}; };
        return (b(at) << 24) | (b(at + 1) << 16) | (b(at + 2) << 8) | b(at + 3);
    };
    return Bits{u32(1), u32(5), u32(9), static_cast<unsigned char>(k[0])};
}

NodeKey to_key(const Bits& p) {  // cert::encode_key (CERTIFICATI 5.5.2)
    NodeKey k(13, '\0');
    k[0] = static_cast<char>(p.side);
    const std::uint32_t v[3] = {p.w, p.b, p.k};
    for (int i = 0; i < 3; ++i) {
        for (int j = 0; j < 4; ++j) k[static_cast<std::size_t>(1 + 4 * i + j)] = static_cast<char>(v[i] >> (24 - 8 * j));
    }
    return k;
}

// ------------------------------------------------------------ values
namespace {

int count_of(std::uint32_t x) { return std::popcount(x); }

// copre(material, side) tabulated for counts 0..5 of each kind (the scan
// never meets more: at most 5 pieces per side, Lemma 1); larger counts are
// asked to the reader directly.
class CoverTable {
public:
    explicit CoverTable(const cert::RawReader& r) : r_(r) {
        for (int i = 0; i < 6 * 6 * 6 * 6 * 2; ++i) {
            int x = i;
            const int side = x % 2;
            x /= 2;
            cert::Material m;
            m.black_kings = x % 6;
            x /= 6;
            m.black_men = x % 6;
            x /= 6;
            m.white_kings = x % 6;
            x /= 6;
            m.white_men = x;
            t_[static_cast<std::size_t>(i)] = r.covers(m, side == 0 ? Player::W : Player::B);
        }
    }
    bool covers(const Bits& p) const {
        const int wm = count_of(p.w & ~p.k), wk = count_of(p.w & p.k), bm = count_of(p.b & ~p.k), bk = count_of(p.b & p.k);
        if (wm > 5 || wk > 5 || bm > 5 || bk > 5) {
            cert::Material m;
            m.white_men = wm;
            m.white_kings = wk;
            m.black_men = bm;
            m.black_kings = bk;
            return r_.covers(m, p.side == 0 ? Player::W : Player::B);
        }
        return t_[static_cast<std::size_t>((((wm * 6 + wk) * 6 + bm) * 6 + bk) * 2 + p.side)];
    }

private:
    const cert::RawReader& r_;
    std::array<bool, 6 * 6 * 6 * 6 * 2> t_{};
};

class ReaderValues final : public Values {
public:
    explicit ReaderValues(const cert::RawReader& r) : r_(r), cover_(r) {}
    bool covers(const Bits& p) const override { return cover_.covers(p); }
    cert::RawValue value(const Bits& p) const override { return r_.value(to_position(p)); }

private:
    const cert::RawReader& r_;
    CoverTable cover_;
};

// Square n -> egdb_raw bit 4 r + (3 - c), r = (n-1) div 4, c = (n-1) mod 4
// (cert_kingsrow2.cpp, FORMATO 3.1): inside each group of four bits the order
// is reversed (c = 0 -> +3, 1 -> +1, 2 -> -1, 3 -> -3).
std::uint32_t to_egdb_bits(std::uint32_t x) {
    return ((x & 0x11111111u) << 3) | ((x & 0x22222222u) << 1) | ((x & 0x44444444u) >> 1) | ((x & 0x88888888u) >> 3);
}

class EgdbValues final : public Values {
public:
    EgdbValues(const cert::RawReader& r, const egdb_raw::FastReader& fr) : fr_(fr), cover_(r) {}
    bool covers(const Bits& p) const override { return cover_.covers(p); }
    cert::RawValue value(const Bits& p) const override {
        egdb_raw::Position e;
        e.white = to_egdb_bits(p.w);
        e.black = to_egdb_bits(p.b);
        e.kings = to_egdb_bits(p.k);
        e.to_move = p.side == 0 ? egdb_raw::Color::White : egdb_raw::Color::Black;
        switch (fr_.lookup(e)) {  // the mapping of Kingsrow2Reader::value
            case egdb_raw::Result::Win: return cert::RawValue::V;
            case egdb_raw::Result::Draw: return cert::RawValue::P;
            case egdb_raw::Result::Loss: return cert::RawValue::S;
            case egdb_raw::Result::Unknown: return cert::RawValue::Sconosciuto;
            case egdb_raw::Result::NotCovered:
            case egdb_raw::Result::NotStored:
                break;
        }
        throw std::logic_error("kingsrow2: valore() su una posizione non coperta (precondizione di 3.2 violata): " +
                               to_fen(to_position(p)));
    }

private:
    const egdb_raw::FastReader& fr_;
    CoverTable cover_;
};

}  // namespace

std::unique_ptr<Values> values_from_reader(const cert::RawReader& r) { return std::make_unique<ReaderValues>(r); }
std::unique_ptr<Values> values_from_egdb(const cert::RawReader& r, const egdb_raw::FastReader& fr) {
    return std::make_unique<EgdbValues>(r, fr);
}

// ------------------------------------------------------------ classification
Cls classify(const Bits& p, const Values& v) {
    Cls c;
    // scan_core classify: succ(p) empty -> SenzaMosse. succ(p) is empty iff
    // there is no capture and no move without capture (movegen.cpp, rules.hpp).
    const bool capture = has_capture(p, p.side);
    if (!capture && !has_quiet_move(p)) {
        c.kind = Kind::SenzaMosse;
        return c;
    }
    // DamaInstance::leaf, steps 2-6 (CERTIFICATI 3.3).
    c.kind = Kind::NonFoglia;
    if (capture) {
        c.reason = Reason::PresaAlTratto;  // step 2
    } else if (has_capture(p, 1 - p.side)) {
        c.reason = Reason::PresaAvversaria;  // step 3
    } else if (p.w == 0 || p.b == 0) {
        c.reason = Reason::SenzaPezzi;  // step 4
    } else if (!v.covers(p)) {
        c.reason = Reason::NonCoperta;  // step 5
    } else {
        const cert::RawValue r = v.value(p);  // step 6
        if (r == cert::RawValue::Sconosciuto) {
            c.reason = Reason::Sconosciuto;
        } else {
            c.kind = Kind::Foglia;
            c.value = r == cert::RawValue::V ? Value::V : (r == cert::RawValue::P ? Value::P : Value::S);
        }
    }
    return c;
}

// ------------------------------------------------------------ the graph for Solver<G>
std::uint64_t DamaGraph::code(const Bits& p) const {
    std::uint64_t c;
    if (!code57(p, c)) throw ScanFailure("posizione con piu' di 12 pezzi: " + show(p));
    return c;
}

std::string DamaGraph::show(const Bits& p) const { return to_fen(to_position(p)); }  // as DamaInstance::show

void DamaGraph::successors(const Bits& p, std::vector<Bits>& out) {
    if (!has_capture(p, p.side)) {
        quiet_moves(p, out);  // no capture: the moves of REGOLE 3 (movegen.cpp, equal to the generator's)
        return;
    }
    // A capture: the trusted generator, as DamaInstance::successors (or, for
    // the non-trusted diagnostic, the alternative reading of R4).
    if (alt_) {
        successors_alt_r4(to_position(p), pos_);
    } else {
        std::string error;
        if (!gen_.successors(to_position(p), pos_, &error)) cert::fail("E_INTERNO", "-", "generatore: " + error);
    }
    out.clear();
    for (const Position& s : pos_) out.push_back(from_position(s));
}

Cls DamaGraph::classify(const Bits& p) const { return cls_ != nullptr ? cls_->get(p, v_) : fast::classify(p, v_); }

bool DamaGraph::memo_find(const Bits& p, std::uint8_t& b) const {
    if (win_ != nullptr) {
        // A node of the window is only ever stored there (memo_put).
        const int r = win_->find(p, b);
        if (r >= 0) return r == 1;
    }
    return memo_.find(p, b);
}

void DamaGraph::memo_put(const Bits& p, std::uint8_t b) {
    if (win_ != nullptr && win_->put(p, b)) return;
    memo_.put(p, b);
}

// ------------------------------------------------------------ shared memo
bool code57(const Bits& p, std::uint64_t& code) {
    const std::uint32_t occ = p.w | p.b;
    if (std::popcount(occ) > 12) return false;
    std::uint64_t kinds = 0;
    int i = 0;
    for (std::uint32_t x = occ; x != 0; x &= x - 1, ++i) {
        const std::uint32_t b = x & (0u - x);
        const std::uint64_t kind = ((p.b & b) ? 2u : 0u) | ((p.k & b) ? 1u : 0u);  // 0 WM, 1 WK, 2 BM, 3 BK
        kinds |= kind << (2 * i);
    }
    code = std::uint64_t{occ} | (kinds << 32) | (std::uint64_t(p.side & 1) << 56);
    return true;
}

namespace {

constexpr std::uint64_t kCodeMask = (std::uint64_t{1} << 57) - 1;
constexpr std::uint64_t kUsed = std::uint64_t{1} << 63;

std::uint64_t mix(std::uint64_t x) {  // splitmix64 finaliser: spreads the codes over the table
    x ^= x >> 30;
    x *= 0xbf58476d1ce4e5b9ull;
    x ^= x >> 27;
    x *= 0x94d049bb133111ebull;
    return x ^ (x >> 31);
}

}  // namespace

SharedSolved::SharedSolved(std::size_t min_entries) {
    std::size_t n = 1024;
    while (n < min_entries) n *= 2;
    slots_ = std::vector<std::atomic<std::uint64_t>>(n);
    for (auto& s : slots_) s.store(0, std::memory_order_relaxed);
    mask_ = n - 1;
}

// Entry: bit 63 used, bits 57..60 the low four bits of encode_solved (nl_w,
// nl_b, value), bits 0..56 the exact code of the position.
bool SharedSolved::find(const Bits& p, std::uint8_t& b) const {
    std::uint64_t c;
    if (!code57(p, c)) return false;
    const std::uint64_t e = slots_[mix(c) & mask_].load(std::memory_order_relaxed);
    if ((e & kUsed) == 0 || (e & kCodeMask) != c) return false;
    b = static_cast<std::uint8_t>(0x80u | ((e >> 57) & 0x0Fu));
    return true;
}

void SharedSolved::put(const Bits& p, std::uint8_t b) {
    std::uint64_t c;
    if (!code57(p, c)) return;
    slots_[mix(c) & mask_].store(kUsed | (std::uint64_t(b & 0x0Fu) << 57) | c, std::memory_order_relaxed);
}

// ------------------------------------------------------------ enumeration by men
namespace {

// C(n, k), n = 0..32, k = 0..12, by Pascal's rule (as Placement's table).
constexpr std::array<std::array<std::uint64_t, 13>, 33> kBin = [] {
    std::array<std::array<std::uint64_t, 13>, 33> c{};
    for (std::size_t n = 0; n <= 32; ++n) {
        c[n][0] = 1;
        for (std::size_t k = 1; k <= 12; ++k) c[n][k] = n == 0 ? 0 : c[n - 1][k - 1] + c[n - 1][k];
    }
    return c;
}();
std::uint64_t bin(int n, int k) {
    if (n < 0 || k < 0 || n > 32 || k > 12 || k > n) return 0;
    return kBin[static_cast<std::size_t>(n)][static_cast<std::size_t>(k)];
}

// Colex unranking of a k-subset of {0 .. n-1} (as Placement::unrank_combo, 0-based).
void unrank_subset(std::uint64_t r, int k, int n, int* s) {
    int c = n - 1;
    for (int i = k - 1; i >= 0; --i) {
        while (bin(c, i + 1) > r) --c;
        s[i] = c;
        r -= bin(c, i + 1);
        --c;
    }
}

// Lexicographic unranking of a word of a zeros and b ones (0 before 1).
void unrank_word(std::uint64_t r, int a, int b, int* w) {
    const int n = a + b;
    for (int i = 0; i < n; ++i) {
        const std::uint64_t with_zero = a > 0 ? bin(a + b - 1, a - 1) : 0;  // words with 0 here (a, b: still to place)
        if (a > 0 && r < with_zero) {
            w[i] = 0;
            --a;
        } else {
            r -= with_zero;
            w[i] = 1;
            --b;
        }
    }
}

}  // namespace

bool next_subset(int* s, int k, int n) {
    for (int i = 0; i < k; ++i) {
        const int limit = i + 1 < k ? s[i + 1] : n;
        if (s[i] + 1 < limit) {
            ++s[i];
            for (int j = 0; j < i; ++j) s[j] = j;
            return true;
        }
    }
    return false;
}

MenKings::MenKings(const Material& m) : m_(m), nm_(m.wm + m.bm), nk_(m.wk + m.bk) {
    const Placement pl(m);  // ScanFailure for materials outside 1..12 pieces
    men_words_ = bin(nm_, m.wm);
    king_words_ = bin(nk_, m.wk);
    men_count_ = bin(32, nm_) * men_words_;
    king_count_ = bin(32 - nm_, nk_) * king_words_;
    if (men_count_ * king_count_ != pl.size()) throw ScanFailure("enumerazione per pedine: dimensione errata per " + m.name());
}

std::uint64_t MenKings::index(const Bits& p) const {
    if ((p.w & p.b) != 0 || (p.k & ~(p.w | p.b)) != 0) return UINT64_MAX;
    const std::uint32_t wmen = p.w & ~p.k, bmen = p.b & ~p.k, wk = p.w & p.k, bk = p.b & p.k;
    if (std::popcount(wmen) != m_.wm || std::popcount(bmen) != m_.bm || std::popcount(wk) != m_.wk ||
        std::popcount(bk) != m_.bk) {
        return UINT64_MAX;
    }
    const std::uint32_t men = wmen | bmen;
    std::uint64_t set = 0, word = 0;
    int i = 0, a = m_.wm, b = m_.bm;
    for (std::uint32_t x = men; x != 0; x &= x - 1, ++i) {
        const int s = std::countr_zero(x);
        set += bin(s, i + 1);
        if ((bmen >> s) & 1u) {
            word += a > 0 ? bin(a + b - 1, a - 1) : 0;  // the words with a white man here come first
            --b;
        } else {
            --a;
        }
    }
    std::uint64_t kset = 0, kword = 0;
    i = 0;
    a = m_.wk;
    b = m_.bk;
    for (std::uint32_t x = wk | bk; x != 0; x &= x - 1, ++i) {
        const int s = std::countr_zero(x);
        const int rel = s - std::popcount(men & ((std::uint32_t{1} << s) - 1u));  // among the squares free of men
        kset += bin(rel, i + 1);
        if ((bk >> s) & 1u) {
            kword += a > 0 ? bin(a + b - 1, a - 1) : 0;
            --b;
        } else {
            --a;
        }
    }
    return (set * men_words_ + word) * king_count_ + kset * king_words_ + kword;
}

void MenKings::men(std::uint64_t r, int* sq, int* colour) const {
    unrank_subset(r / men_words_, nm_, 32, sq);
    unrank_word(r % men_words_, m_.wm, m_.bm, colour);
}

void MenKings::men(std::uint64_t r, std::uint32_t& white, std::uint32_t& black) const {
    int sq[12], col[12];
    men(r, sq, col);
    white = black = 0;
    for (int i = 0; i < nm_; ++i) (col[i] == 0 ? white : black) |= std::uint32_t{1} << sq[i];
}

void MenKings::kings(std::uint64_t r, int* rel, int* colour) const {
    unrank_subset(r / king_words_, nk_, 32 - nm_, rel);
    unrank_word(r % king_words_, m_.wk, m_.bk, colour);
}

// ------------------------------------------------------------ tables of a window
namespace {

// The value of a solved node for its side to move, and back (see WindowSolved).
Solved solved_from_value(int side, Value v) {
    Solved s;
    s.value = v;
    // NL_X = not in the attractor of the other player: for the side to move
    // that is "value != S", for the other player "value != V".
    s.nl_w = side == 0 ? v != Value::S : v != Value::V;
    s.nl_b = side == 1 ? v != Value::S : v != Value::V;
    return s;
}

}  // namespace

std::uint64_t WindowSolved::bytes(std::uint64_t n) { return (n * 2 + 31) / 32 * 8; }

WindowSolved::WindowSolved(const MenKings& mk, std::uint64_t lo, std::uint64_t hi) : mk_(mk), lo_(lo), hi_(hi) {
    words_ = std::vector<std::atomic<std::uint64_t>>(((hi - lo) * 2 + 31) / 32);
    for (auto& w : words_) w.store(0, std::memory_order_relaxed);
}

int WindowSolved::find(const Bits& p, std::uint8_t& b) const {
    const std::uint64_t r = mk_.index(p);
    if (r < lo_ || r >= hi_) return -1;  // also UINT64_MAX: another material
    const std::uint64_t i = (r - lo_) * 2 + static_cast<std::uint64_t>(p.side);
    const unsigned x = static_cast<unsigned>((words_[i >> 5].load(std::memory_order_relaxed) >> (2 * (i & 31))) & 3u);
    if (x == 0) return 0;
    b = encode_solved(solved_from_value(p.side, static_cast<Value>(x - 1)));
    return 1;
}

bool WindowSolved::put(const Bits& p, std::uint8_t b) {
    const std::uint64_t r = mk_.index(p);
    if (r < lo_ || r >= hi_) return false;
    const Solved s = decode_solved(b);
    const Solved t = solved_from_value(p.side, s.value);
    if (s.nl_w != t.nl_w || s.nl_b != t.nl_b) throw ScanFailure("nodo risolto incoerente con la dualita' in " + to_fen(to_position(p)));
    const std::uint64_t i = (r - lo_) * 2 + static_cast<std::uint64_t>(p.side);
    words_[i >> 5].fetch_or(std::uint64_t(static_cast<unsigned>(s.value) + 1) << (2 * (i & 31)), std::memory_order_relaxed);
    return true;
}

// Nibble: 0 not known; 1 SenzaMosse; 2 + value (V, P, S) Foglia; 5 + reason NonFoglia (6..11).
std::uint64_t WindowClassified::bytes(std::uint64_t n) { return (n * 2 + 15) / 16 * 8; }

WindowClassified::WindowClassified(const MenKings& mk, std::uint64_t lo, std::uint64_t hi) : mk_(mk), lo_(lo), hi_(hi) {
    words_ = std::vector<std::atomic<std::uint64_t>>(((hi - lo) * 2 + 15) / 16);
    for (auto& w : words_) w.store(0, std::memory_order_relaxed);
}

Cls WindowClassified::get(const Bits& p, const Values& v) {
    const std::uint64_t r = mk_.index(p);
    if (r < lo_ || r >= hi_) return classify(p, v);  // not in the window: computed every time
    const std::uint64_t i = (r - lo_) * 2 + static_cast<std::uint64_t>(p.side);
    std::atomic<std::uint64_t>& word = words_[i >> 4];
    const unsigned shift = static_cast<unsigned>(4 * (i & 15));
    const unsigned x = static_cast<unsigned>((word.load(std::memory_order_relaxed) >> shift) & 15u);
    Cls c;
    if (x == 1) {
        c.kind = Kind::SenzaMosse;
    } else if (x >= 2 && x <= 4) {
        c.kind = Kind::Foglia;
        c.value = static_cast<Value>(x - 2);
    } else if (x >= 6 && x <= 11) {
        c.kind = Kind::NonFoglia;
        c.reason = static_cast<Reason>(x - 5);
    } else {
        // Not known yet (x == 0): classify() and keep it. Two threads store the same nibble.
        c = classify(p, v);
        unsigned y = 0;
        if (c.kind == Kind::SenzaMosse) y = 1;
        if (c.kind == Kind::Foglia) y = 2 + static_cast<unsigned>(c.value);
        if (c.kind == Kind::NonFoglia) y = 5 + static_cast<unsigned>(c.reason);
        if (x != 0 || y < 1 || y > 11 || y == 5) throw ScanFailure("classificazione memorizzata non valida in " + to_fen(to_position(p)));
        word.fetch_or(std::uint64_t{y} << shift, std::memory_order_relaxed);
    }
    return c;
}

// ------------------------------------------------------------ modes, flat slices, context
const char* mode_name(Mode m) {
    switch (m) {
        case Mode::Piena: return "piena";
        case Mode::Meta: return "meta";
        case Mode::Coppia: return "coppia";
    }
    return "?";
}

bool parse_mode(const std::string& s, Mode& m) {
    for (Mode x : {Mode::Piena, Mode::Meta, Mode::Coppia}) {
        if (s == mode_name(x)) {
            m = x;
            return true;
        }
    }
    return false;
}

Material mirror_material(const Material& m) { return Material{m.bm, m.bk, m.wm, m.wk}; }

namespace {

// The normalised (slice, colour) that lookup() reads for material m with `side` to move.
bool locus_of(const Material& m, int side, egdb_raw::Material& nm, egdb_raw::Color& nc) {
    if (m.wm < 0 || m.wk < 0 || m.bm < 0 || m.bk < 0 || m.white() == 0 || m.black() == 0) return false;
    const egdb_raw::Material em{m.bm, m.bk, m.wm, m.wk};
    nm = egdb_raw::format::normalized_material(em, side == 0 ? egdb_raw::Color::White : egdb_raw::Color::Black, &nc);
    return true;
}

int pack(const egdb_raw::Material& m) { return ((m.bm * 8 + m.bk) * 8 + m.wm) * 8 + m.wk; }
egdb_raw::Material unpack(int x) { return egdb_raw::Material{x / 512, x / 64 % 8, x / 8 % 8, x % 8}; }

}  // namespace

void FlatKeeper::keep(const Material& w, std::uint64_t budget, std::uint64_t& used, int threads) {
    if (fr_ == nullptr) return;
    for (int s = 0; s < 2; ++s) {
        egdb_raw::Material nm;
        egdb_raw::Color nc;
        if (!locus_of(w, s, nm, nc) || !fr_->stored(nm, nc) || fr_->is_flat(nm, nc)) continue;
        if (used + egdb_raw::FastReader::flat_bytes(nm) > budget) continue;
        const std::uint64_t b = fr_->keep_flat(nm, nc, threads);
        used += b;
        bytes_ += b;
        kept_.emplace_back(pack(nm), static_cast<int>(nc));
    }
}

void FlatKeeper::release() {
    for (const auto& [m, c] : kept_) fr_->drop_flat(unpack(m), static_cast<egdb_raw::Color>(c));
    kept_.clear();
    bytes_ = 0;
}

void expected_sizes(const Material& m, std::uint64_t out[2]) {  // SCANSIONE 4.3
    for (int s = 0; s < 2; ++s) {
        egdb_raw::Material nm;
        egdb_raw::Color nc;
        out[s] = locus_of(m, s, nm, nc) ? egdb_raw::format::slice_size(nm) : 0;
    }
}

SliceContext::SliceContext(const Material& mat, const cert::RawReader& reader, const SliceOptions& opt)
    : m(mat), mk(mat), flats(opt.fast_reader) {
    const int T = std::max(1, opt.threads);
    if (opt.fast_reader != nullptr) {
        // With a FastReader: the same database (manifest) as `reader`.
        if (reader.identity().kind != cert::DbKind::Kingsrow2 || to_hex(reader.identity().hash) != opt.fast_reader->manifest_hex()) {
            failure = "lettore veloce di un database diverso";
        }
        values = values_from_egdb(reader, *opt.fast_reader);
    } else {
        values = values_from_reader(reader);
    }
    solved = std::make_unique<SharedSolved>(opt.memo_limit * static_cast<std::size_t>(T));
    if (opt.alt_r4) solved_alt = std::make_unique<SharedSolved>(opt.memo_limit * static_cast<std::size_t>(T));
}

// ------------------------------------------------------------ one unit
namespace {

// The k smallest samples, as a max-heap (std::push_heap order on Sample::operator<).
void keep_sample(std::vector<Sample>& heap, int k, std::uint64_t key, const auto& make_text) {
    if (k <= 0) return;
    if (static_cast<int>(heap.size()) >= k && key > heap.front().key) return;  // cannot be among the k first
    Sample s{key, make_text()};
    if (static_cast<int>(heap.size()) < k) {
        heap.push_back(std::move(s));
        std::push_heap(heap.begin(), heap.end());
    } else if (s < heap.front()) {
        std::pop_heap(heap.begin(), heap.end());
        heap.back() = std::move(s);
        std::push_heap(heap.begin(), heap.end());
    }
}

std::vector<Sample> smallest(std::vector<std::vector<Sample>>& per_thread, int k) {
    std::vector<Sample> all;
    for (auto& v : per_thread) all.insert(all.end(), v.begin(), v.end());
    std::sort(all.begin(), all.end());
    if (static_cast<int>(all.size()) > k) all.resize(static_cast<std::size_t>(std::max(0, k)));
    return all;
}

void add_stats(ExpansionStats& a, const ExpansionStats& b) {
    a.expansions += b.expansions;
    a.nodes += b.nodes;
    a.max_nodes = std::max(a.max_nodes, b.max_nodes);
    a.draw_nodes += b.draw_nodes;
    a.uncovered_nodes += b.uncovered_nodes;
}

bool self_mirrored(const Material& m) { return m.wm == m.bm && m.wk == m.bk; }

}  // namespace

UnitResult scan_unit(SliceContext& ctx, Mode mode, std::uint64_t lo, std::uint64_t hi, const SliceOptions& opt,
                     std::ostream* progress) {
    UnitResult u;
    const Material& m = ctx.m;
    u.material = m;
    u.mode = mode;
    u.lo = lo;
    u.hi = hi;
    u.samples = opt.samples;
    SliceResult& res = u.r;
    res.material = m;
    res.threads = std::max(1, opt.threads);
    res.placements = ctx.mk.size();
    expected_sizes(m, res.expected);
    const auto t0 = std::chrono::steady_clock::now();
    if (!ctx.failure.empty()) res.failure = ctx.failure;
    else if (lo >= hi || hi > ctx.mk.size()) res.failure = "intervallo dell'unita' non valido";
    else if (mode == Mode::Meta && !self_mirrored(m)) res.failure = "modo meta su una fetta non speculare a se stessa";
    else if (mode == Mode::Coppia && self_mirrored(m)) res.failure = "modo coppia su una fetta speculare a se stessa";
    else if (mode != Mode::Piena && opt.alt_r4) res.failure = "il diagnostico R4 alternativo richiede il modo pieno";
    if (!res.failure.empty()) return u;

    std::mutex mu;  // protects res during merges and `failure`
    std::atomic<bool> abort{false};
    auto set_failure = [&](const std::string& why) {
        std::lock_guard<std::mutex> lock(mu);
        if (res.failure.empty()) res.failure = why;
        abort = true;
    };

    // Memory within the budget, in order of use (SCANSIONE_VELOCE.md 3.5, 3.7,
    // 5): the solved nodes and the classifications of the window, then flat
    // values: the slice itself (both sides to move: the leaves and their
    // successors), the two promotion slices, the slices with one piece less.
    // Everything else is read through the checkpoints / kept in the shared table.
    const std::uint64_t budget = opt.flat_budget;
    std::uint64_t used = ctx.flats.bytes();
    std::unique_ptr<WindowSolved> win_solved;
    std::unique_ptr<WindowClassified> win_cls;
    const int T = res.threads;
    try {
        const std::uint64_t n = hi - lo;
        if (used + WindowSolved::bytes(n) <= budget) {
            win_solved = std::make_unique<WindowSolved>(ctx.mk, lo, hi);
            used += WindowSolved::bytes(n);
        }
        if (used + WindowClassified::bytes(n) <= budget) {
            win_cls = std::make_unique<WindowClassified>(ctx.mk, lo, hi);
            used += WindowClassified::bytes(n);
        }
        ctx.flats.keep(m, budget, used, T);
        if (m.wm > 0) ctx.flats.keep(Material{m.wm - 1, m.wk + 1, m.bm, m.bk}, budget, used, T);
        if (m.bm > 0) ctx.flats.keep(Material{m.wm, m.wk, m.bm - 1, m.bk + 1}, budget, used, T);
        if (m.wm > 0) ctx.flats.keep(Material{m.wm - 1, m.wk, m.bm, m.bk}, budget, used, T);
        if (m.wk > 0) ctx.flats.keep(Material{m.wm, m.wk - 1, m.bm, m.bk}, budget, used, T);
        if (m.bm > 0) ctx.flats.keep(Material{m.wm, m.wk, m.bm - 1, m.bk}, budget, used, T);
        if (m.bk > 0) ctx.flats.keep(Material{m.wm, m.wk, m.bm, m.bk - 1}, budget, used, T);
    } catch (const std::exception& e) {
        res.failure = std::string("tabelle in memoria: ") + e.what();
        return u;
    }
    if (progress) {
        *progress << "  fetta " << m.name() << " [" << lo << ", " << hi << "): " << ctx.flats.count() << " tabelle piatte"
                  << (win_solved ? " + nodi risolti" : "") << (win_cls ? " + classificazioni" : "") << ", "
                  << used / 1048576 << " MiB, "
                  << std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count() << " s\n"
                  << std::flush;
    }

    const MenKings& mk = ctx.mk;
    const std::uint64_t K = mk.king_count();
    const int nm = mk.men_pieces(), nk = mk.king_pieces();
    const Placement pl(m), pl2(mirror_material(m));  // own index of SCANSIONE 4.2: the order of the example lines
    const int sides = mode == Mode::Meta ? 1 : 2;
    const std::uint64_t chunk = std::max<std::uint64_t>(1, std::min<std::uint64_t>(1 << 16, (hi - lo) / (static_cast<std::uint64_t>(T) * 64) + 1));
    std::atomic<std::uint64_t> next{lo};
    std::vector<std::vector<Sample>> sv(static_cast<std::size_t>(T)), sm(static_cast<std::size_t>(T)),
        sa(static_cast<std::size_t>(T)), sr(static_cast<std::size_t>(T)), sv2(static_cast<std::size_t>(T)),
        sm2(static_cast<std::size_t>(T));
    const int k = opt.samples;

    auto worker = [&](int tid) {
        try {
            const auto t = static_cast<std::size_t>(tid);
            DamaGraph graph(*ctx.values, *ctx.solved, win_solved.get(), win_cls.get());
            Solver<DamaGraph> solver(graph, opt.max_expansion);
            std::unique_ptr<DamaGraph> graph_alt;
            std::unique_ptr<Solver<DamaGraph>> solver_alt;
            if (opt.alt_r4) {
                graph_alt = std::make_unique<DamaGraph>(*ctx.values, *ctx.solved_alt, nullptr, win_cls.get(), true);
                solver_alt = std::make_unique<Solver<DamaGraph>>(*graph_alt, opt.max_expansion);
            }
            std::vector<Bits> succ, succ_alt;
            std::vector<std::uint64_t> codes, codes_alt;
            SliceResult loc;
            int rel[12], colour[12], freesq[32], msq[12], mcol[12];
            // The example lines of a position (SCANSIONE 5.1), and in the
            // symmetric modes those of its mirror image T(p) (SCANSIONE 1.7).
            auto violation = [&](const Bits& p, int x, Value v) {
                keep_sample(sv[t], k, pl.rank_masks(p.w, p.b, p.k) * 2 + static_cast<std::uint64_t>(p.side), [&] {
                    return std::string(x == 0 ? "W " : "B ") + to_fen(to_position(p)) + " " + value_char(v);
                });
                if (mode == Mode::Piena) return;
                const Bits q = mirror(p);
                const auto text = [&] { return std::string(x == 0 ? "B " : "W ") + to_fen(to_position(q)) + " " + value_char(v); };
                if (mode == Mode::Meta) keep_sample(sv[t], k, pl.rank_masks(q.w, q.b, q.k) * 2 + 1, text);
                else keep_sample(sv2[t], k, pl2.rank_masks(q.w, q.b, q.k) * 2 + static_cast<std::uint64_t>(q.side), text);
            };
            auto mismatch = [&](const Bits& p, Value v, Value r) {
                const std::string vr = std::string(" ") + value_char(v) + " " + value_char(r);
                keep_sample(sm[t], k, pl.rank_masks(p.w, p.b, p.k) * 2 + static_cast<std::uint64_t>(p.side),
                            [&] { return to_fen(to_position(p)) + vr; });
                if (mode == Mode::Piena) return;
                const Bits q = mirror(p);
                const auto text = [&] { return to_fen(to_position(q)) + vr; };
                if (mode == Mode::Meta) keep_sample(sm[t], k, pl.rank_masks(q.w, q.b, q.k) * 2 + 1, text);
                else keep_sample(sm2[t], k, pl2.rank_masks(q.w, q.b, q.k) * 2 + static_cast<std::uint64_t>(q.side), text);
            };
            while (!abort) {
                const std::uint64_t c0 = next.fetch_add(chunk);
                if (c0 >= hi) break;
                const std::uint64_t c1 = std::min(hi, c0 + chunk);
                // The men configuration of c0, then the next ones in order (MenKings::men).
                std::uint64_t kr = c0 % K;
                mk.men(c0 / K, msq, mcol);
                for (std::uint64_t idx = c0; idx < c1; kr = 0) {
                    // The king placements [kr, kr + here) of the current men configuration.
                    const std::uint64_t here = std::min(K - kr, c1 - idx);
                    std::uint32_t wmen = 0, bmen = 0;
                    for (int i = 0; i < nm; ++i) (mcol[i] == 0 ? wmen : bmen) |= std::uint32_t{1} << msq[i];
                    if (!std::next_permutation(mcol, mcol + nm)) next_subset(msq, nm, 32);
                    // dv::validate: no white man on 1..4, no black man on 29..32 (kings may stand anywhere).
                    if (!valid(Bits{wmen, bmen, 0, 0})) {
                        loc.invalid_placements += here;
                        idx += here;
                        continue;
                    }
                    int f = 0;
                    for (std::uint32_t x = ~(wmen | bmen); x != 0; x &= x - 1) freesq[f++] = std::countr_zero(x);
                    mk.kings(kr, rel, colour);
                    for (std::uint64_t j = 0; j < here; ++j, ++idx) {
                        Bits p{wmen, bmen, 0, 0};
                        for (int i = 0; i < nk; ++i) {
                            const std::uint32_t b = std::uint32_t{1} << freesq[rel[i]];
                            (colour[i] == 0 ? p.w : p.b) |= b;
                            p.k |= b;
                        }
                        // the next king placement: the next word of colours, else the next set of squares
                        if (!std::next_permutation(colour, colour + nk)) next_subset(rel, nk, 32 - nm);
                        // SCANSIONE 4.2: the index computed from the position equals the counter.
                        // Counted per side to move, as the reference counts its two checks per position.
                        const std::uint64_t rank_bad = mk.index(p) != idx ? 2 : 0;
                        for (int s = 0; s < sides; ++s) {
                            p.side = s;
                            ++loc.positions[s];
                            loc.rank_errors += rank_bad;
                            const Cls cl = graph.classify(p);
                            if (cl.kind == Kind::SenzaMosse) ++loc.no_moves[s];
                            if (cl.kind == Kind::NonFoglia) ++loc.excluded[s][static_cast<int>(cl.reason)];
                            if (graph_alt && cl.kind == Kind::NonFoglia && cl.reason == Reason::PresaAlTratto) {
                                // SCANSIONE 6: the two sets of successors differ (compared as sets of exact codes).
                                graph.successors(p, succ);
                                graph_alt->successors(p, succ_alt);
                                codes.clear();
                                codes_alt.clear();
                                for (const Bits& q : succ) codes.push_back(graph.code(q));
                                for (const Bits& q : succ_alt) codes_alt.push_back(graph.code(q));
                                std::sort(codes.begin(), codes.end());
                                std::sort(codes_alt.begin(), codes_alt.end());
                                if (codes != codes_alt) {
                                    ++loc.r4_differs;
                                    keep_sample(sr[t], k, pl.rank_masks(p.w, p.b, p.k) * 2 + static_cast<std::uint64_t>(s),
                                                [&] { return to_fen(to_position(p)); });
                                }
                            }
                            if (cl.kind != Kind::Foglia) continue;
                            ++loc.leaves[s];
                            ++loc.values[s][static_cast<int>(cl.value)];
                            const LeafCheck lc = solver.check_leaf(p, cl.value);
                            for (int x = 0; x < 2; ++x) {
                                if (lc.label_nl[x]) ++loc.label_nl[x];
                                if (lc.violation[x]) {
                                    ++loc.violations[x];
                                    violation(p, x, cl.value);
                                }
                            }
                            if (lc.mismatch) {
                                ++loc.mismatches;
                                mismatch(p, cl.value, lc.recomputed);
                            }
                            if (solver_alt) {
                                const LeafCheck ra = solver_alt->check_leaf(p, cl.value);
                                for (int x = 0; x < 2; ++x) {
                                    if (ra.violation[x]) ++loc.violations_alt[x];
                                }
                                if (ra.mismatch) {
                                    ++loc.mismatches_alt;
                                    keep_sample(sa[t], k, pl.rank_masks(p.w, p.b, p.k) * 2 + static_cast<std::uint64_t>(s), [&] {
                                        return to_fen(to_position(p)) + " " + value_char(cl.value) + " " + value_char(ra.recomputed);
                                    });
                                }
                            }
                        }
                    }
                }
            }
            std::lock_guard<std::mutex> lock(mu);
            res.invalid_placements += loc.invalid_placements;
            res.rank_errors += loc.rank_errors;
            res.r4_differs += loc.r4_differs;
            for (int s = 0; s < 2; ++s) {
                res.positions[s] += loc.positions[s];
                res.no_moves[s] += loc.no_moves[s];
                res.leaves[s] += loc.leaves[s];
                for (int r = 0; r < kReasons; ++r) res.excluded[s][r] += loc.excluded[s][r];
                for (int v = 0; v < 3; ++v) res.values[s][v] += loc.values[s][v];
            }
            for (int x = 0; x < 2; ++x) {
                res.label_nl[x] += loc.label_nl[x];
                res.violations[x] += loc.violations[x];
                res.violations_alt[x] += loc.violations_alt[x];
            }
            res.mismatches += loc.mismatches;
            res.mismatches_alt += loc.mismatches_alt;
            add_stats(res.exp, solver.stats());
            if (solver_alt) add_stats(res.exp_alt, solver_alt->stats());
        } catch (const ScanFailure& e) {
            set_failure(e.what());
        } catch (const cert::Violation& v) {
            set_failure("violazione interna " + v.code + " " + v.detail);
        } catch (const std::exception& e) {
            set_failure(std::string("eccezione: ") + e.what());
        }
    };
    std::vector<std::thread> th;
    for (int t = 0; t < T; ++t) th.emplace_back(worker, t);
    for (auto& t : th) t.join();
    u.sv = smallest(sv, k);
    u.sm = smallest(sm, k);
    u.sa = smallest(sa, k);
    u.sr = smallest(sr, k);
    u.sv2 = smallest(sv2, k);
    u.sm2 = smallest(sm2, k);
    res.seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    if (progress) {
        *progress << "  fetta " << m.name() << " [" << lo << ", " << hi << "): conclusa in " << res.seconds << " s\n" << std::flush;
    }
    return u;
}

// ------------------------------------------------------------ units of a slice
std::uint64_t units_for(std::uint64_t size, std::uint64_t budget, std::uint64_t per_unit) {
    std::uint64_t k = 1;
    // 1.5 bytes per placement (WindowSolved + WindowClassified) within 3/4 of the budget.
    const std::uint64_t room = budget / 4 * 3;
    if (room > 0) {
        const std::uint64_t per = std::max<std::uint64_t>(1, room / 3 * 2);  // placements per window
        k = std::max(k, (size + per - 1) / per);
    }
    if (per_unit > 0) k = std::max(k, (size + per_unit - 1) / per_unit);
    return std::min<std::uint64_t>(std::min<std::uint64_t>(k, 65536), std::max<std::uint64_t>(size, 1));
}

std::uint64_t unit_bound(std::uint64_t size, std::uint64_t k, std::uint64_t i) {
    // floor(size * i / k) without overflow: (size div k) * i + floor((size mod k) * i / k), i <= k <= 2^16
    return size / k * i + size % k * i / k;
}

std::vector<SliceResult> scan_slice_units(const Material& m, Mode mode, const cert::RawReader& reader,
                                          const SliceOptions& opt, std::ostream* progress) {
    SliceResult fail;
    fail.material = m;
    fail.threads = std::max(1, opt.threads);
    std::unique_ptr<SliceContext> ctx;
    try {
        ctx = std::make_unique<SliceContext>(m, reader, opt);
    } catch (const std::exception& e) {
        fail.failure = e.what();
        return {fail};
    }
    const std::uint64_t size = ctx->mk.size();
    const std::uint64_t K = units_for(size, opt.flat_budget, 0);
    std::vector<UnitResult> units;
    for (std::uint64_t i = 0; i < K; ++i) {
        units.push_back(scan_unit(*ctx, mode, unit_bound(size, K, i), unit_bound(size, K, i + 1), opt, progress));
        if (!units.back().r.failure.empty()) break;
    }
    ctx->flats.release();
    SliceResult out, mir;
    std::string why;
    if (!units.back().r.failure.empty()) {
        // A failed unit: the slice is FALLITA; only `stato` is significant (SCANSIONE 5.1 (c)).
        out = units.back().r;
        out.placements = size;
        return {out};
    }
    if (!compose_units(std::move(units), out, mode == Mode::Coppia ? &mir : nullptr, why)) {
        fail.failure = "composizione delle unita': " + why;
        return {fail};
    }
    if (mode == Mode::Coppia && out.complete) return {out, mir};
    return {out};
}

SliceResult scan_slice_fast(const Material& m, const cert::RawReader& reader, const SliceOptions& opt,
                            std::ostream* progress) {
    return scan_slice_units(m, Mode::Piena, reader, opt, progress).front();
}

}  // namespace dv::scan::fast
