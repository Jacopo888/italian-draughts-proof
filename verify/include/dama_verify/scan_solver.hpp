// dama_verify -- the per-position computations of the consistency scan,
// written once for any node type (docs/SCANSIONE_VELOCE.md 3).
//
// Solver<G>::solve and Solver<G>::check_leaf are Expander::solve and
// check_leaf of scan_core.cpp, line by line, with three changes that do not
// touch what is computed:
//   * nodes are any type G::Node with an exact 64-bit code (equal codes <=>
//     equal nodes) instead of NodeKey strings; the node index of a graph is an
//     open-addressing table on that code instead of std::unordered_map;
//   * the buffers live in the Solver and are reused from one call to the next;
//   * successors may come in any order (the fixed points do not depend on
//     the order: they are defined on sets, SCANSIONE 1.3).
// The abstract graphs of the tests run through it (InstanceGraph in
// scan_fast.hpp), so that the same examples check both versions.
//
// G must provide:
//   using Node = ...;
//   std::uint64_t code(const Node&);              exact code, < 2^63
//   Player side(const Node&);
//   Cls classify(const Node&);                    == scan::classify (kind, value, reason)
//   void successors(const Node&, std::vector<Node>&);   succ(n), each once, any order
//   bool memo_find(const Node&, std::uint8_t&);   SolvedMemo::find
//   void memo_put(const Node&, std::uint8_t);     SolvedMemo::put
//   std::string show(const Node&);                text of a node for messages
// classify and successors must not call back into the Solver.
#pragma once

#include "dama_verify/scan.hpp"

#include <algorithm>
#include <cstdint>
#include <string>
#include <vector>

namespace dv::scan {

// code -> id, open addressing, reused between graphs (only the used slots are cleared).
class CodeIndex {
public:
    static constexpr std::uint32_t kNone = 0xFFFFFFFFu;
    std::uint32_t find(std::uint64_t code) const {
        if (keys_.empty()) return kNone;
        for (std::size_t i = slot(code);; i = (i + 1) & mask_) {
            if (keys_[i] == 0) return kNone;
            if (keys_[i] == (code | kUsed)) return ids_[i];
        }
    }
    void insert(std::uint64_t code, std::uint32_t id) {  // precondition: find(code) == kNone
        if ((used_.size() + 1) * 2 > keys_.size()) grow();
        std::size_t i = slot(code);
        while (keys_[i] != 0) i = (i + 1) & mask_;
        keys_[i] = code | kUsed;
        ids_[i] = id;
        used_.push_back(i);
    }
    void clear() {
        for (const std::size_t i : used_) keys_[i] = 0;
        used_.clear();
    }

private:
    static constexpr std::uint64_t kUsed = std::uint64_t{1} << 63;
    std::size_t slot(std::uint64_t c) const {
        c ^= c >> 31;
        c *= 0x9e3779b97f4a7c15ull;
        return static_cast<std::size_t>(c >> 20) & mask_;
    }
    void grow() {
        std::vector<std::pair<std::uint64_t, std::uint32_t>> old;
        for (const std::size_t i : used_) old.emplace_back(keys_[i] & ~kUsed, ids_[i]);
        const std::size_t n = std::max<std::size_t>(64, keys_.size() * 2);
        keys_.assign(n, 0);
        ids_.assign(n, 0);
        mask_ = n - 1;
        used_.clear();
        for (const auto& [c, id] : old) insert(c, id);
    }
    std::vector<std::uint64_t> keys_;
    std::vector<std::uint32_t> ids_;
    std::vector<std::size_t> used_;
    std::size_t mask_ = 0;
};

template <class G>
class Solver {
public:
    using Node = typename G::Node;
    Solver(G& g, std::size_t max_nodes) : g_(g), max_nodes_(max_nodes) {}
    // Expander::solve. Precondition: classify(root).kind == NonFoglia.
    Solved solve(const Node& root);
    // check_leaf. Precondition: classify(q) is Foglia with value `stored`.
    LeafCheck check_leaf(const Node& q, Value stored);
    const ExpansionStats& stats() const { return stats_; }

private:
    struct GNode {
        Player side = Player::W;
        bool terminal = false;
        Solved t;  // terminal: NL_W, NL_B and exact value (rule, database or memo)
        std::uint32_t first = 0, count = 0;  // successors: edges_[first .. first+count)
    };
    std::uint32_t add(const Node& k, const Node& root, std::size_t& nonleaf);

    G& g_;
    std::size_t max_nodes_;
    ExpansionStats stats_;
    std::vector<GNode> g;
    std::vector<Node> keys_, succ_, leaf_succ_;
    std::vector<std::uint32_t> edges_, todo_, tmp_, pred_first_, preds_, fill_, cnt_, queue_;
    std::vector<char> nlw_, nlb_, win_w_, win_b_;
    CodeIndex index_;
};

// SCANSIONE.md 2.3: H(s) = s, every non-leaf node reachable from s through
// non-leaf nodes, and their successors; terminals are the nodes without
// moves, the valid leaves and the nodes already solved (memo).
template <class G>
std::uint32_t Solver<G>::add(const Node& k, const Node& root, std::size_t& nonleaf) {
    const std::uint64_t code = g_.code(k);
    const std::uint32_t found = index_.find(code);
    if (found != CodeIndex::kNone) return found;
    const auto id = static_cast<std::uint32_t>(g.size());
    GNode n;
    n.side = g_.side(k);
    const Cls c = g_.classify(k);
    switch (c.kind) {
        case Kind::SenzaMosse:  // the side to move loses (rule)
            n.terminal = true;
            n.t.nl_w = n.side != Player::W;
            n.t.nl_b = n.side != Player::B;
            n.t.value = Value::S;
            break;
        case Kind::Foglia:  // the database label, as the checker reads it
            n.terminal = true;
            n.t.nl_w = non_perde(Player::W, n.side, c.value);
            n.t.nl_b = non_perde(Player::B, n.side, c.value);
            n.t.value = c.value;
            break;
        case Kind::NonFoglia: {
            std::uint8_t mb = 0;
            if (g_.memo_find(k, mb)) {
                n.terminal = true;
                n.t = decode_solved(mb);
            } else {
                if (++nonleaf > max_nodes_) {
                    throw ScanFailure("espansione oltre il limite di " + std::to_string(max_nodes_) + " nodi a partire da " +
                                      g_.show(root));
                }
                if (c.reason != Reason::PresaAlTratto && c.reason != Reason::PresaAvversaria &&
                    c.reason != Reason::SenzaPezzi) {
                    ++stats_.uncovered_nodes;
                }
                todo_.push_back(id);
            }
            break;
        }
        case Kind::Ignoto:
            throw ScanFailure("classificazione mancante per " + g_.show(k));
    }
    g.push_back(n);
    keys_.push_back(k);
    index_.insert(code, id);
    return id;
}

template <class G>
Solved Solver<G>::solve(const Node& root) {
    {
        std::uint8_t b = 0;
        if (g_.memo_find(root, b)) return decode_solved(b);
    }
    g.clear();
    keys_.clear();
    edges_.clear();
    todo_.clear();
    index_.clear();
    std::size_t nonleaf = 0;

    if (g_.classify(root).kind != Kind::NonFoglia) throw ScanFailure("solve su una foglia: " + g_.show(root));
    add(root, root, nonleaf);
    // A shared memo may have received the root from another thread between the
    // lookup above and add(): then node 0 is a terminal with its exact value.
    if (g[0].terminal) return g[0].t;
    for (std::size_t head = 0; head < todo_.size(); ++head) {  // first in, first out
        const std::uint32_t id = todo_[head];
        g_.successors(keys_[id], succ_);
        tmp_.clear();
        for (const Node& s : succ_) tmp_.push_back(add(s, root, nonleaf));
        g[id].first = static_cast<std::uint32_t>(edges_.size());
        g[id].count = static_cast<std::uint32_t>(tmp_.size());
        edges_.insert(edges_.end(), tmp_.begin(), tmp_.end());
        if (tmp_.empty()) throw ScanFailure("nodo non foglia senza successori: " + g_.show(keys_[id]));
    }

    const std::size_t N = g.size();
    // Predecessors among non-terminal nodes (successors of a node are distinct).
    pred_first_.assign(N + 1, 0);
    for (std::size_t i = 0; i < N; ++i) {
        if (g[i].terminal) continue;
        for (std::uint32_t e = g[i].first; e < g[i].first + g[i].count; ++e) ++pred_first_[edges_[e] + 1];
    }
    for (std::size_t i = 0; i < N; ++i) pred_first_[i + 1] += pred_first_[i];
    preds_.resize(pred_first_[N]);
    fill_.assign(pred_first_.begin(), pred_first_.end() - 1);
    for (std::size_t i = 0; i < N; ++i) {
        if (g[i].terminal) continue;
        for (std::uint32_t e = g[i].first; e < g[i].first + g[i].count; ++e) {
            preds_[fill_[edges_[e]]++] = static_cast<std::uint32_t>(i);
        }
    }

    // ---- Safety: greatest fixed point Z_X (SCANSIONE 2.3). Start with every
    // non-terminal node in Z and remove the nodes that violate the closure
    // condition until none does. cnt = good successors (X to move) or bad
    // successors (Y to move).
    auto gfp = [&](Player x, std::vector<char>& in) {
        auto nl_term = [&](std::uint32_t j) { return x == Player::W ? g[j].t.nl_w : g[j].t.nl_b; };
        in.assign(N, 0);
        cnt_.assign(N, 0);
        queue_.clear();
        for (std::size_t i = 0; i < N; ++i) {
            if (g[i].terminal) continue;
            in[i] = 1;
        }
        for (std::size_t i = 0; i < N; ++i) {
            if (g[i].terminal) continue;
            std::uint32_t c = 0;
            for (std::uint32_t e = g[i].first; e < g[i].first + g[i].count; ++e) {
                const std::uint32_t j = edges_[e];
                const bool good = g[j].terminal ? nl_term(j) : true;  // non-terminal: in Z initially
                if (g[i].side == x ? good : !good) ++c;
            }
            cnt_[i] = c;
            if (g[i].side == x ? c == 0 : c > 0) {
                in[i] = 0;
                queue_.push_back(static_cast<std::uint32_t>(i));
            }
        }
        while (!queue_.empty()) {
            const std::uint32_t j = queue_.back();
            queue_.pop_back();
            for (std::uint32_t k = pred_first_[j]; k < pred_first_[j + 1]; ++k) {
                const std::uint32_t p = preds_[k];
                if (!in[p]) continue;
                if (g[p].side == x) {
                    if (--cnt_[p] == 0) {
                        in[p] = 0;
                        queue_.push_back(p);
                    }
                } else {
                    in[p] = 0;  // a successor left Z: the opponent can leave
                    queue_.push_back(p);
                }
            }
        }
    };
    gfp(Player::W, nlw_);
    gfp(Player::B, nlb_);

    // ---- Diagnostic: attractor A_P (least fixed point) of the set where P wins.
    auto attractor = [&](Player p, std::vector<char>& in) {
        auto wins_term = [&](std::uint32_t j) { return seen_by(g[j].side, p, g[j].t.value) == Value::V; };
        in.assign(N, 0);
        cnt_.assign(N, 0);  // `need` of scan_core.cpp
        queue_.clear();
        for (std::size_t i = 0; i < N; ++i) {
            if (g[i].terminal) continue;
            std::uint32_t c = g[i].side == p ? 1 : g[i].count;
            for (std::uint32_t e = g[i].first; e < g[i].first + g[i].count && c > 0; ++e) {
                const std::uint32_t j = edges_[e];
                if (g[j].terminal && wins_term(j)) c = g[i].side == p ? 0 : c - 1;
            }
            cnt_[i] = c;
            if (c == 0) {
                in[i] = 1;
                queue_.push_back(static_cast<std::uint32_t>(i));
            }
        }
        while (!queue_.empty()) {
            const std::uint32_t j = queue_.back();
            queue_.pop_back();
            for (std::uint32_t k = pred_first_[j]; k < pred_first_[j + 1]; ++k) {
                const std::uint32_t q = preds_[k];
                if (in[q]) continue;
                if (g[q].side == p) {
                    cnt_[q] = 0;
                } else {
                    --cnt_[q];
                }
                if (cnt_[q] == 0) {
                    in[q] = 1;
                    queue_.push_back(q);
                }
            }
        }
    };
    attractor(Player::W, win_w_);
    attractor(Player::B, win_b_);

    ++stats_.expansions;
    std::uint64_t count = 0;
    for (std::size_t i = 0; i < N; ++i) {
        if (g[i].terminal) continue;
        ++count;
        if (win_w_[i] && win_b_[i]) throw ScanFailure("attrattori non disgiunti in " + g_.show(keys_[i]));
        // Determinacy of finite reachability games: NL_X = complement of the
        // attractor of the opponent. A disagreement is an internal error.
        if (static_cast<bool>(nlw_[i]) == static_cast<bool>(win_b_[i]) ||
            static_cast<bool>(nlb_[i]) == static_cast<bool>(win_w_[i])) {
            throw ScanFailure("punto fisso massimo e attrattore discordi in " + g_.show(keys_[i]));
        }
        Solved s;
        s.nl_w = nlw_[i] != 0;
        s.nl_b = nlb_[i] != 0;
        const Player me = g[i].side;
        if (win_w_[i]) {
            s.value = me == Player::W ? Value::V : Value::S;
        } else if (win_b_[i]) {
            s.value = me == Player::B ? Value::V : Value::S;
        } else {
            s.value = Value::P;
            ++stats_.draw_nodes;
        }
        g_.memo_put(keys_[i], encode_solved(s));
    }
    stats_.nodes += count;
    stats_.max_nodes = std::max(stats_.max_nodes, count);
    // The root is node 0 and is not terminal.
    Solved s;
    s.nl_w = nlw_[0] != 0;
    s.nl_b = nlb_[0] != 0;
    s.value = win_w_[0] ? (g[0].side == Player::W ? Value::V : Value::S)
                        : (win_b_[0] ? (g[0].side == Player::B ? Value::V : Value::S) : Value::P);
    return s;
}

// SCANSIONE.md 2.1, 1.4 (safety) and 3.1 (diagnostic) on a valid leaf q.
template <class G>
LeafCheck Solver<G>::check_leaf(const Node& q, Value stored) {
    LeafCheck r;
    const Player me = g_.side(q);
    g_.successors(q, leaf_succ_);
    if (leaf_succ_.empty()) throw ScanFailure("foglia senza mosse: " + g_.show(q));
    bool any_nl[2] = {false, false};
    bool all_nl[2] = {true, true};
    Value best = Value::S;  // for `me`
    for (const Node& s : leaf_succ_) {
        const Player ys = g_.side(s);
        const Cls c = g_.classify(s);
        Solved v;
        switch (c.kind) {
            case Kind::SenzaMosse:
                v.nl_w = ys != Player::W;
                v.nl_b = ys != Player::B;
                v.value = Value::S;
                break;
            case Kind::Foglia:
                v.nl_w = non_perde(Player::W, ys, c.value);
                v.nl_b = non_perde(Player::B, ys, c.value);
                v.value = c.value;
                break;
            case Kind::NonFoglia:
                v = solve(s);
                break;
            case Kind::Ignoto:
                throw ScanFailure("classificazione mancante per " + g_.show(s));
        }
        const bool nl[2] = {v.nl_w, v.nl_b};
        for (int x = 0; x < 2; ++x) {
            any_nl[x] = any_nl[x] || nl[x];
            all_nl[x] = all_nl[x] && nl[x];
        }
        const Value mine = seen_by(ys, me, v.value);
        if (mine == Value::V || (mine == Value::P && best == Value::S)) best = mine;
    }
    for (int x = 0; x < 2; ++x) {
        const Player X = x == 0 ? Player::W : Player::B;
        r.label_nl[x] = non_perde(X, me, stored);
        if (!r.label_nl[x]) continue;
        // SCANSIONE 2.2: X to move needs one successor in NL_X, otherwise all.
        r.violation[x] = me == X ? !any_nl[x] : !all_nl[x];
    }
    r.recomputed = best;
    r.mismatch = best != stored;
    return r;
}

}  // namespace dv::scan
