#include <atomic>
#include <chrono>
#include <ctime>
#include <iomanip>
#include <iostream>
#include "bench_datasets.hpp"
#include "dama/solver.hpp"
#include "../../solver/src/common.hpp"
namespace {
std::uint32_t material(const dama::Position& p) {
    return std::popcount(p.white & ~p.kings) | (std::popcount(p.white & p.kings) << 8) |
        (std::popcount(p.black & ~p.kings) << 16) | (std::uint32_t(std::popcount(p.black & p.kings)) << 24);
}
}
int main(int argc, char** argv) {
    const std::string mode = argc > 1 ? argv[1] : "incremental";
    const unsigned rounds = argc > 2 ? std::stoul(argv[2]) : 2048;
    const bool old_mode = mode == "old" || mode == "facts-old";
    const bool facts_mode = mode == "facts-old" || mode == "facts-new";
    auto datasets = bench::datasets();
    std::cout << std::setprecision(9);
    for (const auto& ds : datasets) {
#ifndef DAMA_SOLVER_OLD
        std::vector<dama::SolverContext> contexts;
        for (const auto& p : ds.positions) contexts.push_back(dama::solver_context(p));
#endif
        dama::SuccessorList raw;
        dama::SolverSuccessorList out;
        std::vector<solver::Key> keys; keys.reserve(dama::MAX_SUCCESSORS);
        std::uint64_t check = 0, hashes = 0;
        const auto t0 = std::clock();
        for (unsigned r = 0; r < rounds; ++r) {
            std::atomic_signal_fence(std::memory_order_seq_cst);
            for (unsigned i = 0; i < ds.positions.size(); ++i) {
                const auto& p = ds.positions[i];
                if (old_mode) {
                    dama::generate_successors(p, raw);
                    keys.clear();
                    for (const auto& q : raw) keys.push_back({q.white,q.black,q.kings,std::uint8_t(q.side)});
                    std::sort(keys.begin(),keys.end());
                    for (const auto& k : keys) {
                        hashes += solver::key_hash(k);
                        const dama::Position q{k.white,k.black,k.kings,k.side};
                        check = check * 31 + corpus::checksum(q);
                        if (facts_mode) {
                            auto opposite=q; opposite.side^=1;
                            check += material(q) + dama::FactsValid +
                                (!dama::has_legal_move(q) ? dama::NoLegalMove : 0u) +
                                (dama::has_capture(q) ? dama::CaptureToMove : 0u) +
                                (dama::has_capture(opposite) ? dama::CaptureOther : 0u);
                        }
                    }
                }
#ifndef DAMA_SOLVER_OLD
                else {
                    const auto facts = mode == "facts-new" ? dama::SolverFacts::Classify : dama::SolverFacts::None;
                    const auto hash = mode == "legacy" ? dama::SolverHash::Legacy : dama::SolverHash::Incremental;
                    if (mode == "root") dama::generate_solver_successors(p, out, hash, facts);
                    else dama::generate_solver_successors(p, contexts[i], out, hash, facts);
                    for (const auto& q : out) {
                        hashes += q.hash;
                        check = check * 31 + corpus::checksum(q.key);
                        if (facts == dama::SolverFacts::Classify) check += q.material + q.flags;
                    }
                }
#endif
            }
        }
        const double elapsed = double(std::clock()-t0)/CLOCKS_PER_SEC;
        std::cout << ds.name << '\t' << mode << '\t' << rounds*ds.positions.size() << '\t'
                  << elapsed << '\t' << check << '\t' << hashes << '\n';
    }
}
