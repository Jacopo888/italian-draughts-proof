// Experimental image checksum. Kept out of the trusted raw reader.
#pragma once
#include <cstddef>
#include <cstdint>
#include <cstring>
#if defined(__x86_64__) || defined(__i386__)
#include <nmmintrin.h>
#endif

namespace egdb::detail {
inline std::uint32_t image_crc_soft(std::uint32_t crc, const void* data, std::size_t n) {
    const auto* p = static_cast<const std::uint8_t*>(data);
    std::uint32_t c = ~crc;
    for (std::size_t i = 0; i < n; ++i) {
        c ^= p[i];
        for (int bit = 0; bit < 8; ++bit) c = (c >> 1) ^ (0x82f63b78u & (0u - (c & 1u)));
    }
    return ~c;
}
#if defined(__x86_64__) || defined(__i386__)
__attribute__((target("sse4.2"))) inline std::uint32_t image_crc_hw(std::uint32_t crc, const void* data, std::size_t n) {
    const auto* p = static_cast<const std::uint8_t*>(data);
    std::uint32_t c = ~crc;
#if defined(__x86_64__)
    for (; n >= 8; n -= 8, p += 8) {
        std::uint64_t word;
        std::memcpy(&word, p, 8);
        c = static_cast<std::uint32_t>(_mm_crc32_u64(c, word));
    }
#endif
    for (; n > 0; --n, ++p) c = _mm_crc32_u8(c, *p);
    return ~c;
}
#endif
inline std::uint32_t image_crc_update(std::uint32_t crc, const void* data, std::size_t n) {
#if defined(__x86_64__) || defined(__i386__)
    if (__builtin_cpu_supports("sse4.2")) return image_crc_hw(crc, data, n);
#endif
    return image_crc_soft(crc, data, n);
}
}
