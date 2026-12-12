#include <iostream>
#include <stdexcept>
#include "corpus.hpp"
#include "dama/solver.hpp"
#include "../../solver/src/common.hpp"
extern "C" int solver_cpp_successors(const void*, void*, int, int);
#ifdef DAMA_SOLVER_BASELINE
extern "C" int dama_baseline_successors(const void*, void*, bool*);
#endif
namespace {
solver::Key key(const dama::Position& p) { return {p.white, p.black, p.kings, std::uint8_t(p.side)}; }
std::uint64_t reference_hash(const dama::Position& p) {
    std::uint64_t seed = 0x243f6a8885a308d3ULL, h = 0;
    for (const auto mask : {p.white, p.black, p.kings}) for (unsigned i = 0; i < 32; ++i) {
        const auto v = solver::mix64(seed += 0x9e3779b97f4a7c15ULL);
        if ((mask >> i) & 1) h ^= v;
    }
    if (p.side) h ^= solver::mix64(seed + 0x9e3779b97f4a7c15ULL);
    return h;
}
std::uint32_t material(const dama::Position& p) {
    return std::popcount(p.white & ~p.kings) + (std::popcount(p.white & p.kings) << 8) +
        (std::popcount(p.black & ~p.kings) << 16) + (std::uint32_t(std::popcount(p.black & p.kings)) << 24);
}
}
int main(int argc, char** argv) {
    const auto n = argc > 1 ? std::stoull(argv[1]) : 10000000ULL;
    corpus::Rng rng;
    dama::SuccessorList old;
    dama::SolverSuccessorList out, twin;
    unsigned total = 2, white = 0;
    std::uint64_t children = 0;
    const char* worked[]{
        "W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12",
        "W:W7,K14,28:B1", "W:W29:B10,18,19,26", "W:WK21,31:B10,18,27",
        "W:WK23,31:B19,26,27", "W:WK23:B19,K28", "W:WK30:B10,12,18,K20,K26,27",
        "W:WK30:B10,K12,K18,20,K26,K27", "W:WK30:BK10,12,K18,20,26,K27",
        "W:WK31:B18,20,K27,K28", "W:W22:BK18", "B:W22:BK18", "W:W10:B6,7",
        "W:WK27:B1,14,15,22,K23", "W:WK22:B4,10,11,18,19,26", "W:W30:BK26,K27",
        "W:W29:B22,25,26", "B:W14,15,23:B11", "W:W:B", "B:W:B"
    };
    const auto extra = std::size(worked) * 4;
    for (std::uint64_t i = 0; i < n + extra; ++i) {
        dama::Position p;
        if (i < extra) {
            if (!dama::parse_fen(worked[i/4], p)) return 3;
        } else {
            p = corpus::random(rng, white, total-white, (i%4)*33);
            if (++white > total) { white = 0; if (++total > 32) total = 2; }
        }
#ifdef DAMA_SOLVER_BASELINE
        bool cap;
        old.size = dama_baseline_successors(&p, old.pos, &cap);
#else
        dama::generate_successors(p, old);
#endif
        std::sort(old.pos, old.pos+old.size, [](const auto& a, const auto& b) { return key(a) < key(b); });
        const auto context = dama::solver_context(p);
        if (context.hash != reference_hash(p) || context.material != material(p)) return 2;
        for (const auto hash : {dama::SolverHash::Incremental, dama::SolverHash::Legacy}) {
            // Both fact modes, and both overloads, over the complete sample.
            const auto facts = (i & 1) ? dama::SolverFacts::Classify : dama::SolverFacts::None;
            if (i & 2) dama::generate_solver_successors(p, context, out, hash, facts);
            else dama::generate_solver_successors(p, out, hash, facts);
            twin.size = solver_cpp_successors(&p, twin.child, int(hash), int(facts));
            bool ok = old.size == out.size && twin.size == out.size;
            for (int j = 0; ok && j < out.size; ++j) {
                const auto& q = out.child[j];
                const auto expected = hash == dama::SolverHash::Legacy ? solver::key_hash(key(old.pos[j])) : reference_hash(old.pos[j]);
                std::uint32_t flags = 0;
                if (facts == dama::SolverFacts::Classify) {
                    auto opposite = q.key; opposite.side ^= 1;
                    flags = dama::FactsValid | (!dama::has_legal_move(q.key) ? dama::NoLegalMove : 0u) |
                        (dama::has_capture(q.key) ? dama::CaptureToMove : 0u) |
                        (dama::has_capture(opposite) ? dama::CaptureOther : 0u);
                }
                const auto& t = twin.child[j];
                ok = q.key == old.pos[j] && q.hash == expected && q.material == material(q.key) && q.flags == flags &&
                    q.key == t.key && q.hash == t.hash && q.material == t.material && q.flags == t.flags;
            }
            if (!ok) {
                std::cerr << "MISMATCH index=" << i << " FEN=" << dama::to_fen(p) << " hash=" << int(hash) << '\n';
                return 1;
            }
        }
        children += old.size;
    }
    std::cout << "solver random_positions=" << n << " worked_cases=" << extra << " children=" << children << " OK\n";
}
