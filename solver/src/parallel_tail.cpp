// parallel_tail.cpp - parallel worker only: the end of the team and the team archive
// (docs/TRATTO_SERIALE_INTERNO.md). Kept out of parallel.cpp so that the team's hot code is
// compiled in a translation unit of the same size as before (inlining limits are per unit).
#include "par_util.hpp"
#include "parallel.hpp"
#include "tratto.hpp"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <thread>
#include <time.h>

namespace solver {
namespace {
u64 nanos(clockid_t clock) {
    timespec t{};
    if (clock_gettime(clock, &t)) throw InternalError("clock_gettime failed");
    return u64(t.tv_sec) * 1000000000 + t.tv_nsec;
}
}  // namespace

// The archive record of a compact one: the witness key found again among the successors of k by
// its fingerprint (team_archive.hpp). If several siblings share the fingerprint, the first that is
// itself a witness of the same kind for X = goal: NON_PERDE: archived NON_PERDE, or a terminal that
// does not lose for X; PERDE: archived PERDE with a smaller rank, or a terminal certainly lost
// for X (the PERDE strategy then stays acyclic, ranks decrease along it). Any such sibling is a
// valid witness of the record. `team` and `arch` are where archived children are looked up.
ArchRec expand_record(Instance& view, const Key& k, const CompactArchive::Record& r,
                      const Session::TeamArchive* team, const Archive* arch, int goal) {
    ArchRec a;
    a.np = r.np;
    a.scelta = r.scelta;
    a.rank = r.rank;
    if (!r.scelta) return a;
    thread_local std::vector<Key> F;
    view.successors(k, F);
    const Key* candidates[8];
    unsigned n = 0;
    for (const Key& c : F)
        if ((CompactArchive::fingerprint(key_hash(c)) & r.witness_mask()) == r.witness && n < 8) candidates[n++] = &c;
    if (!n) throw InternalError("no successor with the archived witness fingerprint in " + view.text(k));
    a.witness = *candidates[0];
    if (n == 1) return a;
    auto qualifies = [&](const Key& c) {
        const u64 h = key_hash(c);
        if (arch)
            if (const ArchRec* x = arch->get(c, h)) return r.np ? x->np : (!x->np && x->rank < std::int64_t(r.rank));
        CompactArchive::Record x;
        if (team && team->shards[ParallelTeam::shard_of(*team->tt, h)].get(c, h, x))
            return r.np ? x.np : (!x.np && x.rank < r.rank);
        const Classification cl = view.classify(c);
        const int side = view.side(c);
        if (cl.kind == ClassKind::SenzaMosse) return r.np ? side != goal : side == goal;
        if (cl.kind == ClassKind::Foglia) return r.np ? non_perde(side, cl.value, goal) : (cl.cert && perde(side, cl.value, goal));
        return false;
    };
    for (unsigned i = 0; i < n; ++i)
        if (qualifies(*candidates[i])) {
            a.witness = *candidates[i];
            break;
        }
    return a;
}

bool Session::TeamArchive::get(const Key& k, u64 h, ArchRec& out, Instance& view, const Archive* arch,
                               int goal) const {
    CompactArchive::Record r;
    if (!shards[ParallelTeam::shard_of(*tt, h)].get(k, h, r)) return false;
    out = expand_record(view, k, r, this, arch, goal);
    return true;
}

void ParallelTeam::finish(bool keep_shards) {
    // No live paths. The original extractor and fixed-point closure see the
    // same immutable witnesses as the search and the same fixed table.
    TRATTO("squadra_fine");
#ifdef SOLVER_PAR_PROFILE
    if (const char* path = std::getenv("DAMA_SERA_DUMP")) dump_archive(path);
#endif
    PAR_PROF_PHASE("merge_start");
    const u64 merge_start = nanos(CLOCK_MONOTONIC);
    // The shards become the session's team archive. When the team ends with a proof they stay
    // as they are: the extraction reads them in place, and only a consumer that needs the whole
    // archive in arch (serial extraction, closure, children certificates, ...) merges them
    // (Session::merge_team_archive). Otherwise, or with the lab-2 dump, they are merged now.
    auto kept = std::make_unique<Session::TeamArchive>();
    kept->tt = &main_.tt;
    kept->shards = std::vector<CompactArchive>(shard_count);
    for (unsigned s = 0; s < shard_count; ++s) kept->shards[s].swap(shards_[s].archive);
    const unsigned threads = std::max(1u, main_.cfg.threads);
    std::atomic<unsigned> next{0};
    std::vector<std::array<u64, 2>> counted(threads, {0, 0});  // np, pe
    par::run(threads, [&](unsigned t) {
        for (unsigned s; (s = next.fetch_add(1, std::memory_order_relaxed)) < shard_count;)
            kept->shards[s].for_each([&](const Key&, const CompactArchive::Record& r) { ++counted[t][r.np ? 0 : 1]; });
    });
    for (const auto& c : counted) main_.st.archivio_np += c[0], main_.st.archivio_pe += c[1];
    main_.team_archive = std::move(kept);
    if (!keep_shards || !main_.cfg.lab2.dump.empty()) main_.merge_team_archive();
    merge_ns_ = nanos(CLOCK_MONOTONIC) - merge_start;
    TRATTO("fusione");
    PAR_PROF_PHASE("merge_end");
    main_.exp_used_ = spent_;
    main_.track_ = std::move(workers_.front()->search->track_);
    // Fold relief contexts after joining. Their CPU is already included in
    // the corresponding physical worker's elapsed thread CPU.
    const size_t physical = workers_.size();
    for (size_t i = 0; i < physical; ++i) {
        if (!workers_[i]->relief) continue;
        workers_[i]->cpu_ns -= workers_[i]->relief->cpu_ns;
        workers_.push_back(std::move(workers_[i]->relief));
    }
    for (auto& w : workers_) {
        main_.st.espansioni += w->stats.espansioni;
        main_.st.prime_espansioni += w->stats.prime_espansioni;
        main_.st.riespansioni += w->stats.riespansioni;
        main_.st.letture_database += w->stats.letture_database;
        main_.st.ripetizioni += w->stats.ripetizioni;
        main_.st.attivazioni += w->stats.attivazioni;
        main_.st.iterazioni_mid += w->stats.iterazioni_mid;
        main_.st.classificazioni += w->stats.classificazioni;
        main_.st.tt_ricerche += w->stats.tt_ricerche;
        main_.st.tt_inserimenti += w->stats.tt_inserimenti;
        main_.st.tt_sostituzioni_aperte += w->stats.tt_sostituzioni_aperte;
        main_.st.tt_sostituzioni_terminali += w->stats.tt_sostituzioni_terminali;
        main_.st.tt_sostituzioni_copie += w->stats.tt_sostituzioni_copie;
        main_.st.profondita_max = std::max(main_.st.profondita_max, w->stats.profondita_max);
    }
}

// The team archive into arch, with the job's threads: every thread takes whole shards and
// inserts their records concurrently. A key lives in one shard only and arch holds no node
// yet (the session that owns it has not searched), so every record is absent and distinct
// (Archive::emplace_absent_concurrent). Otherwise the serial copy. The copy is bound by cache
// misses in the destination map: prefetch its home slot a few records ahead. The shards are freed
// only at the end: a witness shared by fingerprint between siblings is resolved by looking the
// siblings up in the team archive (expand_record), from any thread.
void Session::merge_team_archive() {
    if (!team_archive) return;
    TRATTO("fusione_inizio");
    auto& shards = team_archive->shards;
    std::size_t records = 0;
    for (const auto& part : shards) records += part.size();
    arch.reserve_more(records);
    const unsigned threads = arch.no_nodes() ? std::max(1u, cfg.threads) : 1;
    std::atomic<std::size_t> next{0};
    std::vector<u64> inserted(threads, 0);
    par::run(threads, [&](unsigned t) {
        // witness keys are generated back from the successors (team_archive.hpp): a view per thread
        auto view = inst.worker_view();
        constexpr std::size_t ahead = 16;
        std::pair<Key, ArchRec> ring[ahead];
        u64 hashes[ahead];
        auto insert = [&](std::size_t j) {
            const auto& [k, a] = ring[j];
            if (threads > 1) arch.emplace_absent_concurrent(k, hashes[j], a);
            else arch.emplace(k, a);
            ++inserted[t];
        };
        for (std::size_t s; (s = next.fetch_add(1, std::memory_order_relaxed)) < shards.size();) {
            auto& part = shards[s];
            std::size_t queued = 0;
            part.for_each([&](const Key& k, const CompactArchive::Record& r) {
                const u64 h = key_hash(k);
                arch.prefetch(h);
                if (queued >= ahead) insert(queued % ahead);
                ring[queued % ahead] = {k, expand_record(*view, k, r, team_archive.get(), nullptr, cfg.goal)};
                hashes[queued % ahead] = h;
                ++queued;
            });
            for (std::size_t i = queued > ahead ? queued - ahead : 0; i < queued; ++i) insert(i % ahead);
        }
    });
    if (threads > 1) {
        u64 n = 0;
        for (u64 c : inserted) n += c;
        arch.count_absent(n);
    }
    team_archive.reset();
    TRATTO("fusione_fine");
}

#ifdef SOLVER_PAR_PROFILE
namespace {
constexpr char kDumpMagic[8] = {'S', 'E', 'R', 'A', 'A', 'R', 'C', '1'};
using DumpItem = std::pair<Key, ArchRec>;
}
void ParallelTeam::dump_archive(const std::string& path) const {
    std::FILE* f = std::fopen(path.c_str(), "wb");
    if (!f) throw InternalError("DAMA_SERA_DUMP: cannot write " + path);
    std::vector<char> buffer(64 << 20);
    std::setvbuf(f, buffer.data(), _IOFBF, buffer.size());
    u64 total = 0;
    for (const auto& part : shards_) total += part.archive.size();
    bool ok = std::fwrite(kDumpMagic, 8, 1, f) == 1 && std::fwrite(&total, 8, 1, f) == 1;
    // shards in order, the records with their witness keys (expanded by a thread per shard)
    const unsigned threads = std::max(1u, main_.cfg.threads);
    for (unsigned first = 0; first < shard_count; first += threads) {
        const unsigned n = std::min(threads, shard_count - first);
        std::vector<std::vector<DumpItem>> items(n);
        par::run(n, [&](unsigned t) {
            auto view = main_.inst.worker_view();
            shards_[first + t].archive.for_each([&](const Key& k, const CompactArchive::Record& r) {
                items[t].emplace_back(k, expand_record(*view, k, r, nullptr, nullptr, main_.cfg.goal));
            });
        });
        for (const auto& v : items) ok = ok && (v.empty() || std::fwrite(v.data(), sizeof(DumpItem), v.size(), f) == v.size());
    }
    if (std::fclose(f) || !ok) throw InternalError("DAMA_SERA_DUMP: write error on " + path);
}
RootResult ParallelTeam::replay(Session& main, const Key& root, const std::string& path) {
    main.root_ = root;
    ParallelTeam team(main);
    std::FILE* f = std::fopen(path.c_str(), "rb");
    if (!f) throw InternalError("DAMA_SERA_REPLAY: cannot read " + path);
    char magic[8];
    u64 total = 0;
    if (std::fread(magic, 8, 1, f) != 1 || std::memcmp(magic, kDumpMagic, 8) || std::fread(&total, 8, 1, f) != 1)
        throw InternalError("DAMA_SERA_REPLAY: not an archive dump");
    std::vector<DumpItem> all(total);
    if (total && std::fread(all.data(), sizeof(DumpItem), total, f) != total)
        throw InternalError("DAMA_SERA_REPLAY: truncated dump");
    std::fclose(f);
    // The dump lists the shards in order, so a shard's records are contiguous: shards are filled
    // by several threads (load time only; not part of the measured tail).
    auto shard_of = [&](u64 i) { return team.shard(key_hash(all[i].first)); };
    std::vector<u64> start(shard_count + 1, total);
    for (unsigned s = 0; s < shard_count; ++s) {
        u64 lo = 0, hi = total;
        while (lo < hi) {
            const u64 mid = lo + (hi - lo) / 2;
            if (shard_of(mid) < s) lo = mid + 1;
            else hi = mid;
        }
        start[s] = lo;
    }
    std::atomic<unsigned> next{0};
    std::atomic<bool> disorder{false};
    std::vector<std::thread> pool;
    for (unsigned t = 0; t < std::max(1u, main.cfg.threads); ++t)
        pool.emplace_back([&] {
            for (unsigned s; (s = next.fetch_add(1)) < shard_count;) {
                // reserve first: keys in the slot order of a map with the same home function
                // pile up in long probe runs while a map grows
                team.shards_[s].archive.reserve(start[s + 1] - start[s]);
                for (u64 i = start[s]; i < start[s + 1]; ++i) {
                    const auto& [k, a] = all[i];
                    const u64 h = key_hash(k);
                    if (team.shard(h) != s) { disorder = true; continue; }
                    CompactArchive::Record r;
                    r.np = a.np;
                    r.scelta = a.scelta;
                    r.witness = a.scelta ? CompactArchive::fingerprint(key_hash(a.witness)) & r.witness_mask() : 0;
                    r.rank = std::uint32_t(a.rank);
                    team.shards_[s].archive.emplace_new(k, h, r);
                }
            }
        });
    for (auto& th : pool) th.join();
    if (disorder) throw InternalError("DAMA_SERA_REPLAY: dump not in shard order");
    std::vector<DumpItem>().swap(all);
    team.archive_size_ = total;
    const u64 h = key_hash(root);
    CompactArchive::Record r;
    if (!team.shards_[team.shard(h)].archive.get(root, h, r))
        throw InternalError("DAMA_SERA_REPLAY: the root is not in the dump");
    RootResult result;
    result.esito = r.np ? Esito::NonPerde : Esito::Perde;
    PAR_PROF_PHASE("replay_loaded");
    team.finish(true);
    team.write_samples();
    return result;
}
#endif
}  // namespace solver
