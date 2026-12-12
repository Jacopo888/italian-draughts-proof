// team_archive.hpp - parallel worker only: one shard of the team's archive in a compact form
// (docs/TRATTO_SERIALE_INTERNO.md, "Archive memory").
//
// A record of the archive is a proven node: its key, NON_PERDE or PERDE, `scelta` (one witness)
// or `tutte`, the witness, and for PERDE its rank. Here a record takes 16 bytes plus one control
// byte, instead of the 48-byte slot of FlatMap<ArchRec> plus a control byte:
//   - the key in 13 bytes;
//   - the witness as a fingerprint of its key (22 bits for NON_PERDE, 8 bits for PERDE), stored
//     without generating anything when the record is published (a successor generation per
//     record, under the shard's lock, slowed the whole team by a third: jobs 37203-37207); the
//     witness key is found again among the successors of the record's key when it is needed
//     (extraction, merge): the successor with that fingerprint, and if several siblings share it,
//     the first that is itself a witness of the same kind (proven NON_PERDE; or PERDE with a
//     smaller rank, so that the PERDE strategy stays acyclic). Any such sibling is a valid witness;
//   - 2 bytes for np, scelta and, for PERDE, the rank (14 bits; a larger rank goes to a small
//     side map: heights above 16 382 are rare), for NON_PERDE 14 more bits of the fingerprint.
// The table has any capacity (home slot = top bits of the hash scaled to the capacity: the team's
// shards are chosen by the low bits, which are therefore the same for every key of a shard), grows
// by 1.4x at 85 % load, so the load stays
// between 61 % and 85 % instead of 37-75 % for a power-of-two map: about 20-28 bytes per record.
// Linear probing over a dense control array (1 byte per slot, 7 bits of hash): a miss reads only
// control bytes. The key is always compared in full. Not thread-safe: the team holds the
// shard's lock.
#pragma once
#ifdef SOLVER_PARALLEL
#include "common.hpp"

#include <cstdlib>
#include <cstring>
#include <memory>
#include <new>
#include <unordered_map>

namespace solver {

// Budget of the team archive per record (--mib-archivio): 17 bytes per slot at 61-85 % load,
// rounded up (the serial archive keeps ARCH_BYTES_PER_RECORD).
inline constexpr u64 PAR_ARCH_BYTES_PER_RECORD = 28;

class CompactArchive {
public:
    static constexpr std::uint32_t kMaxInlineRank = (1u << 14) - 2;  // 14 bits, the top code = side map
    // Fingerprint of a witness key, from its hash (bits unused by the shard, home slot and tag).
    static std::uint32_t fingerprint(u64 witness_hash) { return std::uint32_t(witness_hash >> 8) & 0x3FFFFF; }
    struct Record {
        bool np = true, scelta = false;
        std::uint32_t witness = 0;  // fingerprint of the witness (scelta only); 22 bits NP, 8 bits PE
        std::uint32_t rank = 0;     // PERDE only
        std::uint32_t witness_mask() const { return np ? 0x3FFFFF : 0xFF; }
    };

    CompactArchive() = default;
    CompactArchive(const CompactArchive&) = delete;
    CompactArchive& operator=(const CompactArchive&) = delete;
    ~CompactArchive() { free_memory(); }

    std::size_t size() const { return size_; }
    // Control bytes and capacity, for a prefetch of a key's home slot taken without the shard's lock
    // (ParallelTeam::ArchiveView): the slot of hash h in a table of capacity cap.
    const std::uint8_t* control() const { return ctrl_; }
    std::size_t capacity() const { return cap_; }
    static std::size_t home_of(u64 h, std::size_t cap) {
        __extension__ typedef unsigned __int128 u128;
        return std::size_t((u128(h) * cap) >> 64);
    }
    std::size_t bytes() const { return cap_ * (sizeof(Slot) + 1) + (big_rank_ ? big_rank_->size() * 48 : 0); }

    bool contains(const Key& k, u64 h) const { return find(k, h) != npos; }
    bool get(const Key& k, u64 h, Record& out) const {
        const std::size_t i = find(k, h);
        if (i == npos) return false;
        out = decode(i);
        return true;
    }
    // Inserts a record for a key that is not present (the caller checked under the same lock).
    void emplace_new(const Key& k, u64 h, const Record& r) {
        if ((size_ + 1) * 20 > cap_ * 17) grow(cap_ < 16 ? 16 : cap_ + cap_ * 2 / 5);
        std::size_t i = home(h);
        while (ctrl_[i]) i = i + 1 == cap_ ? 0 : i + 1;
        ctrl_[i] = tag_of(h);
        put(slots_[i], k, r);
        if (r.rank > kMaxInlineRank && !r.np) {
            if (!big_rank_) big_rank_ = std::make_unique<std::unordered_map<Key, std::uint32_t, KeyHash>>();
            (*big_rank_)[k] = r.rank;
        }
        ++size_;
    }
    void reserve(std::size_t n) {
        if (n * 20 > cap_ * 17) grow(n * 20 / 17 + 16);
    }
    // f(key, record) for every record, in slot order.
    template <class F>
    void for_each(F f) const {
        for (std::size_t i = 0; i < cap_; ++i)
            if (ctrl_[i]) f(key_of(slots_[i]), decode(i));
    }
    void free_memory() {
        std::free(ctrl_);
        std::free(slots_);
        ctrl_ = nullptr;
        slots_ = nullptr;
        cap_ = size_ = 0;
        big_rank_.reset();
    }
    void swap(CompactArchive& o) noexcept {
        std::swap(ctrl_, o.ctrl_);
        std::swap(slots_, o.slots_);
        std::swap(cap_, o.cap_);
        std::swap(size_, o.size_);
        big_rank_.swap(o.big_rank_);
    }

private:
    struct Slot {
        std::uint8_t key[13];
        std::uint8_t witness;  // fingerprint bits 0-7
        std::uint16_t bits;    // bit 15 np, bit 14 scelta, bits 0-13: PE rank (kMaxInlineRank + 1 = side
                               // map), NP fingerprint bits 8-21
    };
    static_assert(sizeof(Slot) == 16);
    static constexpr std::size_t npos = SIZE_MAX;

    static std::uint8_t tag_of(u64 h) { return std::uint8_t(0x80 | ((h >> 32) & 0x7f)); }
    std::size_t home(u64 h) const { return home_of(h, cap_); }
    static void pack(std::uint8_t* p, const Key& k) {
        p[0] = k.side;
        std::memcpy(p + 1, &k.white, 4);
        std::memcpy(p + 5, &k.black, 4);
        std::memcpy(p + 9, &k.kings, 4);
    }
    static Key key_of(const Slot& s) {
        Key k;
        k.side = s.key[0];
        std::memcpy(&k.white, s.key + 1, 4);
        std::memcpy(&k.black, s.key + 5, 4);
        std::memcpy(&k.kings, s.key + 9, 4);
        return k;
    }
    static void put(Slot& s, const Key& k, const Record& r) {
        pack(s.key, k);
        s.witness = std::uint8_t(r.witness);
        const std::uint32_t low =
            r.np ? (r.witness >> 8) & 0x3FFF : (r.rank > kMaxInlineRank ? kMaxInlineRank + 1 : r.rank);
        s.bits = std::uint16_t((r.np ? 0x8000 : 0) | (r.scelta ? 0x4000 : 0) | low);
    }
    Record decode(std::size_t i) const {
        const Slot& s = slots_[i];
        Record r;
        r.np = s.bits & 0x8000;
        r.scelta = s.bits & 0x4000;
        if (r.np) {
            r.witness = s.witness | (std::uint32_t(s.bits & 0x3FFF) << 8);
        } else {
            r.witness = s.witness;
            r.rank = s.bits & 0x3FFF;
            if (r.rank == kMaxInlineRank + 1) r.rank = big_rank_->at(key_of(s));
        }
        return r;
    }
    std::size_t find(const Key& k, u64 h) const {
        if (!size_) return npos;
        std::uint8_t packed[13];
        pack(packed, k);
        const std::uint8_t tag = tag_of(h);
        for (std::size_t i = home(h);; i = i + 1 == cap_ ? 0 : i + 1) {
            const std::uint8_t c = ctrl_[i];
            if (!c) return npos;
            if (c == tag && std::memcmp(slots_[i].key, packed, 13) == 0) return i;
        }
    }
    void grow(std::size_t ncap) {
        std::uint8_t* oc = ctrl_;
        Slot* os = slots_;
        const std::size_t ocap = cap_;
        ctrl_ = static_cast<std::uint8_t*>(std::calloc(ncap, 1));
        slots_ = static_cast<Slot*>(std::malloc(ncap * sizeof(Slot)));
        if (!ctrl_ || !slots_) throw std::bad_alloc();
        cap_ = ncap;
        for (std::size_t i = 0; i < ocap; ++i) {
            if (!oc[i]) continue;
            const u64 h = key_hash(key_of(os[i]));
            std::size_t j = home(h);
            while (ctrl_[j]) j = j + 1 == cap_ ? 0 : j + 1;
            ctrl_[j] = oc[i];
            slots_[j] = os[i];
        }
        std::free(oc);
        std::free(os);
    }

    std::uint8_t* ctrl_ = nullptr;
    Slot* slots_ = nullptr;
    std::size_t cap_ = 0, size_ = 0;
    // Ranks above kMaxInlineRank (rare): allocated on first use, so that the fields above and the
    // shard's lock and revision stay in one cache line (they move between cores with the lock).
    std::unique_ptr<std::unordered_map<Key, std::uint32_t, KeyHash>> big_rank_;
};

}  // namespace solver
#endif
