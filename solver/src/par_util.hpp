// par_util.hpp - parallel worker only: the few helpers used by the tail after the team
// (extraction, certificate writing and self-check with the job's threads,
// docs/TRATTO_SERIALE_INTERNO.md).
#pragma once
#ifdef SOLVER_PARALLEL
#include <algorithm>
#include <exception>
#include <thread>
#include <vector>

namespace solver::par {

// f(t) for every t in [0, n), t = 0 on the calling thread. The first exception (lowest t) is
// rethrown after every thread has returned.
template <class F>
void run(unsigned n, F&& f) {
    if (n <= 1) {
        f(0u);
        return;
    }
    std::vector<std::exception_ptr> error(n);
    std::vector<std::thread> pool;
    pool.reserve(n - 1);
    for (unsigned t = 1; t < n; ++t)
        pool.emplace_back([&, t] {
            try {
                f(t);
            } catch (...) {
                error[t] = std::current_exception();
            }
        });
    try {
        f(0u);
    } catch (...) {
        error[0] = std::current_exception();
    }
    for (auto& th : pool) th.join();
    for (auto& e : error)
        if (e) std::rethrow_exception(e);
}

// Number of elements of a that come before output position k when the sorted ranges a[0, m)
// and b[0, n) are merged as std::merge does (on ties, a first).
template <class It, class Less>
std::size_t corank(std::size_t k, It a, std::size_t m, It b, std::size_t n, Less less) {
    std::size_t lo = k > n ? k - n : 0, hi = std::min(k, m);
    while (lo < hi) {
        const std::size_t i = lo + (hi - lo) / 2, j = k - i;
        if (j > 0 && i < m && !less(b[j - 1], a[i])) lo = i + 1;  // a[i] goes before b[j - 1]
        else hi = i;
    }
    return lo;
}

// Sorts v with `threads` threads: sorted runs, then rounds of pairwise merges, each merge
// split into equal pieces of the output (merge path), so that every round uses every thread.
// The result is what std::sort gives for a strict weak order without equivalent elements.
template <class T, class Less>
void sort(std::vector<T>& v, unsigned threads, Less less) {
    const std::size_t n = v.size();
    if (threads <= 1 || n < (1u << 16)) {
        std::sort(v.begin(), v.end(), less);
        return;
    }
    unsigned runs = 1;
    while (runs * 2 <= threads) runs *= 2;
    std::vector<std::size_t> edge(runs + 1);
    for (unsigned i = 0; i <= runs; ++i) edge[i] = n * i / runs;
    run(runs, [&](unsigned t) { std::sort(v.begin() + edge[t], v.begin() + edge[t + 1], less); });
    std::vector<T> other(n);
    std::vector<T>*src = &v, *dst = &other;
    for (unsigned width = 1; width < runs; width *= 2) {
        const unsigned pairs = runs / (2 * width), pieces = std::max(1u, threads / pairs);
        run(pairs * pieces, [&](unsigned t) {
            const unsigned p = t / pieces, piece = t % pieces;
            const std::size_t lo = edge[2 * width * p], mid = edge[2 * width * p + width], hi = edge[2 * width * (p + 1)];
            const auto a = src->begin() + lo, b = src->begin() + mid;
            const std::size_t m = mid - lo, k = hi - mid, total = hi - lo;
            const std::size_t o0 = total * piece / pieces, o1 = total * (piece + 1) / pieces;
            const std::size_t i0 = corank(o0, a, m, b, k, less), i1 = corank(o1, a, m, b, k, less);
            std::merge(a + i0, a + i1, b + (o0 - i0), b + (o1 - i1), dst->begin() + lo + o0, less);
        });
        std::swap(src, dst);
    }
    if (src != &v) v.swap(other);
}

// True when v is sorted (strictly increasing under less), checked by `threads` threads.
template <class T, class Less>
bool strictly_sorted(const std::vector<T>& v, unsigned threads, Less less) {
    const std::size_t n = v.size();
    if (n < 2) return true;
    threads = std::max(1u, std::min<unsigned>(threads, unsigned(n / 4096) + 1));
    std::vector<char> ok(threads, 1);
    run(threads, [&](unsigned t) {
        const std::size_t b = std::max<std::size_t>(1, (n - 1) * t / threads + 1), e = (n - 1) * (t + 1) / threads + 1;
        for (std::size_t i = b; i < e; ++i)
            if (!less(v[i - 1], v[i])) { ok[t] = 0; return; }
    });
    return std::all_of(ok.begin(), ok.end(), [](char c) { return c != 0; });
}

}  // namespace solver::par
#endif
