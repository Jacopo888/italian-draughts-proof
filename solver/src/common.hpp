// common.hpp - basic types shared by the whole solver (docs/SOLVER.md).
#pragma once

#include <array>
#include <chrono>
#include <climits>
#include <cstdint>
#include <cstring>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace solver {

// ---------------------------------------------------------------- keys
// A node key. Dama instance: the 13-byte key of CERTIFICATE_SPEC 5.5.2
// (side, white, black, kings; big-endian), held as integers so that the
// numeric order (side, white, black, kings) equals the byte order.
// Abstract instance: `white` = node index, everything else 0 (SOLVER 5.1).
struct Key {
    std::uint32_t white = 0, black = 0, kings = 0;
    std::uint8_t side = 0;  // 0 = W, 1 = B (dama); 0 in the abstract instance

    friend bool operator==(const Key&, const Key&) = default;
    // Order of CERTIFICATE_SPEC 5.5.2 (memcmp of the 13 bytes).
    friend bool operator<(const Key& a, const Key& b) {
        if (a.side != b.side) return a.side < b.side;
        if (a.white != b.white) return a.white < b.white;
        if (a.black != b.black) return a.black < b.black;
        return a.kings < b.kings;
    }
    std::array<std::uint8_t, 13> bytes() const;
    static Key from_bytes(const std::uint8_t* p);
};

inline std::uint64_t mix64(std::uint64_t x) {
    x ^= x >> 30;
    x *= 0xbf58476d1ce4e5b9ULL;
    x ^= x >> 27;
    x *= 0x94d049bb133111ebULL;
    x ^= x >> 31;
    return x;
}
// The hash of the baseline (= dama::solver_legacy_hash).
inline std::uint64_t legacy_key_hash(const Key& k) {
    return mix64((std::uint64_t(k.white) | (std::uint64_t(k.black) << 32)) ^
                 mix64(std::uint64_t(k.kings) * 2 + k.side + 0x9e3779b97f4a7c15ULL));
}
// key_hash places keys in every table (TT bucket, archive/PEND/path index,
// closure graph). Default: the baseline hash. With SOLVER_HASH_ZOBRIST (CMake
// SOLVER_HASH_INCREMENTALE, algorithmic option: it changes bucket placement and
// therefore replacement) it is core's incremental Zobrist hash
// (dama::solver_context(p).hash), updated per move by the generator.
#ifdef SOLVER_HASH_ZOBRIST
std::uint64_t zobrist_key_hash(const Key& k);  // common.cpp
inline std::uint64_t key_hash(const Key& k) { return zobrist_key_hash(k); }
#else
inline std::uint64_t key_hash(const Key& k) { return legacy_key_hash(k); }
#endif
struct KeyHash {
    std::size_t operator()(const Key& k) const { return static_cast<std::size_t>(key_hash(k)); }
};

using u64 = std::uint64_t;

// x mod d for a fixed divisor d >= 1 without a division instruction (Lemire,
// Kaser, Kurz, "Faster remainder by direct computation", 2019: with a 128-bit
// fraction M = ceil(2^128 / d) the result is exact for every 64-bit x and d).
// Checked against % by the selftest.
struct FastMod {
    __extension__ typedef unsigned __int128 u128;
    u128 M = 0;
    u64 d = 1;
    void set(u64 div) {
        d = div;
        M = (~u128(0)) / div + 1;  // for d = 1 this wraps to 0, and mod() gives 0: correct
    }
    u64 mod(u64 x) const {
        const u128 low = M * x;  // fractional part of x / d, scaled by 2^128 (mod 2^128)
        const u128 bottom = (u128)(u64)low * d;
        const u128 top = (low >> 64) * d;
        return u64((top + (bottom >> 64)) >> 64);
    }
};

// ---------------------------------------------------------------- numbers (3.3)
inline constexpr u64 INF = u64(1) << 63;   // "infinite": node solved
inline constexpr u64 MAXF = u64(1) << 62;  // largest finite value
inline constexpr int COND_INF = INT_MAX;   // cond = infinity (unconditional)

// Saturated sum a (+) b (3.3). `sat` is incremented when a finite sum saturates.
inline u64 sat_add(u64 a, u64 b, u64& sat) {
    if (a >= INF || b >= INF) return INF;
    u64 s = a + b;  // a, b <= MAXF: no overflow
    if (s > MAXF) {
        ++sat;
        return MAXF;
    }
    return s;
}

// ---------------------------------------------------------------- players, values
inline constexpr int W = 0, B = 1;
inline char side_char(int s) { return s == W ? 'W' : 'B'; }

// Value for the side to move (CERTIFICATE_SPEC 0): V win, P draw, S loss.
enum class Val : std::uint8_t { V, P, S };
inline char val_char(Val v) { return v == Val::V ? 'V' : v == Val::P ? 'P' : 'S'; }

// CERTIFICATE_SPEC 1.4
inline bool non_perde(int side, Val v, int x) {
    return side == x ? (v == Val::V || v == Val::P) : (v == Val::P || v == Val::S);
}
inline bool perde(int side, Val v, int x) { return side == x ? v == Val::S : v == Val::V; }

// ---------------------------------------------------------------- classification (8.2)
enum class ClassKind : std::uint8_t { SenzaMosse, Foglia, NonFoglia };
enum class Reason : std::uint8_t {
    Nessuno,
    PresaAlTratto,
    PresaAvversaria,
    SenzaPezzi,
    Ablazione,
    NonCoperta,
    Sconosciuto,
    Altro,
    Count
};
const char* reason_name(Reason r);

struct Classification {
    ClassKind kind = ClassKind::NonFoglia;
    Val value = Val::P;      // FOGLIA only
    bool cert = false;       // FOGLIA only: sconfitta_certificata
    Reason reason = Reason::Nessuno;  // NON_FOGLIA only
};
std::string class_text(const Classification& c);  // "SENZA_MOSSE", "FOGLIA V cert", "NON_FOGLIA presa_al_tratto"

// ---------------------------------------------------------------- misc
std::string to_hex(const std::uint8_t* p, std::size_t n);
template <std::size_t N>
std::string to_hex(const std::array<std::uint8_t, N>& a) { return to_hex(a.data(), N); }
bool from_hex(std::string_view s, std::uint8_t* out, std::size_t n);
std::array<std::uint8_t, 32> sha256(std::string_view bytes);
std::string sha256_hex(std::string_view bytes);
std::string normalize_crlf(std::string_view s);
std::string read_file(const std::string& path);  // throws std::runtime_error
// Writes <path>.tmp, fsyncs, renames (SOLVER 2.8).
void write_file_atomic(const std::string& path, std::string_view content);
// Microseconds spent in the fsync of write_file_atomic by this process (a
// measurement for statistiche.txt, tempo_fsync).
std::uint64_t fsync_micros();

struct UsageError : std::runtime_error {
    using std::runtime_error::runtime_error;
};
struct InternalError : std::runtime_error {
    using std::runtime_error::runtime_error;
};

using Clock = std::chrono::steady_clock;
inline double seconds_since(Clock::time_point t) {
    return std::chrono::duration<double>(Clock::now() - t).count();
}
inline u64 micros_since(Clock::time_point t) {
    return static_cast<u64>(std::chrono::duration_cast<std::chrono::microseconds>(Clock::now() - t).count());
}

// Text tokenizer of CERTIFICATE_SPEC 5.2 (spaces/tabs, '#' comments, LF or CR LF).
struct TextLine {
    int number = 0;
    std::vector<std::string> tok;
};
std::vector<TextLine> split_lines(std::string_view text);

}  // namespace solver
