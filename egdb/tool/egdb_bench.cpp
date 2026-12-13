// egdb_bench -- benchmark of egdb (fast reader) against egdb_raw (trusted reader).
//
//   egdb_bench --db DIR [--n COUNT] [--threads N] [--reps R] [--seed S]
//              [--pieces MIN-MAX] [--workloads LIST] [--flat P] [--prebuild T]
//              [--raw-n COUNT] [--cursor-n COUNT] [--walk-len L]
//
// Workloads (comma separated, default random,search,cursor,scan,scaling):
//   random     uniform random stored positions over the loaded slices with
//              MIN..MAX pieces (as egdb_tool velocita), random orientation and
//              side to move
//   search     random walks with core from random non-capture positions of MAX
//              pieces; every successor of every visited node is looked up
//   cursor     sequential decoding of whole slices (values only; values +
//              positions); egdb_raw baseline on the same positions
//   scan       consistency-scan shape: cursor over a slice, and for every
//              position without captures, all successors looked up in a batch
//   scaling    random and search with 1, 2, 4, ... N threads
//   parallel   random and search at exactly --threads N
//   breakdown  time of each stage of a lookup (conversion, index, block, ...)
//
// Output: TSV on stdout, one line per measurement; lines starting with '#'
// are comments (configuration, memory, statistics). The checksum column is
// the sum of the values (must be equal between implementations on the same
// workload and pass). Speed-up = egdb_raw median time / this median time.
#include "egdb/egdb.hpp"
#include "egdb_raw/format.hpp"
#include "internal.hpp"

#include <time.h>
#include <sys/resource.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <functional>
#include <fstream>
#include <iostream>
#include <map>
#include <random>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

namespace raw = egdb_raw;
namespace fmt = egdb_raw::format;

namespace {

struct Config {
    std::string db;
    std::size_t n = 1000000;
    int threads = 1;
    int reps = 3;
    std::uint64_t seed = 20261113;
    int min_pieces = 2, max_pieces = 0;  // 0 = all loaded
    std::string workloads = "random,search,cursor,scan,scaling";
    int flat = 5;
    int prebuild = 0;
    std::size_t raw_n = 0;  // 0 = same as n
    std::size_t cursor_n = 30000000;
    int walk_len = 30;
    bool checkpoints = true, buckets = true, huge = true;
    std::string accelerator;
    std::string index_image;  // --index-image FILE: Options::index_image (docs/worklog/DATABASE_OPENING.md)
    bool image_copy = false;  // --index-image-huge-copy
    bool accelerator_copy = false;
    bool flat_copy = false;
    bool checkpoint_copy = false;
    bool locality = false;
    bool flat_men = false, men_only = false;
    bool leaves_only = false;
    int direct_prefetch_lines = 1;
};

double now() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }

const char* variant_name() { return egdb::build_variant(); }

// CPU time of the calling thread: on a shared machine it excludes the time
// the thread waited for a CPU (it still includes cache and memory contention).
double thread_cpu() {
    timespec ts;
    clock_gettime(CLOCK_THREAD_CPUTIME_ID, &ts);
    return static_cast<double>(ts.tv_sec) + 1e-9 * static_cast<double>(ts.tv_nsec);
}

// ------------------------------------------------------------ positions
dama::Position random_position(std::mt19937_64& rng, int bm, int bk, int wm, int wk, bool black) {
    dama::Position p{0, 0, 0, black ? dama::BLACK : dama::WHITE};
    std::uint32_t used = 0;
    auto place = [&](int count, std::uint32_t allowed, std::uint32_t& colour, bool king) {
        for (int i = 0; i < count; ++i) {
            int b;
            do b = static_cast<int>(rng() % 32);
            while (((used >> b) & 1u) || !((allowed >> b) & 1u));
            used |= 1u << b;
            colour |= 1u << b;
            if (king) p.kings |= 1u << b;
        }
    };
    place(bm, 0x0FFFFFFFu, p.black, false);
    place(wm, 0xFFFFFFF0u, p.white, false);
    place(bk, 0xFFFFFFFFu, p.black, true);
    place(wk, 0xFFFFFFFFu, p.white, true);
    return p;
}

std::vector<raw::Material> slices_in(int lo, int hi) {
    std::vector<raw::Material> v;
    for (int n = lo; n <= hi; ++n)
        for (const raw::Material& m : fmt::normalized_slices(n)) v.push_back(m);
    return v;
}

std::vector<dama::Position> random_positions(const Config& c, std::size_t n, std::uint64_t seed) {
    std::mt19937_64 rng(seed);
    std::vector<raw::Material> sl = slices_in(c.min_pieces, c.max_pieces);
    if (c.men_only) std::erase_if(sl, [](const auto& m) { return m.bk || m.wk; });
    std::vector<dama::Position> v;
    v.reserve(n);
    while (v.size() < n) {
        raw::Material m = sl[rng() % sl.size()];
        if (rng() & 1) m = raw::Material{m.wm, m.wk, m.bm, m.bk};
        v.push_back(random_position(rng, m.bm, m.bk, m.wm, m.wk, rng() & 1));
    }
    return v;
}

bool quiet(const dama::Position& p) {
    dama::Position q = p;
    q.side ^= 1u;
    return !dama::has_capture(p) && !dama::has_capture(q);
}

int pieces(const dama::Position& p) { return std::popcount(p.white | p.black); }

// Random walks: nodes[i] has successors succ[first[i] .. first[i+1]).
struct Walks {
    std::vector<dama::Position> succ;
    std::vector<std::uint32_t> first;
};

Walks random_walks(const Config& c, std::size_t n, std::uint64_t seed) {
    std::mt19937_64 rng(seed);
    std::vector<raw::Material> sl = slices_in(c.max_pieces, c.max_pieces);
    if (c.men_only) std::erase_if(sl, [](const auto& m) { return m.bk || m.wk; });
    Walks w;
    w.first.push_back(0);
    dama::SuccessorList list;
    while (w.succ.size() < n) {
        dama::Position p;
        do {
            raw::Material m = sl[rng() % sl.size()];
            if (rng() & 1) m = raw::Material{m.wm, m.wk, m.bm, m.bk};
            p = random_position(rng, m.bm, m.bk, m.wm, m.wk, rng() & 1);
        } while (!quiet(p));
        for (int ply = 0; ply < c.walk_len && w.succ.size() < n; ++ply) {
            const int k = dama::generate_successors(p, list);
            if (k == 0) break;
            for (int i = 0; i < k; ++i) {
                const auto& child = list.pos[i];
                if (!c.leaves_only || (pieces(child) >= c.min_pieces && pieces(child) <= c.max_pieces &&
                                      quiet(child) && dama::has_legal_move(child)))
                    w.succ.push_back(child);
            }
            w.first.push_back(static_cast<std::uint32_t>(w.succ.size()));
            p = list.pos[rng() % static_cast<unsigned>(k)];
            if (pieces(p) < c.min_pieces) break;
        }
    }
    return w;
}

// ------------------------------------------------------------ measurement
struct Result {
    double seconds = 0;
    double cpu = 0;  // sum over threads of thread CPU time
    std::uint64_t checksum = 0;
    std::uint64_t ops = 0;
    std::uint64_t extra = 0;  // e.g. conditional answers
};

std::map<std::string, double> g_raw_median, g_raw_median_cpu;  // key workload|threads -> seconds per op
std::map<std::pair<std::string, std::uint64_t>, std::uint64_t> g_checksums;

void print_header() {
    std::cout << "workload\timpl\tvariant\tthreads\trep\tops\tseconds\tops_per_s\tns_per_op\tspeedup_vs_raw\tcpu_seconds"
                 "\tcpu_ns_per_op\tcpu_speedup_vs_raw\tchecksum\textra\n";
}

void emit(const std::string& workload, const std::string& impl, int threads, const std::string& rep, const Result& r) {
    const double per = r.seconds / static_cast<double>(std::max<std::uint64_t>(r.ops, 1));
    const std::string key = workload + "|" + std::to_string(threads);
    const double cper = r.cpu / static_cast<double>(std::max<std::uint64_t>(r.ops, 1));
    double speedup = 0, cspeedup = 0;
    auto it = g_raw_median.find(key);
    if (it != g_raw_median.end() && per > 0) speedup = it->second / per;
    auto ic = g_raw_median_cpu.find(key);
    if (ic != g_raw_median_cpu.end() && cper > 0) cspeedup = ic->second / cper;
    char b[640];
    std::snprintf(b, sizeof b, "%s\t%s\t%s\t%d\t%s\t%llu\t%.4f\t%.0f\t%.1f\t%.2f\t%.4f\t%.1f\t%.2f\t%llu\t%llu\n",
                  workload.c_str(), impl.c_str(), variant_name(), threads, rep.c_str(), static_cast<unsigned long long>(r.ops),
                  r.seconds, static_cast<double>(r.ops) / r.seconds, per * 1e9, speedup, r.cpu, cper * 1e9, cspeedup,
                  static_cast<unsigned long long>(r.checksum), static_cast<unsigned long long>(r.extra));
    std::cout << b << std::flush;
    std::ifstream load("/proc/loadavg");
    std::string load_text;
    if (std::getline(load, load_text))
        std::cout << "# load " << workload << ' ' << impl << ' ' << threads << ' ' << rep << ' ' << load_text << '\n';
}

egdb::Stats g_stats_sum;
std::atomic<int> g_stats_lock{0};
void add_thread_stats() {
    if (!egdb::stats_enabled()) return;
    const egdb::Stats s = egdb::thread_stats();
    while (g_stats_lock.exchange(1)) {
    }
    g_stats_sum.lookups += s.lookups;
    g_stats_sum.early += s.early;
    g_stats_sum.single_value += s.single_value;
    g_stats_sum.flat_hits += s.flat_hits;
    g_stats_sum.block_lookups += s.block_lookups;
    g_stats_sum.checkpoint_hits += s.checkpoint_hits;
    g_stats_sum.checkpoint_builds += s.checkpoint_builds;
    g_stats_sum.bytes_scanned += s.bytes_scanned;
    g_stats_sum.not_cheap += s.not_cheap;
    g_stats_sum.cursor_values += s.cursor_values;
    g_stats_lock.store(0);
}
void print_stats(const std::string& what) {
    if (!egdb::stats_enabled()) return;
    const egdb::Stats& s = g_stats_sum;
    std::cout << "# stats " << what << ": lookups " << s.lookups << " early " << s.early << " single " << s.single_value << " flat "
              << s.flat_hits << " block " << s.block_lookups << " checkpoint_hits " << s.checkpoint_hits
              << " checkpoint_builds " << s.checkpoint_builds << " bytes_scanned " << s.bytes_scanned << " not_cheap "
              << s.not_cheap << " cursor_values " << s.cursor_values << "\n";
    g_stats_sum = {};
}

// Runs body(thread, begin, end) on T threads over [0, n), returns the wall time.
Result run_threads(int T, std::size_t n, const std::function<Result(int, std::size_t, std::size_t)>& body) {
    std::vector<Result> rs(static_cast<std::size_t>(T));
    std::atomic<int> ready{0};
    std::atomic<bool> go{false};
    std::vector<std::thread> pool;
    double t0 = 0;
    for (int t = 0; t < T; ++t) {
        pool.emplace_back([&, t] {
            egdb::thread_stats() = {};
            ready.fetch_add(1);
            while (!go.load(std::memory_order_acquire)) {
            }
            const std::size_t b = n * static_cast<std::size_t>(t) / static_cast<std::size_t>(T);
            const std::size_t e = n * static_cast<std::size_t>(t + 1) / static_cast<std::size_t>(T);
            const double c0 = thread_cpu();
            rs[static_cast<std::size_t>(t)] = body(t, b, e);
            rs[static_cast<std::size_t>(t)].cpu = thread_cpu() - c0;
            add_thread_stats();
        });
    }
    while (ready.load() != T) {
    }
    t0 = now();
    go.store(true, std::memory_order_release);
    for (std::thread& th : pool) th.join();
    Result r;
    r.seconds = now() - t0;
    for (const Result& x : rs) {
        r.checksum += x.checksum;
        r.cpu += x.cpu;
        r.ops += x.ops;
        r.extra += x.extra;
    }
    return r;
}

double median(std::vector<double> v) {
    std::sort(v.begin(), v.end());
    return v.empty() ? 0 : v[v.size() / 2];
}

// Measures `reps` passes; prints each and the median; returns the median seconds per op.
// The first pass of an egdb implementation on a fresh database also builds checkpoint lines.
double measure(const Config& c, const std::string& workload, const std::string& impl, int T, std::size_t n,
               const std::function<Result(int, std::size_t, std::size_t)>& body, bool is_raw) {
    std::vector<double> per, cper;
    Result last;
    for (int rep = 0; rep < c.reps; ++rep) {
        rusage before{}, after{};
        getrusage(RUSAGE_SELF, &before);
        const Result r = run_threads(T, n, body);
        getrusage(RUSAGE_SELF, &after);
        // Compare implementations only over identical ranges. Incomplete
        // conditional passes and deliberately sampled raw passes are separate.
        if (impl != "egdb_if_cheap" || r.extra == r.ops) {
            const auto [it, inserted] = g_checksums.emplace(std::make_pair(workload, r.ops), r.checksum);
            if (!inserted && it->second != r.checksum)
                throw std::runtime_error("checksum mismatch: " + workload + " " + impl);
        }
        emit(workload, impl, T, std::to_string(rep + 1), r);
        std::cout << "# faults " << workload << ' ' << impl << ' ' << T << ' ' << rep + 1
            << " minor " << after.ru_minflt - before.ru_minflt << " major " << after.ru_majflt - before.ru_majflt << '\n';
        print_stats(workload + " " + impl + " threads " + std::to_string(T) + " rep " + std::to_string(rep + 1));
        per.push_back(r.seconds / static_cast<double>(std::max<std::uint64_t>(r.ops, 1)));
        cper.push_back(r.cpu / static_cast<double>(std::max<std::uint64_t>(r.ops, 1)));
        last = r;
    }
    const double med = median(per);
    const double cmed = median(cper);
    if (is_raw) {
        g_raw_median[workload + "|" + std::to_string(T)] = med;
        g_raw_median_cpu[workload + "|" + std::to_string(T)] = cmed;
    }
    Result m = last;
    m.seconds = med * static_cast<double>(last.ops);
    m.cpu = cmed * static_cast<double>(last.ops);
    emit(workload, impl, T, "median", m);
    return med;
}

// ------------------------------------------------------------ workloads
using RawDb = raw::Database;
using FastDb = egdb::Database;

std::uint64_t vsum(egdb::Value v) { return static_cast<std::uint64_t>(v); }

void lookups_suite(const Config& c, const RawDb& rdb, const FastDb& fdb, const std::string& workload,
                   const std::vector<dama::Position>& ps, const std::vector<std::uint32_t>* groups, int T, bool with_raw,
                   std::size_t raw_n) {
    std::vector<raw::Position> rps(ps.size());
    for (std::size_t i = 0; i < ps.size(); ++i) rps[i] = egdb::to_raw(ps[i]);
    if (T == 1) {
        // self-check: egdb must equal egdb_raw on (a sample of) these positions
        std::size_t bad = 0, checked = 0;
        for (std::size_t i = 0; i < ps.size(); i += 1 + ps.size() / 20000, ++checked) {
            egdb::Value want;
            try {
                want = egdb::from_raw(rdb.lookup(rps[i]));
            } catch (const std::invalid_argument&) {
                want = egdb::Value::Invalid;
            }
            const egdb::Value got = fdb.lookup(ps[i]);
            if (got != want && bad++ < 3) {
                std::cout << "# MISMATCH " << workload << " " << dama::to_fen(ps[i]) << " egdb " << egdb::value_name(got)
                          << " egdb_raw " << egdb::value_name(want) << "\n";
            }
        }
        std::cout << "# self-check " << workload << ": " << checked << " positions, " << bad << " mismatches\n";
        if (bad != 0) throw std::runtime_error("egdb differs from egdb_raw in " + workload);
    }
    if (with_raw) {
        const std::size_t nr = std::min(raw_n, ps.size());
        measure(c, workload, "egdb_raw", T, nr,
                [&](int, std::size_t b, std::size_t e) {
                    Result r;
                    for (std::size_t i = b; i < e; ++i) r.checksum += vsum(egdb::from_raw(rdb.lookup(rps[i])));
                    r.ops = e - b;
                    return r;
                },
                true);
    }
    measure(c, workload, "egdb_single", T, ps.size(),
            [&](int, std::size_t b, std::size_t e) {
                Result r;
                for (std::size_t i = b; i < e; ++i) r.checksum += vsum(fdb.lookup(ps[i]));
                r.ops = e - b;
                return r;
            },
            false);
    measure(c, workload, "egdb_prepare_finish", T, ps.size(),
            [&](int, std::size_t b, std::size_t e) {
                Result r;
                constexpr std::size_t L = 8;  // lookahead
                egdb::Probe ring[L];
                for (std::size_t i = b; i < std::min(e, b + L); ++i) ring[i % L] = fdb.prepare(ps[i]);
                for (std::size_t i = b; i < e; ++i) {
                    const egdb::Probe pr = ring[i % L];
                    if (i + L < e) ring[i % L] = fdb.prepare(ps[i + L]);
                    r.checksum += vsum(fdb.finish(pr));
                }
                r.ops = e - b;
                return r;
            },
            false);
    measure(c, workload, groups ? "egdb_batch_node" : "egdb_batch16", T, ps.size(),
            [&](int, std::size_t b, std::size_t e) {
                Result r;
                std::vector<egdb::Value> out(256);
                if (groups) {
                    // whole successor lists of the nodes whose lists start in [b, e)
                    const auto& g = *groups;
                    std::size_t gi = static_cast<std::size_t>(std::lower_bound(g.begin(), g.end(), b) - g.begin());
                    for (; gi + 1 < g.size() && g[gi] < e; ++gi) {
                        const std::size_t m = g[gi + 1] - g[gi];
                        if (out.size() < m) out.resize(m);
                        fdb.lookup_batch(ps.data() + g[gi], m, out.data());
                        for (std::size_t j = 0; j < m; ++j) r.checksum += vsum(out[j]);
                        r.ops += m;
                    }
                } else {
                    for (std::size_t i = b; i < e; i += 16) {
                        const std::size_t m = std::min<std::size_t>(16, e - i);
                        fdb.lookup_batch(ps.data() + i, m, out.data());
                        for (std::size_t j = 0; j < m; ++j) r.checksum += vsum(out[j]);
                    }
                    r.ops = e - b;
                }
                return r;
            },
            false);
    measure(c, workload, "egdb_if_cheap", T, ps.size(),
            [&](int, std::size_t b, std::size_t e) {
                Result r;
                for (std::size_t i = b; i < e; ++i) {
                    const egdb::Value v = fdb.lookup_if_cheap(ps[i]);
                    if (v != egdb::Value::NotCheap) {
                        r.checksum += vsum(v);
                        ++r.extra;
                    }
                }
                r.ops = e - b;
                return r;
            },
            false);
}

void workload_random(const Config& c, const RawDb& rdb, const FastDb& fdb, int T, const std::string& name) {
    const std::vector<dama::Position> ps = random_positions(c, c.n, c.seed);
    lookups_suite(c, rdb, fdb, name, ps, nullptr, T, true, c.raw_n ? c.raw_n : c.n);
}

void workload_search(const Config& c, const RawDb& rdb, const FastDb& fdb, int T, const std::string& name) {
    const Walks w = random_walks(c, c.n, c.seed + 1);
#ifndef EGDB_FROZEN
    if (c.locality && T == 1) {
        std::uint64_t compressed = 0, blocks = 0, entries = 0, lines = 0;
        const auto& d = fdb.impl();
        for (std::size_t node = 0; node + 1 < w.first.size(); ++node) {
            std::vector<std::pair<const void*, std::uint64_t>> bs, es, ls;
            for (std::size_t j = w.first[node]; j < w.first[node + 1]; ++j) {
                const auto p = fdb.prepare(w.succ[j]);
                const auto* s = static_cast<const egdb::detail::Sub*>(p.sub);
                if (!s || s->kind != egdb::detail::kCompressed) continue;
                ++compressed;
                const auto block = d.find_block(*s, p.index);
                auto count = [](auto& seen, const void* sub, std::uint64_t index) {
                    const std::pair<const void*, std::uint64_t> key{sub, index};
                    if (std::find(seen.begin(), seen.end(), key) != seen.end()) return 0;
                    seen.push_back(key); return 1;
                };
                blocks += count(bs, s, block);
                if (s->direct()) {
                    const auto e = p.index >> s->direct_shift;
                    entries += count(es, s, e);
                    lines += count(ls, s, reinterpret_cast<std::uintptr_t>(s->direct() + e) >> 6);
                }
            }
        }
        std::cout << "# locality compressed " << compressed << " distinct sibling blocks " << blocks
            << " direct entries " << entries << " direct cache lines " << lines << '\n';
    }
#endif
    if (T == 1) {
        std::size_t q = 0, stored = 0, men_values = 0, stored_men = 0;
        for (const dama::Position& p : w.succ) {
            q += quiet(p) ? 1 : 0;
            const bool has_value = static_cast<int>(fdb.lookup(p)) <= 3;
            stored += has_value;
            men_values += p.kings == 0;
            stored_men += p.kings == 0 && has_value;
        }
        std::cout << "# search: " << w.first.size() - 1 << " nodes, " << w.succ.size() << " successors ("
                  << static_cast<double>(w.succ.size()) / static_cast<double>(w.first.size() - 1) << " per node), quiet "
                  << q << ", with a value " << stored << "\n";
        std::cout << "# men_share " << men_values << ' ' << w.succ.size() << " stored_men " << stored_men << '\n';
    }
    lookups_suite(c, rdb, fdb, name, w.succ, &w.first, T, true, c.raw_n ? c.raw_n : c.n);
}

void workload_cursor(const Config& c, const RawDb& rdb, const FastDb& fdb) {
    // slices: the largest of each piece count in range (up to cursor_n positions each)
    std::vector<egdb::Material> list;
    for (int n = std::max(c.min_pieces, 4); n <= c.max_pieces; ++n) {
        egdb::Material best{};
        std::uint64_t bs = 0;
        for (const raw::Material& m : fmt::normalized_slices(n)) {
            const std::uint64_t s = fmt::slice_size(m);
            if (s > bs && m.bm + m.wm >= 2) bs = s, best = egdb::Material{m.bm, m.bk, m.wm, m.wk};
        }
        list.push_back(best);
    }
    for (const egdb::Material& m : list) {
        const std::uint64_t size = std::min<std::uint64_t>(egdb::Database::slice_size(m), c.cursor_n);
        const std::string tag = "cursor_" + std::to_string(m.bm) + std::to_string(m.bk) + std::to_string(m.wm) +
                                std::to_string(m.wk);
        std::vector<std::uint8_t> vals(static_cast<std::size_t>(size));
        // raw baseline: lookup of every position (sampled: the first raw_n)
        const std::size_t nr = std::min<std::size_t>(static_cast<std::size_t>(size), c.raw_n ? c.raw_n : 1000000);
        std::vector<raw::Position> rps;
        rps.reserve(nr);
        {
            egdb::Cursor cur(fdb, m, raw::Color::Black, 0, nr);
            while (cur.next()) rps.push_back(cur.raw_position());
        }
        measure(c, tag, "egdb_raw", 1, nr,
                [&](int, std::size_t b, std::size_t e) {
                    Result r;
                    for (std::size_t i = b; i < e; ++i) r.checksum += vsum(egdb::from_raw(rdb.lookup(rps[i])));
                    r.ops = e - b;
                    return r;
                },
                true);
        measure(c, tag, "egdb_decode_values", 1, size,
                [&](int, std::size_t b, std::size_t e) {
                    Result r;
                    fdb.decode_values(m, raw::Color::Black, b, e, vals.data() + b);
                    for (std::size_t i = b; i < e; ++i) r.checksum += vals[i];
                    r.ops = e - b;
                    return r;
                },
                false);
        measure(c, tag, "egdb_cursor", 1, size,
                [&](int, std::size_t b, std::size_t e) {
                    Result r;
                    egdb::Cursor cur(fdb, m, raw::Color::Black, b, e);
                    std::uint64_t x = 0;
                    while (cur.next()) {
                        r.checksum += static_cast<std::uint64_t>(cur.value());
                        x ^= cur.raw_position().black;
                    }
                    r.extra = x;
                    r.ops = e - b;
                    return r;
                },
                false);
        measure(c, tag, "egdb_unrank_lookup", 1, nr,
                [&](int, std::size_t b, std::size_t e) {
                    Result r;
                    for (std::size_t i = b; i < e; ++i) r.checksum += vsum(fdb.lookup(egdb::Database::unrank(m, raw::Color::Black, i)));
                    r.ops = e - b;
                    return r;
                },
                false);
    }
}

void workload_scan(const Config& c, const RawDb& rdb, const FastDb& fdb) {
    // the largest slice with MAX pieces that has men on both sides
    egdb::Material m{};
    std::uint64_t bs = 0;
    for (const raw::Material& x : fmt::normalized_slices(c.max_pieces)) {
        const std::uint64_t s = fmt::slice_size(x);
        if (s > bs && x.bm > 0 && x.wm > 0) bs = s, m = egdb::Material{x.bm, x.bk, x.wm, x.wk};
    }
    const std::uint64_t count = std::min<std::uint64_t>(bs, c.n);
    const std::string tag = "scan_" + std::to_string(m.bm) + std::to_string(m.bk) + std::to_string(m.wm) + std::to_string(m.wk);
    for (int impl = 0; impl < 3; ++impl) {
        const char* name = impl == 0 ? "egdb_raw" : impl == 1 ? "egdb_single" : "egdb_batch_node";
        const std::uint64_t cnt = impl == 0 ? std::min<std::uint64_t>(count, c.raw_n ? c.raw_n : count / 4) : count;
        measure(c, tag, name, 1, cnt,
                [&](int, std::size_t b, std::size_t e) {
                    Result r;
                    egdb::Cursor cur(fdb, m, raw::Color::Black, b, e);
                    dama::SuccessorList list;
                    egdb::Value out[dama::MAX_SUCCESSORS];
                    while (cur.next()) {
                        const dama::Position p = cur.position();
                        r.checksum += static_cast<std::uint64_t>(cur.value());
                        if (!quiet(p)) continue;
                        const int k = dama::generate_successors(p, list);
                        if (impl == 0) {
                            for (int i = 0; i < k; ++i) r.checksum += vsum(egdb::from_raw(rdb.lookup(egdb::to_raw(list.pos[i]))));
                        } else if (impl == 1) {
                            for (int i = 0; i < k; ++i) r.checksum += vsum(fdb.lookup(list.pos[i]));
                        } else {
                            fdb.lookup_batch(list.pos, static_cast<std::size_t>(k), out);
                            for (int i = 0; i < k; ++i) r.checksum += vsum(out[i]);
                        }
                        r.extra += static_cast<std::uint64_t>(k);
                    }
                    r.ops = e - b;
                    return r;
                },
                impl == 0);
    }
}

// Stage-by-stage timing of a lookup on the random positions (single thread).
void workload_breakdown(const Config& c, const RawDb& rdb, const FastDb& fdb) {
    using namespace egdb::detail;
    const std::vector<dama::Position> ps = random_positions(c, c.n, c.seed);
    std::vector<raw::Position> rps(ps.size());
    for (std::size_t i = 0; i < ps.size(); ++i) rps[i] = egdb::to_raw(ps[i]);
    const egdb::Database::Impl& d = fdb.impl();
    // warm: build the checkpoint lines of the blocks these positions use
    for (const dama::Position& p : ps) (void)fdb.lookup(p);
    auto stage = [&](const std::string& name, const std::function<std::uint64_t(std::size_t)>& f) {
        std::vector<double> t, tc;
        std::uint64_t sum = 0;
        for (int rep = 0; rep < c.reps; ++rep) {
            const double t0 = now(), c0 = thread_cpu();
            for (std::size_t i = 0; i < ps.size(); ++i) sum += f(i);
            tc.push_back((thread_cpu() - c0) / static_cast<double>(ps.size()));
            t.push_back((now() - t0) / static_cast<double>(ps.size()));
        }
        char b[384];
        std::snprintf(b, sizeof b, "breakdown\t%s\t%s\t1\tmedian\t%zu\t%.4f\t%.0f\t%.1f\t0\t%.4f\t%.1f\t0\t%llu\t0\n",
                      name.c_str(), variant_name(), ps.size(), median(t) * static_cast<double>(ps.size()), 1.0 / median(t),
                      median(t) * 1e9, median(tc) * static_cast<double>(ps.size()), median(tc) * 1e9,
                      static_cast<unsigned long long>(sum));
        std::cout << b << std::flush;
    };
    stage("0_loop_only", [&](std::size_t i) { return std::uint64_t{ps[i].black}; });
    stage("1_convert", [&](std::size_t i) {
        return std::uint64_t{egdb::core_to_egdb_mask(ps[i].black) ^ egdb::core_to_egdb_mask(ps[i].white) ^
                             egdb::core_to_egdb_mask(ps[i].kings)};
    });
    auto loc = [&](std::size_t i) {
        return d.locate(egdb::core_to_egdb_mask(ps[i].black), egdb::core_to_egdb_mask(ps[i].white),
                        egdb::core_to_egdb_mask(ps[i].kings), ps[i].side == dama::BLACK ? 0 : 1);
    };
    stage("2_locate_index", [&](std::size_t i) { const Located l = loc(i); return std::uint64_t{l.index} + (l.sub != nullptr); });
#ifndef EGDB_FROZEN
    if (d.use_direct) {
        std::uint64_t compressed = 0, first_hits = 0;
        for (std::size_t i = 0; i < ps.size(); ++i) {
            const auto l = loc(i);
            if (!l.sub || l.sub->kind != kCompressed) continue;
            ++compressed;
            const auto entry = l.sub->direct()[l.index >> l.sub->direct_shift];
            const auto r = (l.index & ((1u << l.sub->direct_shift) - 1)) + static_cast<std::uint16_t>(entry >> 32);
            const auto code = l.sub->data[static_cast<std::uint32_t>(entry)];
            first_hits += d.tables->rl[entry >> 48 & 255][code] > r;
        }
        std::cout << "# direct compressed_queries " << compressed << " first_code_hits " << first_hits << '\n';
        stage("3d_direct_entry", [&](std::size_t i) {
            const Located l = loc(i);
            return l.sub && l.sub->kind == kCompressed ? l.sub->direct()[l.index >> l.sub->direct_shift] : std::uint64_t{l.index};
        });
        stage("4d_direct_data_byte", [&](std::size_t i) {
            const Located l = loc(i);
            if (!l.sub || l.sub->kind != kCompressed) return std::uint64_t{l.index};
            return std::uint64_t{l.sub->data[static_cast<std::uint32_t>(l.sub->direct()[l.index >> l.sub->direct_shift])]};
        });
    }
#endif
    // the same on 4096 positions only (all tables in cache): pure computation
    stage("2h_locate_index_hot", [&](std::size_t i) { const Located l = loc(i & 4095); return std::uint64_t{l.index} + (l.sub != nullptr); });
    stage("5h_full_lookup_hot", [&](std::size_t i) { return vsum(fdb.lookup(ps[i & 4095])); });
    // 64 positions: everything they touch stays in L1/L2, so this is the pure instruction cost
    stage("2l_locate_index_l1", [&](std::size_t i) { const Located l = loc(i & 63); return std::uint64_t{l.index} + (l.sub != nullptr); });
    stage("5l_full_lookup_l1", [&](std::size_t i) { return vsum(fdb.lookup(ps[i & 63])); });
    stage("5l_raw_full_lookup_l1", [&](std::size_t i) { return vsum(egdb::from_raw(rdb.lookup(rps[i & 63]))); });
    stage("3_find_block", [&](std::size_t i) {
        const Located l = loc(i);
        if (l.sub == nullptr || l.sub->kind != kCompressed) return std::uint64_t{l.index};
        return std::uint64_t{d.find_block(*l.sub, l.index)};
    });
    stage("4_segment", [&](std::size_t i) {
        const Located l = loc(i);
        if (l.sub == nullptr || l.sub->kind != kCompressed) return std::uint64_t{l.index};
        const std::uint32_t k = d.find_block(*l.sub, l.index);
        return std::uint64_t(d.find_segment(d.lines[l.sub->first + k], l.index - d.start[l.sub->first + k]));
    });
    stage("5_full_lookup", [&](std::size_t i) { return vsum(fdb.lookup(ps[i])); });
    // egdb_raw stages: normalisation + index (format functions), full lookup
    stage("raw_1_normalize_index", [&](std::size_t i) {
        const fmt::Pieces pc = fmt::split(rps[i]);
        const raw::Material m = fmt::count(pc);
        if (m.bm + m.bk == 0 || m.wm + m.wk == 0 || m.bm + m.bk > 5 || m.wm + m.wk > 5) return std::uint64_t{0};
        return fmt::slice_index(fmt::normalize(pc, rps[i].to_move).pieces);
    });
    stage("raw_2_full_lookup", [&](std::size_t i) { return vsum(egdb::from_raw(rdb.lookup(rps[i]))); });
}

int usage() {
    std::cerr << "usage: egdb_bench --db DIR [--n COUNT] [--threads N] [--reps R] [--seed S] [--pieces MIN-MAX]\n"
                 "                  [--workloads random,search,cursor,scan,scaling,parallel,breakdown] [--flat P] [--prebuild T]\n"
                 "                  [--raw-n COUNT] [--cursor-n COUNT] [--walk-len L]\n"
                 "                  [--no-checkpoints] [--no-buckets] [--no-huge-pages]   (experiments)\n";
    return 2;
}

}  // namespace

int main(int argc, char** argv) {
    Config c;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        auto val = [&]() -> std::string {
            if (i + 1 >= argc) throw std::invalid_argument("missing value for " + a);
            return argv[++i];
        };
        try {
            if (a == "--db") c.db = val();
            else if (a == "--n") c.n = std::stoull(val());
            else if (a == "--threads") c.threads = std::stoi(val());
            else if (a == "--reps") c.reps = std::stoi(val());
            else if (a == "--seed") c.seed = std::stoull(val());
            else if (a == "--workloads") c.workloads = val();
            else if (a == "--flat") c.flat = std::stoi(val());
            else if (a == "--prebuild") c.prebuild = std::stoi(val());
            else if (a == "--accelerator") c.accelerator = val();
            else if (a == "--index-image") c.index_image = val();
            else if (a == "--index-image-huge-copy") c.image_copy = true;
            else if (a == "--accelerator-huge-copy") c.accelerator_copy = true;
            else if (a == "--accelerator-flat-huge-copy") c.flat_copy = true;
            else if (a == "--accelerator-checkpoint-huge-copy") c.checkpoint_copy = true;
            else if (a == "--locality") c.locality = true;
            else if (a == "--flat-men") c.flat_men = true;
            else if (a == "--men-only") c.men_only = true;
            else if (a == "--leaves-only") c.leaves_only = true;
            else if (a == "--direct-prefetch") c.direct_prefetch_lines = std::stoi(val());
            else if (a == "--raw-n") c.raw_n = std::stoull(val());
            else if (a == "--cursor-n") c.cursor_n = std::stoull(val());
            else if (a == "--walk-len") c.walk_len = std::stoi(val());
            else if (a == "--no-checkpoints") c.checkpoints = false;
            else if (a == "--no-buckets") c.buckets = false;
            else if (a == "--no-huge-pages") c.huge = false;
            else if (a == "--pieces") {
                const std::string v = val();
                const std::size_t dash = v.find('-');
                c.min_pieces = std::stoi(v.substr(0, dash));
                c.max_pieces = dash == std::string::npos ? c.min_pieces : std::stoi(v.substr(dash + 1));
            } else return usage();
        } catch (const std::exception& e) {
            std::cerr << e.what() << "\n";
            return usage();
        }
    }
    if (c.db.empty() || c.reps < 1 || c.threads < 1) return usage();
    try {
        const double t0 = now();
        auto rdb = raw::Database::open(c.db);
        const double t1 = now();
        egdb::Options o;
        o.flat_max_pieces = c.flat;
        o.prebuild_threads = c.prebuild;
        o.experimental_checkpoints = c.checkpoints;
        o.experimental_buckets = c.buckets;
        o.huge_pages = c.huge;
#ifndef EGDB_FROZEN
        o.accelerator_path = c.accelerator;
        o.index_image = c.index_image;
        o.index_image_huge_copy = c.image_copy;
        o.accelerator_huge_copy = c.accelerator_copy;
        o.accelerator_flat_huge_copy = c.flat_copy;
        o.accelerator_checkpoint_huge_copy = c.checkpoint_copy;
        o.flat_men_only = c.flat_men;
        o.direct_prefetch_lines = c.direct_prefetch_lines;
#endif
        auto fdb = egdb::Database::open(c.db, o);
        if (c.max_pieces == 0 || c.max_pieces > fdb->max_pieces_loaded()) c.max_pieces = fdb->max_pieces_loaded();
        if (c.min_pieces < 2 || c.min_pieces > c.max_pieces) return usage();
        const egdb::Database::MemoryReport mr = fdb->memory();
        std::cout << "# egdb_bench variant " << variant_name() << ", stats " << (egdb::stats_enabled() ? "on" : "off")
                  << ", hardware threads " << std::thread::hardware_concurrency() << "\n";
        std::cout << "# db " << c.db << " pieces " << c.min_pieces << "-" << c.max_pieces << " manifest "
                  << rdb->manifest().sha256_hex << "\n";
        std::cout << "# open: egdb_raw " << (t1 - t0) << " s, egdb " << mr.open_seconds << " s; mapped " << mr.mapped_data
                  << " B, blocks " << mr.blocks << ", index " << mr.index_bytes << " B, checkpoints (virtual) "
                  << mr.checkpoint_bytes << " B, flat " << mr.flat_bytes << " B in " << mr.flat_subslices << " subslices\n";
#ifndef EGDB_FROZEN
        std::cout << "# accelerator " << mr.accelerator_bytes << " B, direct " << mr.direct_bytes << " B, copied " << mr.copied_bytes << " B\n";
        std::cout << "# index image state " << mr.image_state << ", " << mr.image_bytes << " B\n";
        if (c.accelerator_copy || c.flat_copy || c.checkpoint_copy) {
            std::ifstream smaps("/proc/self/smaps_rollup");
            std::string line;
            while (std::getline(smaps, line))
                if (line.starts_with("AnonHugePages:") || line.starts_with("Pss:") || line.starts_with("Rss:"))
                    std::cout << "# memory " << line << '\n';
        }
#endif
        std::cout << "# n " << c.n << " reps " << c.reps << " seed " << c.seed << " flat " << c.flat << " prebuild " << c.prebuild
                  << " checkpoints " << c.checkpoints << " buckets " << c.buckets << " huge_pages " << c.huge
                  << " seg_bytes " << egdb::detail::kSeg << "\n";
        print_header();
        std::stringstream ws(c.workloads);
        std::string w;
        while (std::getline(ws, w, ',')) {
            if (w == "random") workload_random(c, *rdb, *fdb, 1, "random");
            else if (w == "search") workload_search(c, *rdb, *fdb, 1, "search");
            else if (w == "leaves" || w == "leaves_parallel") {
                Config leaves = c;
                leaves.leaves_only = true;
                workload_search(leaves, *rdb, *fdb, w == "leaves" ? 1 : c.threads, w);
            }
            else if (w == "cursor") workload_cursor(c, *rdb, *fdb);
            else if (w == "scan") workload_scan(c, *rdb, *fdb);
            else if (w == "breakdown") workload_breakdown(c, *rdb, *fdb);
            else if (w == "parallel") {
                workload_random(c, *rdb, *fdb, c.threads, "random_T");
                workload_search(c, *rdb, *fdb, c.threads, "search_T");
            }
            else if (w == "scaling") {
                std::vector<int> ts;
                for (int T = 1; T < c.threads; T *= 2) ts.push_back(T);
                ts.push_back(c.threads);
                for (int T : ts) {
                    workload_random(c, *rdb, *fdb, T, "random_T");
                    workload_search(c, *rdb, *fdb, T, "search_T");
                }
            } else {
                std::cerr << "unknown workload " << w << "\n";
                return usage();
            }
        }
    } catch (const std::exception& e) {
        std::cerr << "error: " << e.what() << "\n";
        return 1;
    }
    return 0;
}
