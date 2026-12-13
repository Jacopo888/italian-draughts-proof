// serb_spezza -- untrusted measurement tool (docs/worklog/VERIFICATION_AND_STARTUP.md).
//
// Splits a closed binary certificate C (no references, no exits) into
//   - a glue certificate G: same type, goal and root as C; its records are the
//     top of the proof (a breadth-first prefix from the root over the proof
//     edges); every node on the boundary of that prefix is an exit of G;
//   - N piece certificates P_j without references: each is the set of C's records
//     reachable from its seeds (boundary nodes) along the proof edges, so it is
//     closed in itself. Records reachable from two pieces are written in both.
// Proof edges: `scelta` -> its witness; `tutte` -> every successor (generated
// with the verifier's own generator); `foglia` -> none.
// G's exits point to the piece that holds the boundary node (CERTIFICATE_SPEC 4.1:
// any node of the referred certificate, not only its root).
//
// Nothing here is trusted: every file written is checked by the unmodified
// verifier. The tool reads C with the verifier's library (full integrity pass).
//
// usage: serb_spezza <cert.bin> <N> <out-dir> [seeds-per-piece=64] [threads=8]
// writes <out-dir>/glue.bin, piece_<j>.bin and pezzi.tsv:
//   glue  <file> <records> <exits> <refs> <root FEN>
//   piece <file> <records> <seeds> <root FEN>
//   info  <key> <value>
#include "dama_verify/cert.hpp"

#include <algorithm>
#include <chrono>
#include <cstring>
#include <fstream>
#include <iostream>
#include <thread>

using namespace dv::cert;
using u32 = std::uint32_t;
using u64 = std::uint64_t;

namespace {

double since(std::chrono::steady_clock::time_point t) {
    return std::chrono::duration<double>(std::chrono::steady_clock::now() - t).count();
}

struct Graph {
    std::vector<u64> off;  // CSR
    std::vector<u32> to;
    u32 deg(u32 i) const { return u32(off[i + 1] - off[i]); }
};

std::string write_cert(const std::string& path, const Content& c) {
    const std::string bytes = write_binary(c);
    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    out.write(bytes.data(), std::streamsize(bytes.size()));
    if (!out) throw std::runtime_error("cannot write " + path);
    return bytes.substr(bytes.size() - 32);  // content hash (5.5.6)
}

}  // namespace

int main(int argc, char** argv) try {
    if (argc < 4) {
        std::cerr << "usage: serb_spezza <cert.bin> <N> <out-dir> [seeds-per-piece=64] [threads=8]\n";
        return 2;
    }
    const std::string path = argv[1], dir = argv[3];
    const u32 N = u32(std::stoul(argv[2]));
    const u64 per = argc > 4 ? std::stoull(argv[4]) : 64;
    const unsigned T = argc > 5 ? unsigned(std::stoul(argv[5])) : 8;
    const auto t0 = std::chrono::steady_clock::now();

    std::unique_ptr<Instance> inst = make_dama_instance(nullptr);
    BlockCache cache(u64(1) << 36);
    Content c;
    try {
        std::unique_ptr<Certificate> cert = open_binary_certificate(path, cache);
        c = read_content(*cert, *inst);
    } catch (const Violation& v) {
        std::cerr << "certificate not readable: " << v.code << " " << v.detail << "\n";
        return 1;
    }
    if (!c.refs.empty() || !c.exits.empty()) {
        std::cerr << "only closed certificates (no references, no exits)\n";
        return 2;
    }
    const std::vector<Record>& R = c.records;
    const u32 M = u32(R.size());
    const double t_read = since(t0);

    auto find = [&](const NodeKey& k) -> int64_t {
        auto it = std::lower_bound(R.begin(), R.end(), k, [](const Record& r, const NodeKey& key) {
            return std::memcmp(r.node.data(), key.data(), 13) < 0;
        });
        if (it == R.end() || it->node != k) return -1;
        return it - R.begin();
    };

    // Proof edges, in parallel (one generator per thread).
    const auto t1 = std::chrono::steady_clock::now();
    std::vector<std::vector<u64>> loff(T);
    std::vector<std::vector<u32>> lto(T);
    std::vector<u64> missing(T, 0);
    std::vector<std::thread> th;
    for (unsigned t = 0; t < T; ++t) {
        th.emplace_back([&, t] {
            std::unique_ptr<Instance> gen = make_dama_instance(nullptr);
            std::vector<NodeKey> succ;
            const u32 lo = u32(u64(M) * t / T), hi = u32(u64(M) * (t + 1) / T);
            loff[t].reserve(hi - lo);
            for (u32 i = lo; i < hi; ++i) {
                loff[t].push_back(lto[t].size());
                if (R[i].genre == Genre::Scelta) {
                    succ.assign(1, R[i].witness);
                } else if (R[i].genre == Genre::Tutte) {
                    gen->successors(R[i].node, succ);
                } else {
                    continue;
                }
                for (const NodeKey& s : succ) {
                    const int64_t j = find(s);
                    if (j < 0) ++missing[t];
                    else lto[t].push_back(u32(j));
                }
            }
        });
    }
    for (auto& x : th) x.join();
    Graph g;
    g.off.reserve(u64(M) + 1);
    for (unsigned t = 0; t < T; ++t) {
        const u64 base = g.to.size();
        for (u64 o : loff[t]) g.off.push_back(base + o);
        g.to.insert(g.to.end(), lto[t].begin(), lto[t].end());
        std::vector<u32>().swap(lto[t]);
    }
    g.off.push_back(g.to.size());
    u64 miss = 0;
    for (u64 m : missing) miss += m;
    if (miss) {
        std::cerr << miss << " proof edges leave the certificate: not a closed certificate\n";
        return 1;
    }
    const double t_edges = since(t1);

    // Glue: breadth-first prefix from the root until the boundary has N*per nodes.
    const int64_t r0 = find(c.header.root);
    if (r0 < 0) {
        std::cerr << "root without record\n";
        return 1;
    }
    std::vector<std::uint8_t> seen(M, 0);
    std::vector<u32> q{u32(r0)};
    seen[r0] = 1;
    std::size_t head = 0;
    const u64 want = u64(N) * per;
    while (head < q.size() && q.size() - head < want) {
        const u32 x = q[head++];
        for (u64 e = g.off[x]; e < g.off[x + 1]; ++e) {
            if (!seen[g.to[e]]) {
                seen[g.to[e]] = 1;
                q.push_back(g.to[e]);
            }
        }
    }
    const std::vector<u32> interior(q.begin(), q.begin() + std::ptrdiff_t(head));
    const std::vector<u32> seeds(q.begin() + std::ptrdiff_t(head), q.end());
    std::vector<std::uint8_t>().swap(seen);

    // Pieces: seeds in breadth-first order, greedy fill up to a target size;
    // the target is chosen by bisection to minimise the largest piece.
    std::vector<u32> mark(M), owner(M);
    std::vector<u32> stack;
    std::vector<u32> seed_piece(seeds.size());
    auto assign = [&](u64 target, std::vector<std::vector<u32>>* lists) {
        std::fill(mark.begin(), mark.end(), 0);
        std::fill(owner.begin(), owner.end(), 0);
        std::vector<u64> size(1, 0);
        u32 j = 0;
        for (std::size_t s = 0; s < seeds.size(); ++s) {
            const u32 f = seeds[s];
            if (owner[f]) {  // already a record of an earlier piece: the exit points there
                seed_piece[s] = owner[f] - 1;
                continue;
            }
            if (j + 1 < N && size[j] >= target) {
                ++j;
                size.push_back(0);
            }
            seed_piece[s] = j;
            stack.assign(1, f);
            while (!stack.empty()) {
                const u32 x = stack.back();
                stack.pop_back();
                if (mark[x] == j + 1) continue;
                mark[x] = j + 1;
                if (!owner[x]) owner[x] = j + 1;
                ++size[j];
                if (lists) (*lists)[j].push_back(x);
                for (u64 e = g.off[x]; e < g.off[x + 1]; ++e) {
                    if (mark[g.to[e]] != j + 1) stack.push_back(g.to[e]);
                }
            }
        }
        return size;
    };
    const auto t2 = std::chrono::steady_clock::now();
    u64 lo = 1, hi = u64(M) + 1, best = hi, best_max = UINT64_MAX;
    for (int it = 0; it < 40 && lo < hi; ++it) {
        const u64 mid = lo + (hi - lo) / 2;
        const std::vector<u64> s = assign(mid, nullptr);
        const u64 mx = *std::max_element(s.begin(), s.end());
        if (mx < best_max) best_max = mx, best = mid;
        // the last piece too large -> raise the target of the earlier ones
        if (s.size() == N && s.back() > mid) lo = mid + 1;
        else hi = mid;
    }
    std::vector<std::vector<u32>> lists(N);
    const std::vector<u64> sizes = assign(best, &lists);
    const double t_part = since(t2);

    // Write the pieces, then the glue.
    const auto t3 = std::chrono::steady_clock::now();
    std::ofstream tsv(dir + "/pezzi.tsv");
    std::vector<Ref> refs;
    std::vector<std::uint32_t> ref_of_piece(N, 0);
    u64 total = 0;
    for (u32 j = 0; j < sizes.size(); ++j) {
        std::vector<u32>& L = lists[j];
        if (L.empty()) continue;
        const u32 root = L.front();  // its first seed
        std::sort(L.begin(), L.end());
        Content p;
        p.header = c.header;
        p.header.root = R[root].node;
        p.header.root_valid = true;
        p.header.root_text = inst->show(R[root].node);
        p.records.reserve(L.size());
        for (u32 i : L) p.records.push_back(R[i]);
        const std::string file = "piece_" + std::to_string(j) + ".bin";
        const std::string h = write_cert(dir + "/" + file, p);
        Ref r;
        std::memcpy(r.hash.data(), h.data(), 32);
        r.kind = c.header.kind;
        r.goal = c.header.goal;
        r.root = p.header.root;
        r.root_text = p.header.root_text;
        ref_of_piece[j] = u32(refs.size());
        refs.push_back(r);
        total += L.size();
        u64 nseeds = 0;
        for (std::size_t s = 0; s < seeds.size(); ++s) nseeds += seed_piece[s] == j;
        tsv << "piece " << file << " " << L.size() << " " << nseeds << " " << p.header.root_text << "\n";
        std::vector<u32>().swap(L);
    }
    Content gl;
    gl.header = c.header;
    gl.refs = refs;
    for (std::size_t s = 0; s < seeds.size(); ++s) gl.exits.push_back(Exit{R[seeds[s]].node, ref_of_piece[seed_piece[s]]});
    for (u32 i : interior) gl.records.push_back(R[i]);
    write_cert(dir + "/glue.bin", gl);
    tsv << "glue glue.bin " << gl.records.size() << " " << gl.exits.size() << " " << refs.size() << " "
        << c.header.root_text << "\n";
    const double t_write = since(t3);
    tsv << "info records " << M << "\ninfo edges " << g.to.size() << "\ninfo piece_records " << total
        << "\ninfo duplication " << double(total) / M << "\ninfo largest_piece "
        << *std::max_element(sizes.begin(), sizes.end()) << "\ninfo seconds_read " << t_read
        << "\ninfo seconds_edges " << t_edges << "\ninfo seconds_partition " << t_part << "\ninfo seconds_write "
        << t_write << "\n";
    std::cout << "records " << M << " glue " << interior.size() << " seeds " << seeds.size() << " pieces "
              << refs.size() << " piece_records " << total << " duplication " << double(total) / M << " largest "
              << *std::max_element(sizes.begin(), sizes.end()) << " seconds " << since(t0) << "\n";
    return 0;
} catch (const UsageError& e) {
    std::cerr << "error: " << e.message << "\n";
    return 2;
} catch (const std::exception& e) {
    std::cerr << "error: " << e.what() << "\n";
    return 3;
}
