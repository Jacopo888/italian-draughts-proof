// Compiled with -Ddama=dama_base and ONLY the frozen baseline include path.
#include <cstring>
#include "dama/core.hpp"
extern "C" int dama_baseline_successors(const void* input, void* output, bool* capture) {
    dama::Position p;
    std::memcpy(&p, input, sizeof(p));
    dama::SuccessorList list;
    dama::generate_successors(p, list);
    std::memcpy(output, list.pos, sizeof(p) * list.size);
    *capture = dama::has_capture(p);
    return list.size;
}
