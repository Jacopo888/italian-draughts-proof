// tt.hpp - transposition table of SOLVER section 5: buckets of
// 4 entries, full key compared, locked entries (nodes on the path) never replaced.
// Fixed by default; optional deterministic splits: docs/worklog/GROWING_TABLE.md.
//
// Entries are reached through TTEntry, a small handle, never through a pointer
// to a struct, so that two memory layouts can be compared on the same code
// (docs/worklog/SOLVER_OPTIMISATION.md, E3):
//   default: the 40-byte records of SOLVER 5.2, 4 per 160-byte bucket;
//   SOLVER_TT_RIGHE (experiment): the fields of a bucket split by use into a
//     64-byte key/state/md line, a 64-byte pn/dn line and the `lavoro` words
//     (144 bytes per bucket). Fewer lines per lookup in theory, but slower on
//     the cluster (×0,97 on the benchmark, ×0,98 on the campaign set).
// The number of buckets is the same in both (mib_tabella * 2^20 / 160, 5.5).
// Bucket index without a division (FastMod); huge pages requested by the
// search according to the budget (promote_huge, tt.cpp).
#pragma once
#ifdef SOLVER_PARALLEL
#include <atomic>
// The production layout has a naturally aligned revision in each record.
// Experimental layouts retain the shard-locked path (including their control bytes).
#if !defined(SOLVER_TT_COMPATTA) && !defined(SOLVER_TT_RIGHE) && !defined(SOLVER_TT_CONTROL)
#define SOLVER_VERSIONED_RECORDS 1
#include <thread>
#include <immintrin.h>
#endif
#endif

#include "common.hpp"
#include "stats.hpp"
#include "key_kernel.hpp"

#include <cstdlib>
#include <memory>
#include <new>
#include <type_traits>
#include <vector>
#if defined(__SSE2__)
#include <emmintrin.h>
#endif

namespace solver {

enum class TTState : std::uint8_t { Empty = 0, Aperto, TermBuono, TermCattivo, Indizio, Dim, Conf };

inline std::uint16_t md_sat(long d) { return d > 65535 ? 65535 : d < 0 ? 0 : static_cast<std::uint16_t>(d); }

struct alignas(64) TTKeyLine {
    std::uint32_t white[4], black[4], kings[4];
    TTState state[4];
    std::uint8_t sf[4];  // bit 7: side to move of the key; bits 0-2: flags
    std::uint16_t md[4];
};
static_assert(sizeof(TTKeyLine) == 64, "one cache line");
struct alignas(64) TTNumLine {
    u64 pn[4], dn[4];
};
static_assert(sizeof(TTNumLine) == 64, "one cache line");
struct TTAuxLine {
    std::uint32_t lavoro[4];
};
static_assert(sizeof(TTAuxLine) == 16, "16 bytes");

#if defined(SOLVER_TT_COMPATTA)
// Same logical fields/capacity/replacement as the 40-byte reference entry.
// Hot records occupy two lines per bucket; work and the reserved bytes live
// in a side array, read only on insertion/exit. Total allocation stays 160/B.
struct TTRecord {
    std::uint32_t white = 0, black = 0, kings = 0;
    std::uint8_t side = 0, sf = 0; // state in bits 0..2, flags in bits 3..5
    std::uint16_t md = 0;
    u64 pn = 1, dn = 1;
};
static_assert(sizeof(TTRecord) == 32);
struct TTWorkLine {
    std::uint32_t lavoro[4]{};
    std::uint32_t reserved[4]{};
};
static_assert(sizeof(TTWorkLine) == 32);
class TTEntry {
public:
    static constexpr std::uint8_t ESPANSO = 1, BLOCCATA = 2, CLASSIFICATA = 4;
    TTEntry() = default;
    TTEntry(TTRecord* r, std::uint32_t* work) : r_(r), work_(work) {}
    explicit operator bool() const { return r_ != nullptr; }
    bool operator==(const TTEntry& o) const { return r_ == o.r_; }
    Key key() const { return Key{r_->white, r_->black, r_->kings, r_->side}; }
    void set_key(const Key& k) const { r_->white = k.white; r_->black = k.black; r_->kings = k.kings; r_->side = k.side; }
    TTState state() const { return TTState(r_->sf & 7); }
    void set_state(TTState s) const { r_->sf = (r_->sf & 0xf8) | std::uint8_t(s); }
    std::uint8_t flags() const { return r_->sf >> 3; }
    void set_flags(std::uint8_t f) const { r_->sf = (r_->sf & 7) | (f << 3); }
    void add_flags(std::uint8_t f) const { r_->sf |= f << 3; }
    void clear_flags(std::uint8_t f) const { r_->sf &= std::uint8_t(~(f << 3)); }
    bool expanded() const { return flags() & ESPANSO; }
    bool locked() const { return flags() & BLOCCATA; }
    bool classified() const { return flags() & CLASSIFICATA; }
    std::uint16_t md() const { return r_->md; }
    void set_md(std::uint16_t v) const { r_->md = v; }
    u64 pn() const { return r_->pn; }
    u64 dn() const { return r_->dn; }
    void set_pn_dn(u64 p, u64 d) const { r_->pn = p; r_->dn = d; }
    void set_pn_dn(std::pair<u64, u64> v) const { set_pn_dn(v.first, v.second); }
    std::uint32_t lavoro() const { return *work_; }
    void prefetch_aux() const { __builtin_prefetch(work_, 1, 3); }
    void set_lavoro(std::uint32_t v) const { *work_ = v; }
    void reset(const Key& k) const { *r_ = TTRecord{}; *work_ = 0; set_key(k); }
private:
    friend class TT;
    TTRecord* r_ = nullptr;
    std::uint32_t* work_ = nullptr;
};
struct TTLocal {
    TTRecord r;
    std::uint32_t work = 0;
    TTEntry entry() { return TTEntry(&r, &work); }
};
#elif !defined(SOLVER_TT_RIGHE)
// Default layout (as the baseline and SOLVER 5.2): one
// 40-byte record per entry, 4 records per 160-byte bucket. The split-line layout
// below (CMake SOLVER_TT_RIGHE=ON) was slower on the cluster (docs/worklog/SOLVER_OPTIMISATION.md, E3).
//
// The state byte `st` also carries the table's generation in bits 3-7 (bits
// 0-2: TTState). A table whose memory is reused by the next job of a fork
// server (TTStorage, docs/worklog/WORKER_PER_JOB_COST.md) starts a new generation
// instead of being zeroed: an entry is *live* only if its generation is the
// table's current one and its state is not Empty (TT::live); every other
// entry is, for every reader of the table, an Empty entry. A fresh (zeroed)
// table has generation 0, where `live` is exactly `state != Empty`.
#ifdef SOLVER_VERSIONED_RECORDS
// The parallel layout uses the three trailing padding bytes of Key for bucket
// metadata. Payload operations use only the four logical key fields.
struct TTRecordKey {
    std::uint32_t white = 0, black = 0, kings = 0;
    std::uint8_t side = 0;
    std::uint8_t gate = 0;
    std::uint16_t bucket_data = 0;

    TTRecordKey() = default;
    TTRecordKey(const Key& k) : white(k.white), black(k.black), kings(k.kings), side(k.side) {}
    operator Key() const { return {white, black, kings, side}; }
};
static_assert(sizeof(TTRecordKey) == sizeof(Key));
#endif
struct TTRecord {
#ifdef SOLVER_VERSIONED_RECORDS
    TTRecordKey key;
#else
    Key key;
#endif
    std::uint8_t st = 0;  // TTState in bits 0-2, generation in bits 3-7
    std::uint8_t flags = 0;
    std::uint16_t md = 0;
    std::uint32_t lavoro = 0;
    u64 pn = 1, dn = 1;
};
static_assert(sizeof(TTRecord) == 40, "40-byte entry of the baseline");
class TTEntry {
public:
    static constexpr std::uint8_t ESPANSO = 1, BLOCCATA = 2, CLASSIFICATA = 4;
    TTEntry() = default;
    explicit TTEntry(TTRecord* r) : r_(r) {}
    explicit operator bool() const { return r_ != nullptr; }
    bool operator==(const TTEntry& o) const { return r_ == o.r_; }
    Key key() const { return r_->key; }
    void set_key(const Key& x) const { r_->key = x; }
    // Handles are only made for live entries (or local ones): the generation
    // bits are kept as they are.
    TTState state() const { return TTState(r_->st & 7); }
    void set_state(TTState s) const { r_->st = std::uint8_t((r_->st & 0xf8) | std::uint8_t(s)); }
    std::uint8_t flags() const { return r_->flags; }
    void set_flags(std::uint8_t f) const { r_->flags = f; }
    void add_flags(std::uint8_t f) const { r_->flags |= f; }
    void clear_flags(std::uint8_t f) const { r_->flags &= std::uint8_t(~f); }
    bool expanded() const { return flags() & ESPANSO; }
    bool locked() const { return flags() & BLOCCATA; }
    bool classified() const { return flags() & CLASSIFICATA; }
    std::uint16_t md() const { return r_->md; }
    void set_md(std::uint16_t v) const { r_->md = v; }
    u64 pn() const { return r_->pn; }
    u64 dn() const { return r_->dn; }
    void set_pn_dn(u64 p, u64 d) const {
        r_->pn = p;
        r_->dn = d;
    }
    void set_pn_dn(std::pair<u64, u64> v) const { set_pn_dn(v.first, v.second); }
    std::uint32_t lavoro() const { return r_->lavoro; }
    void prefetch_aux() const {}
    void set_lavoro(std::uint32_t v) const { r_->lavoro = v; }
    // The value of a fresh entry with key x, in the same generation (TT::insert
    // stamps the table's generation on a recycled victim).
    void reset(const Key& x) const {
        const std::uint8_t g = r_->st & 0xf8;
        *r_ = TTRecord{};
        r_->st = g;
        r_->key = x;
    }

private:
    friend class TT;
    TTRecord* r_ = nullptr;
};
struct TTLocal {
    TTRecord r{};
    TTEntry entry() { return TTEntry(&r); }
};
#else
// Handle to one entry (or null). Copyable, 32 bytes.
class TTEntry {
public:
    static constexpr std::uint8_t ESPANSO = 1, BLOCCATA = 2, CLASSIFICATA = 4;

    TTEntry() = default;
    TTEntry(TTKeyLine* k, TTNumLine* n, TTAuxLine* a, int i) : k_(k), n_(n), a_(a), i_(i) {}
    explicit operator bool() const { return k_ != nullptr; }
    bool operator==(const TTEntry& o) const { return k_ == o.k_ && i_ == o.i_; }

    // field access (the entry must not be null)
    Key key() const {
        Key r;
        r.white = k_->white[i_];
        r.black = k_->black[i_];
        r.kings = k_->kings[i_];
        r.side = std::uint8_t(k_->sf[i_] >> 7);
        return r;
    }
    // Key and flags share the sf byte: set_key keeps the flags.
    void set_key(const Key& x) const {
        k_->white[i_] = x.white;
        k_->black[i_] = x.black;
        k_->kings[i_] = x.kings;
        k_->sf[i_] = std::uint8_t((k_->sf[i_] & 0x7f) | ((x.side & 1) << 7));
    }
    TTState state() const { return k_->state[i_]; }
    void set_state(TTState s) const { k_->state[i_] = s; }
    std::uint8_t flags() const { return k_->sf[i_] & 0x7f; }
    void set_flags(std::uint8_t f) const { k_->sf[i_] = std::uint8_t((k_->sf[i_] & 0x80) | (f & 0x7f)); }
    void add_flags(std::uint8_t f) const { k_->sf[i_] |= std::uint8_t(f & 0x7f); }
    void clear_flags(std::uint8_t f) const { k_->sf[i_] &= std::uint8_t(~(f & 0x7f)); }
    bool expanded() const { return flags() & ESPANSO; }
    bool locked() const { return flags() & BLOCCATA; }
    bool classified() const { return flags() & CLASSIFICATA; }
    std::uint16_t md() const { return k_->md[i_]; }
    void set_md(std::uint16_t v) const { k_->md[i_] = v; }
    u64 pn() const { return n_->pn[i_]; }
    u64 dn() const { return n_->dn[i_]; }
    void set_pn_dn(u64 p, u64 d) const {
        n_->pn[i_] = p;
        n_->dn[i_] = d;
    }
    void set_pn_dn(std::pair<u64, u64> v) const { set_pn_dn(v.first, v.second); }
    std::uint32_t lavoro() const { return a_->lavoro[i_]; }
    void prefetch_aux() const { __builtin_prefetch(a_, 1, 3); }
    void set_lavoro(std::uint32_t v) const { a_->lavoro[i_] = v; }
    // The value of a fresh entry (the default TTEntry of the baseline): key k,
    // state Empty, no flags, md 0, lavoro 0, pn = dn = 1.
    void reset(const Key& x) const {
        set_key(x);
        set_state(TTState::Empty);
        set_flags(0);
        set_md(0);
        set_lavoro(0);
        set_pn_dn(1, 1);
    }

private:
    friend class TT;
    TTKeyLine* k_ = nullptr;
    TTNumLine* n_ = nullptr;
    TTAuxLine* a_ = nullptr;
    int i_ = 0;
};

// Storage for one entry outside the table (MID when a bucket is all locked).
struct TTLocal {
    TTKeyLine k{};
    TTNumLine n{};
    TTAuxLine a{};
    TTEntry entry() { return TTEntry(&k, &n, &a, 0); }
};
#endif

class TT {
public:
    static constexpr int BUCKET = 4;
    // Bytes per entry used to size the table from --mib-tabella (SOLVER 5.2,
    // 5.5): the 40 bytes of the specified entry, whatever the memory layout.
    static constexpr u64 NOMINAL_ENTRY_BYTES = 40;
#ifdef SOLVER_TT_COMPATTA
    static constexpr u64 BYTES_PER_BUCKET = 4 * sizeof(TTRecord) + sizeof(TTWorkLine);
#elif !defined(SOLVER_TT_RIGHE)
    static constexpr u64 BYTES_PER_BUCKET = 4 * sizeof(TTRecord);
#else
    static constexpr u64 BYTES_PER_BUCKET = sizeof(TTKeyLine) + sizeof(TTNumLine) + sizeof(TTAuxLine);
#endif

    TT() = default;
    TT(const TT&) = delete;
    TT& operator=(const TT&) = delete;
    ~TT() { release(); }

    // n_entries rounded up to a multiple of 4 (at least 4).
    void init(u64 n_entries, bool aging = false, u64 max_entries = 0);
    // Optional private virtual reservation. Every grow splits b into b and b+B,
    // retaining slot numbers; no entry is evicted. Fixed tables never use it.
    bool grow();
    bool growing() const { return max_buckets_ != 0; }
    bool can_grow() const { return max_buckets_ && buckets_ < max_buckets_; }
    // The only long-lived TT handles are the locked entries of MID. Register
    // their stack variables, so a split updates the handle as well as the entry.
    class Pin {
    public:
        Pin(TT& t, TTEntry& e) : t_(t), active_(t.can_grow() && t.owns(e)) {
            if (active_) t_.pins_.push_back(&e);
        }
        ~Pin() { if (active_) t_.pins_.pop_back(); }
        Pin(const Pin&) = delete;
        Pin& operator=(const Pin&) = delete;
    private:
        TT& t_;
        bool active_;
    };
    TTEntry find(const Key& k) { return find(k, key_hash(k)); }
    // Mechanical twin: deliberately reads all four entries, with no summary.
    TTEntry find_reference(const Key& k, u64 h) const {
        const u64 b = bucket(h);
        for (int i = 0; i < BUCKET; ++i) {
            auto e = at(b, i);
#if !defined(SOLVER_TT_COMPATTA) && !defined(SOLVER_TT_RIGHE)
            if (live(recs_[b * BUCKET + i]) && e.key() == k) return e;
#else
            if (e.state() != TTState::Empty && e.key() == k) return e;
#endif
        }
        return {};
    }
#if !defined(SOLVER_TT_COMPATTA) && !defined(SOLVER_TT_RIGHE)
    // A live entry: current generation, state not Empty (see TTRecord). With
    // generation 0 (fresh table) this is `state != Empty`.
    bool live(const TTRecord& r) const { return std::uint8_t(r.st - gen3_ - 1) < 7; }
    // Generation of the table (0 for a fresh table, 1..31 for reused memory).
    unsigned generation() const { return gen3_ >> 3; }
#endif
    // Bytes of reused memory under the table (TTStorage), 0 for a fresh table.
    u64 external_bytes() const { return blocks_[0].external ? blocks_[0].len : 0; }
    void prefetch_ctrl(u64 h) const {
#ifdef SOLVER_TT_CONTROL
        __builtin_prefetch(&ctrl_[bucket(h)], 0, 3);
#else
        (void)h;
#endif
    }
    // h must be key_hash(k) (computed once by the caller).
#ifdef SOLVER_TT_COMPATTA
    TTEntry find(const Key& k, u64 h) {
        const u64 b = bucket(h);
#ifdef SOLVER_TT_CONTROL
        const unsigned mask = ctrl_[b];
        if (!mask) return {};
#endif
        TTRecord* rows = recs_ + b * BUCKET;
        for (int i = 0; i < BUCKET; ++i) {
#ifdef SOLVER_TT_CONTROL
            if (!(mask & (1u << i))) continue;
#endif
            const auto& r = rows[i];
            if ((r.sf & 7) && r.white == k.white && r.black == k.black && r.kings == k.kings && r.side == k.side)
                return TTEntry(rows + i, &work_[b].lavoro[i]);
        }
        return {};
    }
    void prefetch(u64 h) const {
        const u64 b = bucket(h);
        const char* p = reinterpret_cast<const char*>(recs_ + b * BUCKET);
#ifdef SOLVER_TT_CONTROL
        const unsigned mask = ctrl_[b];
        if (mask & 3) __builtin_prefetch(p, 1, 3);
        if (mask & 12) __builtin_prefetch(p + 64, 1, 3);
#else
        __builtin_prefetch(p, 1, 3);
        __builtin_prefetch(p + 64, 1, 3);
#endif
    }
    void prefetch_aux(u64 h) const { __builtin_prefetch(&work_[bucket(h)], 1, 3); }
#elif !defined(SOLVER_TT_RIGHE)
    TTEntry find(const Key& k, u64 h) {
        const u64 bi = bucket(h);
        TTRecord* b = &recs_[bi * BUCKET];
#ifdef SOLVER_TT_CONTROL
        const unsigned mask = ctrl_[bi];
        if (!mask) return {};
#endif
        for (int i = 0; i < BUCKET; ++i) {
#ifdef SOLVER_TT_CONTROL
            if (!(mask & (1u << i))) continue;
#endif
#ifdef SOLVER_TT_SIMD
            if (live(b[i]) && key_equal_simd(b[i].key, k)) return TTEntry(&b[i]);
#else
            if (live(b[i]) && b[i].key == k) return TTEntry(&b[i]);
#endif
        }
        return TTEntry();
    }
    void prefetch(u64 h) const {
        const u64 b = bucket(h);
        const char* p = reinterpret_cast<const char*>(&recs_[b * BUCKET]);
#ifdef SOLVER_TT_CONTROL
        // Cache lines intersecting the occupied 40-byte records, relative to
        // the first line of the bucket. Odd buckets begin at line offset 32.
        static constexpr std::uint8_t lines[2][16] = {
            {0,1,3,3,2,3,3,3,6,7,7,7,6,7,7,7},
            {0,3,2,3,6,7,6,7,4,7,6,7,6,7,6,7}};
        const unsigned m = lines[b & 1][ctrl_[b]];
        if (m & 1) __builtin_prefetch(p, 1, 3);
        if (m & 2) __builtin_prefetch(p + 64, 1, 3);
        if (m & 4) __builtin_prefetch(p + 128, 1, 3);
#else
        __builtin_prefetch(p, 1, 3);
        __builtin_prefetch(p + 64, 1, 3);
        __builtin_prefetch(p + BYTES_PER_BUCKET - 1, 1, 3);
#endif
    }
    void prefetch_aux(u64 h) const {
#ifdef SOLVER_TT_CONTROL
        const char* p = reinterpret_cast<const char*>(&recs_[bucket(h) * BUCKET]);
        // A new key needs a writable record even when the summary was empty.
        __builtin_prefetch(p, 1, 3);
        __builtin_prefetch(p + 64, 1, 3);
        __builtin_prefetch(p + 128, 1, 3);
#else
        (void)h;
#endif
    }
#else
    TTEntry find(const Key& k, u64 h) {
        const u64 b = bucket(h);
#ifdef SOLVER_TT_CONTROL
        if (!ctrl_[b]) return {};
#endif
        TTKeyLine* L = &keys_[b];
        const int i = match(*L, k);
        return i < 0 ? TTEntry() : TTEntry(L, &nums_[b], &aux_[b], i);
    }
    // Software prefetch of the key line and the number line of the bucket of h.
    void prefetch(u64 h) const {
        const u64 b = bucket(h);
#ifdef SOLVER_TT_CONTROL
        if (!ctrl_[b]) return;
#endif
        __builtin_prefetch(&keys_[b], 1, 3);
        __builtin_prefetch(&nums_[b], 1, 3);
    }
    // Prefetch of the lavoro line (read by insert's replacement choice).
    void prefetch_aux(u64 h) const { __builtin_prefetch(&aux_[bucket(h)], 1, 3); }
#endif
    // A fresh entry for k (state Empty, flags 0), or a null entry if the bucket
    // is all locked. Precondition: k not present.
    TTEntry insert(const Key& k, Stats& s) { return insert(k, key_hash(k), s); }
    TTEntry insert(const Key& k, u64 h, Stats& s);
    u64 capacity() const { return n_; }
    u64 maximum_bytes() const { return max_buckets_ ? bytes() * (max_buckets_ / buckets_) : bytes(); }
    u64 occupancy() const { return occupied_; }
    u64 occupancy_scan() const;
    u64 bytes() const { return buckets_ * BYTES_PER_BUCKET + ages_.size() * sizeof(std::uint32_t)
#ifdef SOLVER_TT_CONTROL
        + buckets_
#endif
        ; }
    u64 locked_count() const;
    // Bytes of the table's arrays resident in memory (mincore; the whole size
    // for heap blocks): a measurement of what the job touched.
    u64 resident_bytes() const;
    // Every live entry, in table order (laboratory 2, training rows: read-only use).
    template <class F>
    void for_each_entry(F&& f) const {
        for (u64 b = 0; b < buckets_; ++b)
            for (int i = 0; i < BUCKET; ++i) {
#if !defined(SOLVER_TT_COMPATTA) && !defined(SOLVER_TT_RIGHE)
                if (!live(recs_[b * BUCKET + i])) continue;
#endif
                const TTEntry e = at(b, i);
                if (e.state() != TTState::Empty) f(e);
            }
    }
    // Removes every INDIZIO entry (used when a session switches to mode `certo`).
    void drop_indizi();
    // The keys of the INDIZIO entries, in table order (docs/worklog/ENGINE_DIAGNOSIS.md, shared
    // results; the experimental layouts give none).
    void indizi(std::vector<Key>& out) const;
    // Transparent huge pages, requested lazily (tt.cpp): called by the search
    // once a job has done enough expansions; idempotent. Returns whether the
    // advice was accepted.
    bool promote_huge();
    void forbid_huge();  // MADV_NOHUGEPAGE before any page is touched; promote_huge() becomes a no-op
    bool huge_pages() const { return huge_; }
    bool huge_collapsed() const { return collapsed_; }

private:
#ifdef SOLVER_VERSIONED_RECORDS
    // Serial code only accesses the records after the team has joined. During
    // the team each bucket is written under either its shard lock or its gate.
    class BucketGate {
        TTRecord* slots_ = nullptr;
        static std::uint16_t archive_bit(u64 h) { return std::uint16_t(1u << ((h >> 8) & 15)); }
    public:
        BucketGate() = default;
        void lock(TTRecord* slots, std::uint8_t generation) {
            slots_ = slots;
            const std::atomic_ref<std::uint8_t> state(slots_[0].key.gate);
            for (;;) {
                std::uint8_t free = 0;
                if (state.compare_exchange_weak(free, 1, std::memory_order_acquire, std::memory_order_relaxed)) break;
                for (int spin = 0; state.load(std::memory_order_relaxed) != 0; ++spin) {
                    if (spin == 64) { std::this_thread::yield(); spin = 0; }
                    else _mm_pause();
                }
            }
            // A fork-server table can be reused without zeroing its slots.
            if (generation && slots_[1].key.gate != generation) {
                slots_[0].key.bucket_data = 0;
                slots_[1].key.bucket_data = slots_[2].key.bucket_data = 0;
                slots_[1].key.gate = generation;
            }
        }
        BucketGate(const BucketGate&) = delete;
        BucketGate& operator=(const BucketGate&) = delete;
        ~BucketGate() { unlock(); }
        void unlock() {
            if (!slots_) return;
            std::atomic_ref<std::uint8_t>(slots_[0].key.gate).store(0, std::memory_order_release);
            slots_ = nullptr;
        }
        bool maybe_archived(u64 h) const { return slots_[0].key.bucket_data & archive_bit(h); }
        void remember_archive(u64 h) { slots_[0].key.bucket_data |= archive_bit(h); }
        std::uint32_t next_revision() {
            auto& low = slots_[1].key.bucket_data;
            auto& high = slots_[2].key.bucket_data;
            if (low == UINT16_MAX) {
                if (high == UINT16_MAX) throw InternalError("parallel TT revision exhausted");
                ++high;
            }
            ++low;
            return (std::uint32_t(high) << 16) | low;
        }
    };
    TTRecord* record_bucket(u64 h) const { return &recs_[bucket(h) * BUCKET]; }

    template<class T> static T sample(T& field) {
        static_assert(std::atomic_ref<T>::is_always_lock_free);
        return std::atomic_ref<T>(field).load(std::memory_order_acquire);
    }
    template<class T> static void publish(T& field, T value) {
        std::atomic_ref<T>(field).store(value, std::memory_order_release);
    }
    static TTRecord* revision_slot(TTRecord* slots, u64 revision) {
        if (!revision) return nullptr;
        for (int i = 0; i < BUCKET; ++i)
            if (sample(slots[i].lavoro) == revision) return &slots[i];
        return nullptr;
    }
    static bool same_key(TTRecord& r, const Key& k) {
        return sample(r.key.white) == k.white && sample(r.key.black) == k.black &&
               sample(r.key.kings) == k.kings && sample(r.key.side) == k.side;
    }
    TTRecord* snapshot(const Key& k, u64 h, TTRecord& out, bool writer_lock = false) const {
        auto* bucket_start = &recs_[bucket(h) * BUCKET];
        for (int i = 0; i < BUCKET; ++i) {
            auto& r = bucket_start[i];
            const auto rev = sample(r.lavoro);
            if (!rev || !same_key(r, k)) continue;
            const auto st = sample(r.st);
            if (std::uint8_t(st - gen3_ - 1) >= 7) continue;
            out = {k, st, sample(r.flags), sample(r.md), rev, sample(r.pn), sample(r.dn)};
            if (writer_lock || sample(r.lavoro) == rev) return &r;
        }
        return nullptr;
    }
    // All writers for a given bucket use the same lock. Zero marks a slot in
    // flight. Each publication receives a revision unique within that bucket.
    // Observing ANY new payload field (release/acquire) puts the invalidation
    // before the reader's final revision check, even on weakly ordered CPUs.
    void store_record(TTRecord& dst, const TTRecord& src, bool replacing) {
        publish(dst.lavoro, std::uint32_t(0));
        if (replacing) {
            publish(dst.key.white, src.key.white);
            publish(dst.key.black, src.key.black);
            publish(dst.key.kings, src.key.kings);
            publish(dst.key.side, src.key.side);
        }
        publish(dst.st, std::uint8_t(gen3_ | (src.st & 7)));
        publish(dst.flags, src.flags);
        publish(dst.md, src.md);
        publish(dst.pn, src.pn);
        publish(dst.dn, src.dn);
        publish(dst.lavoro, src.lavoro);
    }
    // A fresh slot is counted under the shard lock when shard_occupied is given,
    // otherwise in occupied_ when count_globally is set. Bucket-gated jobs can
    // instead derive it from per-worker insertion and replacement counts after the join.
    // Returns the victim's class (0 empty, 1 archive copy, 2 terminal, 3 open); *evicted, when given,
    // receives the victim's record when it is open or terminal (measurement build: saturation registry).
    // keep_expanded (lever, docs/worklog/TABLE_SATURATION.md §12): while a bucket holds at most half its slots of
    // open and INDIZIO entries of positions already expanded (ESPANSO), those form a last class, taken only when
    // the bucket holds nothing else; with more of them they compete as before (a table full of expanded entries
    // would otherwise evict every new child at once). Without the lever the order is the old one (open entries
    // oldest first after copies and terminals).
    int insert_record(u64 h, const TTRecord& src, Stats& stats, u64* shard_occupied = nullptr,
                      TTRecord* evicted = nullptr, bool keep_expanded = false, bool count_globally = true) {
        auto* slots = &recs_[bucket(h) * BUCKET];
        int victim = 0, best = 5;
        std::uint32_t oldest = UINT32_MAX;
        auto expanded = [&](int i) {
            const auto state = TTState(sample(slots[i].st) & 7);
            return (state == TTState::Aperto || state == TTState::Indizio) && (sample(slots[i].flags) & TTEntry::ESPANSO);
        };
        if (keep_expanded) {
            int n = 0;
            for (int i = 0; i < BUCKET; ++i) n += std::uint8_t(sample(slots[i].st) - gen3_ - 1) < 7 && expanded(i);
            keep_expanded = n <= BUCKET / 2;
        }
        for (int i = 0; i < BUCKET; ++i) {
            const auto st = sample(slots[i].st);
            if (std::uint8_t(st - gen3_ - 1) >= 7) { victim = i; best = 0; break; }
            // Concurrent MID frames pin local copies only. Same priority as TT::insert.
            const auto state = TTState(st & 7);
            int cls = state == TTState::Aperto ? 3 :
                      (state == TTState::Dim || state == TTState::Conf ? 1 : 2);
            if (keep_expanded && expanded(i)) cls = 4;
            const auto rev = cls >= 3 ? sample(slots[i].lavoro) : 0;
            if (cls < best || (cls >= 3 && cls == best && rev < oldest)) {
                victim = i; best = cls; oldest = rev;
            }
        }
        // The victim's own kind, for the counters and the caller (class 4 is open or INDIZIO).
        if (best == 4) best = TTState(sample(slots[victim].st) & 7) == TTState::Aperto ? 3 : 2;
        ++stats.tt_inserimenti;
        if (best == 0) {
            if (shard_occupied) {
                std::atomic_ref<u64> n(*shard_occupied);
                n.store(n.load(std::memory_order_relaxed) + 1, std::memory_order_relaxed);
            } else if (count_globally) {
                occupied_.fetch_add(1, std::memory_order_relaxed);
            }
        }
        else if (best == 1) ++stats.tt_sostituzioni_copie;
        else if (best == 2) ++stats.tt_sostituzioni_terminali;
        else ++stats.tt_sostituzioni_aperte;
        if (evicted && best >= 2) {
            auto& r = slots[victim];
            const Key k{sample(r.key.white), sample(r.key.black), sample(r.key.kings), sample(r.key.side)};
            *evicted = {k, sample(r.st), sample(r.flags), sample(r.md), sample(r.lavoro), sample(r.pn), sample(r.dn)};
        }
        store_record(slots[victim], src, true);
        return best;
    }
    void prefetch_shared(u64 h) const {
        const char* line = reinterpret_cast<const char*>(&recs_[bucket(h) * BUCKET]);
        __builtin_prefetch(line, 0, 3);
        __builtin_prefetch(line + 64, 0, 3);
        __builtin_prefetch(line + BYTES_PER_BUCKET - 1, 0, 3);
    }
#endif
#ifdef SOLVER_TT_CONTROL
    TTEntry insert_empty_bucket(u64 b, const Key& k, Stats& stats) {
        // ctrl == 0 implies that every state is Empty. The reference scan
        // chooses slot zero irrespective of stale key/flags/number bytes.
        ++stats.tt_inserimenti;
        ++occupied_;
        TTEntry e = at(b, 0);
        e.reset(k);
        stamp(b * BUCKET);
        inserted(b * BUCKET);
        mark_inserted(b, 0);
        return e;
    }
#endif
    // The table's generation on a just recycled entry (state Empty).
    void stamp(u64 index) {
#if !defined(SOLVER_TT_COMPATTA) && !defined(SOLVER_TT_RIGHE)
        recs_[index].st = gen3_;
#else
        (void)index;
#endif
    }
    std::uint8_t gen3_ = 0;  // generation << 3 (default layout only)
    void mark_inserted(u64 b, unsigned i) {
#ifdef SOLVER_TT_CONTROL
        ctrl_[b] |= std::uint8_t(1u << i);
#else
        (void)b; (void)i;
#endif
    }
    void mark_empty(u64 index) {
#ifdef SOLVER_TT_CONTROL
        ctrl_[index / BUCKET] &= std::uint8_t(~(1u << (index % BUCKET)));
#else
        (void)index;
#endif
    }
#ifdef SOLVER_TT_CONTROL
    std::uint8_t* ctrl_ = nullptr;
#endif
    // Replacement heuristic only. A half-life is approximately capacity/32
    // insertions (power of two). No proof value or lock is aged/modified.
    std::uint32_t replacement_work(u64 index, std::uint32_t work) const {
        if (ages_.empty()) return work;
        const std::uint32_t age = std::uint32_t(age_clock_ >> age_shift_) - ages_[index];
        return age >= 32 ? 0 : work >> age;
    }
    void begin_insert() { if (!ages_.empty()) ++age_clock_; }
    void inserted(u64 index) { if (!ages_.empty()) ages_[index] = std::uint32_t(age_clock_ >> age_shift_); }
    std::vector<std::uint32_t> ages_;
    u64 age_clock_ = 0;
    unsigned age_shift_ = 0;
    // First slot holding k (state not Empty, same key), or -1: the slot the
    // baseline's linear scan returns.
    static int match(const TTKeyLine& L, const Key& k) {
#if defined(__SSE2__)
        const __m128i w = _mm_cmpeq_epi32(_mm_load_si128(reinterpret_cast<const __m128i*>(L.white)),
                                          _mm_set1_epi32(int(k.white)));
        const __m128i bl = _mm_cmpeq_epi32(_mm_load_si128(reinterpret_cast<const __m128i*>(L.black)),
                                           _mm_set1_epi32(int(k.black)));
        const __m128i kg = _mm_cmpeq_epi32(_mm_load_si128(reinterpret_cast<const __m128i*>(L.kings)),
                                           _mm_set1_epi32(int(k.kings)));
        int m = _mm_movemask_ps(_mm_castsi128_ps(_mm_and_si128(_mm_and_si128(w, bl), kg)));
        while (m) {
            const int i = __builtin_ctz(unsigned(m));
            if (L.state[i] != TTState::Empty && (L.sf[i] >> 7) == k.side) return i;
            m &= m - 1;
        }
        return -1;
#else
        for (int i = 0; i < BUCKET; ++i)
            if (L.state[i] != TTState::Empty && L.white[i] == k.white && L.black[i] == k.black &&
                L.kings[i] == k.kings && (L.sf[i] >> 7) == k.side)
                return i;
        return -1;
#endif
    }
#ifdef SOLVER_DIVISIONE  // experiment switch: the division of the baseline
    u64 bucket(u64 h) const { return h % buckets_; }
#else
    // h mod buckets_ (the index of the baseline) without a division (FastMod, exact).
    u64 bucket(u64 h) const { return mod_.mod(h); }
#endif
#ifdef SOLVER_TT_COMPATTA
    TTEntry at(u64 b, int i) const { return TTEntry(&recs_[b * BUCKET + i], &work_[b].lavoro[i]); }
    TTRecord* recs_ = nullptr;
    TTWorkLine* work_ = nullptr;
#elif !defined(SOLVER_TT_RIGHE)
    TTEntry at(u64 b, int i) const { return TTEntry(&recs_[b * BUCKET + i]); }
    TTRecord* recs_ = nullptr;  // in blocks_[0]
#else
    TTEntry at(u64 b, int i) const { return TTEntry(&keys_[b], &nums_[b], &aux_[b], i); }
#endif
    void* alloc(std::size_t bytes, bool& mapped, std::size_t& len, std::size_t reserve_bytes = 0);
    bool owns(TTEntry e) const;
    void set_used_lengths();
    void release();
    // Zero-filled memory: all-zero lines are Empty entries, and untouched pages
    // cost nothing, so a large table is ready at once (5.5). Growing tables
    // reserve their final virtual address range without touching it. Large
    // arrays are anonymous mappings aligned to 2 MiB with
    // MADV_HUGEPAGE (fewer TLB misses and page faults); small ones use
    // aligned zeroed heap memory.
    struct Block {
        void* base = nullptr;
        std::size_t len = 0;
        bool mapped = false;
        bool external = false;  // memory of a TTStorage: neither freed nor unmapped here
        std::size_t used = 0;   // active prefix of a growing reservation (0 for a fixed table)
    };
    Block blocks_[3];
    TTKeyLine* keys_ = nullptr;
    TTNumLine* nums_ = nullptr;
    TTAuxLine* aux_ = nullptr;
    bool huge_ = false, collapsed_ = false, promoted_ = false;
    FastMod mod_;
    u64 n_ = 0;
#ifdef SOLVER_PARALLEL
    friend class ParallelTeam;
    // Own cache line: written on every fresh insert by every thread, while the
    // fields around it (mod_, n_, recs_) are read by every probe.
    alignas(64) std::atomic<u64> occupied_{0};
    char occupied_pad_[64 - sizeof(std::atomic<u64>)];
#else
    u64 occupied_ = 0;
#endif
    u64 buckets_ = 0;
    u64 max_buckets_ = 0;
    std::vector<TTEntry*> pins_;
};

// Memory that a fork server lends to the table of the next job (main.cpp,
// servizio; docs/worklog/WORKER_PER_JOB_COST.md): a shared anonymous mapping that
// survives the job, with its generation byte. TT::init uses it, instead of
// fresh zeroed memory, when the table fits: the generation is advanced (mod 32,
// the memory is zeroed when it wraps) and every entry of earlier jobs becomes an
// Empty entry (TTRecord). Only the default layout uses it.
struct TTStorage {
    void* base = nullptr;          // page aligned
    std::size_t bytes = 0;
    std::uint8_t* generation = nullptr;
};
// The storage for the tables created from now on by this process (nullptr: none).
void tt_set_storage(const TTStorage* s);

}  // namespace solver
