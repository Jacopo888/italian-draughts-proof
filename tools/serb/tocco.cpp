// serb_tocco -- untrusted micro-benchmark (docs/worklog/VERIFICATION_AND_STARTUP.md): cost of the first
// touch and of the release of a large anonymous mapping, as the worker's table and archive.
//
// usage: serb_tocco <GiB> <threads> <4k|thp|thpc|thpp> <munmap|exit>
//   thpc = MADV_HUGEPAGE then MADV_COLLAPSE on the untouched range, as TT::promote_huge() does
//   thpp = thpc, then each thread MADV_POPULATE_WRITE on its chunk instead of storing bytes
//   prints: map, touch (threads write one byte per 4 KiB page, contiguous chunks),
//   AnonHugePages after the touch, and the munmap time (or nothing with `exit`: then the
//   caller times the process end, which frees the same pages in the kernel).
#include <sys/mman.h>

#include <chrono>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <string>
#include <thread>
#include <vector>

using Clock = std::chrono::steady_clock;
static double s(Clock::duration d) { return std::chrono::duration<double>(d).count(); }

static long smaps_kib(const char* field) {
    std::ifstream in("/proc/self/smaps_rollup");
    std::string line;
    while (std::getline(in, line)) {
        if (line.rfind(field, 0) == 0) return std::stol(line.substr(std::strlen(field)));
    }
    return -1;
}

int main(int argc, char** argv) {
    if (argc < 5) {
        std::fprintf(stderr, "usage: serb_tocco <GiB> <threads> <4k|thp|thpc|thpp> <munmap|exit>\n");
        return 2;
    }
    const std::size_t bytes = std::stoull(argv[1]) << 30;
    const unsigned T = unsigned(std::stoul(argv[2]));
    const std::string mode = argv[3];
    const bool thp = mode == "thp" || mode == "thpc" || mode == "thpp";
    const bool unmap = std::string(argv[4]) == "munmap";
    constexpr std::size_t HP = std::size_t(2) << 20;
    const auto t0 = Clock::now();
    char* m = static_cast<char*>(mmap(nullptr, bytes + HP, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0));
    if (m == MAP_FAILED) return 3;
    char* a = reinterpret_cast<char*>((reinterpret_cast<std::uintptr_t>(m) + HP - 1) / HP * HP);
    madvise(a, bytes, thp ? MADV_HUGEPAGE : MADV_NOHUGEPAGE);
#ifndef MADV_COLLAPSE
#define MADV_COLLAPSE 25
#endif
    if (mode == "thpc" || mode == "thpp") madvise(a, bytes, MADV_COLLAPSE);
    const auto t1 = Clock::now();
    std::vector<std::thread> th;
    for (unsigned t = 0; t < T; ++t) {
        th.emplace_back([=] {
            const std::size_t lo = bytes / T * t / 4096 * 4096, hi = t + 1 == T ? bytes : bytes / T * (t + 1) / 4096 * 4096;
            if (mode == "thpp" && madvise(a + lo, hi - lo, 23 /* MADV_POPULATE_WRITE */) == 0) return;
            for (std::size_t o = lo; o < hi; o += 4096) a[o] = 1;
        });
    }
    for (auto& x : th) x.join();
    const auto t2 = Clock::now();
    const long huge = smaps_kib("AnonHugePages:");
    std::printf("gib %s threads %u mode %s map %.3f touch %.3f anon_huge_gib %.1f", argv[1], T, argv[3], s(t1 - t0),
                s(t2 - t1), huge / 1048576.0);
    if (unmap) {
        const auto t3 = Clock::now();
        munmap(m, bytes + HP);
        std::printf(" munmap %.3f\n", s(Clock::now() - t3));
    } else {
        std::printf(" exit\n");
    }
    std::fflush(stdout);
    return 0;
}
