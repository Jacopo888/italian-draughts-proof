// tratto.hpp - parallel worker only: timestamps of the steps between the end of the team and
// the end of run_job (docs/TRATTO_SERIALE_INTERNO.md), with the resident set and its peak so
// far (VmHWM, never reset here: statistiche.txt memoria_picco_rss stays the job's peak).
// Written by run_job to <uscita>/tratto.tsv. A few dozen marks per job: no cost that matters.
#pragma once
#ifdef SOLVER_PARALLEL
#include <cstdio>
#include <mutex>
#include <string>
#include <time.h>
#include <vector>

namespace solver::tratto {
struct Mark { std::string name; long long ns; long rss_mib, hwm_mib; };
inline std::mutex m;
inline std::vector<Mark> marks;
inline long long now_ns() {
    timespec t{};
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (long long)t.tv_sec * 1000000000LL + t.tv_nsec;
}
inline void mark(const std::string& name) {
    const long long t = now_ns();
    long rss_kib = 0, hwm_kib = 0;
    if (std::FILE* s = std::fopen("/proc/self/status", "r")) {
        char line[256];
        while (std::fgets(line, sizeof line, s)) {
            std::sscanf(line, "VmHWM: %ld kB", &hwm_kib);
            std::sscanf(line, "VmRSS: %ld kB", &rss_kib);
        }
        std::fclose(s);
    }
    std::lock_guard l(m);
    marks.push_back({name, t, rss_kib / 1024, hwm_kib / 1024});
}
// "name<TAB>ns since the first mark<TAB>rss MiB<TAB>peak MiB so far", one line per mark.
inline std::string text() {
    std::lock_guard l(m);
    std::string o;
    char buf[256];
    for (const auto& k : marks) {
        std::snprintf(buf, sizeof buf, "\t%lld\t%ld\t%ld\n", k.ns - marks.front().ns, k.rss_mib, k.hwm_mib);
        o += k.name + buf;
    }
    return o;
}
}  // namespace solver::tratto
#define TRATTO(name) ::solver::tratto::mark(name)
#else
#define TRATTO(name) ((void)0)
#endif
