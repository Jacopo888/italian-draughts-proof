// serb_profilo -- untrusted measurement tool (docs/worklog/VERIFICATION_AND_STARTUP.md).
//
// Where the time of `dama_verify cert` goes on a closed binary certificate: it
// repeats, with the verifier's own library and in the verifier's order, the
// operations of a full check (cert_check.cpp, read only) and times them by
// category. It is not a checker (it stops at nothing and decides nothing).
//
//   open      database open (egdb_raw, OnFirstUse, as the verifier) and file identity
//   read      phase 1: header and body: block hashes, file hash, order, index of first keys
//   records   phase 2: record_at() through the block cache
//   succ      successor generation (every record: scelta, tutte and foglia)
//   cover     membership queries for witnesses and successors (find_record / find_exit)
//   leaf      oracle foglia(q) (captures of both sides, coverage, database value)
//
// usage: serb_profilo <cert.bin> <db-dir|-> [cache-MiB=256]
#include "dama_verify/cert.hpp"
#include "dama_verify/kingsrow2.hpp"

#include <chrono>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <string>

using namespace dv::cert;
using Clock = std::chrono::steady_clock;

namespace {
double s(Clock::duration d) { return std::chrono::duration<double>(d).count(); }
long status_kib(const char* field) {
    std::ifstream in("/proc/self/status");
    std::string line;
    while (std::getline(in, line)) {
        if (line.rfind(field, 0) == 0) return std::stol(line.substr(std::string(field).size()));
    }
    return -1;
}
}  // namespace

int main(int argc, char** argv) try {
    if (argc < 3) {
        std::cerr << "usage: serb_profilo <cert.bin> <db-dir|-> [cache-MiB=256]\n";
        return 2;
    }
    const std::string path = argv[1], db = argv[2];
    const std::uint64_t cache_bytes = (argc > 3 ? std::stoull(argv[3]) : 256) << 20;
    const auto t0 = Clock::now();
    std::unique_ptr<Instance> inst = make_dama_instance(db == "-" ? nullptr : open_kingsrow2(db));
    (void)file_content_hash(path);
    const auto t1 = Clock::now();
    BlockCache cache(cache_bytes);
    std::unique_ptr<Certificate> c = open_binary_certificate(path, cache);
    c->read_header(*inst);
    c->read_body(*inst);
    const auto t2 = Clock::now();

    Clock::duration d_rec{}, d_succ{}, d_cover{}, d_leaf{};
    std::uint64_t n[4] = {0, 0, 0, 0}, nsucc = 0, ncover = 0, nleaf = 0, nleaf_db = 0;
    std::vector<NodeKey> succ;
    auto cover = [&](const NodeKey& k) {
        ++ncover;
        if (c->find_record(k)) return;
        (void)c->find_exit(k);
    };
    for (std::uint64_t i = 0; i < c->exit_count(); ++i) (void)c->exit_at(i);
    const std::uint64_t m = c->record_count();
    for (std::uint64_t i = 0; i < m; ++i) {
        auto a = Clock::now();
        const Record q = c->record_at(i);
        auto b = Clock::now();
        d_rec += b - a;
        ++n[int(q.genre)];
        inst->successors(q.node, succ);
        a = Clock::now();
        d_succ += a - b;
        nsucc += succ.size();
        if (q.genre == Genre::Scelta) {
            cover(q.witness);
        } else if (q.genre == Genre::Tutte) {
            for (const NodeKey& x : succ) cover(x);
        }
        b = Clock::now();
        d_cover += b - a;
        if (q.genre == Genre::Foglia && !succ.empty()) {
            ++nleaf;
            const LeafAnswer la = inst->leaf(q.node);
            nleaf_db += la.leaf;
            d_leaf += Clock::now() - b;
        }
    }
    const auto t3 = Clock::now();
    std::printf("records %llu scelta %llu tutte %llu foglia %llu successors %llu cover_queries %llu leaf_calls %llu "
                "leaf_db %llu\n",
                (unsigned long long)m, (unsigned long long)n[1], (unsigned long long)n[2], (unsigned long long)n[3],
                (unsigned long long)nsucc, (unsigned long long)ncover, (unsigned long long)nleaf,
                (unsigned long long)nleaf_db);
    std::printf("seconds open %.3f read %.3f records %.3f succ %.3f cover %.3f leaf %.3f phase2 %.3f total %.3f\n",
                s(t1 - t0), s(t2 - t1), s(d_rec), s(d_succ), s(d_cover), s(d_leaf), s(t3 - t2), s(t3 - t0));
    std::printf("memory hwm_kib %ld cache_mib %llu\n", status_kib("VmHWM:"),
                (unsigned long long)(cache_bytes >> 20));
    return 0;
} catch (const Violation& v) {
    std::cerr << "violation " << v.code << " " << v.detail << "\n";
    return 1;
} catch (const UsageError& e) {
    std::cerr << "error: " << e.message << "\n";
    return 2;
}
