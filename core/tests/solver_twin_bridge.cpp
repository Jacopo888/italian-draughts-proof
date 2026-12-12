// Built with dama=dama_cpp and without DAMA_ORDER_PDEP, even in native builds.
#include <cstring>
#include "dama/solver.hpp"
extern "C" int solver_cpp_successors(const void* input, void* output, int hash, int facts) {
    dama::Position p;
    std::memcpy(&p, input, sizeof(p));
    dama::SolverSuccessorList list;
    dama::generate_solver_successors(p, list, static_cast<dama::SolverHash>(hash),
                                    static_cast<dama::SolverFacts>(facts));
    std::memcpy(output, list.child, sizeof(list.child[0]) * list.size);
    return list.size;
}
