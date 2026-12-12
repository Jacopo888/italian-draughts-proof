// Audit 3, follow-up: exhaustive comparison of the scan's reader (egdb_raw of commit 0cc0683:
// FastReader with the slice kept flat, and FastReader with checkpoints only) with the checker's
// reader (Database::lookup of the current egdb_raw, opened as cert::open_kingsrow2 does) on
// every stored value of every normalised slice with 2..8 pieces.
//
// Work item = (normalised slice m, colour c) with data. For every valid position p of material m
// with c to move (the stored orientation; enumerated independently of the index function):
//   A. new lookup(p) == old flat lookup(p) == old checkpoint lookup(p)            (the value)
//   B. q = T(p) (rotation by 180 degrees + colour exchange + other side to move; the other orientation):
//      old flat lookup(q) == old checkpoint lookup(q) == A's value                (old reader, both orientations)
//      new: format::normalize(split(q), q.to_move) == (m, c, split(p)) and coverage(q) == Stored
//      (Database::lookup uses nothing but that normalised triple after normalize(): so new lookup(q) ==
//      new lookup(p); stated, not executed, to halve the cost)
//      old locate(p) == old locate(q) == (m, c, new format::slice_index(split(p)))
//   C. the number of positions == format::slice_size(m).
// A3_INJECT set: one value of the first item is altered (to show a mismatch is reported).
// Restartable: items already in <results file> are skipped; no new item starts <seconds> after the readers are open.
//
//   exh <db dir> <threads> <results file> <seconds>
#include "egdb_raw/egdb_raw.hpp"
#include "egdb_raw/format.hpp"

#include "old_wrap.hpp"

#include <algorithm>
#include <atomic>
#include <bit>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <mutex>
#include <set>
#include <sstream>
#include <string>
#include <thread>
#include <vector>

using namespace egdb_raw;

namespace {

std::uint64_t C[33][13];
void init_binomials() {
    for (int n = 0; n <= 32; ++n) {
        C[n][0] = 1;
        for (int k = 1; k <= 12; ++k) C[n][k] = n == 0 ? 0 : C[n - 1][k - 1] + C[n - 1][k];
    }
}
// colex unranking of a k-subset of {0..n-1}
void unrank(std::uint64_t r, int k, int n, int* s) {
    int c = n - 1;
    for (int i = k - 1; i >= 0; --i) {
        while (C[c][i + 1] > r) --c;
        s[i] = c;
        r -= C[c][i + 1];
        --c;
    }
}
bool next_subset(int* s, int k, int n) {
    for (int i = 0; i < k; ++i) {
        const int limit = i + 1 < k ? s[i + 1] : n;
        if (s[i] + 1 < limit) {
            ++s[i];
            for (int j = 0; j < i; ++j) s[j] = j;
            return true;
        }
    }
    return false;
}
std::uint64_t mix(std::uint64_t x) {
    x ^= x >> 30;
    x *= 0xbf58476d1ce4e5b9ull;
    x ^= x >> 27;
    x *= 0x94d049bb133111ebull;
    return x ^ (x >> 31);
}
int code_of(Result r) {
    switch (r) {
        case Result::Win: return 0;
        case Result::Loss: return 1;
        case Result::Draw: return 2;
        case Result::Unknown: return 3;
        case Result::NotCovered: return 4;
        case Result::NotStored: return 5;
    }
    return 9;
}
std::uint32_t rev(std::uint32_t x) {
    std::uint32_t y = 0;
    for (int i = 0; i < 32; ++i)
        if (x >> i & 1u) y |= 1u << (31 - i);
    return y;
}

}  // namespace

int main(int argc, char** argv) {
    if (argc != 5) {
        std::fprintf(stderr, "uso: exh <db> <threads> <results> <seconds>\n");
        return 2;
    }
    init_binomials();
    const std::string dir = argv[1];
    const int T = std::atoi(argv[2]);
    const std::string results = argv[3];
    const double budget = std::atof(argv[4]);
    const auto t0 = std::chrono::steady_clock::now();
    auto elapsed = [&] { return std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count(); };

    std::set<std::string> done;
    {
        std::ifstream in(results);
        std::string line;
        while (std::getline(in, line)) {
            std::istringstream ls(line);
            std::string tag, item;
            ls >> tag >> item;
            if (tag == "item") done.insert(item);
        }
    }
    auto db = Database::open(dir, 10, Database::Loading::OnFirstUse);  // as cert::open_kingsrow2
    OldReader* old = old_open(dir.c_str(), T);
    std::printf("new manifest %s\nold manifest %s\nopened in %.0f s, items done before: %zu\n", db->manifest().sha256_hex.c_str(),
                old_manifest(old), elapsed(), done.size());
    if (db->manifest().sha256_hex != old_manifest(old)) return 3;
    std::fflush(stdout);
    const double t_open = elapsed();  // the budget counts from here
    FILE* out = std::fopen(results.c_str(), "a");

    int items_now = 0, stopped = 0;
    const bool inject = std::getenv("A3_INJECT") != nullptr;  // negative control: alter one value of the first item
    for (int n = 2; n <= 8; ++n) {
        for (const Material& m : format::normalized_slices(n)) {
            for (int c = 0; c < 2; ++c) {
                const Color col = c ? Color::White : Color::Black;
                char name[64];
                std::snprintf(name, sizeof name, "%d%d%d%d_%c", m.bm, m.bk, m.wm, m.wk, c ? 'w' : 'b');
                Color nc;
                format::normalized_material(m, col, &nc);
                if (nc != col) continue;  // self-mirrored material, White to move: read as (m, Black), the item above
                if (db->coverage(m, col) != Coverage::Stored) {
                    std::printf("not stored %s: %s\n", name,
                                db->coverage(m, col) == Coverage::NotStored ? "NotStored" : "other");
                    continue;
                }
                if (done.count(name)) continue;
                if (elapsed() - t_open > budget) {
                    ++stopped;
                    continue;
                }
                const double s0 = elapsed();
                old_keep_flat(old, m.bm, m.bk, m.wm, m.wk, c == 1, T);
                const int nm = m.bm + m.wm, nk = m.bk + m.wk;
                const std::uint64_t men_sets = C[32][nm];
                std::atomic<std::uint64_t> next{0}, positions{0}, bad_value{0}, bad_map{0}, digest{0}, hist[6];
                for (auto& h : hist) h = 0;
                std::mutex mu;
                auto report = [&](const char* what, const Position& p, int a, int b, int d) {
                    std::lock_guard<std::mutex> l(mu);
                    std::fprintf(out, "MISMATCH %s %s b=%08x w=%08x k=%08x tomove=%c new=%d oldflat=%d oldcp=%d\n", name, what, p.black,
                                 p.white, p.kings, p.to_move == Color::White ? 'W' : 'B', a, b, d);
                    std::fflush(out);
                };
                const std::uint64_t chunk = std::max<std::uint64_t>(1, men_sets / (T * 256ull));
                auto worker = [&] {
                    std::uint64_t lpos = 0, lbadv = 0, lbadm = 0, ldig = 0, lh[6] = {};
                    int ms[12], kw[12], mw[12], ks[12], freesq[32];
                    for (;;) {
                        const std::uint64_t r0 = next.fetch_add(chunk);
                        if (r0 >= men_sets) break;
                        const std::uint64_t r1 = std::min(men_sets, r0 + chunk);
                        unrank(r0, nm, 32, ms);
                        for (std::uint64_t r = r0; r < r1; ++r) {
                            // colour words of the men: 0 = black, 1 = white, sorted then next_permutation
                            for (int i = 0; i < nm; ++i) mw[i] = i < m.bm ? 0 : 1;
                            std::uint32_t occ = 0;
                            for (int i = 0; i < nm; ++i) occ |= 1u << ms[i];
                            int f = 0;
                            for (int b = 0; b < 32; ++b)
                                if (!(occ >> b & 1u)) freesq[f++] = b;
                            do {
                                std::uint32_t bmen = 0, wmen = 0;
                                for (int i = 0; i < nm; ++i) (mw[i] ? wmen : bmen) |= 1u << ms[i];
                                if ((bmen & 0xF0000000u) || (wmen & 0x0000000Fu)) continue;  // man on its promotion row
                                if (nk > 0) unrank(0, nk, 32 - nm, ks);
                                do {
                                    for (int i = 0; i < nk; ++i) kw[i] = i < m.bk ? 0 : 1;
                                    do {
                                        Position p;
                                        p.black = bmen;
                                        p.white = wmen;
                                        for (int i = 0; i < nk; ++i) {
                                            const std::uint32_t bit = 1u << freesq[ks[i]];
                                            (kw[i] ? p.white : p.black) |= bit;
                                            p.kings |= bit;
                                        }
                                        p.to_move = col;
                                        ++lpos;
                                        // A
                                        int a = code_of(db->lookup(p));
                                        if (inject && items_now == 0 && lpos == 1 && a <= 2) a = (a + 1) % 3;  // negative control
                                        OldPos op{p.black, p.white, p.kings, c == 1};
                                        const int b = old_lookup_flat(old, op), d = old_lookup_cp(old, op);
                                        if (a != b || a != d || a > 2) {
                                            ++lbadv;
                                            report("value", p, a, b, d);
                                        }
                                        if (a <= 2) ++lh[a]; else ++lh[3];
                                        // B
                                        Position q;
                                        q.black = rev(p.white);
                                        q.white = rev(p.black);
                                        q.kings = rev(p.kings);
                                        q.to_move = c ? Color::Black : Color::White;
                                        OldPos oq{q.black, q.white, q.kings, q.to_move == Color::White};
                                        const int bq = old_lookup_flat(old, oq), dq = old_lookup_cp(old, oq);
                                        if (bq != a || dq != a) {
                                            ++lbadv;
                                            report("value_mirror_old", q, a, bq, dq);
                                        }
                                        const format::Pieces pp = format::split(p);
                                        const format::Normalized nq = format::normalize(format::split(q), q.to_move);
                                        const std::uint64_t idx = format::slice_index(pp);
                                        bool ok = nq.material == m && nq.to_move == col && nq.pieces.bm == pp.bm &&
                                                  nq.pieces.bk == pp.bk && nq.pieces.wm == pp.wm && nq.pieces.wk == pp.wk &&
                                                  db->coverage(format::count(format::split(q)), q.to_move) == Coverage::Stored &&
                                                  idx < format::slice_size(m);
                                        int om[4], oqm[4];
                                        bool ow = false, oqw = false;
                                        std::uint64_t oi = 0, oqi = 0;
                                        ok = ok && old_locate(old, op, om, ow, oi) && old_locate(old, oq, oqm, oqw, oqi);
                                        ok = ok && om[0] == m.bm && om[1] == m.bk && om[2] == m.wm && om[3] == m.wk && ow == (c == 1) &&
                                             oi == idx && oqm[0] == om[0] && oqm[1] == om[1] && oqm[2] == om[2] && oqm[3] == om[3] &&
                                             oqw == ow && oqi == oi;
                                        if (!ok) {
                                            ++lbadm;
                                            report("mapping", p, a, b, d);
                                        }
                                        ldig += mix(idx * 8 + static_cast<std::uint64_t>(a));
                                    } while (std::next_permutation(kw, kw + nk));
                                } while (nk > 0 && next_subset(ks, nk, 32 - nm));
                            } while (std::next_permutation(mw, mw + nm));
                            next_subset(ms, nm, 32);
                        }
                    }
                    positions += lpos;
                    bad_value += lbadv;
                    bad_map += lbadm;
                    digest += ldig;
                    for (int i = 0; i < 6; ++i) hist[i] += lh[i];
                };
                std::vector<std::thread> th;
                for (int t = 0; t < T; ++t) th.emplace_back(worker);
                for (auto& x : th) x.join();
                old_drop_flat(old, m.bm, m.bk, m.wm, m.wk, c == 1);
                const std::uint64_t size = format::slice_size(m);
                std::fprintf(out,
                             "item %s pieces %d positions %llu slice_size %llu count %s value_mismatches %llu mapping_mismatches %llu "
                             "W %llu L %llu D %llu other %llu digest %016llx seconds %.0f\n",
                             name, n, (unsigned long long)positions.load(), (unsigned long long)size,
                             positions.load() == size ? "OK" : "WRONG", (unsigned long long)bad_value.load(),
                             (unsigned long long)bad_map.load(), (unsigned long long)hist[0].load(), (unsigned long long)hist[1].load(),
                             (unsigned long long)hist[2].load(), (unsigned long long)hist[3].load(), (unsigned long long)digest.load(),
                             elapsed() - s0);
                std::fflush(out);
                std::printf("item %s %llu positions, %.0f s\n", name, (unsigned long long)positions.load(), elapsed() - s0);
                std::fflush(stdout);
                ++items_now;
            }
        }
    }
    std::printf("items this run %d, items left %d, %.0f s\n", items_now, stopped, elapsed());
    std::fclose(out);
    return stopped == 0 ? 0 : 10;
}
