#pragma once
#include "common.hpp"
#include <cstddef>
#if defined(__SSE2__)
#include <emmintrin.h>
#endif
namespace solver {
inline bool key_equal_cpp(const Key& a, const Key& b) { return a == b; }
inline bool key_equal_simd(const Key& a, const Key& b) {
#if defined(__SSE2__)
    static_assert(sizeof(Key) == 16);
    static_assert(offsetof(Key, side) == 12);
    // Compare precisely 13 bytes; the last three are C++ padding, never key.
    const auto x = _mm_loadu_si128(reinterpret_cast<const __m128i*>(&a));
    const auto y = _mm_loadu_si128(reinterpret_cast<const __m128i*>(&b));
    return (_mm_movemask_epi8(_mm_cmpeq_epi8(x, y)) & 0x1fff) == 0x1fff;
#else
    return key_equal_cpp(a, b);
#endif
}
} // namespace solver
