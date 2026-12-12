#pragma once
#include "instance.hpp"
#include <algorithm>
#include <cstdlib>
#include <new>
#include <type_traits>

namespace solver {
// Bounded, disposable cache of pure move generation, independent of TT and of
// every proof state. Large move lists bypass it. calloc keeps untouched pages
// nonresident; no per-node allocation, no pointers survive a nested expansion.
class SuccessorCache {
    static constexpr std::size_t WIDTH = 16;
    struct Slot {
        Key parent;
        std::uint32_t count_plus_one;
        Key keys[WIDTH];
        u64 hashes[WIDTH];
    };
    static_assert(std::is_trivially_copyable_v<Slot>);
    Slot* slots_ = nullptr;
    std::size_t mask_ = 0;
public:
    ~SuccessorCache() { std::free(slots_); }
    SuccessorCache() = default;
    SuccessorCache(const SuccessorCache&) = delete;
    SuccessorCache& operator=(const SuccessorCache&) = delete;
    void init(u64 mib) {
        if (!mib) return;
        std::size_t n = 1;
        while (n <= (mib << 20) / sizeof(Slot) / 2) n *= 2;
        slots_ = static_cast<Slot*>(std::calloc(n, sizeof(Slot)));
        if (!slots_) throw std::bad_alloc();
        mask_ = n - 1;
    }
    void children(Instance& inst, const Key& k, u64 h, std::vector<Key>& keys, std::vector<u64>& hashes) {
        Slot* s = slots_ ? &slots_[h & mask_] : nullptr;
        if (s && s->count_plus_one && s->parent == k) {
            const auto n = s->count_plus_one - 1;
            keys.assign(s->keys, s->keys + n);
            hashes.assign(s->hashes, s->hashes + n);
            return;
        }
        inst.ordered_children(k, h, keys, hashes);
        if (s && keys.size() <= WIDTH) {
            s->parent = k;
            s->count_plus_one = keys.size() + 1;
            std::copy(keys.begin(), keys.end(), s->keys);
            std::copy(hashes.begin(), hashes.end(), s->hashes);
        }
    }
};
} // namespace solver
