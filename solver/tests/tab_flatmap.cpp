// reserve must reject a wrapped request before allocating anything.
#include "flatmap.hpp"

int main() {
    solver::FlatMap<int> m;
    try {
        m.reserve(std::size_t(1) << (sizeof(std::size_t) * 8 - 2));
    } catch (const std::bad_alloc&) {
        return 0;
    }
    return 1;
}
