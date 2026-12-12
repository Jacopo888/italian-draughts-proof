// flatmap.hpp - open-addressing hash map keyed by Key (docs/OTTIMIZZAZIONE_RISOLUTORE.md).
// Replaces std::unordered_map in the hot paths of the search (archive, path,
// PEND index, closure graph): no allocation per element, one control byte per
// slot (0 = empty, 0x80 | 7 bits of the hash otherwise) so that a lookup that
// misses usually reads only the dense control array, linear probing, backward
// shift deletion (no tombstones). The full key is always compared: a hash
// collision can only cost a probe, never a wrong answer.
//
// The interface is the subset of std::unordered_map used by the solver
// (find / end / count / at / emplace / operator[] / erase / iteration with
// structured bindings), plus variants taking a precomputed key_hash() so that
// the hash of a child is computed once per activation. Iteration order is the
// slot order: nothing in the solver depends on it (see the document).
#pragma once

#include "common.hpp"

#include <cstdlib>
#include <memory>
#include <new>
#include <stdexcept>
#include <utility>

namespace solver {

inline void prefetch_read(const void* p) { __builtin_prefetch(p, 0, 3); }
inline void prefetch_write(const void* p) { __builtin_prefetch(p, 1, 3); }

template <class V>
class FlatMap {
public:
    using value_type = std::pair<Key, V>;

    FlatMap() = default;
    FlatMap(const FlatMap&) = delete;
    FlatMap& operator=(const FlatMap&) = delete;
    ~FlatMap() { release(); }
#ifdef SOLVER_PARALLEL
    void free_memory() { release(); }  // parallel archive merge: drop a shard once copied
    // Parallel archive merge (docs/TRATTO_SERIALE_INTERNO.md): several threads at once insert
    // keys that are absent from the map and pairwise distinct (each thread its own shards).
    // A slot is claimed by a compare-and-swap of its control byte; nothing is looked up or
    // erased meanwhile. Without erasures no probe run ever gets a hole, so the result is a
    // valid linear-probing table (only the slot order differs from serial inserts). The
    // caller must have reserved room (reserve) and adds the count afterwards (add_size).
    void emplace_absent_concurrent(const Key& k, u64 h, const V& v) {
        const std::uint8_t tag = tag_of(h);
        for (std::size_t i = home(h);; i = (i + 1) & mask_) {
            std::uint8_t free = 0;
            if (__atomic_load_n(&ctrl_[i], __ATOMIC_RELAXED) == 0 &&
                __atomic_compare_exchange_n(&ctrl_[i], &free, tag, false, __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {
                new (&slots_[i]) value_type(k, v);
                return;
            }
        }
    }
    void add_size(std::size_t n) { size_ += n; }
    void swap(FlatMap& o) noexcept {
        std::swap(ctrl_, o.ctrl_);
        std::swap(slots_, o.slots_);
        std::swap(cap_, o.cap_);
        std::swap(mask_, o.mask_);
        std::swap(size_, o.size_);
        std::swap(shift_, o.shift_);
    }
#endif

    class iterator {
    public:
        iterator() = default;
        iterator(FlatMap* m, std::size_t i) : m_(m), i_(i) {}
        value_type& operator*() const { return m_->slots_[i_]; }
        value_type* operator->() const { return &m_->slots_[i_]; }
        iterator& operator++() {
            ++i_;
            skip();
            return *this;
        }
        bool operator==(const iterator& o) const { return i_ == o.i_; }
        bool operator!=(const iterator& o) const { return i_ != o.i_; }
        void skip() {
            while (i_ < m_->cap_ && m_->ctrl_[i_] == 0) ++i_;
        }
        std::size_t index() const { return i_; }

    private:
        FlatMap* m_ = nullptr;
        std::size_t i_ = 0;
    };
    using const_iterator = iterator;

    std::size_t size() const { return size_; }
    bool empty() const { return size_ == 0; }
    iterator begin() const {
        iterator it(const_cast<FlatMap*>(this), 0);
        if (cap_) it.skip();
        return it;
    }
    iterator end() const { return iterator(const_cast<FlatMap*>(this), cap_); }

    // ---- lookups
    std::size_t find_index(const Key& k, u64 h) const {
        if (size_ == 0) return cap_;
        const std::uint8_t tag = tag_of(h);
        std::size_t i = home(h);
        for (;;) {
            const std::uint8_t c = ctrl_[i];
            if (c == 0) return cap_;
            if (c == tag && slots_[i].first == k) return i;
            i = (i + 1) & mask_;
        }
    }
    iterator find(const Key& k, u64 h) const { return iterator(const_cast<FlatMap*>(this), find_index(k, h)); }
    iterator find(const Key& k) const { return find(k, key_hash(k)); }
    V* get(const Key& k, u64 h) {
        std::size_t i = find_index(k, h);
        return i == cap_ ? nullptr : &slots_[i].second;
    }
    const V* get(const Key& k, u64 h) const {
        std::size_t i = find_index(k, h);
        return i == cap_ ? nullptr : &slots_[i].second;
    }
    std::size_t count(const Key& k) const { return find_index(k, key_hash(k)) != cap_ ? 1 : 0; }
    std::size_t count(const Key& k, u64 h) const { return find_index(k, h) != cap_ ? 1 : 0; }
    V& at(const Key& k) {
        std::size_t i = find_index(k, key_hash(k));
        if (i == cap_) throw std::out_of_range("FlatMap::at");
        return slots_[i].second;
    }
    const V& at(const Key& k) const { return const_cast<FlatMap*>(this)->at(k); }
    // Prefetch of the control byte of the home position (all a lookup that
    // misses reads), and of the slot (what a hit reads).
    void prefetch(u64 h) const {
        if (cap_ == 0) return;
        const std::size_t i = home(h);
        prefetch_read(&ctrl_[i]);
        prefetch_read(&slots_[i]);
    }
    void prefetch_ctrl(u64 h) const {
        if (cap_ == 0) return;
        prefetch_read(&ctrl_[home(h)]);
    }

    // Room for n elements without growing. Needed before inserting many keys in the slot
    // order of another map with the same hash (e.g. a file written by iterating one):
    // into a table that is still small such keys pile up in long probe runs.
    void reserve(std::size_t n) {
        // The next power-of-two capacity can exceed 4*n/3 by almost 2x.
        if (n > SIZE_MAX / sizeof(value_type) / 4) throw std::bad_alloc();
        while (n > cap_ - cap_ / 4) grow();
    }

    // ---- insertion: like unordered_map::emplace (no overwrite)
    std::pair<iterator, bool> emplace(const Key& k, const V& v) { return emplace(k, key_hash(k), v); }
    std::pair<iterator, bool> emplace(const Key& k, u64 h, const V& v) {
        if ((size_ + 1) * 4 > cap_ * 3) grow();
        const std::uint8_t tag = tag_of(h);
        std::size_t i = home(h);
        for (;;) {
            const std::uint8_t c = ctrl_[i];
            if (c == 0) break;
            if (c == tag && slots_[i].first == k) return {iterator(this, i), false};
            i = (i + 1) & mask_;
        }
        ctrl_[i] = tag;
        new (&slots_[i]) value_type(k, v);
        ++size_;
        return {iterator(this, i), true};
    }
    V& operator[](const Key& k) { return emplace(k, key_hash(k), V{}).first->second; }

    // ---- deletion (backward shift)
    std::size_t erase(const Key& k) { return erase(k, key_hash(k)); }
    std::size_t erase(const Key& k, u64 h) {
        std::size_t i = find_index(k, h);
        if (i == cap_) return 0;
        erase_at(i);
        return 1;
    }
    // Returns an iterator to the next element to examine (the same slot if an
    // element was shifted into it). With wrap-around an element may be visited
    // twice by an erase-while-iterating loop, never skipped.
    iterator erase(iterator it) {
        std::size_t i = it.index();
        erase_at(i);
        iterator r(this, i);
        r.skip();
        return r;
    }
    template <class P>
    void erase_if(P pred) {
        for (auto it = begin(); it != end();) {
            if (pred(*it)) it = erase(it);
            else ++it;
        }
    }
    void clear() {
        if (!cap_) return;
        for (std::size_t i = 0; i < cap_; ++i)
            if (ctrl_[i]) slots_[i].~value_type();
        std::memset(ctrl_, 0, cap_);
        size_ = 0;
    }
    // Bytes allocated (for the documentation; the budgets use the estimates of search.hpp).
    std::size_t bytes() const { return cap_ * (sizeof(value_type) + 1); }

private:
    static std::uint8_t tag_of(u64 h) { return std::uint8_t(0x80 | (h & 0x7f)); }
    std::size_t home(u64 h) const { return std::size_t(h >> shift_) & mask_; }

    void erase_at(std::size_t i) {
        slots_[i].~value_type();
        ctrl_[i] = 0;
        --size_;
        std::size_t hole = i;
        std::size_t j = (i + 1) & mask_;
        while (ctrl_[j] != 0) {
            const std::size_t hj = home(key_hash(slots_[j].first));
            // move j into the hole if its home is not cyclically in (hole, j]
            const bool in_range = hole <= j ? (hole < hj && hj <= j) : (hole < hj || hj <= j);
            if (!in_range) {
                new (&slots_[hole]) value_type(std::move(slots_[j]));
                slots_[j].~value_type();
                ctrl_[hole] = ctrl_[j];
                ctrl_[j] = 0;
                hole = j;
            }
            j = (j + 1) & mask_;
        }
    }

    void grow() {
        const std::size_t ncap = cap_ ? cap_ * 2 : 16;
        std::uint8_t* oc = ctrl_;
        value_type* os = slots_;
        const std::size_t ocap = cap_;
        ctrl_ = static_cast<std::uint8_t*>(std::calloc(ncap, 1));
        // calloc, not malloc: fresh pages are zero anyway, and g++ then knows the
        // slots are initialised (no -Wmaybe-uninitialized false positive).
#if defined(SOLVER_MAP_ALLINEATA) && !defined(SOLVER_PARALLEL)
        // Parallel build: plain calloc, whose large blocks are fresh untouched pages. The
        // aligned path writes every byte at once, and the archive merge reserves the whole
        // merged map while the shards still hold every record (+17-35 GB peak on slow exits).
        if constexpr (sizeof(value_type) % 64 == 0) {
            // In particular Archive's Key + NodeRecord is exactly one line.
            // malloc/calloc commonly return page+16: then every node straddles
            // two lines (key first, path/archive flag second).
            slots_ = static_cast<value_type*>(std::aligned_alloc(64, ncap * sizeof(value_type)));
            if (slots_) std::memset(static_cast<void*>(slots_), 0, ncap * sizeof(value_type)); // raw storage, before placement new
        } else slots_ = static_cast<value_type*>(std::calloc(ncap, sizeof(value_type)));
#else
        slots_ = static_cast<value_type*>(std::calloc(ncap, sizeof(value_type)));
#endif
        if (!ctrl_ || !slots_) throw std::bad_alloc();
        cap_ = ncap;
        mask_ = ncap - 1;
        int lg = 0;
        while ((std::size_t(1) << lg) < ncap) ++lg;
        shift_ = 64 - lg;
        for (std::size_t i = 0; i < ocap; ++i) {
            if (!oc[i]) continue;
            const u64 h = key_hash(os[i].first);
            std::size_t p = home(h);
            while (ctrl_[p]) p = (p + 1) & mask_;
            ctrl_[p] = oc[i];
            new (&slots_[p]) value_type(std::move(os[i]));
            os[i].~value_type();
        }
        std::free(oc);
        std::free(os);
    }
    void release() {
        if (!cap_) return;
        for (std::size_t i = 0; i < cap_; ++i)
            if (ctrl_[i]) slots_[i].~value_type();
        std::free(ctrl_);
        std::free(slots_);
        ctrl_ = nullptr;
        slots_ = nullptr;
        cap_ = 0;
    }

    std::uint8_t* ctrl_ = nullptr;
    value_type* slots_ = nullptr;
    std::size_t cap_ = 0, mask_ = 0, size_ = 0;
    int shift_ = 64;
};

}  // namespace solver
