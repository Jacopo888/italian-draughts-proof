// Audit 3: an independent retrograde solution of every position with at most
// MAXP pieces (default 3), written only from docs/REGOLE.md (own neighbour
// table, own capture generator with the N, Q, D, V priority, own fixed point;
// nothing from verify/, core/ or ref/), compared with the value that
// egdb_raw::Database::lookup (the reader used by the certificate checker)
// returns for every position of the database domain (both sides have pieces,
// neither side has a capture), both sides to move.
//
//   retro <db dir> [maxp]
//
// Game value: a player to move without moves loses; an infinite game is a
// draw (DESIGN 2.1). Win/Loss = least fixed point (attractors), rest = draw.
#include "egdb_raw/egdb_raw.hpp"

#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <unordered_map>
#include <vector>

namespace {

// ---------------------------------------------------------------- board (REGOLE 2.2)
int nb[33][4];  // directions 0 SS (up-left), 1 SD (up-right), 2 GS (down-left), 3 GD (down-right); 0 = off board
int row_of(int n) { return (n - 1) / 4; }
void build_neighbours() {
    for (int n = 1; n <= 32; ++n) {
        const int r = (n - 1) / 4, c = 2 * ((n - 1) % 4) + (r % 2);
        const int dr[4] = {-1, -1, 1, 1}, dc[4] = {-1, 1, -1, 1};
        for (int d = 0; d < 4; ++d) {
            const int r2 = r + dr[d], c2 = c + dc[d];
            nb[n][d] = (r2 < 0 || r2 > 7 || c2 < 0 || c2 > 7) ? 0 : 4 * r2 + c2 / 2 + 1;
        }
    }
}

// piece codes: 0 empty, 1 white man, 2 white king, 3 black man, 4 black king
struct Pos {
    std::array<std::uint8_t, 33> b{};  // squares 1..32
    int side = 0;                      // 0 white, 1 black to move
};
bool white(int p) { return p == 1 || p == 2; }
bool black(int p) { return p == 3 || p == 4; }
bool king(int p) { return p == 2 || p == 4; }
bool mine(int p, int side) { return side == 0 ? white(p) : black(p); }
bool theirs(int p, int side) { return side == 0 ? black(p) : white(p); }
bool may_go(int p, int d) {
    if (king(p)) return true;
    return white(p) ? (d == 0 || d == 1) : (d == 2 || d == 3);
}
bool promotes(int p, int sq) { return (p == 1 && row_of(sq) == 0) || (p == 3 && row_of(sq) == 7); }

std::uint64_t key(const Pos& p) {
    std::uint64_t occ = 0, kinds = 0;
    int i = 0;
    for (int n = 1; n <= 32; ++n) {
        if (p.b[n]) {
            occ |= 1ull << (n - 1);
            kinds |= std::uint64_t(p.b[n] - 1) << (3 * i);
            ++i;
        }
    }
    return occ | (kinds << 32) | (std::uint64_t(p.side) << 63);
}

struct Seq {
    int from, to;
    std::vector<int> taken;  // squares, in order
    int q;                   // capturing piece is a king
    std::vector<int> v;      // 1 = king taken
};

void jumps(Pos& p, int piece, int from, int at, std::vector<int>& taken, std::vector<int>& v, std::vector<Seq>& out) {
    bool any = false;
    // a man that reached the far row ends the capture (REGOLE 4.4)
    if (!(taken.size() > 0 && promotes(piece, at))) {
        for (int d = 0; d < 4; ++d) {
            if (!may_go(piece, d)) continue;
            const int m = nb[at][d];
            if (!m) continue;
            const int t = nb[m][d];
            if (!t) continue;
            const int victim = p.b[m];
            if (!theirs(victim, white(piece) ? 0 : 1)) continue;
            if (!king(piece) && king(victim)) continue;  // a man does not take a king
            if (std::find(taken.begin(), taken.end(), m) != taken.end()) continue;
            if (p.b[t] != 0 && t != from) continue;  // landing square free (the start square is free)
            if (t == from) {
                // free: the capturing piece left it
            }
            any = true;
            taken.push_back(m);
            v.push_back(king(victim) ? 1 : 0);
            jumps(p, piece, from, t, taken, v, out);
            taken.pop_back();
            v.pop_back();
        }
    }
    if (!any && !taken.empty()) out.push_back(Seq{from, at, taken, king(piece) ? 1 : 0, v});
}

bool better(const Seq& a, const Seq& b) {  // a beats b
    if (a.taken.size() != b.taken.size()) return a.taken.size() > b.taken.size();
    if (a.q != b.q) return a.q > b.q;
    const int da = std::count(a.v.begin(), a.v.end(), 1), db = std::count(b.v.begin(), b.v.end(), 1);
    if (da != db) return da > db;
    return a.v > b.v;  // lexicographic, same length
}

void successors(const Pos& p0, std::vector<Pos>& out) {
    out.clear();
    Pos p = p0;
    std::vector<Seq> seqs;
    for (int n = 1; n <= 32; ++n) {
        if (!mine(p.b[n], p.side)) continue;
        const int piece = p.b[n];
        std::vector<int> taken, v;
        p.b[n] = 0;  // the start square is free during the capture
        jumps(p, piece, n, n, taken, v, seqs);
        p.b[n] = piece;
    }
    if (!seqs.empty()) {
        std::vector<const Seq*> best;
        for (const Seq& s : seqs) {
            bool beaten = false;
            for (const Seq& t : seqs) beaten = beaten || better(t, s);
            if (!beaten) best.push_back(&s);
        }
        for (const Seq* s : best) {
            Pos q = p;
            const int piece = q.b[s->from];
            q.b[s->from] = 0;
            for (int m : s->taken) q.b[m] = 0;
            q.b[s->to] = promotes(piece, s->to) ? (piece == 1 ? 2 : 4) : piece;
            q.side = 1 - p.side;
            out.push_back(q);
        }
    } else {
        for (int n = 1; n <= 32; ++n) {
            const int piece = p.b[n];
            if (!mine(piece, p.side)) continue;
            for (int d = 0; d < 4; ++d) {
                if (!may_go(piece, d)) continue;
                const int t = nb[n][d];
                if (!t || p.b[t]) continue;
                Pos q = p;
                q.b[n] = 0;
                q.b[t] = promotes(piece, t) ? (piece == 1 ? 2 : 4) : piece;
                q.side = 1 - p.side;
                out.push_back(q);
            }
        }
    }
    std::sort(out.begin(), out.end(), [](const Pos& a, const Pos& b) { return key(a) < key(b); });
    out.erase(std::unique(out.begin(), out.end(), [](const Pos& a, const Pos& b) { return key(a) == key(b); }), out.end());
}

bool has_capture(const Pos& p0, int side) {
    Pos p = p0;
    p.side = side;
    for (int n = 1; n <= 32; ++n) {
        const int piece = p.b[n];
        if (!mine(piece, side)) continue;
        for (int d = 0; d < 4; ++d) {
            if (!may_go(piece, d)) continue;
            const int m = nb[n][d];
            if (!m) continue;
            const int t = nb[m][d];
            if (!t || p.b[t]) continue;
            if (!theirs(p.b[m], side)) continue;
            if (!king(piece) && king(p.b[m])) continue;
            return true;
        }
    }
    return false;
}

std::uint32_t egdb_bit(int n) { return 1u << (4 * ((n - 1) / 4) + (3 - (n - 1) % 4)); }  // FORMATO 3.1

}  // namespace

int main(int argc, char** argv) {
    if (argc < 2) {
        std::fprintf(stderr, "uso: retro <db> [maxp]\n");
        return 2;
    }
    const int MAXP = argc > 2 ? std::atoi(argv[2]) : 3;
    build_neighbours();
    // all valid positions with 1..MAXP pieces (a colour may have none), both sides to move
    std::vector<Pos> all;
    std::unordered_map<std::uint64_t, std::uint32_t> idx;
    std::vector<int> sq(MAXP);
    for (int k = 1; k <= MAXP; ++k) {
        std::vector<int> c(k);
        for (int i = 0; i < k; ++i) c[i] = i + 1;
        while (true) {
            int total = 1;
            for (int i = 0; i < k; ++i) total *= 4;
            for (int code = 0; code < total; ++code) {
                Pos p;
                int x = code;
                bool ok = true;
                for (int i = 0; i < k; ++i) {
                    const int piece = x % 4 + 1;
                    x /= 4;
                    if ((piece == 1 && row_of(c[i]) == 0) || (piece == 3 && row_of(c[i]) == 7)) ok = false;
                    p.b[c[i]] = static_cast<std::uint8_t>(piece);
                }
                if (!ok) continue;
                for (int s = 0; s < 2; ++s) {
                    p.side = s;
                    idx.emplace(key(p), static_cast<std::uint32_t>(all.size()));
                    all.push_back(p);
                }
            }
            int i = k - 1;
            while (i >= 0 && c[i] == 32 - (k - 1 - i)) --i;
            if (i < 0) break;
            ++c[i];
            for (int j = i + 1; j < k; ++j) c[j] = c[j - 1] + 1;
        }
    }
    const std::size_t N = all.size();
    std::printf("positions %zu\n", N);
    // successor lists
    std::vector<std::uint32_t> first(N + 1), edges;
    std::vector<Pos> succ;
    for (std::size_t i = 0; i < N; ++i) {
        first[i] = static_cast<std::uint32_t>(edges.size());
        successors(all[i], succ);
        for (const Pos& q : succ) {
            auto it = idx.find(key(q));
            if (it == idx.end()) {
                std::printf("successor outside the set\n");
                return 3;
            }
            edges.push_back(it->second);
        }
    }
    first[N] = static_cast<std::uint32_t>(edges.size());
    // retrograde: value for the side to move, 1 win, 2 loss, 0 draw/unknown
    std::vector<std::vector<std::uint32_t>> pred(N);
    for (std::size_t i = 0; i < N; ++i)
        for (std::uint32_t e = first[i]; e < first[i + 1]; ++e) pred[edges[e]].push_back(static_cast<std::uint32_t>(i));
    std::vector<std::uint8_t> val(N, 0);
    std::vector<std::uint32_t> left(N), queue;
    for (std::size_t i = 0; i < N; ++i) {
        left[i] = first[i + 1] - first[i];
        if (left[i] == 0) {
            val[i] = 2;
            queue.push_back(static_cast<std::uint32_t>(i));
        }
    }
    for (std::size_t h = 0; h < queue.size(); ++h) {
        const std::uint32_t j = queue[h];
        for (std::uint32_t q : pred[j]) {
            if (val[q]) continue;
            if (val[j] == 2) {
                val[q] = 1;
                queue.push_back(q);
            } else if (--left[q] == 0) {
                val[q] = 2;
                queue.push_back(q);
            }
        }
    }
    // comparison on the database domain
    auto db = egdb_raw::Database::open(argv[1], 10, egdb_raw::Database::Loading::OnFirstUse);
    std::uint64_t compared = 0, same = 0, diff[4][4] = {};
    int shown = 0;
    std::uint64_t per_n[11] = {};
    for (std::size_t i = 0; i < N; ++i) {
        const Pos& p = all[i];
        int w = 0, b = 0;
        egdb_raw::Position e;
        for (int n = 1; n <= 32; ++n) {
            const int x = p.b[n];
            if (!x) continue;
            if (white(x)) ++w, e.white |= egdb_bit(n);
            if (black(x)) ++b, e.black |= egdb_bit(n);
            if (king(x)) e.kings |= egdb_bit(n);
        }
        if (w == 0 || b == 0 || w + b < 2) continue;
        if (first[i + 1] == first[i]) continue;  // no moves: the rule, not the database
        if (has_capture(p, p.side) || has_capture(p, 1 - p.side)) continue;
        e.to_move = p.side == 0 ? egdb_raw::Color::White : egdb_raw::Color::Black;
        const egdb_raw::Result r = db->lookup(e);
        int dbv = r == egdb_raw::Result::Win ? 1 : r == egdb_raw::Result::Loss ? 2 : r == egdb_raw::Result::Draw ? 0 : 3;
        ++compared;
        ++per_n[w + b];
        if (dbv == val[i]) {
            ++same;
        } else {
            ++diff[val[i]][dbv];
            if (shown++ < 20) {
                std::printf("DIFF side %c", p.side ? 'B' : 'W');
                for (int n = 1; n <= 32; ++n)
                    if (p.b[n]) std::printf(" %d:%c", n, "-mMbB"[p.b[n]]);  // m white man, M white king, b black man, B black king
                std::printf(" retro %d db %s\n", val[i], egdb_raw::result_name(r));
            }
        }
    }
    std::printf("compared %llu same %llu (by pieces:", (unsigned long long)compared, (unsigned long long)same);
    for (int n = 2; n <= MAXP; ++n) std::printf(" %d:%llu", n, (unsigned long long)per_n[n]);
    std::printf(")\n");
    for (int a = 0; a < 3; ++a)
        for (int c = 0; c < 4; ++c)
            if (diff[a][c]) std::printf("retro %d db %d : %llu\n", a, c, (unsigned long long)diff[a][c]);
    std::uint64_t wins = 0, losses = 0, draws = 0;
    for (std::size_t i = 0; i < N; ++i) (val[i] == 1 ? wins : val[i] == 2 ? losses : draws)++;
    std::printf("retro values: win %llu loss %llu draw %llu\n", (unsigned long long)wins, (unsigned long long)losses,
                (unsigned long long)draws);
    return compared == same ? 0 : 1;
}
