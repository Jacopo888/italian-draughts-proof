// Exact sizing even on targets where long double has only 53 significand bits.
#include "search.hpp"

int main() {
    const solver::u64 n = (1ULL << 53) + 1, cap = 1ULL << 40;
#ifdef TAB_VECCHIA
    const long double want = (long double)n * 24 / (1 << 20);
    solver::u64 m = want >= (long double)cap ? cap : solver::u64(want);
    if ((long double)m < want) ++m;
    m = (m + 15) / 16 * 16;
#else
    const auto m = solver::table_mib_for_budget(n, cap);
#endif
    return m == (24ULL << 33) + 16 ? 0 : 1;
}
