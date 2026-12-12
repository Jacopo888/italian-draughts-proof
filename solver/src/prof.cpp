// prof.cpp - see prof.hpp. Empty unless SOLVER_PROFILE is defined.
#include "prof.hpp"

#ifdef SOLVER_PROFILE
#include <chrono>
#include <cstdlib>
#include <ctime>
#if defined(__x86_64__) || defined(__i386__)
#include <x86intrin.h>
#endif

namespace solver::prof {

State g;

namespace {
const char* const kNames[] = {
#define SOLVER_PROF_NAME(n) #n,
    SOLVER_PROF_SECTIONS(SOLVER_PROF_NAME)
#undef SOLVER_PROF_NAME
};
struct Start {
    std::uint64_t t0;
    std::chrono::steady_clock::time_point c0;
    Start() {
        grow();
        g.stack[0] = altro;
        t0 = now();
        g.last = t0;
        c0 = std::chrono::steady_clock::now();
    }
} start;
}  // namespace

std::uint64_t now() {
#if defined(__x86_64__) || defined(__i386__)
    return __rdtsc();
#else
    timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return std::uint64_t(ts.tv_sec) * 1000000000u + std::uint64_t(ts.tv_nsec);
#endif
}

void grow() {
    int cap = g.cap ? g.cap * 2 : 1 << 16;
    int* p = static_cast<int*>(std::realloc(g.stack, sizeof(int) * std::size_t(cap)));
    if (!p) std::abort();
    g.stack = p;
    g.cap = cap;
}

void report(std::FILE* f, std::uint64_t expansions) {
    const std::uint64_t t = now();
    g.cyc[g.stack[g.sp]] += t - g.last;
    g.last = t;
    const double secs = std::chrono::duration<double>(std::chrono::steady_clock::now() - start.c0).count();
    const double hz = secs > 0 ? double(t - start.t0) / secs : 1e9;
    std::uint64_t tot = 0;
    for (int i = 0; i < N_SEC; ++i) tot += g.cyc[i];
    std::fprintf(f, "PROFILO-RISOLUTORE 1\n");
    std::fprintf(f, "PROFILO hz %.0f\n", hz);
    std::fprintf(f, "PROFILO espansioni %llu\n", (unsigned long long)expansions);
    for (int i = 0; i < N_SEC; ++i)
        std::fprintf(f, "PROFILO sezione %s %llu %llu\n", kNames[i], (unsigned long long)g.cyc[i],
                     (unsigned long long)g.calls[i]);
    std::fprintf(f, "%-16s %14s %7s %12s %10s\n", "sezione", "cicli", "quota", "chiamate", "ns/esp");
    for (int i = 0; i < N_SEC; ++i) {
        std::fprintf(f, "%-16s %14llu %6.1f%% %12llu %10.1f\n", kNames[i], (unsigned long long)g.cyc[i],
                     tot ? 100.0 * double(g.cyc[i]) / double(tot) : 0.0, (unsigned long long)g.calls[i],
                     expansions ? 1e9 * double(g.cyc[i]) / hz / double(expansions) : 0.0);
    }
}

}  // namespace solver::prof
#endif
