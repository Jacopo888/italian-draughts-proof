// Generic part of the consistency scan (docs/SCANSIONE.md 2 and 3), written
// against cert::Instance only: it knows nothing about draughts.
//
//   classify      CERTIFICATI 3.3 step 1 here (successors first), steps 2-6
//                 by Instance::leaf -- the checker's own predicate;
//   Expander      expansion graph of a non-leaf node (SCANSIONE 2.3):
//                 greatest fixed point NL_X (safety) and attractors (exact
//                 value, diagnostic), with a hard bound on its size;
//   check_leaf    the per-position checks of SCANSIONE 2.2 and 3.1.
#include "dama_verify/scan.hpp"

#include <algorithm>
#include <deque>

namespace dv::scan {

bool non_perde(Player x, Player side, Value v) {
    // CERTIFICATI 1.4.
    return (side == x && (v == Value::V || v == Value::P)) || (side != x && (v == Value::P || v == Value::S));
}

Value seen_by(Player from, Player to, Value v) {
    if (from == to || v == Value::P) return v;
    return v == Value::V ? Value::S : Value::V;
}

char value_char(Value v) { return v == Value::V ? 'V' : (v == Value::P ? 'P' : 'S'); }

const char* reason_name(Reason r) {
    switch (r) {
        case Reason::Nessuna: return "nessuna";
        case Reason::PresaAlTratto: return "presa_al_tratto";
        case Reason::PresaAvversaria: return "presa_avversaria";
        case Reason::SenzaPezzi: return "senza_pezzi";
        case Reason::NonCoperta: return "non_coperta";
        case Reason::Sconosciuto: return "sconosciuto";
        case Reason::Altro: return "altro";
    }
    return "?";
}

// Byte layout: bits 0-1 kind, bits 2-3 value, bits 4-6 reason.
std::uint8_t encode(const Cls& c) {
    return static_cast<std::uint8_t>(static_cast<unsigned>(c.kind) | (static_cast<unsigned>(c.value) << 2) |
                                     (static_cast<unsigned>(c.reason) << 4));
}

Cls decode(std::uint8_t b) {
    Cls c;
    c.kind = static_cast<Kind>(b & 3u);
    c.value = static_cast<Value>((b >> 2) & 3u);
    c.reason = static_cast<Reason>((b >> 4) & 7u);
    return c;
}

namespace {

// The reasons are the exact strings of DamaInstance::leaf (cert_dama.cpp).
Reason reason_of(const std::string& s) {
    if (s == "chi muove ha una presa") return Reason::PresaAlTratto;
    if (s == "l'altro giocatore avrebbe una presa") return Reason::PresaAvversaria;
    if (s == "un giocatore non ha pezzi") return Reason::SenzaPezzi;
    if (s == "materiale o tratto non coperto") return Reason::NonCoperta;
    if (s == "valore sconosciuto") return Reason::Sconosciuto;
    return Reason::Altro;
}

}  // namespace

Cls classify(Instance& inst, const NodeKey& key, std::vector<NodeKey>& succ) {
    Cls c;
    inst.successors(key, succ);
    if (succ.empty()) {  // CERTIFICATI 1.1 / D3: the rule, never the database
        c.kind = Kind::SenzaMosse;
        return c;
    }
    const cert::LeafAnswer a = inst.leaf(key);
    if (a.leaf) {
        c.kind = Kind::Foglia;
        c.value = a.value;
    } else {
        c.kind = Kind::NonFoglia;
        c.reason = reason_of(a.reason);
    }
    return c;
}

Cls DirectClassifier::get(const NodeKey& key) {
    auto it = memo_.find(key);
    if (it != memo_.end()) return decode(it->second);
    const Cls c = classify(inst_, key, succ_);
    if (memo_.size() >= memo_limit_) memo_.clear();
    memo_.emplace(key, encode(c));
    return c;
}

// ------------------------------------------------------------ expansion
std::uint8_t encode_solved(const Solved& s) {
    return static_cast<std::uint8_t>(0x80u | (s.nl_w ? 1u : 0u) | (s.nl_b ? 2u : 0u) |
                                     (static_cast<unsigned>(s.value) << 2));
}
Solved decode_solved(std::uint8_t b) {
    Solved s;
    s.nl_w = (b & 1u) != 0;
    s.nl_b = (b & 2u) != 0;
    s.value = static_cast<Value>((b >> 2) & 3u);
    return s;
}

namespace {

struct GNode {
    Player side = Player::W;
    bool terminal = false;
    // Terminal: its NL_W, NL_B and exact value (for its side to move), given by
    // the rule (no moves), the database (valid leaf) or the memo (solved).
    Solved t;
    std::uint32_t first = 0, count = 0;  // successors: edges[first .. first+count)
};

}  // namespace

// SCANSIONE.md 2.3. The graph H(s): s, every non-leaf node reachable from s
// through non-leaf nodes, and their successors. Its terminals are the nodes
// without moves, the valid leaves and the nodes already solved (memo).
Solved Expander::solve(const NodeKey& root) {
    {
        std::uint8_t b = 0;
        if (memo_.find(root, b)) return decode_solved(b);
    }
    std::vector<GNode> g;
    std::vector<NodeKey> keys;
    std::vector<std::uint32_t> edges;
    std::unordered_map<NodeKey, std::uint32_t> index;
    std::deque<std::uint32_t> todo;
    std::size_t nonleaf = 0;

    auto add = [&](const NodeKey& k) -> std::uint32_t {
        auto it = index.find(k);
        if (it != index.end()) return it->second;
        const auto id = static_cast<std::uint32_t>(g.size());
        GNode n;
        n.side = cls_.side(k);
        const Cls c = cls_.get(k);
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
                if (memo_.find(k, mb)) {
                    n.terminal = true;
                    n.t = decode_solved(mb);
                } else {
                    if (++nonleaf > max_nodes_) {
                        throw ScanFailure("espansione oltre il limite di " + std::to_string(max_nodes_) +
                                          " nodi a partire da " + inst_.show(root));
                    }
                    if (c.reason != Reason::PresaAlTratto && c.reason != Reason::PresaAvversaria &&
                        c.reason != Reason::SenzaPezzi) {
                        ++stats_.uncovered_nodes;
                    }
                    todo.push_back(id);
                }
                break;
            }
            case Kind::Ignoto:
                throw ScanFailure("classificazione mancante per " + inst_.show(k));
        }
        g.push_back(n);
        keys.push_back(k);
        index.emplace(k, id);
        return id;
    };

    if (cls_.get(root).kind != Kind::NonFoglia) throw ScanFailure("solve su una foglia: " + inst_.show(root));
    add(root);
    // A shared memo may have received the root from another thread between the
    // lookup above and add(): then node 0 is a terminal with its exact value.
    if (g[0].terminal) return g[0].t;
    std::vector<std::uint32_t> tmp;
    while (!todo.empty()) {
        const std::uint32_t id = todo.front();
        todo.pop_front();
        inst_.successors(keys[id], succ_);
        // succ_ is reused by add() only through cls_.get, which has its own buffer.
        const std::vector<NodeKey> succ = succ_;
        tmp.clear();
        for (const NodeKey& s : succ) tmp.push_back(add(s));
        g[id].first = static_cast<std::uint32_t>(edges.size());
        g[id].count = static_cast<std::uint32_t>(tmp.size());
        edges.insert(edges.end(), tmp.begin(), tmp.end());
        if (tmp.empty()) throw ScanFailure("nodo non foglia senza successori: " + inst_.show(keys[id]));
    }

    const std::size_t N = g.size();
    // Predecessors among non-terminal nodes (successors of a node are distinct).
    std::vector<std::uint32_t> pred_first(N + 1, 0), preds;
    for (std::size_t i = 0; i < N; ++i) {
        if (g[i].terminal) continue;
        for (std::uint32_t e = g[i].first; e < g[i].first + g[i].count; ++e) ++pred_first[edges[e] + 1];
    }
    for (std::size_t i = 0; i < N; ++i) pred_first[i + 1] += pred_first[i];
    preds.resize(pred_first[N]);
    {
        std::vector<std::uint32_t> fill(pred_first.begin(), pred_first.end() - 1);
        for (std::size_t i = 0; i < N; ++i) {
            if (g[i].terminal) continue;
            for (std::uint32_t e = g[i].first; e < g[i].first + g[i].count; ++e) {
                preds[fill[edges[e]]++] = static_cast<std::uint32_t>(i);
            }
        }
    }

    // ---- Safety: greatest fixed point Z_X (SCANSIONE 2.3). Start with every
    // non-terminal node in Z and remove the nodes that violate the closure
    // condition until none does. cnt = good successors (X to move) or bad
    // successors (Y to move).
    auto gfp = [&](Player x) {
        auto nl_term = [&](std::uint32_t j) { return x == Player::W ? g[j].t.nl_w : g[j].t.nl_b; };
        std::vector<char> in(N, 0);
        std::vector<std::uint32_t> cnt(N, 0);
        std::vector<std::uint32_t> queue;
        for (std::size_t i = 0; i < N; ++i) {
            if (g[i].terminal) continue;
            in[i] = 1;
        }
        for (std::size_t i = 0; i < N; ++i) {
            if (g[i].terminal) continue;
            std::uint32_t c = 0;
            for (std::uint32_t e = g[i].first; e < g[i].first + g[i].count; ++e) {
                const std::uint32_t j = edges[e];
                const bool good = g[j].terminal ? nl_term(j) : true;  // non-terminal: in Z initially
                if (g[i].side == x ? good : !good) ++c;
            }
            cnt[i] = c;
            if (g[i].side == x ? c == 0 : c > 0) {
                in[i] = 0;
                queue.push_back(static_cast<std::uint32_t>(i));
            }
        }
        while (!queue.empty()) {
            const std::uint32_t j = queue.back();
            queue.pop_back();
            for (std::uint32_t k = pred_first[j]; k < pred_first[j + 1]; ++k) {
                const std::uint32_t p = preds[k];
                if (!in[p]) continue;
                if (g[p].side == x) {
                    if (--cnt[p] == 0) {
                        in[p] = 0;
                        queue.push_back(p);
                    }
                } else {
                    in[p] = 0;  // a successor left Z: the opponent can leave
                    queue.push_back(p);
                }
            }
        }
        return in;
    };
    const std::vector<char> nlw = gfp(Player::W);
    const std::vector<char> nlb = gfp(Player::B);

    // ---- Diagnostic: attractor A_P (least fixed point) of the set where P wins.
    auto attractor = [&](Player p) {
        auto wins_term = [&](std::uint32_t j) { return seen_by(g[j].side, p, g[j].t.value) == Value::V; };
        std::vector<char> in(N, 0);
        std::vector<std::uint32_t> need(N, 0);
        std::vector<std::uint32_t> queue;
        for (std::size_t i = 0; i < N; ++i) {
            if (g[i].terminal) continue;
            std::uint32_t c = g[i].side == p ? 1 : g[i].count;
            for (std::uint32_t e = g[i].first; e < g[i].first + g[i].count && c > 0; ++e) {
                const std::uint32_t j = edges[e];
                if (g[j].terminal && wins_term(j)) c = g[i].side == p ? 0 : c - 1;
            }
            need[i] = c;
            if (c == 0) {
                in[i] = 1;
                queue.push_back(static_cast<std::uint32_t>(i));
            }
        }
        while (!queue.empty()) {
            const std::uint32_t j = queue.back();
            queue.pop_back();
            for (std::uint32_t k = pred_first[j]; k < pred_first[j + 1]; ++k) {
                const std::uint32_t q = preds[k];
                if (in[q]) continue;
                if (g[q].side == p) {
                    need[q] = 0;
                } else {
                    --need[q];
                }
                if (need[q] == 0) {
                    in[q] = 1;
                    queue.push_back(q);
                }
            }
        }
        return in;
    };
    const std::vector<char> win_w = attractor(Player::W);
    const std::vector<char> win_b = attractor(Player::B);

    ++stats_.expansions;
    std::uint64_t count = 0;
    for (std::size_t i = 0; i < N; ++i) {
        if (g[i].terminal) continue;
        ++count;
        if (win_w[i] && win_b[i]) throw ScanFailure("attrattori non disgiunti in " + inst_.show(keys[i]));
        // Determinacy of finite reachability games: NL_X = complement of the
        // attractor of the opponent. A disagreement is an internal error.
        if (static_cast<bool>(nlw[i]) == static_cast<bool>(win_b[i]) ||
            static_cast<bool>(nlb[i]) == static_cast<bool>(win_w[i])) {
            throw ScanFailure("punto fisso massimo e attrattore discordi in " + inst_.show(keys[i]));
        }
        Solved s;
        s.nl_w = nlw[i] != 0;
        s.nl_b = nlb[i] != 0;
        const Player me = g[i].side;
        if (win_w[i]) {
            s.value = me == Player::W ? Value::V : Value::S;
        } else if (win_b[i]) {
            s.value = me == Player::B ? Value::V : Value::S;
        } else {
            s.value = Value::P;
            ++stats_.draw_nodes;
        }
        memo_.put(keys[i], encode_solved(s));
    }
    stats_.nodes += count;
    stats_.max_nodes = std::max(stats_.max_nodes, count);
    // The root is node 0 and is not terminal.
    Solved s;
    s.nl_w = nlw[0] != 0;
    s.nl_b = nlb[0] != 0;
    s.value = win_w[0] ? (g[0].side == Player::W ? Value::V : Value::S)
                       : (win_b[0] ? (g[0].side == Player::B ? Value::V : Value::S) : Value::P);
    return s;
}

// ------------------------------------------------------------ per-position check
LeafCheck check_leaf(Instance& inst, Classifier& cls, Expander& exp, const NodeKey& q, Value stored,
                     std::vector<NodeKey>& succ) {
    LeafCheck r;
    const Player me = cls.side(q);
    inst.successors(q, succ);
    if (succ.empty()) throw ScanFailure("foglia senza mosse: " + inst.show(q));
    const std::vector<NodeKey> list = succ;
    bool any_nl[2] = {false, false};
    bool all_nl[2] = {true, true};
    Value best = Value::S;  // for `me`
    for (const NodeKey& s : list) {
        const Player ys = cls.side(s);
        const Cls c = cls.get(s);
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
                v = exp.solve(s);
                break;
            case Kind::Ignoto:
                throw ScanFailure("classificazione mancante per " + inst.show(s));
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
