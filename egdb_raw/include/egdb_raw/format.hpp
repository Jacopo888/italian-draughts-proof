// egdb_raw -- the pieces of the format, one function per section of
// docs/FORMATO_EGDB.md. Exposed so that tests and reviewers can check each
// piece on its own; Database (egdb_raw.hpp) is built only from these.
#pragma once

#include "egdb_raw/egdb_raw.hpp"

#include <array>
#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

namespace egdb_raw::format {

inline constexpr int kMaxPerSide = 5;               // FORMATO 3.2, [hdat+0x108]
inline constexpr int kSamePiecesOneFile = 7;        // FORMATO 2.1, [hdat+0x110]
inline constexpr std::uint64_t kSubslice = 1ull << 31;  // FORMATO 4.4
inline constexpr std::size_t kBlock = 4096;         // FORMATO 5.2
inline constexpr std::uint8_t kNotSingleValue = 127;  // FORMATO 5.1

// ------------------------------------------------------------ 3.3 normalisation
// The four piece masks in the internal (= EGDB_NORMAL) bit order.
struct Pieces {
    std::uint32_t bm = 0, bk = 0, wm = 0, wk = 0;
};
Pieces split(const Position& p);  // FORMATO 3.1 / A3: bm = black & ~king, ...
Material count(const Pieces& p);

// rev32: bit i -> bit 31 - i (180 degree rotation).
std::uint32_t rev32(std::uint32_t x);

bool needs_reversal(const Material& m, Color to_move);

struct Normalized {
    Pieces pieces;
    Material material;
    Color to_move = Color::Black;
    bool reversed = false;
};
// Applies FORMATO 3.3 once (colour swap + rotation if needs_reversal).
Normalized normalize(const Pieces& p, Color to_move);
// The same on material only.
Material normalized_material(const Material& m, Color to_move, Color* out_to_move);

// ------------------------------------------------------------ 4 index function
// bicoef of FORMATO 4.1: C(n, k) for 0 <= n <= 32, 0 <= k <= 7 (0 when k > n,
// and bicoef[0][k > 0] = 0). Throws std::out_of_range outside that table.
std::uint64_t bicoef(int n, int k);
// man_index_base[bm][wm][bm0] of FORMATO 4.1.
std::uint64_t man_index_base(int nbm, int nwm, int bm0);

// FORMATO 4.2.
std::uint64_t rank_fwd(std::uint32_t bb, std::uint32_t interf);
std::uint64_t rank_off(std::uint32_t bb, int offset);
std::uint64_t rank_rev(std::uint32_t bb, std::uint32_t interf);

// FORMATO 4.3: size of a normalised slice, and index of a position in it.
// slice_index requires a geometrically possible position (no black man on
// bits 28..31, no white man on bits 0..3, disjoint masks) with at most 7
// pieces of each kind; it throws std::invalid_argument otherwise.
std::uint64_t slice_size(const Material& m);
std::uint64_t slice_index(const Pieces& p);
// FORMATO 4.4.
std::uint64_t num_subslices(const Material& m);

// Fast variants used by FastReader (fast.hpp); additive, tested against the
// functions above. rev32_fast(x) == rev32(x) for every x; slice_index_fast(p)
// == slice_index(p) for every p that slice_index accepts (no checks here).
std::uint32_t rev32_fast(std::uint32_t x);
std::uint64_t slice_index_fast(const Pieces& p);

// ------------------------------------------------------------ 2 files
// Prefix of the file that holds a normalised slice: "db<N>" (N <= 7) or
// "db<N>-<bm><bk><wm><wk>" (FORMATO 2.1).
std::string slice_file_prefix(const Material& m);
// Every normalised slice with n pieces (both sides >= 1, <= 5 per side, black
// has more pieces, or as many with bk >= wk), in a fixed order.
std::vector<Material> normalized_slices(int n);
// Every file prefix with n pieces, sorted.
std::vector<std::string> file_prefixes(int n);

// ------------------------------------------------------------ 5.1 .idx1
struct IdxEntry {
    Material material;          // slice as written in the BASE line
    Color color = Color::Black;
    std::uint32_t subslice = 0;
    int line = 0;               // 1-based line of the BASE line
    std::uint8_t single = kNotSingleValue;  // 0..3 (UNKNOWN, WIN, LOSS, DRAW) or kNotSingleValue
    // Only when single == kNotSingleValue:
    std::uint64_t first_block = 0;
    std::uint32_t startbyte = 0;
    std::vector<std::uint32_t> indices;  // indices[0] == 0
    std::vector<std::uint8_t> catalog;
    std::vector<std::uint8_t> vmap;
};
// Strict parser: see README ".idx1 syntax accepted". `name` is used in error
// messages. Checks syntax and every per-line range (counts, subslice number,
// startbyte, catalog < 30, vmap a permutation, indices strictly increasing and
// below the subslice size). Cross-line checks are done by Database::open.
std::vector<IdxEntry> parse_idx1(std::string_view text, const std::string& name);

// ------------------------------------------------------------ 5.3 - 5.5 decoding
// True if vmap = v0 + 4 v1 + 16 v2 + 64 v3 with (v0, v1, v2, v3) a
// permutation of {0, 1, 2, 3}.
bool vmap_is_permutation(std::uint8_t vmap);
// Real value 0..3 (0 UNKNOWN, 1 WIN, 2 LOSS, 3 DRAW) of a virtual value 0..2.
int virtual_to_real(std::uint8_t vmap, int virtual_value);
// Number of positions represented by a code byte in a catalog.
std::uint32_t run_length(std::uint8_t catalog, std::uint8_t code);
// Virtual value at offset r (0 <= r < run_length) inside a code (FORMATO 5.3, last loop).
int virtual_value_in_code(std::uint8_t catalog, std::uint8_t code, std::uint32_t r);

// FORMATO 5.3 inside one block: the bytes data[begin, end) are codes of one
// catalog whose first code starts at position `first_index`; returns the
// virtual value of position `index` (first_index <= index). Throws FormatError
// if the codes end before reaching `index`.
int decode_in_block(const std::uint8_t* data, std::size_t begin, std::size_t end, std::uint8_t catalog,
                    std::uint64_t first_index, std::uint64_t index);

// ------------------------------------------------------------ checksums
std::uint32_t crc32_update(std::uint32_t crc, const void* data, std::size_t n);  // start with 0
std::uint32_t crc32(const void* data, std::size_t n);

class Sha256 {
public:
    Sha256();
    void update(const void* data, std::size_t n);
    std::array<std::uint8_t, 32> finish();

private:
    void block(const std::uint8_t* p);
    std::array<std::uint32_t, 8> h_;
    std::array<std::uint8_t, 64> buf_{};
    std::size_t used_ = 0;
    std::uint64_t total_ = 0;
};
std::string sha256_hex(std::string_view bytes);

// Expected CRC of a file name from the table compiled from the DLL; false if
// the name is not in the table.
bool expected_crc(const std::string& name, std::uint32_t& crc);

}  // namespace egdb_raw::format
