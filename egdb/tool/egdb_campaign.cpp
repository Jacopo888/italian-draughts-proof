// Synchronized processes. Pre-fork immutable tables keep the baseline within
// the 200 GiB job limit. Worker CPUs are restricted to the requested NCPUS.
#include "egdb/egdb.hpp"
#include "egdb_raw/format.hpp"
#include <sys/mman.h>
#include <sys/wait.h>
#include <sched.h>
#include <unistd.h>
#include <atomic>
#include <bit>
#include <chrono>
#include <iostream>
#include <new>
#include <random>
#include <thread>

namespace {
double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
struct Control {
    std::atomic<int> ready{0}, go{0};
    std::uint64_t sum[112]{}, ops[112]{};
    double seconds[112]{};
};
}
int main(int argc, char** argv) {
    if (argc < 7) { std::cerr << "usage: egdb_campaign DB INDEX_OR_DASH PROCESSES N REPS CPUS [men|flat-copy|direct-copy|checkpoint-copy|prefetch2 ...]\n"; return 2; }
    try {
        const int workers = std::stoi(argv[3]), reps = std::stoi(argv[5]), cpus = std::stoi(argv[6]);
        const std::size_t count = std::stoull(argv[4]);
        if (workers < 1 || workers > 112 || reps < 1 || cpus < 1 || cpus > 28 || count < 1000) return 2;
        cpu_set_t allowed;
        if (sched_getaffinity(0, sizeof allowed, &allowed)) throw std::runtime_error("get affinity");
        std::vector<int> cpu;
        for (int i = 0; i < CPU_SETSIZE && cpu.size() < static_cast<std::size_t>(cpus); ++i)
            if (CPU_ISSET(i, &allowed)) cpu.push_back(i);
        if (cpu.empty()) throw std::runtime_error("no allowed CPUs");
        cpu_set_t limited;
        CPU_ZERO(&limited);
        for (int c : cpu) CPU_SET(c, &limited);
        if (sched_setaffinity(0, sizeof limited, &limited)) throw std::runtime_error("limit parent CPUs");
        egdb::Options options;
#ifndef EGDB_FROZEN
        if (std::string(argv[2]) != "-") options.accelerator_path = argv[2];
        for (int i = 7; i < argc; ++i) {
            const std::string flag = argv[i];
            if (flag == "men") options.flat_men_only = true;
            else if (flag == "flat-copy") options.accelerator_flat_huge_copy = true;
            else if (flag == "direct-copy") options.accelerator_huge_copy = true;
            else if (flag == "checkpoint-copy") options.accelerator_checkpoint_huge_copy = true;
            else if (flag == "prefetch2") options.direct_prefetch_lines = 2;
            else throw std::invalid_argument("unknown campaign flag");
        }
#endif
        const auto t = now();
        auto db = egdb::Database::open(argv[1], options);
        db->prebuild_checkpoints(cpus);
        auto raw = egdb_raw::Database::open(argv[1]);
        std::vector<dama::Position> ps;
        std::vector<std::size_t> groups{0};
        std::mt19937_64 rng(20261113);
        const int maxp = db->max_pieces_loaded();
        const auto slices = egdb_raw::format::normalized_slices(maxp);
        dama::SuccessorList successors;
        while (ps.size() < count) {
            const auto rm = slices[rng() % slices.size()];
            egdb::Material m{rm.bm, rm.bk, rm.wm, rm.wk};
            dama::Position p = egdb::Database::unrank(m, egdb_raw::Color::Black, rng() % egdb::Database::slice_size(m));
            if (dama::has_capture_either_side(p)) continue;
            for (int ply = 0; ply < 30 && ps.size() < count; ++ply) {
                const int n = dama::generate_successors(p, successors);
                if (!n) break;
                for (int i = 0; i < n; ++i) {
                    const auto& child = successors.pos[i];
                    if (std::popcount(child.black | child.white) >= maxp - 1 &&
                        !dama::has_capture_either_side(child) && dama::has_legal_move(child))
                        ps.push_back(child);
                }
                groups.push_back(ps.size());
                p = successors.pos[rng() % n];
                if (std::popcount(p.black | p.white) < maxp - 1) break;
            }
        }
        std::vector<egdb::Value> expected(ps.size());
        db->lookup_batch(ps.data(), ps.size(), expected.data());
        for (std::size_t i = 0; i < ps.size(); i += 1 + ps.size()/20000)
            if (expected[i] != egdb::from_raw(raw->lookup(egdb::to_raw(ps[i])))) throw std::runtime_error("raw self-check mismatch");
        std::uint64_t checksum = 0;
        for (auto v : expected) checksum += static_cast<unsigned>(v);
        std::cout << "# manifest " << raw->manifest().sha256_hex << " warm pre-fork open/prebuild/generate " << now()-t
            << " positions " << ps.size() << " nodes " << groups.size()-1 << " checksum " << checksum << '\n';
        raw.reset(); // do not duplicate the reference reader's page tables
        for (int rep = 0; rep < reps; ++rep) {
            void* shared = mmap(nullptr, sizeof(Control), PROT_READ|PROT_WRITE, MAP_SHARED|MAP_ANONYMOUS, -1, 0);
            if (shared == MAP_FAILED) throw std::runtime_error("shared barrier");
            auto* control = new (shared) Control;
            std::vector<pid_t> children;
            bool failed = false;
            for (int worker = 0; worker < workers; ++worker) {
                const pid_t pid = fork();
                if (pid < 0) { failed = true; break; }
                if (pid == 0) {
                    cpu_set_t set;
                    CPU_ZERO(&set); CPU_SET(cpu[worker % cpu.size()], &set);
                    const bool affinity_ok = sched_setaffinity(0, sizeof set, &set) == 0;
                    // File-backed PTEs need not be inherited by fork. Warm
                    // each child's translations before the timed barrier.
                    std::vector<egdb::Value> warm(256);
                    for (std::size_t g = 0; g + 1 < groups.size(); ++g) {
                        const auto n = groups[g+1]-groups[g];
                        if (warm.size() < n) warm.resize(n);
                        db->lookup_batch(ps.data()+groups[g], n, warm.data());
                    }
                    control->ready.fetch_add(1);
                    while (!control->go.load(std::memory_order_acquire)) std::this_thread::yield();
                    const auto begin = now();
                    std::uint64_t sum = 0, ops = 0;
                    egdb::Value out[256];
                    // Distinct cyclic order, same full input and checksum.
                    const auto ng = groups.size()-1;
                    for (std::size_t j = 0; j < ng; ++j) {
                        const auto group = (j + std::size_t{static_cast<unsigned>(worker)}*7919) % ng;
                        const auto first = groups[group], n = groups[group+1]-first;
                        if (n > 256) _exit(3);
                        db->lookup_batch(ps.data()+first, n, out);
                        for (std::size_t k = 0; k < n; ++k) sum += static_cast<unsigned>(out[k]);
                        ops += n;
                    }
                    control->seconds[worker] = now()-begin;
                    control->sum[worker] = sum; control->ops[worker] = ops;
                    _exit(sum == checksum && affinity_ok ? 0 : 4);
                }
                children.push_back(pid);
            }
            while (control->ready.load() < static_cast<int>(children.size())) std::this_thread::yield();
            const auto begin = now();
            control->go.store(1, std::memory_order_release);
            for (pid_t child : children) {
                int status = 0;
                if (waitpid(child, &status, 0) != child || !WIFEXITED(status) || WEXITSTATUS(status)) failed = true;
            }
            const double elapsed = now()-begin;
            const std::uint64_t ops = ps.size() * children.size();
            std::cout << "campaign\t" << workers << '\t' << cpus << '\t' << rep << '\t' << ops << '\t' << elapsed
                << '\t' << ops/elapsed << '\t' << elapsed*1e9/ops << '\t' << failed << std::endl;
            control->~Control(); munmap(shared, sizeof(Control));
            if (failed) return 1;
        }
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
