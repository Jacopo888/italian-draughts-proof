// simple_solver.hpp - the trivial solver of RISOLUTORE 10.5, for differential
// tests. It shares NO code with MID, the table, the archive or PEND: it uses
// only the Instance interface (successors, classify, side).
#pragma once

#include "instance.hpp"

namespace solver {

enum class SimpleVal { NonPerde, PerdeCerto, PerdeIndizio, TroppoGrande };
const char* simple_name(SimpleVal v);

// Plain exhaustive fixed point on the explicit reachable graph of `root`
// (terminals as in 3.1 for the given mode; no lemmas): greatest fixed point
// for NON_PERDE; least fixed point over certain bad terminals for PERDE
// certain; the rest (only in mode `indizi`) is PERDE via hints.
SimpleVal simple_fixpoint(Instance& inst, const Key& root, int x, bool mode_certo, std::size_t max_nodes);

// The literal recursion of 10.5 (first-cycle game, repetition = NON_PERDE),
// two-valued: true = NON_PERDE. Exponential: tiny graphs only. No memory.
bool simple_recursive(Instance& inst, const Key& root, int x, bool mode_certo);

}  // namespace solver
