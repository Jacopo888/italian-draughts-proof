// Deliberately separate from production. Cluster job 02 inserts this kernel
// in the raw capture deduplicator to compare C++, intrinsics and GNU asm.
#pragma once
#include <cstring>
#include <immintrin.h>
#include "dama/core.hpp"
namespace dama::experiment {
inline bool equal_cpp(const Position& a, const Position& b) {
    std::uint64_t x[2], y[2];
    std::memcpy(x, &a, 16); std::memcpy(y, &b, 16);
    return x[0] == y[0] && x[1] == y[1];
}
inline bool equal_simd(const Position& a, const Position& b) {
    const auto x = _mm_loadu_si128(reinterpret_cast<const __m128i*>(&a));
    const auto y = _mm_loadu_si128(reinterpret_cast<const __m128i*>(&b));
    return _mm_movemask_epi8(_mm_cmpeq_epi8(x, y)) == 65535;
}
inline bool equal_asm(const Position& a, const Position& b) {
    __m128i tmp;
    const auto y = _mm_loadu_si128(reinterpret_cast<const __m128i*>(&b));
    unsigned mask;
    asm("movdqu %2, %0\n\tpcmpeqb %3, %0\n\tpmovmskb %0, %1"
        : "=&x"(tmp), "=r"(mask) : "m"(a), "x"(y));
    return mask == 65535;
}
inline bool equal(const Position& a, const Position& b) {
#if defined(EQUAL_ASM)
    return equal_asm(a,b);
#elif defined(EQUAL_SIMD)
    return equal_simd(a,b);
#else
    return equal_cpp(a,b);
#endif
}
}
