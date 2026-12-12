#include <array>
#include <iostream>
#include "corpus.hpp"
#include "dama/solver.hpp"
int main() {
    std::array<std::array<unsigned,65536>,2> bins{};
    corpus::Rng rng;
    constexpr unsigned n=1000000;
    for (unsigned i=0;i<n;++i) {
        const auto p=corpus::random(rng,12,12,(i%4)*33);
        ++bins[0][dama::solver_legacy_hash(p)&65535];
        ++bins[1][dama::solver_context(p).hash&65535];
    }
    for (unsigned mode=0;mode<2;++mode) {
        double chi=0; unsigned maximum=0, empty=0;
        for (const auto count:bins[mode]) {
            const double d=count-double(n)/65536;
            chi+=d*d/(double(n)/65536);
            maximum=std::max(maximum,count); empty+=count==0;
        }
        std::cout << (mode ? "incremental" : "legacy") << " positions=" << n
                  << " bins=65536 chi2_per_df=" << chi/65535 << " empty=" << empty << " max=" << maximum << '\n';
    }
}
