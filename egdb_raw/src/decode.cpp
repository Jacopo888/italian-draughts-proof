// FORMATO_EGDB.md 5.2-5.5: Tunstall codes, run lists, virtual -> real values.
#include "egdb_raw/format.hpp"

#include "generated/tables.hpp"

#include <string>

namespace egdb_raw::format {

bool vmap_is_permutation(std::uint8_t vmap) {
    unsigned seen = 0;
    for (int k = 0; k < 4; ++k) seen |= 1u << ((vmap >> (2 * k)) & 3);
    return seen == 0xFu;
}

int virtual_to_real(std::uint8_t vmap, int virtual_value) {
    if (!vmap_is_permutation(vmap)) throw FormatError("vmap " + std::to_string(vmap) + " is not a permutation");
    if (virtual_value < 0 || virtual_value > 3) throw FormatError("virtual value out of range");
    return (vmap >> (2 * virtual_value)) & 3;  // FORMATO 5.5
}

std::uint32_t run_length(std::uint8_t catalog, std::uint8_t code) {
    if (catalog >= tables::kNumCatalogs) throw FormatError("catalog " + std::to_string(catalog) + " >= 30");
    return tables::kRunLength[catalog][code];
}

int virtual_value_in_code(std::uint8_t catalog, std::uint8_t code, std::uint32_t r) {
    if (catalog >= tables::kNumCatalogs) throw FormatError("catalog " + std::to_string(catalog) + " >= 30");
    if (r >= tables::kRunLength[catalog][code]) throw FormatError("offset beyond the code's run length");
    // off = vo[c]; acc = len(off); while acc <= r: off += 3; acc += len(off)   (FORMATO 5.3)
    std::size_t off = tables::kValueRunsOff[catalog][code];
    auto len = [&](std::size_t o) -> std::uint32_t {
        if (o + 2 >= tables::kValueRunsSize) throw FormatError("run list outside VALUE_RUNS");
        return std::uint32_t{tables::kValueRuns[o + 1]} | (std::uint32_t{tables::kValueRuns[o + 2]} << 8);
    };
    std::uint32_t acc = len(off);
    while (acc <= r) {
        off += 3;
        acc += len(off);
    }
    const int v = tables::kValueRuns[off];
    if (v > 2) throw FormatError("virtual value > 2 in VALUE_RUNS");
    return v;
}

int decode_in_block(const std::uint8_t* data, std::size_t begin, std::size_t end, std::uint8_t catalog,
                    std::uint64_t first_index, std::uint64_t index) {
    if (catalog >= tables::kNumCatalogs) throw FormatError("catalog " + std::to_string(catalog) + " >= 30");
    if (index < first_index) throw FormatError("index before the first index of the block");
    const std::uint16_t* rl = tables::kRunLength[catalog];
    // while n + rl[blk[i]] <= index: n += rl[blk[i]]; i += 1      (FORMATO 5.3)
    std::uint64_t n = first_index;
    std::size_t i = begin;
    for (;;) {
        if (i >= end) throw FormatError("codes end before the requested index (corrupt block)");
        const std::uint64_t next = n + rl[data[i]];
        if (next > index) break;
        n = next;
        ++i;
    }
    return virtual_value_in_code(catalog, data[i], static_cast<std::uint32_t>(index - n));
}

// ------------------------------------------------------------ CRC-32 (FORMATO A10)
namespace {
// t[0] is the table of the byte-at-a-time CRC (reflected, polynomial 0xEDB88320).
// t[j][x] = the CRC register after byte x followed by j zero bytes:
// t[j][x] = (t[j-1][x] >> 8) ^ t[0][t[j-1][x] & 0xFF], one more step of the loop below.
struct CrcTable {
    std::uint32_t t[8][256];
    CrcTable() {
        for (std::uint32_t i = 0; i < 256; ++i) {
            std::uint32_t c = i;
            for (int k = 0; k < 8; ++k) c = (c & 1u) ? 0xEDB88320u ^ (c >> 1) : c >> 1;
            t[0][i] = c;
        }
        for (int j = 1; j < 8; ++j) {
            for (std::uint32_t i = 0; i < 256; ++i) t[j][i] = (t[j - 1][i] >> 8) ^ t[0][t[j - 1][i] & 0xFFu];
        }
    }
};
const CrcTable& crc_table() {
    static const CrcTable t;
    return t;
}
}  // namespace

// Byte at a time: c = t[0][(c ^ byte) & 0xFF] ^ (c >> 8). The register is
// linear in its input bits, so 8 steps on bytes b0..b7 equal the XOR of the
// contributions of each byte, taken through the steps that follow it
// ("slicing by 8"): byte i (mixed with the register when i < 4) is followed
// by 7 - i zero bytes, i.e. looked up in t[7 - i]. The tail goes byte by byte.
// Tested against the byte-at-a-time loop and the published check values
// (tests/unit_tests.cpp), and by the 192 CRCs of the real files (verify_crc).
std::uint32_t crc32_update(std::uint32_t crc, const void* data, std::size_t n) {
    const CrcTable& T = crc_table();
    const auto* p = static_cast<const std::uint8_t*>(data);
    std::uint32_t c = ~crc;
    for (; n >= 8; n -= 8, p += 8) {
        const std::uint32_t lo = c ^ (std::uint32_t{p[0]} | std::uint32_t{p[1]} << 8 | std::uint32_t{p[2]} << 16 |
                                      std::uint32_t{p[3]} << 24);
        c = T.t[7][lo & 0xFFu] ^ T.t[6][(lo >> 8) & 0xFFu] ^ T.t[5][(lo >> 16) & 0xFFu] ^ T.t[4][lo >> 24] ^
            T.t[3][p[4]] ^ T.t[2][p[5]] ^ T.t[1][p[6]] ^ T.t[0][p[7]];
    }
    for (; n > 0; --n, ++p) c = T.t[0][(c ^ *p) & 0xFFu] ^ (c >> 8);
    return ~c;
}

std::uint32_t crc32(const void* data, std::size_t n) { return crc32_update(0, data, n); }

bool expected_crc(const std::string& name, std::uint32_t& crc) {
    for (const tables::CrcEntry& e : tables::kCrcTable) {
        if (name == e.name) {
            crc = e.crc;
            return true;
        }
    }
    return false;
}

}  // namespace egdb_raw::format
