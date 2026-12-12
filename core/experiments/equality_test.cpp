#include <iostream>
#include <cstring>
#include "equality.hpp"
#include "../tests/corpus.hpp"
int main() {
    corpus::Rng rng;
    for (unsigned i=0; i<10000000; ++i) {
        dama::Position a{unsigned(rng.next()),unsigned(rng.next()),unsigned(rng.next()),unsigned(rng.next())};
        auto b=a;
        if (i&1) {
            auto* bytes = reinterpret_cast<unsigned char*>(&b);
            const auto bit = rng.below(128);
            bytes[bit/8] ^= 1u << (bit%8);
        }
        const bool expected = a == b;
        if (dama::experiment::equal_cpp(a,b) != expected ||
            dama::experiment::equal_simd(a,b) != expected || dama::experiment::equal_asm(a,b) != expected) return 1;
    }
    std::cout << "equality C++/SIMD/asm 10000000 OK\n";
}
