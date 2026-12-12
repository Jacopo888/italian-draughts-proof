// Differential test of the project's move generators against auditor 1's independent generator (indip.c).
//
// Compared on every position:
//   indip            : tools/audit/1/indip.c (written from docs/REGOLE.md only)
//   verify           : dv::Generator::successors (the checker's generator), plus the mask fast paths
//                      dv::has_capture (both sides), dv::has_quiet_move, dv::quiet_moves, dv::mirror
//   core             : dama::generate_successors (the solver's generator; PEXT or not depending on the build),
//                      dama::count_successors, has_capture, has_capture_either_side, has_legal_move, color_swap
//   symmetry         : succ(mirror(p)) == mirror(succ(p)) for indip
//
// Usage: diff <seed> <count> [mode]
//   mode: all (default) | rand | dense | kings | walk | caps
// Prints every disagreement (FEN of the position, the three successor lists) and a summary line.
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <random>
#include <string>
#include <vector>

#include "dama/core.hpp"
#include "dama/solver.hpp"
#include "dama_verify/rules.hpp"

extern "C" {
int indip_succ_masks(uint32_t w, uint32_t b, uint32_t k, int side, uint32_t out[][4], int* has_cap, int* nlegal);
void indip_fen(uint32_t w, uint32_t b, uint32_t k, int side, char* buf);
extern long indip_stats[5];
extern int indip_collect_stats;
}

using u32 = std::uint32_t;
struct M {
    u32 w, b, k;
    int s;
    bool operator<(const M& o) const { return std::tie(w, b, k, s) < std::tie(o.w, o.b, o.k, o.s); }
    bool operator==(const M& o) const { return w == o.w && b == o.b && k == o.k && s == o.s; }
};

static std::string fen(const M& m) {
    char buf[256];
    indip_fen(m.w, m.b, m.k, m.s, buf);
    return buf;
}

static std::vector<M> run_indip(const M& p, int& has_cap, int& nlegal) {
    static u32 out[256][4];
    int n = indip_succ_masks(p.w, p.b, p.k, p.s, out, &has_cap, &nlegal);
    std::vector<M> r;
    for (int i = 0; i < n; i++) r.push_back(M{out[i][0], out[i][1], out[i][2], (int)out[i][3]});
    std::sort(r.begin(), r.end());
    return r;
}

static dv::Masks to_dv(const M& p) { return dv::Masks{p.w, p.b, p.k, p.s}; }
static M from_dv(const dv::Masks& m) { return M{m.w, m.b, m.k, m.side}; }

static std::vector<M> run_verify(const M& p, dv::Generator& g, bool& dup, bool& err) {
    std::vector<dv::Position> out;
    std::string e;
    err = !g.successors(dv::to_position(to_dv(p)), out, &e);
    std::vector<M> r;
    for (auto& q : out) r.push_back(from_dv(dv::to_masks(q)));
    std::sort(r.begin(), r.end());
    dup = std::adjacent_find(r.begin(), r.end()) != r.end();
    return r;
}

static std::vector<M> run_core(const M& p, bool& dup, bool& thrown) {
    dama::Position q{p.w, p.b, p.k, (u32)p.s};
    static dama::SuccessorList l;
    std::vector<M> r;
    thrown = false;
    try {
        dama::generate_successors(q, l);
    } catch (...) {
        thrown = true;
        return r;
    }
    for (int i = 0; i < l.size; i++) r.push_back(M{l.pos[i].white, l.pos[i].black, l.pos[i].kings, (int)l.pos[i].side});
    std::sort(r.begin(), r.end());
    dup = std::adjacent_find(r.begin(), r.end()) != r.end();
    return r;
}

static M mirror(const M& p) {
    auto rev = [](u32 x) {
        u32 r = 0;
        for (int i = 0; i < 32; ++i) r |= ((x >> i) & 1u) << (31 - i);
        return r;
    };
    return M{rev(p.b), rev(p.w), rev(p.k), 1 - p.s};
}

static std::mt19937_64 rng;
static int rnd(int n) { return (int)(rng() % (u32)n); }

static const u32 PROMO_W = 0x0000000Fu, PROMO_B = 0xF0000000u;

// place `count` pieces of a colour on random free squares; men avoid their own promotion row
static void place(M& p, bool white, int men, int kings) {
    u32 occ = p.w | p.b;
    for (int i = 0; i < men + kings; i++) {
        bool king = i >= men;
        for (int tries = 0; tries < 200; tries++) {
            int sq = rnd(32);
            u32 bit = 1u << sq;
            if (occ & bit) continue;
            if (!king && white && (bit & PROMO_W)) continue;
            if (!king && !white && (bit & PROMO_B)) continue;
            occ |= bit;
            if (white) p.w |= bit; else p.b |= bit;
            if (king) p.k |= bit;
            break;
        }
    }
}

static M random_pos(int mode) {
    M p{0, 0, 0, rnd(2)};
    int wm, wk, bm, bk;
    switch (mode) {
        case 0:  // anything, up to 12 per side
            wm = rnd(13); wk = rnd(13 - wm); bm = rnd(13); bk = rnd(13 - bm);
            break;
        case 1:  // dense: 9..12 per side, a few kings
            wm = 6 + rnd(7); wk = rnd(13 - wm); bm = 6 + rnd(7); bk = rnd(13 - bm);
            break;
        case 2:  // many kings
            wk = 1 + rnd(8); wm = rnd(5); bk = 1 + rnd(8); bm = rnd(5);
            break;
        default:  // exotic material: up to 16 per side (not reachable, stresses capacity and long sequences)
            wm = rnd(9); wk = rnd(9); bm = rnd(9); bk = rnd(9);
            break;
    }
    place(p, true, wm, wk);
    place(p, false, bm, bk);
    return p;
}

// capture-rich: a lone king (or a few) of the side to move inside a lattice of enemy pieces on alternate squares
static M caps_pos() {
    M p{0, 0, 0, rnd(2)};
    bool white = p.s == 0;
    // enemy pieces on squares whose row is odd/even pattern: choose a random subset of the squares "between" landing squares
    u32 enemy = 0, own = 0, kings = 0;
    int par = rnd(2);
    for (int n = 1; n <= 32; n++) {
        int r = (n - 1) / 4;
        if ((r % 2) == par) {
            if (rnd(100) < 55) enemy |= 1u << (n - 1);
        }
    }
    // capturing pieces: 1..3 on the other parity rows
    int nown = 1 + rnd(3);
    for (int i = 0; i < nown; i++) {
        for (int t = 0; t < 100; t++) {
            int n = 1 + rnd(32);
            int r = (n - 1) / 4;
            u32 bit = 1u << (n - 1);
            if ((r % 2) == par || (enemy & bit) || (own & bit)) continue;
            own |= bit;
            bool k = rnd(100) < 70 || (white ? (bit & PROMO_W) : (bit & PROMO_B));
            if (k) kings |= bit;
            break;
        }
    }
    // enemy kings at random
    for (int n = 1; n <= 32; n++) {
        u32 bit = 1u << (n - 1);
        if (!(enemy & bit)) continue;
        bool must = white ? (bit & PROMO_B) : (bit & PROMO_W);
        if (must || rnd(100) < 40) kings |= bit;
    }
    // keep at most 12 enemy pieces most of the time
    while (std::popcount(enemy) > 12 && rnd(4)) {
        int n = rnd(32);
        u32 bit = 1u << n;
        enemy &= ~bit;
        kings &= ~bit;
    }
    if (white) { p.w = own; p.b = enemy; } else { p.b = own; p.w = enemy; }
    p.k = kings & (p.w | p.b);
    return p;
}

static bool valid(const M& p) {
    if (p.w & p.b) return false;
    if (p.k & ~(p.w | p.b)) return false;
    if (p.w & ~p.k & PROMO_W) return false;
    if (p.b & ~p.k & PROMO_B) return false;
    return true;
}

static long n_pos = 0, n_bad = 0, n_capt = 0, n_multi = 0, n_tie = 0;
static long max_report = 50;

static void report(const char* what, const M& p, const std::vector<M>& a, const std::vector<M>& b, const char* la,
                   const char* lb) {
    n_bad++;
    if (max_report-- <= 0) return;
    std::printf("DISAGREE %s at %s\n  %s (%zu):", what, fen(p).c_str(), la, a.size());
    for (auto& x : a) std::printf(" %s", fen(x).c_str());
    std::printf("\n  %s (%zu):", lb, b.size());
    for (auto& x : b) std::printf(" %s", fen(x).c_str());
    std::printf("\n");
}

static dv::Generator G;

static void check_solver_gen(const M& p, const std::vector<M>& si);

static void check(const M& p) {
    if (!valid(p)) return;
    n_pos++;
    {
        int h0 = 0, n0 = 0;
        auto s0 = run_indip(p, h0, n0);
        check_solver_gen(p, s0);
    }
    int hc = 0, nl = 0;
    indip_collect_stats = 1;
    auto si = run_indip(p, hc, nl);
    indip_collect_stats = 0;
    bool dupv = false, errv = false, dupc = false, thr = false;
    auto sv = run_verify(p, G, dupv, errv);
    auto sc = run_core(p, dupc, thr);
    if (hc) n_capt++;
    if (hc && nl > (int)si.size()) n_tie++;
    if (hc && si.size() > 1) n_multi++;
    if (errv) report("verify-error", p, si, sv, "indip", "verify");
    if (dupv) report("verify-dup", p, si, sv, "indip", "verify");
    if (si != sv) report("succ indip/verify", p, si, sv, "indip", "verify");
    if (thr) report("core-threw", p, si, sc, "indip", "core");
    else {
        if (dupc) report("core-dup", p, si, sc, "indip", "core");
        if (si != sc) report("succ indip/core", p, si, sc, "indip", "core");
    }
    dama::Position cq{p.w, p.b, p.k, (u32)p.s};
    std::vector<M> none;
    if (!thr && dama::count_successors(cq) != (int)si.size()) report("core count_successors", p, si, none, "indip", "-");
    if (dama::has_capture(cq) != (bool)hc) report("core has_capture", p, si, none, "indip", "-");
    if (dama::has_legal_move(cq) != !si.empty()) report("core has_legal_move", p, si, none, "indip", "-");
    // other side
    M o = p;
    o.s = 1 - p.s;
    int hco = 0, nlo = 0;
    auto so = run_indip(o, hco, nlo);
    if (dama::has_capture_either_side(cq) != (hc || hco)) report("core has_capture_either_side", p, si, none, "indip", "-");
    dv::Masks dm = to_dv(p);
    if (dv::has_capture(dm, p.s) != (bool)hc) report("verify has_capture(stm)", p, si, none, "indip", "-");
    if (dv::has_capture(dm, 1 - p.s) != (bool)hco) report("verify has_capture(other)", p, si, none, "indip", "-");
    {
        std::vector<dv::Masks> qm;
        dv::quiet_moves(dm, qm);
        if (dv::has_quiet_move(dm) != !qm.empty()) report("verify has_quiet_move", p, si, none, "indip", "-");
        if (!hc) {
            std::vector<M> qq;
            for (auto& x : qm) qq.push_back(from_dv(x));
            std::sort(qq.begin(), qq.end());
            if (qq != si) report("verify quiet_moves", p, si, qq, "indip", "verify-quiet");
        }
    }
    // symmetry
    M mp = mirror(p);
    if (!(from_dv(dv::mirror(dm)) == mp)) report("verify mirror", p, si, none, "indip", "-");
    dama::Position cs = dama::color_swap(cq);
    if (!(M{cs.white, cs.black, cs.kings, (int)cs.side} == mp)) report("core color_swap", p, si, none, "indip", "-");
    int hm = 0, nm = 0;
    auto sm = run_indip(mp, hm, nm);
    std::vector<M> mi;
    for (auto& x : si) mi.push_back(mirror(x));
    std::sort(mi.begin(), mi.end());
    if (sm != mi) report("indip symmetry", p, sm, mi, "succ(mirror)", "mirror(succ)");
}

// core's solver-facing generator (generate_solver_successors, used by the search through ordered_children):
// same set of children, sorted by solver_key_less without duplicates, correct facts flags, hash and material.
static void check_solver_gen(const M& p, const std::vector<M>& si) {
    static dama::SolverSuccessorList L;
    dama::Position cq{p.w, p.b, p.k, (u32)p.s};
    std::vector<M> none;
    for (int variant = 0; variant < 3; variant++) {
        int n;
        try {
            if (variant == 0) n = dama::generate_solver_successors(cq, dama::SolverContext{0, dama::solver_material(cq)}, L,
                                                                   dama::SolverHash::Legacy);
            else if (variant == 1) n = dama::generate_solver_successors(cq, dama::solver_context(cq), L,
                                                                        dama::SolverHash::Incremental, dama::SolverFacts::Classify);
            else n = dama::generate_solver_successors(cq, dama::SolverContext{0, 0}, L, dama::SolverHash::Legacy,
                                                       dama::SolverFacts::Classify);
        } catch (...) {
            report("solver-gen threw", p, si, none, "indip", "-");
            return;
        }
        std::vector<M> got;
        for (int i = 0; i < n; i++) got.push_back(M{L.child[i].key.white, L.child[i].key.black, L.child[i].key.kings, (int)L.child[i].key.side});
        for (int i = 1; i < n; i++)
            if (!dama::solver_key_less(L.child[i - 1].key, L.child[i].key)) { report("solver-gen order/dup", p, si, got, "indip", "solver"); break; }
        std::vector<M> sg = got;
        std::sort(sg.begin(), sg.end());
        if (sg != si) { report("succ indip/solver-gen", p, si, sg, "indip", "solver"); continue; }
        for (int i = 0; i < n; i++) {
            const auto& c = L.child[i];
            if (variant == 0 && c.hash != dama::solver_legacy_hash(c.key)) report("solver-gen legacy hash", p, si, none, "indip", "-");
            if (variant == 1 && c.hash != dama::solver_context(c.key).hash) report("solver-gen incremental hash", p, si, none, "indip", "-");
            if (variant == 1 && c.material != dama::solver_material(c.key)) report("solver-gen material", p, si, none, "indip", "-");
            if (variant >= 1) {
                const M q = got[(size_t)i];
                int hq, nq, hqo, nqo;
                auto sq = run_indip(q, hq, nq);
                M qo = q;
                qo.s = 1 - q.s;
                run_indip(qo, hqo, nqo);
                u32 want = dama::FactsValid | (sq.empty() ? dama::NoLegalMove : 0) | (hq ? dama::CaptureToMove : 0) |
                           (hqo ? dama::CaptureOther : 0);
                if (c.flags != want) {
                    char buf[200];
                    std::snprintf(buf, sizeof buf, "solver-gen facts flags (got %u want %u) child %s", c.flags, want, fen(q).c_str());
                    report(buf, p, si, none, "indip", "-");
                }
            }
        }
    }
}

static void walk() {
    M p{0xFFF00000u, 0x00000FFFu, 0u, 0};
    for (int ply = 0; ply < 200; ply++) {
        check(p);
        int hc, nl;
        auto s = run_indip(p, hc, nl);
        if (s.empty()) return;
        p = s[rnd((int)s.size())];
    }
}

static void walk_from(M p) {
    for (int ply = 0; ply < 40; ply++) {
        if (!valid(p)) return;
        check(p);
        int hc, nl;
        auto s = run_indip(p, hc, nl);
        if (s.empty()) return;
        p = s[rnd((int)s.size())];
    }
}

int main(int argc, char** argv) {
    if (argc < 3) {
        std::fprintf(stderr, "usage: diff <seed> <count> [all|rand|dense|kings|exotic|walk|caps]\n");
        return 2;
    }
    rng.seed(std::strtoull(argv[1], nullptr, 10));
    long count = std::atol(argv[2]);
    if (count <= 0) count = 1;
    std::string mode = argc > 3 ? argv[3] : "all";
    // sanity: masks layout of core equals ours (initial position)
    if (!(dama::initial_position() == dama::Position{0xFFF00000u, 0x00000FFFu, 0u, 0u})) {
        std::printf("core layout differs\n");
        return 1;
    }
    {
        dama::Position q;
        std::string e;
        const char* f = "W:W7,K14,28:B1";
        if (!dama::parse_fen(f, q, &e) || !(q == dama::Position{(1u << 6) | (1u << 13) | (1u << 27), 1u, 1u << 13, 0u})) {
            std::printf("core FEN layout differs\n");
            return 1;
        }
        dv::Position vp;
        if (!dv::parse_fen(f, vp) || !(dv::to_masks(vp) == dv::Masks{(1u << 6) | (1u << 13) | (1u << 27), 1u, 1u << 13, 0})) {
            std::printf("verify FEN layout differs\n");
            return 1;
        }
    }
    for (long i = 0; i < count; i++) {
        std::string m = mode;
        if (m == "all") {
            static const char* ms[] = {"rand", "dense", "kings", "exotic", "walk", "caps", "caps", "kings"};
            m = ms[i % 8];
        }
        if (m == "rand") check(random_pos(0));
        else if (m == "dense") walk_from(random_pos(1));
        else if (m == "kings") walk_from(random_pos(2));
        else if (m == "exotic") check(random_pos(3));
        else if (m == "walk") walk();
        else if (m == "caps") walk_from(caps_pos());
        else if (m == "fen") {
            char line[512];
            while (std::fgets(line, sizeof line, stdin)) {
                std::string t(line);
                while (!t.empty() && (t.back() == '\n' || t.back() == '\r' || t.back() == ' ')) t.pop_back();
                if (t.empty() || t[0] == '#') continue;
                dv::Position vp;
                if (!dv::parse_fen(t, vp)) { std::printf("bad fen %s\n", t.c_str()); n_bad++; continue; }
                M p = from_dv(dv::to_masks(vp));
                check(p);
                if (std::string(argv[2]) == "verbose") {
                    int hc, nl;
                    auto s = run_indip(p, hc, nl);
                    std::printf("%s ->", t.c_str());
                    for (auto& x : s) std::printf(" %s", fen(x).c_str());
                    std::printf("\n");
                }
            }
            break;
        }
    }
    std::printf("SUMMARY positions=%ld with_capture=%ld multi_successor_captures=%ld same_position_ties=%ld disagreements=%ld\n",
                n_pos, n_capt, n_multi, n_tie, n_bad);
    std::printf("RULE-LEVELS positions where the rule removed a successor position: R1=%ld R2=%ld R3=%ld R4=%ld R4alt_differs=%ld\n",
                indip_stats[1], indip_stats[2], indip_stats[3], indip_stats[4], indip_stats[0]);
    return n_bad ? 1 : 0;
}
