// Cluster-only fixed-trace replay: full buckets, identical misses/replacements
// at every table size. Separates address-space/cache/page effects from changes
// in the searched graph. Optional reporter fork writes private table pages.
#include "tt.hpp"
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <unistd.h>
#include <chrono>
#include <iostream>

using namespace solver;
static double cpu(const rusage& r) {
    return r.ru_utime.tv_sec + r.ru_utime.tv_usec / 1e6 + r.ru_stime.tv_sec + r.ru_stime.tv_usec / 1e6;
}
int main(int argc, char** argv) {
    if (argc != 5) return 2;  // MiB, operations, huge 0|1, fork -1|write-per-mille
    const u64 mib = std::stoull(argv[1]), ops = std::stoull(argv[2]);
    const bool huge = std::stoi(argv[3]) != 0;
    const int writes = std::stoi(argv[4]);
    if (!mib || mib > 4096 || !ops || ops > 10000000 || writes < -1 || writes > 1000) return 2;
    constexpr std::size_t hp = 2 << 20;
    const u64 entries = ((mib << 20) / 160) * 4;
    const std::size_t len = ((entries * sizeof(TTRecord) + hp - 1) / hp) * hp;
    void* base = mmap(nullptr, len + hp, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (base == MAP_FAILED) return 3;
    auto* records = reinterpret_cast<TTRecord*>((reinterpret_cast<std::uintptr_t>(base) + hp - 1) / hp * hp);
    madvise(records, len, huge ? MADV_HUGEPAGE : MADV_NOHUGEPAGE);
    std::uint8_t generation = 0;
    TTStorage storage{records, len, &generation};
    tt_set_storage(&storage);
    TT tt;
    tt.init(entries);
    for (u64 i = 0; i < entries; ++i) {
        records[i] = TTRecord{};
        records[i].key = Key{std::uint32_t(i), 1, 0, 0};
        records[i].st = std::uint8_t((tt.generation() << 3) | unsigned(TTState::Aperto));
        records[i].lavoro = 1;
    }
    struct Op { Key key; u64 hash; };
    std::vector<Op> trace;
    trace.reserve(ops);
    for (u64 i = 0; i < ops; ++i) {
        Key k{std::uint32_t(i), 2, std::uint32_t(mix64(i)), std::uint8_t(i & 1)};
        trace.push_back({k, key_hash(k)});
    }
    rusage reporter{}, before{}, after{};
    double fork_s = 0;
    if (writes >= 0) {
        const auto t0 = Clock::now();
        const pid_t pid = fork();
        fork_s = std::chrono::duration<double>(Clock::now() - t0).count();
        if (pid < 0) return 3;
        if (!pid) {
            for (u64 i = 0; i < entries * unsigned(writes) / 1000; ++i)
                records[mix64(i) % entries].pn ^= i + 1;
            _exit(0);
        }
        int status = 0;
        if (wait4(pid, &status, 0, &reporter) != pid || !WIFEXITED(status) || WEXITSTATUS(status)) return 3;
    }
    getrusage(RUSAGE_SELF, &before);
    Stats st;
    bool correct = true;
    const auto t0 = Clock::now();
    for (const auto& op : trace) {
        correct &= !tt.find(op.key, op.hash);
        const auto e = tt.insert(op.key, op.hash, st);
        if (!e) return 3;
        e.set_state(TTState::Aperto);
        e.set_lavoro(1);
    }
    getrusage(RUSAGE_SELF, &after);
    correct &= st.tt_sostituzioni_aperte == ops && st.tt_inserimenti == ops;
    std::cout << mib << ',' << ops << ',' << huge << ',' << writes << ',' << cpu(after) - cpu(before) << ','
              << std::chrono::duration<double>(Clock::now() - t0).count() << ',' << after.ru_minflt - before.ru_minflt
              << ',' << fork_s << ',' << cpu(reporter) << ',' << reporter.ru_minflt << ',' << correct << '\n';
    tt_set_storage(nullptr);
    munmap(base, len + hp);
    return correct ? 0 : 1;
}
