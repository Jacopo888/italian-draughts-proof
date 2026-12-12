#include "tt.hpp"

#include <cstdint>
#include <cstring>
#include <bit>
#ifdef __linux__
#include <sys/mman.h>
#endif

namespace solver {

namespace {
const TTStorage* g_storage = nullptr;
}
void tt_set_storage(const TTStorage* s) { g_storage = s; }

static_assert(std::is_trivially_copyable_v<TTKeyLine> && std::is_trivially_copyable_v<TTNumLine> &&
                  std::is_trivially_copyable_v<TTAuxLine>,
              "table lines must be implicit-lifetime types (zero-filled memory)");

// Zero-filled memory of `bytes` bytes aligned to 64 (2 MiB for large blocks,
// which are mapped and advised to use transparent huge pages).
void* TT::alloc(std::size_t bytes, bool& mapped, std::size_t& len, std::size_t reserve_bytes) {
    mapped = false;
    len = 0;
#ifdef __linux__
    constexpr std::size_t HUGE_PAGE_BYTES = std::size_t(2) << 20;
    if (reserve_bytes || bytes >= 4 * HUGE_PAGE_BYTES) {
        const std::size_t rounded = (std::max(bytes, reserve_bytes) + HUGE_PAGE_BYTES - 1) / HUGE_PAGE_BYTES * HUGE_PAGE_BYTES;
        const std::size_t l = rounded + HUGE_PAGE_BYTES;
        // A growing table reserves addresses only. set_used_lengths() grants
        // access/commit to the active prefix, so the final size does not charge
        // the kernel's commit limit from the first expansion.
        void* m = mmap(nullptr, l, reserve_bytes ? PROT_NONE : PROT_READ | PROT_WRITE,
                       MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (m != MAP_FAILED) {
            mapped = true;
            len = l;
            // No huge-page advice yet: a short job touches few 4 KiB pages and
            // must not pay the zeroing of whole 2 MiB pages (promote_huge()).
            (void)rounded;
            return m;  // base of the mapping; the caller aligns
        }
        if (reserve_bytes) throw std::bad_alloc(); // growing handles require a stable reservation
    }
#endif
    bytes = std::max(bytes, reserve_bytes);
    const std::size_t sz = (bytes + 63) / 64 * 64;
    void* p = std::aligned_alloc(64, sz ? sz : 64);
    if (!p) throw std::bad_alloc();
    std::memset(p, 0, sz ? sz : 64);
    len = sz ? sz : 64;  // heap block: size only (release() frees it, never unmaps)
    return p;
}

void TT::init(u64 n_entries, bool aging, u64 max_entries) {
    // Check before rounding or multiplying: otherwise UINT64_MAX rounds to
    // zero, and other enormous requests can allocate a wrapped, short array.
    if (std::max(n_entries, max_entries) > (SIZE_MAX / 2 / BYTES_PER_BUCKET) * BUCKET)
        throw UsageError("voci_tabella fuori intervallo");
    release();
    buckets_ = (n_entries + BUCKET - 1) / BUCKET;
    if (buckets_ == 0) buckets_ = 1;
    n_ = buckets_ * BUCKET;
    max_buckets_ = 0;
    if (max_entries) {
        if (max_entries / BUCKET < buckets_) throw UsageError("tabella iniziale oltre il tetto di crescita");
        max_buckets_ = buckets_;
        while (max_buckets_ <= max_entries / BUCKET / 2) max_buckets_ *= 2;
    }
#ifdef SOLVER_TT_CONTROL
    ctrl_ = static_cast<std::uint8_t*>(std::calloc(max_buckets_ ? max_buckets_ : buckets_, 1));
    if (!ctrl_) throw std::bad_alloc();
#endif
    if (aging) {
        if (max_buckets_) ages_.reserve(max_buckets_ * BUCKET);
        ages_.assign(n_, 0);
    }
    const unsigned bits = std::bit_width(n_ - 1);
    age_shift_ = bits > 5 ? bits - 5 : 0;
    age_clock_ = 0;
    mod_.set(buckets_);
    occupied_ = 0;
    huge_ = false;
    gen3_ = 0;
#if !defined(SOLVER_TT_RIGHE) && !defined(SOLVER_TT_COMPATTA)
    if (!max_buckets_ && g_storage && g_storage->base && std::size_t(n_) * sizeof(TTRecord) <= g_storage->bytes) {
        // Reused memory: a new generation instead of zeroing (see TTRecord).
        std::uint8_t g = std::uint8_t(*g_storage->generation + 1);
        if (g >= 32) {  // the 5 bits wrap: zero the memory once, then start again from 1
            std::memset(g_storage->base, 0, g_storage->bytes);
            g = 1;
        }
        *g_storage->generation = g;
        gen3_ = std::uint8_t(g << 3);
        blocks_[0].base = g_storage->base;
        blocks_[0].len = std::size_t(n_) * sizeof(TTRecord);
        blocks_[0].mapped = false;
        blocks_[0].external = true;
        recs_ = static_cast<TTRecord*>(g_storage->base);
        return;
    }
#endif
#ifndef SOLVER_TT_RIGHE
    {
        blocks_[0].base = alloc(std::size_t(n_) * sizeof(TTRecord), blocks_[0].mapped, blocks_[0].len,
                                std::size_t(max_buckets_) * BUCKET * sizeof(TTRecord));
        std::uintptr_t a = reinterpret_cast<std::uintptr_t>(blocks_[0].base);
        if (blocks_[0].mapped) a = (a + (std::uintptr_t(2) << 20) - 1) / (std::uintptr_t(2) << 20) * (std::uintptr_t(2) << 20);
        recs_ = reinterpret_cast<TTRecord*>(a);
#ifdef SOLVER_TT_COMPATTA
        blocks_[1].base = alloc(std::size_t(buckets_) * sizeof(TTWorkLine), blocks_[1].mapped, blocks_[1].len,
                                std::size_t(max_buckets_) * sizeof(TTWorkLine));
        a = reinterpret_cast<std::uintptr_t>(blocks_[1].base);
        if (blocks_[1].mapped) a = (a + (std::uintptr_t(2) << 20) - 1) / (std::uintptr_t(2) << 20) * (std::uintptr_t(2) << 20);
        work_ = reinterpret_cast<TTWorkLine*>(a);
#endif
        set_used_lengths();
        return;
    }
#endif
    const std::size_t sizes[3] = {std::size_t(buckets_) * sizeof(TTKeyLine), std::size_t(buckets_) * sizeof(TTNumLine),
                                  std::size_t(buckets_) * sizeof(TTAuxLine)};
    void* ptr[3];
    for (int i = 0; i < 3; ++i) {
        blocks_[i].base = alloc(sizes[i], blocks_[i].mapped, blocks_[i].len,
                                max_buckets_ ? sizes[i] / buckets_ * max_buckets_ : 0);
        std::uintptr_t a = reinterpret_cast<std::uintptr_t>(blocks_[i].base);
        if (blocks_[i].mapped) a = (a + (std::uintptr_t(2) << 20) - 1) / (std::uintptr_t(2) << 20) * (std::uintptr_t(2) << 20);
        ptr[i] = reinterpret_cast<void*>(a);
    }
    keys_ = static_cast<TTKeyLine*>(ptr[0]);
    nums_ = static_cast<TTNumLine*>(ptr[1]);
    aux_ = static_cast<TTAuxLine*>(ptr[2]);
    set_used_lengths();
}

void TT::set_used_lengths() {
    if (!max_buckets_) return;
    const std::size_t sizes[3] = {
#ifndef SOLVER_TT_RIGHE
        std::size_t(n_) * sizeof(TTRecord),
#ifdef SOLVER_TT_COMPATTA
        std::size_t(buckets_) * sizeof(TTWorkLine), 0
#else
        0, 0
#endif
#else
        std::size_t(buckets_) * sizeof(TTKeyLine), std::size_t(buckets_) * sizeof(TTNumLine),
        std::size_t(buckets_) * sizeof(TTAuxLine)
#endif
    };
    constexpr std::size_t hp = std::size_t(2) << 20;
    for (int i = 0; i < 3; ++i) {
        auto& b = blocks_[i];
        if (!b.base) continue;
        const auto used = b.mapped ? (sizes[i] + hp - 1) / hp * hp + hp : sizes[i];
#ifdef __linux__
        if (b.mapped && used > b.used && mprotect(b.base, used, PROT_READ | PROT_WRITE) != 0) throw std::bad_alloc();
#endif
        b.used = used;
    }
}

bool TT::owns(TTEntry e) const {
    if (!e) return false;
#ifdef SOLVER_TT_RIGHE
    const auto p = reinterpret_cast<std::uintptr_t>(e.k_);
    const auto first = reinterpret_cast<std::uintptr_t>(keys_);
    return p >= first && p < first + buckets_ * sizeof(TTKeyLine);
#else
    const auto p = reinterpret_cast<std::uintptr_t>(e.r_);
    const auto first = reinterpret_cast<std::uintptr_t>(recs_);
    return p >= first && p < first + n_ * sizeof(TTRecord);
#endif
}

bool TT::grow() {
    if (!max_buckets_ || buckets_ == max_buckets_) return false;
    std::vector<Key> pinned;
    pinned.reserve(pins_.size());
    for (auto p : pins_) pinned.push_back(p->key());
    const u64 old = buckets_;
    buckets_ *= 2;
    n_ *= 2;
    mod_.set(buckets_);
    set_used_lengths(); // expose the twin buckets before migrating any entry
    if (!ages_.empty()) ages_.resize(n_, 0);
    for (u64 b = 0; b < old; ++b)
        for (int i = 0; i < BUCKET; ++i) {
#if !defined(SOLVER_TT_COMPATTA) && !defined(SOLVER_TT_RIGHE)
            if (!live(recs_[b * BUCKET + i])) continue;
#endif
            TTEntry e = at(b, i);
            if (e.state() == TTState::Empty || bucket(key_hash(e.key())) == b) continue;
            TTEntry dest = at(b + old, i);
            dest.reset(e.key());
            stamp((b + old) * BUCKET + i);
            dest.set_state(e.state());
            dest.set_flags(e.flags());
            dest.set_md(e.md());
            dest.set_lavoro(e.lavoro());
            dest.set_pn_dn(e.pn(), e.dn());
            if (!ages_.empty()) ages_[(b + old) * BUCKET + i] = ages_[b * BUCKET + i];
            e.reset(Key{});
            mark_empty(b * BUCKET + i);
            mark_inserted(b + old, i);
        }
    // Age unit follows capacity: translate elapsed ages, not absolute truncated
    // timestamps, so uint32 wrap remains well-defined.
    if (!ages_.empty()) {
        const std::uint32_t now = std::uint32_t(age_clock_ >> age_shift_);
        ++age_shift_;
        const std::uint32_t after = std::uint32_t(age_clock_ >> age_shift_);
        for (u64 i = 0; i < n_; ++i) ages_[i] = after - (std::uint32_t(now - ages_[i]) / 2);
    }
    for (std::size_t i = 0; i < pins_.size(); ++i) {
        *pins_[i] = find_reference(pinned[i], key_hash(pinned[i]));
        if (!*pins_[i]) throw InternalError("crescita: persa voce bloccata");
    }
    // Extend advice to the newly active prefix. This changes physical pages only.
    if (huge_) { promoted_ = false; promote_huge(); }
    return true;
}

// Moves the large arrays to transparent huge pages, in place (same addresses:
// the handles held by the activations on the path stay valid): MADV_HUGEPAGE
// for the pages not yet touched and for khugepaged, then MADV_COLLAPSE
// (Linux >= 6.1) to collapse the touched ones at once. Purely a speed matter.
bool TT::promote_huge() {
    if (promoted_) return huge_;
    promoted_ = true;
#ifdef __linux__
    constexpr std::uintptr_t HP = std::uintptr_t(2) << 20;
#ifndef MADV_COLLAPSE
#define MADV_COLLAPSE 25
#endif
    for (auto& b : blocks_) {
        if (!b.base || !b.mapped) continue;
        const std::uintptr_t a = (reinterpret_cast<std::uintptr_t>(b.base) + HP - 1) / HP * HP;
        const std::size_t len = (b.used ? b.used : b.len) - HP;
        if (madvise(reinterpret_cast<void*>(a), len, MADV_HUGEPAGE) == 0) huge_ = true;
        if (madvise(reinterpret_cast<void*>(a), len, MADV_COLLAPSE) == 0) collapsed_ = true;
    }
#endif
    return huge_;
}

// DAMA_SOLVER_PAGINE_GRANDI=0: no huge pages even where the kernel's THP mode
// is `always` (otherwise "never" would only mean "not requested"). Speed only.
void TT::forbid_huge() {
    promoted_ = true;
    huge_ = collapsed_ = false;
#ifdef __linux__
    constexpr std::uintptr_t HP = std::uintptr_t(2) << 20;
    for (auto& b : blocks_) {
        if (!b.base || !b.mapped) continue;
        const std::uintptr_t a = (reinterpret_cast<std::uintptr_t>(b.base) + HP - 1) / HP * HP;
        madvise(reinterpret_cast<void*>(a), b.len - HP, MADV_NOHUGEPAGE);
    }
#endif
}

u64 TT::resident_bytes() const {
    u64 n = 0;
    for (const auto& b : blocks_) {
        if (!b.base) continue;
#ifdef __linux__
        if (b.mapped || b.external) {
            const std::size_t len = b.used ? b.used : b.len;
            const std::size_t page = 4096, pages = (len + page - 1) / page;
            std::vector<unsigned char> v(pages);
            if (mincore(b.base, len, v.data()) == 0)
                for (unsigned char c : v) n += (c & 1) ? page : 0;
            continue;
        }
#endif
        n += b.len;  // heap block: zeroed by memset, all resident
    }
    return n;
}

void TT::release() {
    pins_.clear();
    max_buckets_ = 0;
#ifdef SOLVER_TT_CONTROL
    std::free(ctrl_);
    ctrl_ = nullptr;
#endif
    std::vector<std::uint32_t>().swap(ages_);
    for (auto& b : blocks_) {
        if (!b.base) continue;
        if (b.external) {  // TTStorage: stays with the server for the next job
            b = Block{};
            continue;
        }
#ifdef __linux__
        if (b.mapped) munmap(b.base, b.len);
        else std::free(b.base);
#else
        std::free(b.base);
#endif
        b = Block{};
    }
    keys_ = nullptr;
    nums_ = nullptr;
    aux_ = nullptr;
    promoted_ = collapsed_ = huge_ = false;
#ifndef SOLVER_TT_RIGHE
    recs_ = nullptr;
#ifdef SOLVER_TT_COMPATTA
    work_ = nullptr;
#endif
#endif
}

#ifdef SOLVER_TT_COMPATTA
TTEntry TT::insert(const Key& k, u64 h, Stats& s) {
    begin_insert();
    const u64 b = bucket(h);
#ifdef SOLVER_TT_CONTROL
    if (!ctrl_[b]) return insert_empty_bucket(b, k, s);
#endif
    TTEntry victim;
    int victim_index = -1;
    int victim_class = 4;
    for (int i = 0; i < BUCKET; ++i) {
        TTEntry e = at(b, i);
        const auto state = e.state();
        if (state == TTState::Empty) { victim = e; victim_index = i; victim_class = 0; break; }
        if (e.locked()) continue;
        int cls = state == TTState::Dim || state == TTState::Conf ? 1 : state == TTState::Aperto ? 3 : 2;
        if (cls < victim_class || (cls == 3 && victim_class == 3 &&
            replacement_work(b * BUCKET + i, e.lavoro()) <
            replacement_work(b * BUCKET + victim_index, victim.lavoro()))) {
            victim = e; victim_index = i; victim_class = cls;
        }
    }
    if (!victim) { ++s.inserimenti_falliti; return {}; }
    ++s.tt_inserimenti;
    if (victim_class == 0) ++occupied_;
    else if (victim_class == 1) ++s.tt_sostituzioni_copie;
    else if (victim_class == 2) ++s.tt_sostituzioni_terminali;
    else ++s.tt_sostituzioni_aperte;
    victim.reset(k);
    inserted(b * BUCKET + victim_index);
    mark_inserted(b, victim_index);
    return victim;
}
u64 TT::occupancy_scan() const {
    u64 n = 0;
    for (u64 i = 0; i < n_; ++i) if (recs_[i].sf & 7) ++n;
    return n;
}
u64 TT::locked_count() const {
    u64 n = 0;
    for (u64 i = 0; i < n_; ++i) if ((recs_[i].sf & 7) && (recs_[i].sf & (TTEntry::BLOCCATA << 3))) ++n;
    return n;
}
void TT::drop_indizi() {
    for (u64 i = 0; i < n_; ++i)
        if (TTState(recs_[i].sf & 7) == TTState::Indizio && !(recs_[i].sf & (TTEntry::BLOCCATA << 3))) {
            at(i / BUCKET, int(i % BUCKET)).reset(Key{});
            mark_empty(i);
            --occupied_;
        }
}
void TT::indizi(std::vector<Key>&) const {}
#elif !defined(SOLVER_TT_RIGHE)
TTEntry TT::insert(const Key& k, u64 h, Stats& s) {
    begin_insert();
    const u64 bi = bucket(h);
#ifdef SOLVER_TT_CONTROL
    if (!ctrl_[bi]) return insert_empty_bucket(bi, k, s);
#endif
    TTRecord* b = &recs_[bi * BUCKET];
    TTRecord* victim = nullptr;
    int victim_class = 4;
    for (int i = 0; i < BUCKET; ++i) {
        TTRecord& e = b[i];
        if (!live(e)) {  // Empty, or an entry of an earlier generation
            victim = &e;
            victim_class = 0;
            break;
        }
        if (e.flags & TTEntry::BLOCCATA) continue;
        int cls;
        switch (TTState(e.st & 7)) {
            case TTState::Dim:
            case TTState::Conf: cls = 1; break;
            case TTState::TermBuono:
            case TTState::TermCattivo:
            case TTState::Indizio: cls = 2; break;
            default: cls = 3; break;
        }
        if (cls < victim_class || (cls == 3 && victim_class == 3 &&
            replacement_work(bi * BUCKET + i, e.lavoro) < replacement_work(u64(victim - recs_), victim->lavoro))) {
            victim = &e;
            victim_class = cls;
        }
    }
    if (!victim) {
        ++s.inserimenti_falliti;
        return TTEntry();
    }
    ++s.tt_inserimenti;
    if (victim_class == 0) ++occupied_;
    if (victim_class == 1) ++s.tt_sostituzioni_copie;
    else if (victim_class == 2) ++s.tt_sostituzioni_terminali;
    else if (victim_class == 3) ++s.tt_sostituzioni_aperte;
    TTEntry e(victim);
    e.reset(k);
    stamp(u64(victim - recs_));
    inserted(u64(victim - recs_));
    mark_inserted(bi, unsigned(victim - b));
    return e;
}

u64 TT::occupancy_scan() const {
    u64 n = 0;
    for (u64 i = 0; i < n_; ++i)
        if (live(recs_[i])) ++n;
    return n;
}

u64 TT::locked_count() const {
    u64 n = 0;
    for (u64 i = 0; i < n_; ++i)
        if (live(recs_[i]) && (recs_[i].flags & TTEntry::BLOCCATA)) ++n;
    return n;
}

void TT::drop_indizi() {
    for (u64 i = 0; i < n_; ++i)
        if (live(recs_[i]) && TTState(recs_[i].st & 7) == TTState::Indizio && !(recs_[i].flags & TTEntry::BLOCCATA)) {
            recs_[i] = TTRecord{};
            mark_empty(i);
            --occupied_;
        }
}
void TT::indizi(std::vector<Key>& out) const {
    for (u64 i = 0; i < n_; ++i)
        if (live(recs_[i]) && TTState(recs_[i].st & 7) == TTState::Indizio) out.push_back(recs_[i].key);
}
#else
TTEntry TT::insert(const Key& k, u64 h, Stats& s) {
    begin_insert();
    const u64 b = bucket(h);
#ifdef SOLVER_TT_CONTROL
    if (!ctrl_[b]) return insert_empty_bucket(b, k, s);
#endif
    const TTKeyLine& L = keys_[b];
    const TTAuxLine& A = aux_[b];
    int victim = -1;
    int victim_class = 4;
    for (int i = 0; i < BUCKET; ++i) {
        const TTState st = L.state[i];
        if (st == TTState::Empty) {
            victim = i;
            victim_class = 0;
            break;
        }
        if (L.sf[i] & TTEntry::BLOCCATA) continue;
        int cls;
        switch (st) {
            case TTState::Dim:
            case TTState::Conf: cls = 1; break;  // archive copies: sacrificed first (5.3)
            case TTState::TermBuono:
            case TTState::TermCattivo:
            case TTState::Indizio: cls = 2; break;  // recomputable
            default: cls = 3; break;                // APERTO: smallest `lavoro`
        }
        if (cls < victim_class || (cls == 3 && victim_class == 3 &&
            replacement_work(b * BUCKET + i, A.lavoro[i]) < replacement_work(b * BUCKET + victim, A.lavoro[victim]))) {
            victim = i;
            victim_class = cls;
        }
    }
    if (victim < 0) {
        ++s.inserimenti_falliti;
        return TTEntry();
    }
    ++s.tt_inserimenti;
    if (victim_class == 0) ++occupied_;
    if (victim_class == 1) ++s.tt_sostituzioni_copie;
    else if (victim_class == 2) ++s.tt_sostituzioni_terminali;
    else if (victim_class == 3) ++s.tt_sostituzioni_aperte;
    TTEntry e = at(b, victim);
    e.reset(k);
    inserted(b * BUCKET + victim);
    mark_inserted(b, victim);
    return e;
}

u64 TT::occupancy_scan() const {
    u64 n = 0;
    for (u64 b = 0; b < buckets_; ++b)
        for (int i = 0; i < BUCKET; ++i)
            if (keys_[b].state[i] != TTState::Empty) ++n;
    return n;
}

u64 TT::locked_count() const {
    u64 n = 0;
    for (u64 b = 0; b < buckets_; ++b)
        for (int i = 0; i < BUCKET; ++i)
            if (keys_[b].state[i] != TTState::Empty && (keys_[b].sf[i] & TTEntry::BLOCCATA)) ++n;
    return n;
}

void TT::drop_indizi() {
    for (u64 b = 0; b < buckets_; ++b)
        for (int i = 0; i < BUCKET; ++i)
            if (keys_[b].state[i] == TTState::Indizio && !(keys_[b].sf[i] & TTEntry::BLOCCATA)) {
                at(b, i).reset(Key{});  // the baseline's TTEntry{}: Empty, zero key
                mark_empty(b * BUCKET + i);
                --occupied_;
            }
}
void TT::indizi(std::vector<Key>&) const {}
#endif

}  // namespace solver
