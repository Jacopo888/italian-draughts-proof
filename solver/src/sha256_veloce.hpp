// sha256_veloce.hpp - parallel worker only: SHA-256 (FIPS 180-4) for the certificate writer and
// the self-check of the tail after the team (docs/TRATTO_SERIALE_INTERNO.md), where one pass over
// the whole file is the longest serial step. Same function as egdb_raw::format::Sha256 (checked
// on random inputs by tools/sera/prova_certio.cpp): rounds fully unrolled, words read straight
// from the input, BMI2 rotations when the processor has them (chosen at run time).
#pragma once
#ifdef SOLVER_PARALLEL
#include <array>
#include <cstdint>
#include <cstring>
#include <string_view>

namespace solver::sha {

namespace detail {
inline constexpr std::uint32_t K[64] = {
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2};

inline std::uint32_t rotr(std::uint32_t x, int n) { return (x >> n) | (x << (32 - n)); }
inline std::uint32_t load_be(const std::uint8_t* p) {
    std::uint32_t v;
    std::memcpy(&v, p, 4);
    return __builtin_bswap32(v);
}

// n blocks of 64 bytes into the state h
template <int Variant>
__attribute__((always_inline)) inline void blocks_body(std::uint32_t* h, const std::uint8_t* p, std::size_t n) {
    for (; n; --n, p += 64) {
        std::uint32_t w[16];
        std::uint32_t a = h[0], b = h[1], c = h[2], d = h[3], e = h[4], f = h[5], g = h[6], hh = h[7];
#define SHA_ROUND(i, wi)                                                                                       \
    {                                                                                                          \
        const std::uint32_t t1 = hh + (rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25)) + (g ^ (e & (f ^ g))) + K[i] + (wi); \
        const std::uint32_t t2 = (rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22)) + ((a & b) | (c & (a | b)));        \
        hh = g;                                                                                                \
        g = f;                                                                                                 \
        f = e;                                                                                                 \
        e = d + t1;                                                                                            \
        d = c;                                                                                                 \
        c = b;                                                                                                 \
        b = a;                                                                                                 \
        a = t1 + t2;                                                                                           \
    }
#pragma GCC unroll 16
        for (int i = 0; i < 16; ++i) {
            w[i] = load_be(p + 4 * i);
            SHA_ROUND(i, w[i]);
        }
#pragma GCC unroll 48
        for (int i = 16; i < 64; ++i) {
            const std::uint32_t w15 = w[(i - 15) & 15], w2 = w[(i - 2) & 15];
            const std::uint32_t s0 = rotr(w15, 7) ^ rotr(w15, 18) ^ (w15 >> 3);
            const std::uint32_t s1 = rotr(w2, 17) ^ rotr(w2, 19) ^ (w2 >> 10);
            w[i & 15] += s0 + w[(i - 7) & 15] + s1;
            SHA_ROUND(i, w[i & 15]);
        }
#undef SHA_ROUND
        h[0] += a;
        h[1] += b;
        h[2] += c;
        h[3] += d;
        h[4] += e;
        h[5] += f;
        h[6] += g;
        h[7] += hh;
    }
}
__attribute__((target("bmi2"))) inline void blocks_bmi2(std::uint32_t* h, const std::uint8_t* p, std::size_t n) {
    blocks_body<1>(h, p, n);
}
inline void blocks_plain(std::uint32_t* h, const std::uint8_t* p, std::size_t n) { blocks_body<0>(h, p, n); }
inline void blocks(std::uint32_t* h, const std::uint8_t* p, std::size_t n) {
    static const bool bmi2 = __builtin_cpu_supports("bmi2");
    if (bmi2) blocks_bmi2(h, p, n);
    else blocks_plain(h, p, n);
}
}  // namespace detail

class Hasher {
public:
    void update(const void* data, std::size_t n) {
        const auto* p = static_cast<const std::uint8_t*>(data);
        total_ += n;
        if (used_) {
            const std::size_t take = std::min(n, std::size_t(64) - used_);
            std::memcpy(buf_ + used_, p, take);
            used_ += take, p += take, n -= take;
            if (used_ < 64) return;
            detail::blocks(h_, buf_, 1);
            used_ = 0;
        }
        detail::blocks(h_, p, n / 64);
        p += n / 64 * 64;
        n %= 64;
        std::memcpy(buf_, p, n);
        used_ = n;
    }
    std::array<std::uint8_t, 32> finish() {
        const std::uint64_t bits = total_ * 8;
        buf_[used_++] = 0x80;
        if (used_ > 56) {
            std::memset(buf_ + used_, 0, 64 - used_);
            detail::blocks(h_, buf_, 1);
            used_ = 0;
        }
        std::memset(buf_ + used_, 0, 56 - used_);
        for (int i = 0; i < 8; ++i) buf_[56 + i] = std::uint8_t(bits >> (56 - 8 * i));
        detail::blocks(h_, buf_, 1);
        std::array<std::uint8_t, 32> out{};
        for (int i = 0; i < 8; ++i)
            for (int j = 0; j < 4; ++j) out[4 * i + j] = std::uint8_t(h_[i] >> (24 - 8 * j));
        return out;
    }

private:
    std::uint32_t h_[8] = {0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
                           0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19};
    std::uint8_t buf_[64];
    std::size_t used_ = 0;
    std::uint64_t total_ = 0;
};

inline std::array<std::uint8_t, 32> digest(std::string_view bytes) {
    Hasher h;
    h.update(bytes.data(), bytes.size());
    return h.finish();
}

}  // namespace solver::sha
#endif
