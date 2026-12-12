// Optional allocation-free interface for search consumers. No solver dependency.
#pragma once
#include "dama/core.hpp"

namespace dama {

// Integers encode the 13 bytes: side, white BE, black BE, kings BE.
// All children have the same side. Padding is never serialized or hashed.
inline bool solver_key_less(const Position& a, const Position& b) {
    if (a.side != b.side) return a.side < b.side;
    if (a.white != b.white) return a.white < b.white;
    if (a.black != b.black) return a.black < b.black;
    return a.kings < b.kings;
}

enum class SolverHash { Incremental, Legacy };
enum class SolverFacts { None, Classify };
enum SolverFlag : std::uint32_t {
    FactsValid = 1, NoLegalMove = 2, CaptureToMove = 4, CaptureOther = 8
};

// Four independent unsigned bytes, low to high: white men, white kings,
// black men, black kings. Each is in [0,32]; no nibble packing assumption.
struct SolverContext {
    std::uint64_t hash;       // always the incremental hash, including side
    std::uint32_t material;
};
struct SolverSuccessor {
    Position key;
    std::uint64_t hash;
    std::uint32_t material;
    std::uint32_t flags;      // zero when facts were not requested
};
static_assert(sizeof(SolverSuccessor) == 32);
struct SolverSuccessorList {
    SolverSuccessor child[MAX_SUCCESSORS];
    int size;
    const SolverSuccessor* begin() const { return child; }
    const SolverSuccessor* end() const { return child + size; }
};

// Deterministic version-1 Zobrist (three independent bit planes + side).
// Persist this context with a node; a child's {hash,material} is its context
// when using SolverHash::Incremental. Context must correspond exactly to p.
SolverContext solver_context(const Position& p);
std::uint64_t solver_legacy_hash(const Position& p);
std::uint32_t solver_material(const Position& p);

// Sorted unique successors. Quiet moves are emitted in order; captures use
// ordered insertion during exact deduplication. No heap or intermediate list.
// Legacy hashes match solver/src/common.hpp; they are not incremental.
int generate_solver_successors(const Position& p, const SolverContext& context,
    SolverSuccessorList& out, SolverHash hash = SolverHash::Incremental,
    SolverFacts facts = SolverFacts::None);
int generate_solver_successors(const Position& p, SolverSuccessorList& out,
    SolverHash hash = SolverHash::Incremental, SolverFacts facts = SolverFacts::None);

} // namespace dama
