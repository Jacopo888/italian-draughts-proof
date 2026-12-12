// simple_solver.cpp - see simple_solver.hpp. Deliberately plain.
#include "simple_solver.hpp"

#include <deque>
#include <unordered_map>
#include <unordered_set>

namespace solver {

const char* simple_name(SimpleVal v) {
    switch (v) {
        case SimpleVal::NonPerde: return "NON_PERDE";
        case SimpleVal::PerdeCerto: return "PERDE";
        case SimpleVal::PerdeIndizio: return "PERDE_INDIZIO";
        case SimpleVal::TroppoGrande: return "TROPPO_GRANDE";
    }
    return "?";
}

namespace {
// 0 internal, 1 good, 2 bad certain, 3 bad hint
int terminal(Instance& inst, const Key& k, int x, bool certo) {
    Classification c = inst.classify(k);
    int side = inst.side(k);
    if (c.kind == ClassKind::SenzaMosse) return side == x ? 2 : 1;
    if (c.kind == ClassKind::Foglia) {
        if (non_perde(side, c.value, x)) return 1;
        if (c.cert) return 2;
        return certo ? 0 : 3;
    }
    return 0;
}
}  // namespace

SimpleVal simple_fixpoint(Instance& inst, const Key& root, int x, bool certo, std::size_t max_nodes) {
    std::vector<Key> keys{root};
    std::unordered_map<Key, int, KeyHash> id{{root, 0}};
    std::vector<int> term;
    std::vector<std::vector<int>> succ;
    std::vector<Key> F;
    for (std::size_t i = 0; i < keys.size(); ++i) {
        if (keys.size() > max_nodes) return SimpleVal::TroppoGrande;
        int t = terminal(inst, keys[i], x, certo);
        term.push_back(t);
        succ.emplace_back();
        if (t != 0) continue;
        inst.successors(keys[i], F);
        for (const Key& s : F) {
            auto it = id.find(s);
            int j;
            if (it == id.end()) {
                j = int(keys.size());
                id.emplace(s, j);
                keys.push_back(s);
            } else {
                j = it->second;
            }
            succ[i].push_back(j);
        }
    }
    const std::size_t n = keys.size();
    // NON_PERDE: greatest fixed point, by plain repeated passes.
    std::vector<char> Z(n);
    for (std::size_t i = 0; i < n; ++i) Z[i] = term[i] == 1 || term[i] == 0;
    for (bool changed = true; changed;) {
        changed = false;
        for (std::size_t i = 0; i < n; ++i) {
            if (!Z[i] || term[i] != 0) continue;
            bool xnode = inst.side(keys[i]) == x;
            bool keep;
            if (xnode) {
                keep = false;
                for (int j : succ[i]) keep = keep || Z[j];
            } else {
                keep = true;
                for (int j : succ[i]) keep = keep && Z[j];
            }
            if (!keep) {
                Z[i] = 0;
                changed = true;
            }
        }
    }
    if (Z[0]) return SimpleVal::NonPerde;
    // PERDE certain: least fixed point over the certain bad terminals.
    std::vector<char> A(n);
    for (std::size_t i = 0; i < n; ++i) A[i] = term[i] == 2;
    for (bool changed = true; changed;) {
        changed = false;
        for (std::size_t i = 0; i < n; ++i) {
            if (A[i] || term[i] != 0) continue;
            bool xnode = inst.side(keys[i]) == x;
            bool in;
            if (xnode) {
                in = true;
                for (int j : succ[i]) in = in && A[j];
            } else {
                in = false;
                for (int j : succ[i]) in = in || A[j];
            }
            if (in) {
                A[i] = 1;
                changed = true;
            }
        }
    }
    if (A[0]) return SimpleVal::PerdeCerto;
    return certo ? SimpleVal::PerdeCerto /* impossible by duality */ : SimpleVal::PerdeIndizio;
}

namespace {
bool rec(Instance& inst, const Key& n, int x, bool certo, std::vector<Key>& path) {
    for (const Key& p : path)
        if (p == n) return true;  // first-cycle game (4.1)
    int t = terminal(inst, n, x, certo);
    if (t == 1) return true;
    if (t == 2 || t == 3) return false;
    std::vector<Key> F;
    inst.successors(n, F);
    path.push_back(n);
    bool xnode = inst.side(n) == x;
    bool res = !xnode;
    for (const Key& c : F) {
        bool v = rec(inst, c, x, certo, path);
        if (xnode && v) {
            res = true;
            break;
        }
        if (!xnode && !v) {
            res = false;
            break;
        }
    }
    path.pop_back();
    return res;
}
}  // namespace

bool simple_recursive(Instance& inst, const Key& root, int x, bool certo) {
    std::vector<Key> path;
    return rec(inst, root, x, certo, path);
}

}  // namespace solver
