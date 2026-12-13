// extract.cpp - certificate extraction (SOLVER 6.4-6.6), missing pieces,
// per-child data (2.6), indizio report.
#include "search.hpp"

#include <algorithm>
#include <random>
#include <sstream>

#include "rules_hash.hpp"
#ifdef SOLVER_PARALLEL
#include "par_util.hpp"

#include <atomic>
#include <barrier>
#include <memory>
#include <mutex>
#endif

namespace solver {

std::string executable_hash();  // output.cpp

#ifdef SOLVER_PARALLEL
namespace {
// Keys already queued by the parallel extraction: 4096 stripes, each a map under its own
// mutex. The stripe comes from hash bits that FlatMap uses neither for the home slot (top
// bits) nor for the control tag (bits 0-6).
class KeySet {
public:
    bool insert(const Key& k, u64 h) {
        Stripe& s = stripes_[(h >> 7) & (kStripes - 1)];
        std::lock_guard lock(s.m);
        return s.keys.emplace(k, h, 0).second;
    }

private:
    static constexpr std::size_t kStripes = 4096;
    struct alignas(64) Stripe {
        std::mutex m;
        FlatMap<std::uint8_t> keys;
    };
    std::unique_ptr<Stripe[]> stripes_{new Stripe[kStripes]};
};

// NON_PERDE extraction (6.4) with the job's threads (docs/worklog/SERIAL_TAIL.md): the
// breadth-first visit of extract_np one level at a time, every node of a level handled by
// whichever thread takes it, with the same decision as extract_np (classification first,
// then the archive record). Each reachable node is handled once, so the records are those of
// extract_np; the caller puts them in key order. Returns false, with nothing changed, as soon
// as a node is neither terminal nor a NON_PERDE archive record (or X has no move): then the
// serial extractor runs and decides (supplementary search, failure or internal error).
// Lemmas and the naive test mode are left to the serial extractor (the caller checks).
bool extract_np_parallel(Session& s, const Key& r, Certificate& c, unsigned threads) {
    const int x = s.cfg.goal;
    struct alignas(64) Local {
        std::unique_ptr<Instance> view;
        Stats st;  // the instance's counters (classifications, database reads)
        std::vector<CertRecord> records;
        std::vector<Key> next, F;
        u64 tutte = 0, foglia = 0, scelta = 0;
    };
    std::vector<Local> local(threads);
    for (auto& l : local) {
        l.view = s.inst.worker_view();
        l.view->set_stats(&l.st);
    }
    KeySet queued;
    queued.insert(r, key_hash(r));
    local[0].next.push_back(r);
    // A level is the concatenation of the threads' `next` vectors of the previous level, cut
    // into chunks; thread 0 lays the chunks out between two barriers.
    struct Chunk { unsigned owner; std::size_t begin, end; };
    std::vector<Chunk> chunks;
    std::vector<std::vector<Key>> level(threads);
    std::atomic<std::size_t> cursor{0};
    std::atomic<bool> fail{false};
    std::barrier<> sync{std::ptrdiff_t(threads)};
    auto handle = [&](Local& me, const Key& q) {
        auto push = [&](const Key& k) {
            if (queued.insert(k, key_hash(k))) me.next.push_back(k);
        };
        const Classification cl = me.view->classify(q);
        const int side = me.view->side(q);
        if (cl.kind == ClassKind::SenzaMosse) {
            if (side == x) return false;  // the serial extractor reports it
            me.records.push_back(CertRecord{Genre::Tutte, q, Key{}, 0});
            ++me.tutte;
            return true;
        }
        if (cl.kind == ClassKind::Foglia && non_perde(side, cl.value, x)) {
            me.records.push_back(CertRecord{Genre::Foglia, q, Key{}, 0});
            ++me.foglia;
            return true;
        }
        ArchRec a;  // read-only from every thread (arch or team archive)
        if (!s.archived(q, a, *me.view) || !a.np) return false;
        if (a.scelta) {
            me.records.push_back(CertRecord{Genre::Scelta, q, a.witness, 0});
            ++me.scelta;
            push(a.witness);
        } else {
            me.records.push_back(CertRecord{Genre::Tutte, q, Key{}, 0});
            ++me.tutte;
            me.view->successors(q, me.F);
            for (const Key& k : me.F) push(k);
        }
        return true;
    };
    par::run(threads, [&](unsigned t) {
        Local& me = local[t];
        for (;;) {
            sync.arrive_and_wait();  // every `next` of the previous level is complete
            if (t == 0) {
                chunks.clear();
                for (unsigned o = 0; o < threads; ++o) {
                    level[o].swap(local[o].next);
                    local[o].next.clear();
                    for (std::size_t b = 0; b < level[o].size(); b += 256)
                        chunks.push_back({o, b, std::min(level[o].size(), b + 256)});
                }
                cursor.store(0, std::memory_order_relaxed);
            }
            sync.arrive_and_wait();
            if (chunks.empty() || fail.load(std::memory_order_relaxed)) return;
            for (std::size_t i; (i = cursor.fetch_add(1, std::memory_order_relaxed)) < chunks.size();) {
                const Chunk& ch = chunks[i];
                for (std::size_t j = ch.begin; j < ch.end; ++j)
                    if (!handle(me, level[ch.owner][j])) {
                        fail.store(true, std::memory_order_relaxed);
                        break;
                    }
                if (fail.load(std::memory_order_relaxed)) break;
            }
        }
    });
    if (fail) return false;
    std::size_t total = 0;
    for (const auto& l : local) total += l.records.size();
    c.records.reserve(total);
    for (auto& l : local) {
        c.records.insert(c.records.end(), l.records.begin(), l.records.end());
        s.st.estrazione_tutte += l.tutte;
        s.st.estrazione_foglia += l.foglia;
        s.st.estrazione_scelta += l.scelta;
#define SERA_ADD(f) s.st.f += l.st.f;
        SERA_ADD(classificazioni) SERA_ADD(letture_database) SERA_ADD(letture_V) SERA_ADD(letture_P)
        SERA_ADD(letture_S) SERA_ADD(letture_sconosciuto) SERA_ADD(copertura_non_coperta)
        SERA_ADD(copertura_non_memorizzata) SERA_ADD(tempo_letture_database_stima)
#undef SERA_ADD
    }
    return true;
}
}  // namespace
#endif

std::uint32_t Session::ref_index(Certificate& c, const Lemma& l) {
    std::array<std::uint8_t, 32> h{};
    from_hex(l.cert_hash, h.data(), 32);
    Key root;
    inst.parse(l.cert_root, root, true);
    for (std::size_t i = 0; i < c.refs.size(); ++i)
        if (c.refs[i].hash == h) return std::uint32_t(i);
    CertRef r;
    r.hash = h;
    r.np = l.cert_np;
    r.goal = l.cert_goal;
    r.root = root;
    c.refs.push_back(r);
    ++st.estrazione_rif;
    return std::uint32_t(c.refs.size() - 1);
}

// MANCANTE(q): supplementary RICERCA(q) in the same session (6.6).
// Returns 1 NON_PERDE, 0 PERDE, -1 anything else.
int Session::supplementary(const Key& q) {
    if (cfg.estrazione_ingenua) return -1;
    if (supp_done_ >= cfg.max_ricerche_supplementari) return -1;
    ++supp_done_;
    ++st.ricerche_supplementari;
    begin_extraction_budget();
    RootResult res;
    try {
        res = search_root(q);
    } catch (Interrupt&) {
        return -1;
    }
    if (res.esito == Esito::NonPerde) return 1;
    if (res.esito == Esito::Perde) return 0;
    return -1;
}

bool Session::extract_np(const Key& r, Certificate& c, std::string& why) {
    std::deque<Key> queue{r};
    std::unordered_set<Key, KeyHash> emitted, exited;
    std::vector<Key> F;
    const int x = cfg.goal;
    while (!queue.empty()) {
        Key q = queue.front();
        queue.pop_front();
        if (emitted.count(q) || exited.count(q)) continue;
        if (!(q == r) && lemmas && !lemmas->empty()) {
            LemmaUse u;
            const Lemma* l = lemmas->usable(q, x, u);
            if (l && u == LemmaUse::Proves) {
                c.exits.push_back(CertExit{q, ref_index(c, *l)});
                exited.insert(q);
                ++st.estrazione_uscite;
                continue;
            }
        }
        Classification cl = inst.classify(q);
        const int side = inst.side(q);
        if (cl.kind == ClassKind::SenzaMosse) {
            if (side == x) throw InternalError("estrazione NON_PERDE: X senza mosse in " + inst.text(q));
            c.records.push_back(CertRecord{Genre::Tutte, q, Key{}, 0});
            emitted.insert(q);
            ++st.estrazione_tutte;
            continue;
        }
        if (cl.kind == ClassKind::Foglia && non_perde(side, cl.value, x)) {
            c.records.push_back(CertRecord{Genre::Foglia, q, Key{}, 0});
            emitted.insert(q);
            ++st.estrazione_foglia;
            continue;
        }
        auto it = arch.find(q);
        if (it != arch.end() && it->second.np) {
            emitted.insert(q);
            if (it->second.scelta) {
                c.records.push_back(CertRecord{Genre::Scelta, q, it->second.witness, 0});
                ++st.estrazione_scelta;
                queue.push_back(it->second.witness);
            } else {
                c.records.push_back(CertRecord{Genre::Tutte, q, Key{}, 0});
                ++st.estrazione_tutte;
                inst.successors(q, F);
                for (const Key& s : F) queue.push_back(s);
            }
            continue;
        }
        ++st.pezzi_mancanti;
        if (cfg.estrazione_ingenua) {
            emitted.insert(q);  // emit nothing: what a naive extractor would write
            continue;
        }
        if (it != arch.end() && !it->second.np) throw InternalError("incoerenza interna: nodo PERDE in una prova NON_PERDE: " + inst.text(q));
        int s = supplementary(q);
        if (s == 1 && arch.count(q) && arch.at(q).np) {
            queue.push_front(q);
            continue;
        }
        if (s == 0) throw InternalError("incoerenza interna: ricerca supplementare PERDE per un nodo della prova NON_PERDE " + inst.text(q));
        why = "estrazione_fallita";
        return false;
    }
    return true;
}

bool Session::extract_pe(const Key& r, Certificate& c, std::string& why, bool& cycle) {
    cycle = false;
    std::deque<Key> queue{r};
    std::unordered_map<Key, std::size_t, KeyHash> rec_of;  // key -> record index
    std::unordered_set<Key, KeyHash> exited;
    std::vector<Key> F;
    const int x = cfg.goal;
    // children lists of the collected records (for the heights)
    std::vector<std::vector<Key>> kids;
    while (!queue.empty()) {
        Key q = queue.front();
        queue.pop_front();
        if (rec_of.count(q) || exited.count(q)) continue;
        if (!(q == r) && lemmas && !lemmas->empty()) {
            LemmaUse u;
            const Lemma* l = lemmas->usable(q, x, u);
            if (l && u == LemmaUse::RefutesX) {
                c.exits.push_back(CertExit{q, ref_index(c, *l)});
                exited.insert(q);
                ++st.estrazione_uscite;
                continue;
            }
        }
        Classification cl = inst.classify(q);
        const int side = inst.side(q);
        if (cl.kind == ClassKind::SenzaMosse) {
            if (side != x) throw InternalError("estrazione PERDE: Y senza mosse in " + inst.text(q));
            rec_of[q] = c.records.size();
            c.records.push_back(CertRecord{Genre::Tutte, q, Key{}, 0});
            kids.emplace_back();
            ++st.estrazione_tutte;
            continue;
        }
        if (cl.kind == ClassKind::Foglia && cl.cert && perde(side, cl.value, x)) {
            rec_of[q] = c.records.size();
            c.records.push_back(CertRecord{Genre::Foglia, q, Key{}, 0});
            kids.emplace_back();
            ++st.estrazione_foglia;
            continue;
        }
#ifdef SOLVER_PARALLEL
        // the team archive is read in place (not merged unless a supplementary search is needed)
        ArchRec found;
        const bool in_archive = archived(q, found, inst);
        if (in_archive && !found.np) {
            rec_of[q] = c.records.size();
            if (found.scelta) {
                c.records.push_back(CertRecord{Genre::Scelta, q, found.witness, 0});
                kids.push_back({found.witness});
                ++st.estrazione_scelta;
                queue.push_back(found.witness);
            } else {
#else
        auto it = arch.find(q);
        if (it != arch.end() && !it->second.np) {
            rec_of[q] = c.records.size();
            if (it->second.scelta) {
                c.records.push_back(CertRecord{Genre::Scelta, q, it->second.witness, 0});
                kids.push_back({it->second.witness});
                ++st.estrazione_scelta;
                queue.push_back(it->second.witness);
            } else {
#endif
                c.records.push_back(CertRecord{Genre::Tutte, q, Key{}, 0});
                ++st.estrazione_tutte;
                inst.successors(q, F);
                kids.push_back(F);
                for (const Key& s : F) queue.push_back(s);
            }
            continue;
        }
        ++st.pezzi_mancanti;
        if (cfg.estrazione_ingenua) {
            exited.insert(q);
            continue;
        }
#ifdef SOLVER_PARALLEL
        if (in_archive && found.np) throw InternalError("incoerenza interna: nodo NON_PERDE in una prova PERDE: " + inst.text(q));
        merge_team_archive();  // the supplementary search reads and writes arch
#else
        if (it != arch.end() && it->second.np) throw InternalError("incoerenza interna: nodo NON_PERDE in una prova PERDE: " + inst.text(q));
#endif
        int s = supplementary(q);
        if (s == 0 && arch.count(q) && !arch.at(q).np) {
            queue.push_front(q);
            continue;
        }
        if (s == 1) throw InternalError("incoerenza interna: ricerca supplementare NON_PERDE per un nodo della prova PERDE " + inst.text(q));
        why = "estrazione_fallita";
        return false;
    }
    // heights (6.5 step 2), iterative DFS; a cycle -> RICOSTRUZIONE_PE
    const std::size_t n = c.records.size();
    std::vector<std::int64_t> h(n, -2);
    std::vector<std::uint8_t> color(n, 0);  // 0 white, 1 grey, 2 black
    for (std::size_t s0 = 0; s0 < n; ++s0) {
        if (color[s0]) continue;
        std::vector<std::pair<std::size_t, std::size_t>> stack{{s0, 0}};
        color[s0] = 1;
        while (!stack.empty()) {
            auto& [u, i] = stack.back();
            if (i < kids[u].size()) {
                const Key& k = kids[u][i++];
                auto it = rec_of.find(k);
                if (it == rec_of.end()) continue;  // exit (or missing in the naive mode)
                std::size_t v = it->second;
                if (color[v] == 1) {
                    cycle = true;
                    why = "ciclo";
                    return false;
                }
                if (color[v] == 0) {
                    color[v] = 1;
                    stack.push_back({v, 0});
                }
                continue;
            }
            // all children done
            std::int64_t hv;
            const CertRecord& rec = c.records[u];
            if (kids[u].empty()) {
                hv = 0;  // terminal
            } else if (rec.genre == Genre::Scelta) {
                auto it = rec_of.find(kids[u][0]);
                hv = 1 + (it == rec_of.end() ? -1 : h[it->second]);
            } else {
                std::int64_t mx = -1;
                for (const Key& k : kids[u]) {
                    auto it = rec_of.find(k);
                    if (it != rec_of.end()) mx = std::max(mx, h[it->second]);
                }
                hv = 1 + mx;
            }
            h[u] = hv;
            color[u] = 2;
            stack.pop_back();
        }
    }
    for (std::size_t i = 0; i < n; ++i) {
        if (h[i] > 4294967295LL) throw InternalError("rango oltre 2^32 - 1");
        c.records[i].rank = std::uint32_t(h[i]);
        st.rango_max = std::max<u64>(st.rango_max, u64(h[i]));
        auto it = arch.find(c.records[i].key);
        if (cfg.controlli_interni && it != arch.end() && it->second.rank < h[i])
            throw InternalError("rango d'archivio minore dell'altezza in " + inst.text(c.records[i].key));
    }
    return true;
}

bool Session::extract(const Key& r, bool np, Certificate& c, std::string& why) {
    c = Certificate{};
    c.abstract = inst.abstract();
    c.np = np;
    c.goal = cfg.goal;
    c.root = r;
    if (!c.abstract) {
        c.rules_hex = kRulesHashHex;
        c.generator_hex = executable_hash();
    }
    begin_extraction_budget();
    bool ok;
    if (np) {
#ifdef SOLVER_PARALLEL
        if (cfg.threads > 1 && !cfg.estrazione_ingenua && !(lemmas && !lemmas->empty()) &&
            extract_np_parallel(*this, r, c, cfg.threads))
            ok = true;
        else {
            merge_team_archive();  // the serial extractor and its supplementary searches use arch
            ok = extract_np(r, c, why);
        }
#else
        ok = extract_np(r, c, why);
#endif
    } else {
        bool cycle = false;
        ok = extract_pe(r, c, why, cycle);
        if (!ok && cycle) {
            // RICOSTRUZIONE_PE (6.6): new search with an empty PE archive.
            ++st.ricostruzioni_pe;
#ifdef SOLVER_PARALLEL
            merge_team_archive();
#endif
            for (auto it = arch.begin(); it != arch.end();) {
                if (!it->second.np) it = arch.erase(it);
                else ++it;
            }
            RootResult res;
            try {
                res = search_root(r);
            } catch (Interrupt&) {
                res.esito = Esito::Ignoto;
            }
            if (res.esito != Esito::Perde) {
                if (res.esito == Esito::NonPerde) throw InternalError("incoerenza interna: la ricostruzione PERDE ha dato NON_PERDE");
                why = "estrazione_fallita";
                return false;
            }
            Certificate c2 = Certificate{};
            c2.abstract = c.abstract;
            c2.np = false;
            c2.goal = c.goal;
            c2.root = r;
            c2.rules_hex = c.rules_hex;
            c2.generator_hex = c.generator_hex;
            ok = extract_pe(r, c2, why, cycle);
            if (ok) c = std::move(c2);
            else why = "estrazione_fallita";
        } else if (!ok) {
            why = "estrazione_fallita";
        }
    }
    if (!ok) return false;
#ifdef SOLVER_PARALLEL
    // Key order (the binary order of 5.5): the parallel extraction emits in no fixed order, and
    // the same order at any thread count makes the certificate a function of the archive only.
    par::sort(c.records, std::max(1u, cfg.threads),
              [](const CertRecord& a, const CertRecord& b) { return a.key < b.key; });
#endif
    // database line (6.7, S13): the identity only if some `foglia` record exists
    bool foglia = false;
    for (const auto& rec : c.records)
        if (rec.genre == Genre::Foglia) foglia = true;
    c.db = foglia ? inst.db_identity() : DbIdentity{DbKind::Nessuno, ""};
    // refs sorted by hash, exits re-indexed (canonical in both formats)
    std::vector<std::size_t> order(c.refs.size());
    for (std::size_t i = 0; i < order.size(); ++i) order[i] = i;
    std::sort(order.begin(), order.end(), [&](std::size_t a, std::size_t b) { return c.refs[a].hash < c.refs[b].hash; });
    std::vector<std::uint32_t> newidx(order.size());
    std::vector<CertRef> refs;
    for (std::size_t i = 0; i < order.size(); ++i) {
        newidx[order[i]] = std::uint32_t(i);
        refs.push_back(c.refs[order[i]]);
    }
    c.refs = refs;
    for (auto& e : c.exits) e.ref = newidx[e.ref];
    return true;
}

void Session::inject_missing(double percent, u64 seed) {
    if (percent <= 0) return;
#ifdef SOLVER_PARALLEL
    merge_team_archive();
#endif
    std::vector<Key> keys;
    for (const auto& [k, r] : arch) keys.push_back(k);
    std::sort(keys.begin(), keys.end());
    std::mt19937_64 rng(seed);
    std::uniform_real_distribution<double> U(0, 100);
    for (const Key& k : keys)
        if (U(rng) < percent) arch.erase(k);
}

// ---------------------------------------------------------------- 2.6 per-child data
std::string Session::child_data(const Key& r) {
    std::ostringstream o;
    auto describe = [&](const Key& c, int depth) {
        o << "nodo " << inst.text(c) << " profondita " << depth;
        Classification cl = inst.classify(c);
        LemmaUse lu = LemmaUse::None;
        const Lemma* lem = (lemmas && !lemmas->empty()) ? lemmas->usable(c, cfg.goal, lu) : nullptr;
        o << " classe " << (lem ? std::string("LEMMA") : [&] {
            std::string t = class_text(cl);
            for (auto& ch : t)
                if (ch == ' ') ch = '_';
            return t;
        }());
        std::string state = "NON_VISITATO";
        Term t = term_of(c, cl);
        TTEntry e = tt.find(c);
#ifdef SOLVER_PARALLEL
        ArchRec arec;
        const bool ar = archived(c, arec, inst);  // also in the team archive, not merged
        if (lem) state = lu == LemmaUse::Proves ? "DIMOSTRATO" : "CONFUTATO";
        else if (ar) state = arec.np ? "DIMOSTRATO" : "CONFUTATO";
#else
        auto ait = arch.find(c);
        if (lem) state = lu == LemmaUse::Proves ? "DIMOSTRATO" : "CONFUTATO";
        else if (ait != arch.end()) state = ait->second.np ? "DIMOSTRATO" : "CONFUTATO";
#endif
        else if (t == Term::Good) state = "DIMOSTRATO";
        else if (t == Term::BadCertain) state = "CONFUTATO";
        else if (t == Term::Indizio || (e && e.state() == TTState::Indizio)) state = "INDIZIO";
        else if (e || track_.count(c)) state = "APERTO";
        o << " stato " << state;
        o << " certificato " << (child_certs_.count(c) ? child_certs_[c] : std::string("-"));
        if (state == "DIMOSTRATO") o << " pn 0 dn " << INF;
        else if (state == "CONFUTATO" || state == "INDIZIO") o << " pn " << INF << " dn 0";
        else if (e) o << " pn " << e.pn() << " dn " << e.dn();
        else {
            auto [p, q] = iniz(c);
            o << " pn " << p << " dn " << q;
        }
        o << " md " << (e ? std::to_string(e.md()) : std::string("-"));
        auto tr = track_.find(c);
        o << " espansioni " << (tr != track_.end() ? tr->second.espansioni : 0) << " visite "
          << (tr != track_.end() ? tr->second.visite : 0) << " ripetizione_radice "
          << (tr != track_.end() && tr->second.ripetizione_radice ? 1 : 0) << "\n";
    };
    {
        TTEntry e = tt.find(r);
        bool np;
        o << "radice " << inst.text(r);
#ifdef SOLVER_PARALLEL
        ArchRec arec;
        const bool ar = archived(r, arec, inst);  // also in the team archive, not merged
        if (ar) np = arec.np;
        if (ar) o << (np ? " pn 0 dn " + std::to_string(INF) : " pn " + std::to_string(INF) + " dn 0");
#else
        if (root_in_archive(r, np)) o << (np ? " pn 0 dn " + std::to_string(INF) : " pn " + std::to_string(INF) + " dn 0");
#endif
        else if (e) o << " pn " << e.pn() << " dn " << e.dn();
        else o << " pn 1 dn 1";
        o << " espansioni " << st.espansioni << "\n";
    }
    std::vector<Key> F, G;
    inst.successors(r, F);
    for (const Key& c : F) {
        describe(c, 1);
        if (cfg.profondita_dati >= 2) {
            Classification cl = inst.classify(c);
            if (cl.kind == ClassKind::SenzaMosse) continue;
            inst.successors(c, G);
            for (const Key& g : G) describe(g, 2);
        }
    }
    return o.str();
}

// figli.txt of a light report (docs/worklog/ENGINE_DIAGNOSIS.md): the lines of child_data, computed at
// a budget stop from the state as it is. Nothing is classified, read from the database,
// counted or written: the search goes on (or is started again with a larger budget) exactly
// as if this had not run. A node on the current path gets the numbers of its activation
// (from the states of its children, as MID combines them); the others the numbers of
// their table entry. Depth 1 only.
std::string Session::light_child_data(const Key& r) {
    std::ostringstream o;
    const bool on_path = !path_.empty() && path_[0] == r;
    // numbers of the activation of path_[i], when it has already read its children
    auto live = [&](std::size_t i, u64& p, u64& q) {
        if (!on_path || i + 1 >= path_.size() || i >= frames_.size()) return false;
        const auto& S = frames_[i].S;
        const bool orn = inst.side(path_[i]) == cfg.goal;
        u64 pp = orn ? INF : 0, qq = orn ? 0 : INF, unused = 0;
        for (const auto& c : S) {
            u64 cp, cd;
            if (c.kind == Kind::Dim) cp = 0, cd = INF;
            else if (c.kind == Kind::Aperto) cp = c.pn, cd = c.dn;
            else cp = INF, cd = 0;
            if (orn) pp = std::min(pp, cp), qq = sat_add(qq, cd, unused);
            else pp = sat_add(pp, cp, unused), qq = std::min(qq, cd);
        }
        if (pp == 0 || qq == 0 || pp >= INF || qq >= INF) return false;  // about to be solved: not a number
        p = pp, q = qq;
        return true;
    };
    {
        TTEntry e = tt.find(r);
        u64 p = 1, q = 1;
        if (!live(0, p, q) && e && e.state() == TTState::Aperto) p = e.pn(), q = e.dn();
        o << "radice " << inst.text(r) << " pn " << p << " dn " << q << " espansioni " << st.espansioni << "\n";
    }
    std::vector<Key> F;
    inst.successors(r, F);
    for (const Key& c : F) {
        o << "nodo " << inst.text(c) << " profondita 1 classe -";
        LemmaUse lu = LemmaUse::None;
        const Lemma* lem = (lemmas && !lemmas->empty()) ? lemmas->usable(c, cfg.goal, lu) : nullptr;
        TTEntry e = tt.find(c);
        auto ait = arch.find(c);
        auto tr = track_.find(c);
        const bool current = on_path && path_.size() > 1 && path_[1] == c;
        std::string state = "NON_VISITATO";
        if (lem) state = lu == LemmaUse::Proves ? "DIMOSTRATO" : "CONFUTATO";
        else if (ait != arch.end()) state = ait->second.np ? "DIMOSTRATO" : "CONFUTATO";
        else if (e && e.state() == TTState::TermBuono) state = "DIMOSTRATO";
        else if (e && e.state() == TTState::TermCattivo) state = "CONFUTATO";
        else if (e && e.state() == TTState::Indizio) state = "INDIZIO";
        else if (e || tr != track_.end() || current) state = "APERTO";
        o << " stato " << state << " certificato -";
        u64 p = 1, q = 1;
        if (state == "DIMOSTRATO") o << " pn 0 dn " << INF;
        else if (state == "CONFUTATO" || state == "INDIZIO") o << " pn " << INF << " dn 0";
        else {
            if (!(current && live(1, p, q)) && e && e.state() == TTState::Aperto) p = e.pn(), q = e.dn();
            o << " pn " << p << " dn " << q;
        }
        o << " md " << (e ? std::to_string(e.md()) : std::string("-"));
        u64 spent = tr != track_.end() ? tr->second.espansioni : 0;
        if (current) spent += st.espansioni - live_child_before_;  // the activation in progress
        o << " espansioni " << spent << " visite " << (tr != track_.end() ? tr->second.visite : 0)
          << " ripetizione_radice " << (tr != track_.end() && tr->second.ripetizione_radice ? 1 : 0) << "\n";
    }
    return o.str();
}

std::string Session::indizio_report(const Key& r) {
    // Best effort (2.6): follow refuted children from r; collect the hint leaves.
#ifdef SOLVER_PARALLEL
    merge_team_archive();
#endif
    std::ostringstream o;
    std::deque<Key> queue{r};
    std::unordered_set<Key, KeyHash> seen{r};
    std::vector<Key> F;
    u64 visited = 0;
    std::vector<std::string> leaves;
    auto refuted = [&](const Key& c, bool& hint) {
        hint = false;
        auto it = arch.find(c);
        if (it != arch.end()) return !it->second.np;
        Classification cl = inst.classify(c);
        Term t = term_of(c, cl);
        if (t == Term::BadCertain) return true;
        if (t == Term::Indizio) return hint = true;
        TTEntry e = tt.find(c);
        if (e && e.state() == TTState::Indizio) return hint = true;
        return false;
    };
    while (!queue.empty() && visited < 10000) {
        Key q = queue.front();
        queue.pop_front();
        ++visited;
        Classification cl = inst.classify(q);
        if (term_of(q, cl) == Term::Indizio) {
            leaves.push_back(inst.text(q));
            continue;
        }
        if (cl.kind != ClassKind::NonFoglia && cl.kind != ClassKind::Foglia) continue;
        auto it = arch.find(q);
        if (it != arch.end()) continue;  // certain refutation: no hints below
        inst.successors(q, F);
        const bool xnode = inst.side(q) == cfg.goal;
        for (const Key& c : F) {
            bool hint;
            if (!refuted(c, hint)) continue;
            if (!hint) continue;
            if (seen.insert(c).second) queue.push_back(c);
            if (!xnode) break;  // Y node: one refuting child is enough
        }
    }
    o << "INDIZIO-RISOLUTORE 1\n";
    o << "nota non e' un certificato: non va mai messo in un pacchetto\n";
    o << "radice " << inst.text(r) << "\n";
    o << "foglie_indizio " << leaves.size() << (queue.empty() ? "" : " parziale") << "\n";
    for (const auto& l : leaves) o << "foglia " << l << "\n";
    // principal variation: Y picks the first hint child, X the first child
    o << "variante";
    Key q = r;
    std::unordered_set<Key, KeyHash> pv{r};
    for (int step = 0; step < 200; ++step) {
        o << " " << inst.text(q);
        Classification cl = inst.classify(q);
        if (term_of(q, cl) != Term::Internal) break;
        inst.successors(q, F);
        bool moved = false;
        for (const Key& c : F) {
            bool hint;
            if (refuted(c, hint) && hint && !pv.count(c)) {
                q = c;
                pv.insert(c);
                moved = true;
                break;
            }
        }
        if (!moved) break;
    }
    o << "\n";
    return o.str();
}

}  // namespace solver
