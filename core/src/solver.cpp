// Fused ordered move generation for search consumers.
#include <bit>
#include <stdexcept>
#if defined(__BMI2__)
#include <immintrin.h>
#endif
#include "dama/solver.hpp"
#include "geometry.hpp"
namespace dama {
using namespace geo;
namespace {
#include "movegen_kernels.hpp"
#include "solver_impl.hpp"
} // namespace

SolverContext solver_context(const Position& p) {
    return {incremental_hash(p), solver_material(p)};
}
std::uint64_t solver_legacy_hash(const Position& p) {
    return mix64((std::uint64_t(p.white) | (std::uint64_t(p.black) << 32)) ^
                 mix64(std::uint64_t(p.kings) * 2 + p.side + 0x9e3779b97f4a7c15ULL));
}
std::uint32_t solver_material(const Position& p) {
    return std::uint32_t(std::popcount(p.white & ~p.kings)) |
        (std::uint32_t(std::popcount(p.white & p.kings)) << 8) |
        (std::uint32_t(std::popcount(p.black & ~p.kings)) << 16) |
        (std::uint32_t(std::popcount(p.black & p.kings)) << 24);
}
int generate_solver_successors(const Position& p, const SolverContext& context,
    SolverSuccessorList& out, SolverHash hash, SolverFacts facts) {
    if (hash == SolverHash::Legacy) {
        if (facts == SolverFacts::Classify) return solver_generate<true, true>(p, context, out);
        return solver_generate<true, false>(p, context, out);
    }
    if (facts == SolverFacts::Classify) return solver_generate<false, true>(p, context, out);
    return solver_generate<false, false>(p, context, out);
}
int generate_solver_successors(const Position& p, SolverSuccessorList& out,
    SolverHash hash, SolverFacts facts) {
    const auto context = hash == SolverHash::Legacy ? SolverContext{0, solver_material(p)} : solver_context(p);
    return generate_solver_successors(p, context, out, hash, facts);
}

} // namespace dama
