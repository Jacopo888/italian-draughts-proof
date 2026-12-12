// closure.cpp - CHIUSURA (RISOLUTORE 4.3.2): explicit graph of the explored,
// unresolved part; greatest fixed point (NON_PERDE), least fixed point with
// ranks (PERDE), least fixed point with hints (INDIZIO); forced expansions.
#include "search.hpp"

#include <algorithm>
#include <span>

namespace solver {

namespace {
enum St : std::uint8_t { INTERIOR = 0, FRONTIER = 1, GOOD = 2, BADC = 3, BADI = 4 };
struct CNode {
    Key key;
    std::int64_t rank = 0;  // BADC
    int depth = 0;
    // successors (INTERIOR only): succ_ids[sb .. sb + sn), compressed rows
    // instead of one vector per node (no allocation per node)
    std::uint32_t sb = 0, sn = 0;
    std::uint8_t status = FRONTIER;
    bool queued = false;
};
#ifdef __x86_64__
static_assert(sizeof(CNode) == 40);
#endif
}  // namespace

void Session::closure(const Key& r, bool final_phase) {
    (void)final_phase;
    PROF_SCOPE(chiusura);
    ++st.chiusure;
    const auto t0 = active_now();
    struct Timer {
        Stats& st;
        Clock::time_point t0;
        int& in;
        Session& session;
        ~Timer() { st.tempo_chiusure += session.active_micros_since(t0); --in; }
    } timer{st, t0, in_closure_, *this};
    ++in_closure_;

    PROF_PHASE(phase, chiusura_grafo);

    std::vector<CNode> nodes;
    FlatMap<int> id;
    // Status of a node outside the search (path and PEND are empty, 4.3.2).
    std::vector<int> succ_ids;
    auto succ = [&](int u) {
        return std::span<const int>(succ_ids.data() + nodes[u].sb, nodes[u].sn);
    };
    // h = key_hash(k)
    auto get = [&](const Key& k, int depth, u64 h) -> int {
        const auto [slot, inserted] = id.emplace(k, h, int(nodes.size()));
        if (!inserted) return slot->second;
        CNode n;
        n.key = k;
        n.depth = depth;
        bool done = false;
        if (lemmas && !lemmas->empty()) {
            LemmaUse u;
            if (lemmas->usable(k, cfg.goal, u)) {
                n.status = u == LemmaUse::Proves ? GOOD : BADC;
                n.rank = -1;
                done = true;
            }
        }
        if (!done) {
            if (const ArchRec* a = arch.get(k, h)) {
                n.status = a->np ? GOOD : BADC;
                n.rank = a->rank;
                done = true;
            }
        }
        if (!done) {
            TTEntry e = tt.find(k, h);
            if (e && (e.state() == TTState::Dim || e.state() == TTState::Conf)) {  // stale copy (10.7)
                e.set_state(TTState::Aperto);
                e.set_pn_dn(iniz(k));
            }
            if (e && e.state() == TTState::TermBuono) n.status = GOOD, done = true;
            else if (e && e.state() == TTState::TermCattivo) n.status = BADC, n.rank = 0, done = true;
            else if (e && e.state() == TTState::Indizio) n.status = BADI, done = true;
            else if (e && e.state() == TTState::Aperto && e.classified()) {
                n.status = e.expanded() ? INTERIOR : FRONTIER;
                done = true;
            }
            if (!done) {
                Classification cl = classify_counted(k);
                Term t = term_of(k, cl);
                if (!e) e = tt.insert(k, h, st);
                if (t == Term::Good) n.status = GOOD;
                else if (t == Term::BadCertain) n.status = BADC, n.rank = 0;
                else if (t == Term::Indizio) n.status = BADI;
                else n.status = (e && e.expanded()) ? INTERIOR : FRONTIER;
                if (e) {
                    e.add_flags(TTEntry::CLASSIFICATA);
                    if (t == Term::Good) e.set_state(TTState::TermBuono);
                    else if (t == Term::BadCertain) e.set_state(TTState::TermCattivo);
                    else if (t == Term::Indizio) {
                        if (e.state() != TTState::Indizio) progress();
                        e.set_state(TTState::Indizio);
                    } else if (e.state() != TTState::Aperto) {
                        e.set_state(TTState::Aperto);
                        e.set_pn_dn(iniz(k, depth));
                        e.set_md(md_sat(depth));
                    }
                }
            }
        }
        nodes.push_back(std::move(n));
        return int(nodes.size() - 1);
    };

    // ---- explicit graph: BFS through unresolved nodes
    const u64 limit = cfg.max_nodi_chiusura ? cfg.max_nodi_chiusura : std::max<u64>(1000, (cfg.mib_archivio << 20) / 256);
    const int root = get(r, 0, key_hash(r));
    if (nodes[root].status != INTERIOR && nodes[root].status != FRONTIER) return;  // already resolved
    std::vector<int> queue{root};  // FIFO: queue[qh..] are waiting
    std::size_t qh = 0;
    nodes[root].queued = true;
    std::vector<int> phi;    // frontier, in visit order
    u64 visited = 0;
    std::vector<Key> F;
    std::vector<u64> H;
    while (qh < queue.size()) {
        int u = queue[qh++];
        if (visited >= limit) {  // not visited: counts as frontier
            nodes[u].status = FRONTIER;
            continue;
        }
        ++visited;
        if ((visited & 1023) == 0) check_time();
        if (nodes[u].status == FRONTIER) {
            phi.push_back(u);
            continue;
        }
        successors_.children(inst, nodes[u].key, key_hash(nodes[u].key), F, H);
        // hashes once, then prefetch of the three lookups of every successor
        for (std::size_t i = 0; i < F.size(); ++i) {
            id.prefetch(H[i]);
            arch.prefetch(H[i]);
            tt.prefetch(H[i]);
        }
        const std::uint32_t sb = std::uint32_t(succ_ids.size());
        for (std::size_t i = 0; i < F.size(); ++i) {
            int t = get(F[i], nodes[u].depth + 1, H[i]);
            succ_ids.push_back(t);
            if ((nodes[t].status == INTERIOR || nodes[t].status == FRONTIER) && !nodes[t].queued) {
                nodes[t].queued = true;
                queue.push_back(t);
            }
        }
        nodes[u].sb = sb;
        nodes[u].sn = std::uint32_t(F.size());
    }
    // Queued but never visited nodes are frontier: make sure their status says so.
    for (auto& n : nodes)
        if (n.status == INTERIOR && n.sn == 0) {
            // An INTERIOR node with no recorded successors was not visited
            // (interior nodes have moves: they are not SENZA_MOSSE).
            n.status = FRONTIER;
        }
    st.chiusura_nodi_grafo_somma += visited;
    st.chiusura_nodi_grafo_max = std::max(st.chiusura_nodi_grafo_max, visited);

    // Visited nodes are exactly the FIFO prefix before the visit limit.
    // queue no longer grows: reuse it rather than copying every id.
    const std::span<const int> visit(queue.data(), std::size_t(visited));

    const int x = cfg.goal;
    auto side = [&](int u) { return inst.side(nodes[u].key); };
    std::vector<int> interior;
    for (int u : visit)
        if (nodes[u].status == INTERIOR) interior.push_back(u);
    // predecessors among INTERIOR nodes, compressed rows, each row in the
    // order of `interior` (the order of the per-node vectors it replaces)
    PROF_NEXT(phase, chiusura_pred);
    std::vector<std::uint32_t> pb(nodes.size() + 1, 0);
    for (int u : interior)
        for (int t : succ(u))
            if (nodes[t].status == INTERIOR) ++pb[t + 1];
    for (std::size_t i = 0; i < nodes.size(); ++i) pb[i + 1] += pb[i];
    std::vector<int> pred_ids(pb[nodes.size()]);
    {
        std::vector<std::uint32_t> fill(pb.begin(), pb.end() - 1);
        for (int u : interior)
            for (int t : succ(u))
                if (nodes[t].status == INTERIOR) pred_ids[fill[t]++] = u;
    }
    auto preds = [&](int t) { return std::span<const int>(pred_ids.data() + pb[t], pb[t + 1] - pb[t]); };

    // ---- NON_PERDE: greatest fixed point
    PROF_NEXT(phase, chiusura_np);
    std::vector<char> inZ(nodes.size(), 0);
    for (int u : interior) inZ[u] = 1;
    auto ok = [&](int t) { return nodes[t].status == GOOD || (nodes[t].status == INTERIOR && inZ[t]); };
    std::vector<int> cnt(nodes.size(), 0);
    std::deque<int> bad;
    auto is_bad = [&](int u) {
        return side(u) == x ? cnt[u] == 0 : cnt[u] < int(nodes[u].sn);
    };
    for (int u : interior) {
        for (int t : succ(u))
            if (ok(t)) ++cnt[u];
        if (is_bad(u)) bad.push_back(u);
    }
    while (!bad.empty()) {
        int u = bad.front();
        bad.pop_front();
        if (!inZ[u]) continue;
        inZ[u] = 0;
        for (int p : preds(u)) {
            if (!inZ[p]) continue;
            --cnt[p];
            if (is_bad(p)) bad.push_back(p);
        }
    }
    std::vector<std::tuple<Key, bool, Key>> comp;
    for (int u : interior) {
        if (!inZ[u]) continue;
        if (side(u) == x) {
            int w = -1;
            for (int t : succ(u))
                if (ok(t)) {
                    w = t;
                    break;
                }
            if (w < 0) throw InternalError("chiusura: nodo di X in Z senza successore buono");
            comp.emplace_back(nodes[u].key, true, nodes[w].key);
        } else {
            comp.emplace_back(nodes[u].key, false, Key{});
        }
    }
    u64 resolved_np = comp.size();
    if (!comp.empty()) arch_add_component(comp);
    st.chiusura_risolti_np += resolved_np;

    // ---- least fixed points: PERDE certain (with ranks), then with hints
    PROF_NEXT(phase, chiusura_pe);
    auto attractor = [&](bool with_hints, std::vector<char>& inA, std::vector<int>& order) {
        auto badt = [&](int t) {
            std::uint8_t s = nodes[t].status;
            if (s == BADC) return true;
            if (with_hints && s == BADI) return true;
            return s == INTERIOR && inA[t];
        };
        std::vector<int> cand = interior;
        std::vector<char> mark(nodes.size(), 0);
        for (;;) {
            std::vector<int> fresh;
            for (int u : cand) {
                if (inA[u] || inZ[u]) continue;
                const auto sc = succ(u);
                bool cond;
                if (side(u) == x) {
                    cond = std::all_of(sc.begin(), sc.end(), badt);
                } else {
                    cond = std::any_of(sc.begin(), sc.end(), badt);
                }
                if (cond) fresh.push_back(u);
            }
            if (fresh.empty()) break;
            for (int u : fresh) {
                if (!with_hints) {
                    const auto sc = succ(u);
                    std::int64_t rk;
                    if (side(u) == x) {
                        std::int64_t mx = -1;
                        for (int t : sc) mx = std::max(mx, nodes[t].rank);
                        rk = 1 + mx;
                    } else {
                        int w = -1;
                        for (int t : sc)
                            if (badt(t) && (w < 0 || nodes[t].rank < nodes[w].rank)) w = t;
                        rk = 1 + nodes[w].rank;
                    }
                    nodes[u].rank = rk;
                }
            }
            for (int u : fresh) {
                inA[u] = 1;
                order.push_back(u);
            }
            std::vector<int> next;
            for (int u : fresh)
                for (int p : preds(u))
                    if (!inA[p] && !mark[p]) {
                        mark[p] = 1;
                        next.push_back(p);
                    }
            for (int p : next) mark[p] = 0;
            std::sort(next.begin(), next.end());  // deterministic (ids follow discovery order)
            cand = std::move(next);
        }
    };
    std::vector<char> inA(nodes.size(), 0);
    std::vector<int> orderA;
    attractor(false, inA, orderA);
    for (int u : orderA) {
        // ranks: BADC nodes of A keep their own rank for the predecessors
        const auto sc = succ(u);
        if (side(u) == x) {
            arch_add_pe(nodes[u].key, false, Key{}, nodes[u].rank);
        } else {
            int w = -1;
            for (int t : sc) {
                bool b = nodes[t].status == BADC || (nodes[t].status == INTERIOR && inA[t]);
                if (b && nodes[t].rank < nodes[u].rank && (w < 0 || nodes[t].rank < nodes[w].rank)) w = t;
            }
            if (w < 0) throw InternalError("chiusura: testimone PERDE mancante");
            arch_add_pe(nodes[u].key, true, nodes[w].key, nodes[u].rank);
        }
    }
    st.chiusura_risolti_pe += orderA.size();
    u64 resolved_ind = 0;
    if (!mode_certo) {
        std::vector<char> inI = inA;
        std::vector<int> orderI;
        attractor(true, inI, orderI);
        for (int u : orderI) {
            TTEntry e = tt.find(nodes[u].key);
            if (!e) e = tt.insert(nodes[u].key, st);
            if (e) {
                if (e.state() != TTState::Indizio) progress();  // E3
                e.set_state(TTState::Indizio);
                e.add_flags(TTEntry::CLASSIFICATA);
            }
            ++resolved_ind;
        }
        st.chiusura_indizi += resolved_ind;
    }

    if (resolved_np + orderA.size() + resolved_ind > 0) return;
    PROF_NEXT(phase, chiusura);
    RootResult dummy;
    if (resolved(r, dummy)) return;
    // ---- forced expansions of the first Q frontier nodes
    if (phi.empty()) throw InternalError("chiusura: frontiera vuota e radice non risolta (lemma di dualita')");
    const u64 Q = std::max<u64>(1, cfg.espansioni_forzate);
    for (u64 i = 0; i < Q && i < phi.size(); ++i) {
        const Key k = nodes[phi[i]].key;
        TTEntry e;
        if (!tt.growing()) { // preserve the fixed-table search literally
            e = tt.find(k);
            if (!e) e = tt.insert(k, st);
        }
        budget_expansion();  // may throw INTERRUZIONE (the caller handles it)
        if (tt.growing()) {
            e = tt.find(k);
            if (!e) e = tt.insert(k, st);
        }
        ++st.espansioni;
        ++st.espansioni_forzate;
        if (!e || !e.expanded()) ++st.prime_espansioni;
        else ++st.riespansioni;
        progress();  // E1
        successors_.children(inst, k, key_hash(k), F, H);
        for (const Key& s : F) {
            if (arch.count(s) || tt.find(s)) continue;
            Classification cl = classify_counted(s);
            Term t = term_of(s, cl);
            TTEntry ne = tt.insert(s, st);
            if (!ne) continue;
            ne.set_flags(TTEntry::CLASSIFICATA);
            if (t == Term::Good) ne.set_state(TTState::TermBuono);
            else if (t == Term::BadCertain) ne.set_state(TTState::TermCattivo);
            else if (t == Term::Indizio) ne.set_state(TTState::Indizio);
            else {
                ne.set_state(TTState::Aperto);
                ne.set_pn_dn(iniz(s, nodes[phi[i]].depth + 1));
                ne.set_md(md_sat(nodes[phi[i]].depth + 1));
            }
        }
        // The entry of k may have been replaced by the insertions above.
        e = tt.find(k);
        if (!e) e = tt.insert(k, st);
        if (e) {
            if (e.state() != TTState::Aperto) {
                e.set_state(TTState::Aperto);
                e.set_pn_dn(iniz(k, nodes[phi[i]].depth));
                e.set_md(md_sat(nodes[phi[i]].depth));
            }
            e.add_flags(TTEntry::ESPANSO | TTEntry::CLASSIFICATA);
        }
    }
}

}  // namespace solver
