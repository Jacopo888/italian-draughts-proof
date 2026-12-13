#include "selfcheck.hpp"

#include "rules_hash.hpp"

#include <algorithm>
#include <unordered_map>
#ifdef SOLVER_PARALLEL
#include "par_util.hpp"

#include <atomic>
#include <cstdlib>
#include <memory>
#include <mutex>
#include <thread>
#endif

namespace solver {

#ifdef SOLVER_PARALLEL
namespace {
// Local conditions of one record (CERTIFICATE_SPEC 2.2, 2.3): the body of the serial loop
// below, for the parallel worker's multi-threaded self-check. "" when they hold.
// index_of(k): position of the record of k, or SIZE_MAX. The position text of the messages is
// built only for a failure (same messages as the serial loop).
template <class Covered, class IndexOf>
std::string check_record(const Certificate& c, const CertRecord& r, Instance& inst, bool np, int goal, int choice_side,
                         const Covered& covered, const IndexOf& index_of, std::vector<Key>& F) {
    auto where = [&] { return " in " + inst.text(r.key); };
    const int side = inst.side(r.key);
    inst.successors(r.key, F);
    auto rank_ok = [&](const Key& s) {
        if (np) return true;
        const std::size_t j = index_of(s);
        return j == SIZE_MAX || c.records[j].rank < r.rank;
    };
    switch (r.genre) {
        case Genre::Scelta:
            if (side != choice_side) return "scelta sul nodo del giocatore sbagliato" + where();
            if (F.empty()) return (np ? "X senza mosse in NON_PERDE" : "Y senza mosse in PERDE") + where();
            if (std::find(F.begin(), F.end(), r.witness) == F.end()) return "testimone illegale" + where();
            if (!covered(r.witness)) return "testimone non coperto" + where();
            if (!rank_ok(r.witness)) return "rango non decrescente sul testimone" + where();
            break;
        case Genre::Tutte:
            if (side == choice_side) return "tutte sul nodo del giocatore sbagliato" + where();
            for (const Key& s : F) {
                if (!covered(s)) return "successore non coperto " + inst.text(s) + where();
                if (!rank_ok(s)) return "rango non decrescente verso " + inst.text(s) + where();
            }
            break;
        case Genre::Foglia: {
            if (c.db.kind == DbKind::Nessuno) return "foglia senza database" + where();
            if (F.empty()) {
                if (np && side == goal) return "X senza mosse in NON_PERDE (foglia)" + where();
                if (!np && side != goal) return "Y senza mosse in PERDE (foglia)" + where();
                break;
            }
            Classification cl = inst.classify(r.key);
            if (cl.kind != ClassKind::Foglia) return "foglia fuori dominio (" + class_text(cl) + ")" + where();
            if (np && !non_perde(side, cl.value, goal)) return "foglia NON_PERDE con etichetta falsa" + where();
            if (!np && !perde(side, cl.value, goal)) return "foglia PERDE con etichetta falsa" + where();
            if (!np && !cl.cert) return "foglia PERDE con sconfitta non certificata" + where();
            break;
        }
    }
    return "";
}

// Open-addressing index key -> record position of a certificate whose keys are pairwise distinct
// (a binary certificate that passed read_binary: strictly increasing keys). Built by several
// threads at once: a slot holds position + 1 and is claimed by a compare-and-swap; the keys are
// read from the immutable record array, so a claimed slot is always comparable.
class RecordIndex {
public:
    static constexpr std::size_t npos = SIZE_MAX;
    RecordIndex(const std::vector<CertRecord>& recs, unsigned threads) : recs_(recs) {
        std::size_t cap = 16;
        while (cap < recs.size() + recs.size() / 2 + 1) cap *= 2;  // load <= 2/3
        mask_ = cap - 1;
        slots_.reset(static_cast<std::uint64_t*>(std::calloc(cap, sizeof(std::uint64_t))));
        if (!slots_) throw std::bad_alloc();
        const std::size_t n = recs.size();
        par::run(threads, [&](unsigned t) {
            for (std::size_t i = n * t / threads, e = n * (t + 1) / threads; i < e; ++i) {
                for (std::size_t j = key_hash(recs[i].key) & mask_;; j = (j + 1) & mask_) {
                    std::uint64_t empty = 0;
                    if (__atomic_compare_exchange_n(&slots_[j], &empty, i + 1, false, __ATOMIC_RELAXED, __ATOMIC_RELAXED))
                        break;
                }
            }
        });
    }
    std::size_t find(const Key& k) const {
        for (std::size_t j = key_hash(k) & mask_;; j = (j + 1) & mask_) {
            const std::uint64_t v = slots_[j];
            if (!v) return npos;
            if (recs_[v - 1].key == k) return v - 1;
        }
    }

private:
    struct Free { void operator()(void* p) const { std::free(p); } };
    const std::vector<CertRecord>& recs_;
    std::unique_ptr<std::uint64_t[], Free> slots_;
    std::size_t mask_ = 0;
};

// The self-check of a binary certificate with the job's threads (docs/worklog/SERIAL_TAIL.md):
// the checks of the serial self_check in the same order, with the same first failure. The file
// hash, read_binary's last check, is computed on its own thread during all the others: when it
// fails, that is the answer, as in the serial order where it comes before everything else.
// known_file_hash: -1 = compute it here; 0 / 1 = already computed over these same bytes by the
// reader that re-read the file (self_check_binary_reread).
std::string self_check_binary_parallel(const std::string& bytes, Instance& inst, const Lemmas* lemmas, bool np,
                                       int goal, const Key& root, u64& records_checked, unsigned threads,
                                       int known_file_hash = -1) {
    records_checked = 0;
    bool file_ok = known_file_hash == 1;
    std::thread hasher;
    if (known_file_hash < 0) hasher = std::thread([&] { file_ok = binary_file_hash_ok(bytes); });
    struct Join {
        std::thread& t;
        ~Join() { if (t.joinable()) t.join(); }
    } join{hasher};
    Certificate c;
    std::string err;
    if (!read_binary_body(bytes, c, err, threads)) return "lettura: " + err;
    auto answer = [&](std::string e) {
        if (hasher.joinable()) hasher.join();
        if (!file_ok) {
            records_checked = 0;
            return std::string("lettura: impronta del file");
        }
        return e;
    };
    // 1. header
    if (c.np != np) return answer("intestazione: tipo diverso dalla richiesta");
    if (c.goal != goal) return answer("intestazione: obiettivo diverso dalla richiesta");
    if (!(c.root == root)) return answer("intestazione: radice diversa dalla richiesta");
    if (!inst.abstract() && c.rules_hex != kRulesHashHex) return answer("intestazione: impronta delle regole");
    bool foglia = std::any_of(c.records.begin(), c.records.end(), [](const CertRecord& r) { return r.genre == Genre::Foglia; });
    const DbIdentity id = inst.db_identity();
    if (foglia) {
        if (c.db.kind != id.kind || c.db.hash_hex != id.hash_hex || c.db.kind == DbKind::Nessuno)
            return answer("intestazione: database dichiarato diverso da quello aperto, con record foglia");
    } else if (c.db.kind != DbKind::Nessuno) {
        return answer("intestazione: database dichiarato senza record foglia (attesa 'nessuno', S13)");
    }
    for (std::size_t i = 0; i < c.refs.size(); ++i)
        for (std::size_t j = i + 1; j < c.refs.size(); ++j)
            if (c.refs[i].hash == c.refs[j].hash) return answer("riferimenti ripetuti");
    // 2. duplicates, root: the record keys are strictly increasing (read_binary), so none repeats
    const RecordIndex rec(c.records, threads);
    std::unordered_map<Key, std::size_t, KeyHash> ex;
    for (std::size_t i = 0; i < c.exits.size(); ++i) {
        if (rec.find(c.exits[i].key) != RecordIndex::npos || !ex.emplace(c.exits[i].key, i).second)
            return answer("uscita ripetuta: " + inst.text(c.exits[i].key));
    }
    if (rec.find(c.root) == RecordIndex::npos) return answer("radice senza record");
    // 3. local conditions: chunks taken in increasing order; the failure of the lowest record
    // index wins, as in the serial loop (chunks past a known failure are skipped)
    const int choice_side = np ? goal : 1 - goal;
    auto covered = [&](const Key& k) { return rec.find(k) != RecordIndex::npos || ex.count(k); };
    auto index_of = [&](const Key& k) { return rec.find(k); };
    const std::size_t n = c.records.size();
    constexpr std::size_t chunk = 4096;
    std::atomic<std::size_t> next{0}, first{n};
    std::mutex m;
    std::string first_error;
    par::run(threads, [&](unsigned) {
        auto view = inst.worker_view();
        std::vector<Key> F;
        for (std::size_t b; (b = next.fetch_add(chunk, std::memory_order_relaxed)) < n;) {
            if (b >= first.load(std::memory_order_relaxed)) break;
            for (std::size_t i = b, e = std::min(n, b + chunk); i < e; ++i) {
                std::string e2 = check_record(c, c.records[i], *view, np, goal, choice_side, covered, index_of, F);
                if (e2.empty()) continue;
                std::lock_guard lock(m);
                if (i < first.load(std::memory_order_relaxed)) {
                    first.store(i, std::memory_order_relaxed);
                    first_error = std::move(e2);
                }
                break;
            }
        }
    });
    if (first.load() < n) {
        records_checked = first.load() + 1;
        return answer(first_error);
    }
    records_checked = n;
    // 4. exits cite lemmas of the lemma file
    for (const auto& e : c.exits) {
        if (e.ref >= c.refs.size()) return answer("uscita con riferimento inesistente");
        const CertRef& rf = c.refs[e.ref];
        if (np ? !((rf.np && rf.goal == goal) || (!rf.np && rf.goal != goal)) : !(!rf.np && rf.goal == goal))
            return answer("riferimento incompatibile (4.2) per l'uscita " + inst.text(e.key));
        LemmaUse u;
        const Lemma* l = (lemmas && !lemmas->empty()) ? lemmas->usable(e.key, goal, u) : nullptr;
        if (!l) return answer("uscita senza lemma: " + inst.text(e.key));
        if (l->cert_hash != to_hex(rf.hash) || l->cert_np != rf.np || l->cert_goal != rf.goal)
            return answer("uscita che non corrisponde al lemma: " + inst.text(e.key));
    }
    return answer("");
}
}  // namespace

std::string self_check_binary_reread(const std::string& bytes, bool file_hash_ok, Instance& inst, const Lemmas* lemmas,
                                     bool np, int goal, const Key& root, u64& records_checked, unsigned threads) {
    return self_check_binary_parallel(bytes, inst, lemmas, np, goal, root, records_checked, threads, file_hash_ok ? 1 : 0);
}
#endif

std::string self_check(const std::string& bytes, bool binary, Instance& inst, const Lemmas* lemmas, bool np, int goal,
                       const Key& root, u64& records_checked
#ifdef SOLVER_PARALLEL
                       , unsigned threads
#endif
                       ) {
    Certificate c;
    std::string err;
    records_checked = 0;
#ifdef SOLVER_PARALLEL
    if (binary && threads > 1)
        return self_check_binary_parallel(bytes, inst, lemmas, np, goal, root, records_checked, threads);
#endif
    bool ok = binary ? read_binary(bytes, c, err) : read_text(bytes, inst, c, err);
    if (!ok) return "lettura: " + err;
    // 1. header
    if (c.np != np) return "intestazione: tipo diverso dalla richiesta";
    if (c.goal != goal) return "intestazione: obiettivo diverso dalla richiesta";
    if (!(c.root == root)) return "intestazione: radice diversa dalla richiesta";
    if (!inst.abstract() && c.rules_hex != kRulesHashHex) return "intestazione: impronta delle regole";
    bool foglia = std::any_of(c.records.begin(), c.records.end(), [](const CertRecord& r) { return r.genre == Genre::Foglia; });
    const DbIdentity id = inst.db_identity();
    if (foglia) {
        if (c.db.kind != id.kind || c.db.hash_hex != id.hash_hex || c.db.kind == DbKind::Nessuno)
            return "intestazione: database dichiarato diverso da quello aperto, con record foglia";
    } else if (c.db.kind != DbKind::Nessuno) {
        return "intestazione: database dichiarato senza record foglia (attesa 'nessuno', S13)";
    }
    for (std::size_t i = 0; i < c.refs.size(); ++i)
        for (std::size_t j = i + 1; j < c.refs.size(); ++j)
            if (c.refs[i].hash == c.refs[j].hash) return "riferimenti ripetuti";
    // 2. duplicates, root
    std::unordered_map<Key, std::size_t, KeyHash> rec, ex;
    for (std::size_t i = 0; i < c.records.size(); ++i)
        if (!rec.emplace(c.records[i].key, i).second) return "chiave ripetuta: " + inst.text(c.records[i].key);
    for (std::size_t i = 0; i < c.exits.size(); ++i) {
        if (rec.count(c.exits[i].key) || !ex.emplace(c.exits[i].key, i).second)
            return "uscita ripetuta: " + inst.text(c.exits[i].key);
    }
    if (!rec.count(c.root)) return "radice senza record";
    // 3. local conditions (CERTIFICATE_SPEC 2.2, 2.3)
    const int choice_side = np ? goal : 1 - goal;
    auto covered = [&](const Key& k) { return rec.count(k) || ex.count(k); };
    std::vector<Key> F;
#ifdef SOLVER_PARALLEL
    // Same checks, records split into contiguous ranges; the reported failure is the
    // one of the lowest record index, as in the serial loop.
    if (threads > 1 && c.records.size() >= 100000) {
        auto index_of = [&](const Key& k) {
            auto it = rec.find(k);
            return it == rec.end() ? SIZE_MAX : it->second;
        };
        const std::size_t n = c.records.size();
        std::vector<std::size_t> first(threads, n);
        std::vector<std::string> error(threads);
        std::vector<std::thread> pool;
        for (unsigned t = 0; t < threads; ++t) {
            pool.emplace_back([&, t] {
                auto view = inst.worker_view();
                std::vector<Key> G;
                for (std::size_t i = n * t / threads, end = n * (t + 1) / threads; i < end; ++i) {
                    std::string e = check_record(c, c.records[i], *view, np, goal, choice_side, covered, index_of, G);
                    if (!e.empty()) { first[t] = i; error[t] = std::move(e); return; }
                }
            });
        }
        for (auto& th : pool) th.join();
        for (unsigned t = 0; t < threads; ++t) {
            if (first[t] < n) { records_checked = first[t] + 1; return error[t]; }
        }
        records_checked = n;
    } else
#endif
    for (const auto& r : c.records) {
        ++records_checked;
        const std::string where = " in " + inst.text(r.key);
        const int side = inst.side(r.key);
        inst.successors(r.key, F);
        auto rank_ok = [&](const Key& s) {
            if (np) return true;
            auto it = rec.find(s);
            return it == rec.end() || c.records[it->second].rank < r.rank;
        };
        switch (r.genre) {
            case Genre::Scelta:
                if (side != choice_side) return "scelta sul nodo del giocatore sbagliato" + where;
                if (F.empty()) return (np ? "X senza mosse in NON_PERDE" : "Y senza mosse in PERDE") + where;
                if (std::find(F.begin(), F.end(), r.witness) == F.end()) return "testimone illegale" + where;
                if (!covered(r.witness)) return "testimone non coperto" + where;
                if (!rank_ok(r.witness)) return "rango non decrescente sul testimone" + where;
                break;
            case Genre::Tutte:
                if (side == choice_side) return "tutte sul nodo del giocatore sbagliato" + where;
                for (const Key& s : F) {
                    if (!covered(s)) return "successore non coperto " + inst.text(s) + where;
                    if (!rank_ok(s)) return "rango non decrescente verso " + inst.text(s) + where;
                }
                break;
            case Genre::Foglia: {
                if (c.db.kind == DbKind::Nessuno) return "foglia senza database" + where;
                if (F.empty()) {
                    if (np && side == goal) return "X senza mosse in NON_PERDE (foglia)" + where;
                    if (!np && side != goal) return "Y senza mosse in PERDE (foglia)" + where;
                    break;
                }
                Classification cl = inst.classify(r.key);
                if (cl.kind != ClassKind::Foglia) return "foglia fuori dominio (" + class_text(cl) + ")" + where;
                if (np && !non_perde(side, cl.value, goal)) return "foglia NON_PERDE con etichetta falsa" + where;
                if (!np && !perde(side, cl.value, goal)) return "foglia PERDE con etichetta falsa" + where;
                if (!np && !cl.cert) return "foglia PERDE con sconfitta non certificata" + where;
                break;
            }
        }
    }
    // 4. exits cite lemmas of the lemma file
    for (const auto& e : c.exits) {
        if (e.ref >= c.refs.size()) return "uscita con riferimento inesistente";
        const CertRef& rf = c.refs[e.ref];
        if (np ? !((rf.np && rf.goal == goal) || (!rf.np && rf.goal != goal)) : !(!rf.np && rf.goal == goal))
            return "riferimento incompatibile (4.2) per l'uscita " + inst.text(e.key);
        LemmaUse u;
        const Lemma* l = (lemmas && !lemmas->empty()) ? lemmas->usable(e.key, goal, u) : nullptr;
        if (!l) return "uscita senza lemma: " + inst.text(e.key);
        if (l->cert_hash != to_hex(rf.hash) || l->cert_np != rf.np || l->cert_goal != rf.goal)
            return "uscita che non corrisponde al lemma: " + inst.text(e.key);
    }
    return "";
}

}  // namespace solver
