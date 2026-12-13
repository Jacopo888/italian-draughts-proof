// misura_pagine.cpp - cost of the first touch and of the teardown of anonymous
// memory, as the transposition table uses it (docs/worklog/WORKER_PER_JOB_COST.md).
// Measurement tool only, not part of the solver.
//
//   g++ -O2 -std=c++20 -o misura_pagine misura_pagine.cpp
//   misura_pagine <MiB of the mapping> <bytes touched (MiB, spread uniformly)> <huge 0|1> [condivisa 0|1]
//
// Maps <MiB> of anonymous memory (private, or shared with `condivisa 1`, as a
// fork server would have to share a table between jobs), advises huge pages if
// asked, then writes one 8-byte word in as many distinct 4 KiB pages as needed
// to cover <bytes touched> (pages chosen uniformly at random: the pattern of a
// hash table), and finally unmaps. Prints wall time and user/system CPU of the
// touch phase and of the unmap, page faults, and the resident memory before the
// unmap (VmRSS, and AnonHugePages / ShmemHugePages of smaps_rollup).
#include <sys/mman.h>
#include <sys/resource.h>

#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <random>
#include <string>
#include <vector>

namespace {
double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
struct Ru {
    double u, s;
    long minflt;
};
Ru ru() {
    rusage r{};
    getrusage(RUSAGE_SELF, &r);
    return {r.ru_utime.tv_sec + r.ru_utime.tv_usec * 1e-6, r.ru_stime.tv_sec + r.ru_stime.tv_usec * 1e-6, r.ru_minflt};
}
long rollup(const char* key) {
    std::ifstream f("/proc/self/smaps_rollup");
    std::string k;
    long v = 0;
    while (f >> k) {
        if (k == key) {
            f >> v;
            return v;
        }
    }
    return 0;
}
}  // namespace

int main(int argc, char** argv) {
    if (argc < 4) {
        std::fprintf(stderr, "uso: misura_pagine <MiB> <MiB toccati> <huge 0|1> [condivisa 0|1]\n");
        return 2;
    }
    const std::size_t mib = std::strtoull(argv[1], nullptr, 10), tmib = std::strtoull(argv[2], nullptr, 10);
    const bool huge = std::atoi(argv[3]) != 0, shared = argc > 4 && std::atoi(argv[4]) != 0;
    const std::size_t len = mib << 20, pages = len >> 12;
    std::size_t touch = (tmib << 20) >> 12;
    if (touch > pages) touch = pages;
    void* m = mmap(nullptr, len, PROT_READ | PROT_WRITE, (shared ? MAP_SHARED : MAP_PRIVATE) | MAP_ANONYMOUS, -1, 0);
    if (m == MAP_FAILED) {
        std::perror("mmap");
        return 1;
    }
    madvise(m, len, huge ? MADV_HUGEPAGE : MADV_NOHUGEPAGE);
    // distinct random pages (a permutation prefix)
    std::vector<std::uint32_t> idx(pages);
    for (std::size_t i = 0; i < pages; ++i) idx[i] = std::uint32_t(i);
    std::mt19937_64 g(1);
    for (std::size_t i = 0; i < touch; ++i) std::swap(idx[i], idx[i + g() % (pages - i)]);
    auto* b = static_cast<volatile std::uint64_t*>(m);
    const Ru r0 = ru();
    const double t0 = now();
    for (std::size_t i = 0; i < touch; ++i) b[(std::size_t(idx[i]) << 12) / 8 + (i & 7)] = i + 1;
    const double t1 = now();
    const Ru r1 = ru();
    const long rss = rollup("Rss:"), ah = rollup("AnonHugePages:"), sh = rollup("ShmemPmdMapped:");
    munmap(m, len);
    const double t2 = now();
    const Ru r2 = ru();
    std::printf("mappa_MiB %zu toccati_MiB %zu pagine_4k %zu huge %d condivisa %d | tocco parete %.3f utente %.3f sistema %.3f "
                "fault %ld us_per_pagina %.2f | rss_MiB %ld anon_huge_MiB %ld shmem_pmd_MiB %ld | smontaggio parete %.3f sistema %.3f\n",
                mib, tmib, touch, int(huge), int(shared), t1 - t0, r1.u - r0.u, r1.s - r0.s, r1.minflt - r0.minflt,
                touch ? (t1 - t0) * 1e6 / double(touch) : 0.0, rss >> 10, ah >> 10, sh >> 10, t2 - t1, r2.s - r1.s);
    return 0;
}
