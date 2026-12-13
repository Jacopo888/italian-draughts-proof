// Measurement build only (-DSOLVER_PAR_PROFILE=ON), switched on by DAMA_SATURA=1: what the full
// shared table costs in redone work (docs/worklog/TABLE_SATURATION.md). For a sample of whole keys chosen
// by their hash (DAMA_SATURA_BITS, default 12: 1 key in 4096; 0 = every key) a separate registry,
// which never evicts, follows every event of the key:
//   expanded (and how the table saw it: first time, re-expansion with its ESPANSO mark kept, or
//     a key expanded before whose table entry has lost the mark),
//   evicted while open (with the expansions its activations had stored since the entry was made),
//   an activation's exit whose write-back found the slot gone or rewritten,
//   proved or disproved (published to the team archive), read back from the archive.
// Counts are binned by the team's expansions (DAMA_SATURA_TRATTO, default 0.5 G) and written to
// <uscita>/saturazione.tsv (tools/saturazione/riassunto.py reads it).
#pragma once
#ifdef SOLVER_PAR_PROFILE
#include "common.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <cstdlib>
#include <fstream>
#include <functional>
#include <mutex>
#include <string>
#include <unordered_map>
#include <vector>

namespace solver::parsat {
enum C : int {
    Exp,           // sampled expansions
    First,         // the registry had never seen the key expanded
    Kept,          // seen before, and the table entry still carries ESPANSO
    RedoEvict,     // seen before, the table had lost it: evicted while open (or write-back lost) since
    RedoOther,     // seen before, no mark in the table, no eviction recorded (concurrent first visits)
    KeptUnseen,    // the table says expanded, the registry never saw it (must stay 0)
    EvictOpenExp,  // open entry of a key expanded before evicted
    EvictOpenNew,  // open entry of a sampled key never expanded (classified child) evicted
    EvictActive,   // ... of those expanded: while an activation of the key was running
    EvictMarked,   // ... of those expanded: the evicted entry carried ESPANSO
    LostWork,      // expansions stored by the key's activations since its entry was made, at eviction
    ExitLost,      // write-back of an exit found no slot (entry evicted during the activation)
    ExitLostWork,  // expansions of those activations
    ExitStale,     // write-back found the slot rewritten (another activation's revision)
    ExitStaleWork,
    Proved, Disproved,
    ArchRead,      // a key expanded before, read back from the archive (or an archive copy)
    OtherActive,   // of RedoOther: another activation of the key was running (two workers on one key)
    OtherStale,    // of RedoOther: not that, but a write-back of the key was refused as stale since
    EvictIndizio,  // an INDIZIO entry (heuristic loss, replaced before open ones) of a key expanded before evicted
    RedoIndizio,   // seen before, no ESPANSO in the table, no open eviction but an INDIZIO eviction since
    N
};
inline const char* const names[N] = {"exp", "first", "kept", "redo_evict", "redo_other", "kept_unseen",
                                     "evict_open_exp", "evict_open_new", "evict_active", "evict_marked",
                                     "lost_work", "exit_lost", "exit_lost_work", "exit_stale",
                                     "exit_stale_work", "proved", "disproved", "arch_read",
                                     "other_active", "other_stale", "evict_indizio", "redo_indizio"};
enum class Exit { Stored, Gone, Solved, Stale };

struct Rec {
    std::uint32_t exp = 0, redo = 0, evicts = 0, exits_lost = 0;
    u64 acc_work = 0, lost_work = 0;
    std::uint16_t active = 0;
    bool evicted_since_exp = false, stale_since_exp = false, indizio_evicted = false, proved = false;
};

class Registry {
public:
    static constexpr unsigned BINS = 256, HIST = 48;
    bool on = false;
    unsigned bits = 12;
    u64 width = 500000000;

    Registry() {
        if (const char* v = std::getenv("DAMA_SATURA")) on = *v == '1';
        if (const char* v = std::getenv("DAMA_SATURA_BITS")) bits = unsigned(std::min(20, std::max(0, std::atoi(v))));
        if (const char* v = std::getenv("DAMA_SATURA_TRATTO")) width = u64(std::max(1LL, std::atoll(v)));
    }
    // Independent of the table: the TT bucket is h mod buckets, this is the top of a mix of h.
    bool sampled(u64 h) const { return on && (bits == 0 || (mix64(h ^ 0x5a7u) >> (64 - bits)) == 0); }

    void expand(const Key& k, u64 h, bool first_in_table, u64 spent) {
        auto& p = part(h);
        std::lock_guard l(p.m);
        auto [it, fresh] = p.map.try_emplace(k);
        Rec& r = it->second;
        auto& b = bin(spent);
        add(b, Exp);
        if (fresh) add(b, first_in_table ? First : KeptUnseen);
        else if (!first_in_table) add(b, Kept);
        else if (r.evicted_since_exp) { add(b, RedoEvict); ++r.redo; }
        else if (r.indizio_evicted) add(b, RedoIndizio);
        else {
            add(b, RedoOther);
            if (r.active) add(b, OtherActive);
            else if (r.stale_since_exp) add(b, OtherStale);
        }
        r.stale_since_exp = r.indizio_evicted = false;
        r.evicted_since_exp = false;
        ++r.exp;
        ++r.active;
    }
    void evict(const Key& k, u64 h, bool marked, u64 spent) {
        auto& p = part(h);
        std::lock_guard l(p.m);
        auto& b = bin(spent);
        auto it = p.map.find(k);
        if (it == p.map.end()) { add(b, EvictOpenNew); return; }
        Rec& r = it->second;
        add(b, EvictOpenExp);
        if (r.active) add(b, EvictActive);
        if (marked) add(b, EvictMarked);
        add(b, LostWork, r.acc_work);
        hist_[slot(r.acc_work)].fetch_add(1, std::memory_order_relaxed);
        r.lost_work += r.acc_work;
        r.acc_work = 0;
        ++r.evicts;
        r.evicted_since_exp = true;
    }
    void evict_indizio(const Key& k, u64 h, u64 spent) {
        auto& p = part(h);
        std::lock_guard l(p.m);
        auto it = p.map.find(k);
        if (it == p.map.end()) return;
        add(bin(spent), EvictIndizio);
        it->second.indizio_evicted = true;
    }
    void exit(const Key& k, u64 h, u64 work, Exit how, u64 spent) {
        auto& p = part(h);
        std::lock_guard l(p.m);
        auto it = p.map.find(k);
        if (it == p.map.end()) return;  // an activation that threw before its expansion
        Rec& r = it->second;
        if (r.active) --r.active;
        auto& b = bin(spent);
        switch (how) {
        case Exit::Stored: r.acc_work += work; break;
        case Exit::Gone:
            add(b, ExitLost); add(b, ExitLostWork, work);
            ++r.exits_lost;
            r.evicted_since_exp = true;
            break;
        case Exit::Stale: add(b, ExitStale); add(b, ExitStaleWork, work); r.stale_since_exp = true; break;
        case Exit::Solved: break;
        }
    }
    void solved(const Key& k, u64 h, bool np, u64 spent) {
        auto& p = part(h);
        std::lock_guard l(p.m);
        add(bin(spent), np ? Proved : Disproved);
        if (auto it = p.map.find(k); it != p.map.end()) it->second.proved = true;
    }
    void archive_read(const Key& k, u64 h, u64 spent) {
        auto& p = part(h);
        std::lock_guard l(p.m);
        if (p.map.count(k)) add(bin(spent), ArchRead);
    }

    // After the team (no concurrent writers). totals: name -> value lines for cross-checks.
    void write(const std::string& path, const std::vector<std::pair<std::string, u64>>& totals,
               const std::function<std::string(const Key&)>& text) const {
        if (!on) return;
        std::ofstream out(path);
        out << "bits\t" << bits << "\nwidth\t" << width << '\n';
        for (const auto& [name, v] : totals) out << "total\t" << name << '\t' << v << '\n';
        out << "columns\tbin";
        for (int c = 0; c < N; ++c) out << '\t' << names[c];
        out << '\n';
        for (unsigned i = 0; i < BINS; ++i) {
            bool any = false;
            for (int c = 0; c < N; ++c) any |= bins_[i][c].load(std::memory_order_relaxed) != 0;
            if (!any) continue;
            out << "bin\t" << i;
            for (int c = 0; c < N; ++c) out << '\t' << bins_[i][c].load(std::memory_order_relaxed);
            out << '\n';
        }
        for (unsigned i = 0; i < HIST; ++i)
            if (u64 n = hist_[i].load(std::memory_order_relaxed)) out << "lost_work_log2\t" << i << '\t' << n << '\n';
        // Keys by how many times they were redone after an eviction: keys, their expansions, redone ones.
        std::array<u64, 34> keys{}, exps{}, redos{}, lost{};
        u64 n = 0;
        std::vector<std::pair<std::uint32_t, Key>> top;
        for (const auto& p : parts_)
            for (const auto& [k, r] : p.map) {
                ++n;
                const unsigned s = std::min<unsigned>(33, r.redo);
                ++keys[s]; exps[s] += r.exp; redos[s] += r.redo; lost[s] += r.lost_work;
                if (r.redo >= 4) top.emplace_back(r.redo, k);
            }
        out << "keys\t" << n << '\n';
        for (unsigned s = 0; s < keys.size(); ++s)
            if (keys[s]) out << "redo_per_key\t" << s << '\t' << keys[s] << '\t' << exps[s] << '\t' << redos[s] << '\t' << lost[s] << '\n';
        std::sort(top.begin(), top.end(), [](const auto& a, const auto& b) { return a.first > b.first; });
        if (top.size() > 20) top.resize(20);
        for (const auto& [redo, k] : top) {
            const Rec& r = parts_[(key_hash(k) >> 8) % PARTS].map.at(k);
            out << "top\t" << text(k) << '\t' << r.exp << '\t' << r.redo << '\t' << r.evicts << '\t' << r.lost_work
                << '\t' << r.exits_lost << '\t' << r.proved << '\n';
        }
    }

private:
    static constexpr unsigned PARTS = 256;
    struct alignas(64) Part {
        std::mutex m;
        std::unordered_map<Key, Rec, KeyHash> map;
    };
    std::array<Part, PARTS> parts_;
    std::array<std::array<std::atomic<u64>, N>, BINS> bins_{};
    std::array<std::atomic<u64>, HIST> hist_{};
    Part& part(u64 h) { return parts_[(h >> 8) % PARTS]; }
    std::array<std::atomic<u64>, N>& bin(u64 spent) { return bins_[std::min<u64>(BINS - 1, spent / width)]; }
    static void add(std::array<std::atomic<u64>, N>& b, int c, u64 v = 1) { b[c].fetch_add(v, std::memory_order_relaxed); }
    static unsigned slot(u64 w) { return w ? std::min<unsigned>(HIST - 1, 64 - __builtin_clzll(w)) : 0; }
};
}  // namespace solver::parsat
#endif
