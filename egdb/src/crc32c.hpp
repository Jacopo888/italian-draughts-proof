// CRC-32C for the untrusted index image, not the database's IEEE CRC-32.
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

// Concatenate CRCs by shifting the first over the suffix length in GF(2).
inline std::uint32_t image_crc_times(const std::uint32_t* op, std::uint32_t v) {
    std::uint32_t out = 0;
    for (; v; v >>= 1, ++op) if (v & 1u) out ^= *op;
    return out;
}
inline std::uint32_t image_crc_join(std::uint32_t first, std::uint32_t second, std::size_t bytes) {
    std::uint32_t op[32], square[32];
    for (int bit = 0; bit < 32; ++bit) {
        std::uint32_t c = std::uint32_t{1} << bit;
        for (int i = 0; i < 8; ++i) c = (c >> 1) ^ (0x82f63b78u & (0u - (c & 1u)));
        op[bit] = c;
    }
    while (bytes) {
        if (bytes & 1u) first = image_crc_times(op, first);
        bytes >>= 1;
        if (!bytes) break;
        for (int bit = 0; bit < 32; ++bit) square[bit] = image_crc_times(op, op[bit]);
        for (int bit = 0; bit < 32; ++bit) op[bit] = square[bit];
    }
    return first ^ second;
}
#if defined(__x86_64__) || defined(__i386__)
__attribute__((target("sse4.2"))) inline std::uint32_t image_crc_hw(std::uint32_t crc, const void* data, std::size_t n) {
    const auto* p = static_cast<const std::uint8_t*>(data);
    std::uint32_t c = ~crc;
#if defined(__x86_64__)
    // Three independent instruction chains hide CRC32's dependency latency.
    if (n >= (1u << 20)) {
        const std::size_t part = n / 24 * 8;
        std::uint32_t a = c, b = ~0u, d = ~0u;
        for (std::size_t i = 0; i < part; i += 8) {
            std::uint64_t x, y, z;
            std::memcpy(&x, p + i, 8);
            std::memcpy(&y, p + part + i, 8);
            std::memcpy(&z, p + 2 * part + i, 8);
            a = static_cast<std::uint32_t>(_mm_crc32_u64(a, x));
            b = static_cast<std::uint32_t>(_mm_crc32_u64(b, y));
            d = static_cast<std::uint32_t>(_mm_crc32_u64(d, z));
        }
        c = ~image_crc_join(image_crc_join(~a, ~b, part), ~d, part);
        p += 3 * part;
        n -= 3 * part;
    }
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
