// Measurement build of the parallel worker (-DSOLVER_PAR_PROFILE=ON): every thread's
// wall time is charged to exactly one category at a time (rdtsc). Off by default; the
// macros then expand to nothing. See docs/INDAGINE_PAVIMENTO_PARALLELA.md.
#pragma once
#include <cstdint>

namespace solver::parprof {
enum Cat : int {
    Search,      // MID outside the categories below: move generation, child loop, thresholds
    TableWait,   // acquiring a TT shard mutex (also from publication and donation)
    Table,       // TT probe/insert/update under a shard mutex
    Classify,    // terminal classification and initial numbers of a new child (DB reader)
    Publish,     // witness publication into the sharded archive
    Ticket,      // job-wide expansion budget
    SchedWait,   // acquiring the scheduler mutex
    Sched,       // donation and claim checks under the scheduler mutex
    ClaimSleep,  // waiting for the owner of a claimed key
    IdleInbox,   // helper without a task
    Archive,     // team archive lookups and inserts under a shard mutex (part of "table" before)
    BucketWait,  // acquiring a TT bucket gate
    N
};
inline const char* const names[N] = {"search", "table_wait", "table", "classify", "publish",
                                     "ticket", "sched_wait", "sched", "claim_sleep", "idle_inbox", "archive",
                                     "bucket_wait"};
}

#ifdef SOLVER_PAR_PROFILE
#include <x86intrin.h>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <time.h>
#include <vector>
namespace solver::parprof {
// Process phases (CLOCK_MONOTONIC, same clock as the harness), written at exit to
// <uscita>/fasi.txt: what the process does outside run_job's own timers.
// Each mark also records the resident set (MiB) at that moment and the peak resident set
// since the previous mark (VmHWM, reset through /proc/self/clear_refs after each mark). In this
// build statistiche.txt memoria_picco_rss is therefore the peak since the last mark only:
// take the maximum over fasi.txt.
struct Mark { const char* name; long long ns; long rss_mib; long peak_mib; long anon_mib; long file_mib; };
struct Phases {
    std::vector<Mark> marks;
    std::string dir;
};
inline Phases phases;
inline void phase(const char* name) {
    timespec t{};
    clock_gettime(CLOCK_MONOTONIC, &t);
    long vsz = 0, rss = 0;
    if (std::FILE* m = std::fopen("/proc/self/statm", "r")) {
        if (std::fscanf(m, "%ld %ld", &vsz, &rss) != 2) rss = 0;
        std::fclose(m);
    }
    long peak_kib = 0, anon_kib = 0, file_kib = 0;  // RssFile: mapped DB pages (page cache)
    if (std::FILE* s = std::fopen("/proc/self/status", "r")) {
        char line[256];
        while (std::fgets(line, sizeof line, s)) {
            std::sscanf(line, "VmHWM: %ld kB", &peak_kib);
            std::sscanf(line, "RssAnon: %ld kB", &anon_kib);
            std::sscanf(line, "RssFile: %ld kB", &file_kib);
        }
        std::fclose(s);
    }
    phases.marks.push_back({name, (long long)t.tv_sec * 1000000000LL + t.tv_nsec, rss * 4096 / (1 << 20),
                            peak_kib / 1024, anon_kib / 1024, file_kib / 1024});
    if (std::FILE* c = std::fopen("/proc/self/clear_refs", "w")) {
        std::fputs("5", c);  // reset VmHWM to the current RSS
        std::fclose(c);
    }
}
inline void phases_at_exit(const std::string& dir) {
    phases.dir = dir;
    std::atexit([] {
        phase("exit");
        if (std::FILE* f = std::fopen((phases.dir + "/fasi.txt").c_str(), "w")) {
            for (const auto& m : phases.marks) std::fprintf(f, "%s %lld %ld %ld %ld %ld\n", m.name, m.ns, m.rss_mib, m.peak_mib, m.anon_mib, m.file_mib);
            std::fclose(f);
        }
    });
}
struct Clock {
    std::uint64_t acc[N] = {};
    std::uint64_t last = 0;
    int cur = Search;
    void start() { last = __rdtsc(); cur = Search; }
    int enter(int c) {
        const std::uint64_t now = __rdtsc();
        acc[cur] += now - last;
        last = now;
        const int prev = cur;
        cur = c;
        return prev;
    }
};
inline thread_local Clock clock;
struct Scope {
    int prev;
    explicit Scope(int c) : prev(clock.enter(c)) {}
    ~Scope() { clock.enter(prev); }
    Scope(const Scope&) = delete;
    Scope& operator=(const Scope&) = delete;
};
}
#define PAR_PROF_CAT2(a, b) a##b
#define PAR_PROF_CAT(a, b) PAR_PROF_CAT2(a, b)
#define PAR_PROF_SCOPE(c) ::solver::parprof::Scope PAR_PROF_CAT(par_prof_scope_, __LINE__)(::solver::parprof::c)
#define PAR_PROF_PHASE(n) ::solver::parprof::phase(n)
#else
#define PAR_PROF_SCOPE(c) ((void)0)
#define PAR_PROF_PHASE(n) ((void)0)
#endif
