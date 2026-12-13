// egdb -- fast, UNTRUSTED reader of the Kingsrow Italian WLD endgame database
// (version 2, files .cpr1 / .idx1). See egdb/README.md and docs/worklog/FAST_EGDB_READER.md.
//
// TRUST BOUNDARY
//   * This module is outside the trusted base (DESIGN.md 2.4). It is meant for
//     the search (solver/) and for a fast pre-pass of the consistency scan.
//     Its answers must equal those of egdb_raw::Database::lookup (the trusted
//     reader) for every valid position; the differential tests in egdb/tests
//     check that, but nothing that enters a certificate may rely on it.
//   * Like egdb_raw, lookup() returns the RAW stored value. For positions
//     where either side has a capture the stored value is meaningless
//     (DESIGN.md 2.5). lookup_checked() separates those positions with
//     core's capture detection and reports them as Value::Excluded; this
//     module never turns an excluded position into a leaf value.
//
// THREADS
//   A Database is shared by any number of threads without locks. The only
//   state written after open() is the lazily built per-block checkpoint table
//   (idempotent, published with release/acquire atomics) and per-thread
//   statistics (thread_local).
//
// POSITIONS
//   The main entry points take dama::Position (core/ layout: square n = bit
//   n-1, side WHITE = 0 / BLACK = 1). Positions must be valid in the sense of
//   egdb_raw::is_valid (disjoint colours, kings within pieces, no man on its
//   promotion row); an invalid position gives Value::Invalid where egdb_raw
//   throws std::invalid_argument.
#pragma once

#include "dama/core.hpp"
#include "egdb_raw/egdb_raw.hpp"

#include <cstddef>
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

#if defined(__BMI2__)
#include <immintrin.h>
#endif

namespace egdb {

// Values. The first four have the numeric codes of the DLL (egdb.h) and of
// the real values inside the data, so a decoded 2-bit value converts by cast.
enum class Value : std::uint8_t {
    Unknown = 0,     // stored "unknown" (never occurs up to 8 pieces)
    Win = 1,         // side to move wins
    Loss = 2,        // side to move loses
    Draw = 3,        // draw
    NotCovered = 4,  // material outside the loaded database (egdb_raw Result::NotCovered)
    NotStored = 5,   // material stored, but not for this side to move (Result::NotStored)
    Invalid = 6,     // invalid position (egdb_raw throws std::invalid_argument)
    NotCheap = 7,    // only from lookup_if_cheap(): answering would be expensive
    Excluded = 8,    // only from lookup_checked(): a side has a capture (DESIGN 2.5)
};
const char* value_name(Value v);  // "UNKNOWN", "WIN", ..., same spelling as egdb_raw::result_name
// Same meaning as egdb_raw::Result (for Win..NotStored); Invalid has no Result.
Value from_raw(egdb_raw::Result r);
inline bool is_wld(Value v) { return v == Value::Win || v == Value::Loss || v == Value::Draw; }

// Conversions between the core layout and the egdb_raw (EGDB_NORMAL) layout:
// core bit n-1 <-> egdb bit 4*((n-1) div 4) + 3 - ((n-1) mod 4), i.e. the
// order of the bits is reversed inside every nibble.
constexpr std::uint32_t core_to_egdb_mask(std::uint32_t x) {
    x = ((x >> 1) & 0x55555555u) | ((x & 0x55555555u) << 1);
    return ((x >> 2) & 0x33333333u) | ((x & 0x33333333u) << 2);
}
constexpr std::uint32_t egdb_to_core_mask(std::uint32_t x) { return core_to_egdb_mask(x); }  // involution
egdb_raw::Position to_raw(const dama::Position& p);
dama::Position from_raw(const egdb_raw::Position& p);

// ---------------------------------------------------------------- options
struct Options {
    int max_pieces = 10;          // as egdb_raw::Database::open
    // Subslices of slices with at most this many pieces are decoded at open()
    // into flat 2-bit arrays in RAM (no decoding at lookup). 5 pieces cost
    // about 37 MB for both colours; 0 disables.
    int flat_max_pieces = 5;
    // Ask the kernel for transparent huge pages for the auxiliary tables.
    bool huge_pages = true;
    // Build the checkpoint table of every block at open() with this many
    // threads (0 = lazily, block by block, on first use).
    int prebuild_threads = 0;
    // Experiments only (egdb_bench --no-checkpoints / --no-buckets): turn off
    // the checkpoint lines (scan from the start of the block, as egdb_raw) or
    // the bucket table (binary search over the block starts, as egdb_raw).
    bool experimental_checkpoints = true;
    bool experimental_buckets = true;
    // Optional immutable shared accelerator made by build_accelerator().
    // Source and accelerator files must remain unchanged while mapped.
    std::string accelerator_path;
    // One optional private copy of the direct directory, in anonymous memory
    // eligible for THP. Suitable for a shared Database with many threads (or
    // pre-fork); independent worker processes should keep this disabled.
    bool accelerator_huge_copy = false;
    // Also flatten slices containing men only (no kings), up to max_pieces.
    // Build/share with egdb_index ... men, which verifies every added value.
    bool flat_men_only = false;
    // Copy only the shared packed values to anonymous memory eligible for THP.
    bool accelerator_flat_huge_copy = false;
    // Optional private THP copy of block starts, catalogs, buckets and lines.
    // Share the Database or pre-fork, as with the other copy options.
    bool accelerator_checkpoint_huge_copy = false;
    // Data cache lines prefetched by the direct batch pipeline (1 or 2).
    int direct_prefetch_lines = 1;
    // Shared index image (docs/worklog/DATABASE_OPENING.md). If this file exists and
    // was made from the same files (egdb_raw manifest, stat identity of every
    // file, same max_pieces and table layout), open() checks its checksum,
    // maps it read-only and reads no .idx1; the block tables are shared by every
    // process that maps it. Otherwise open() reads the .idx1 files as usual and
    // writes the image (temporary file + rename, under an flock on
    // "<file>.lock", so that processes starting together build it once).
    // A file that cannot be written only costs the next open. Put it on
    // node-local scratch or next to the build, never in the database
    // directory. Source files and a mapped image must remain immutable while
    // in use; stat identity detects changes, not every possible same-stat edit.
    // With huge_pages, tmpfs/shmem images are mapped at 2 MiB alignment and
    // offered to MADV_COLLAPSE: true shared THP where the kernel allows it.
    // Regular filesystem mappings keep their ordinary pages on these nodes.
    // Aliases of source files are rejected. Excludes accelerator_path. Empty: none.
    std::string index_image;
    // With index_image: copy the three tables into private anonymous memory
    // eligible for THP (as without the image: fastest lookups, but private).
    // For a process that forks its workers (the solver's `servizio`): the
    // children share the copy. Independent processes should keep it off.
    bool index_image_huge_copy = false;
};

// ---------------------------------------------------------------- statistics
// Per-thread counters. They are maintained only when the library is compiled
// with EGDB_STATS=1 (target egdb_stats); otherwise every counter stays 0 and
// the code that would update them is not compiled at all.
struct Stats {
    std::uint64_t lookups = 0;         // value requests (all entry points, cursor excluded)
    std::uint64_t early = 0;           // answered without data: no pieces, not covered, not stored, invalid
    std::uint64_t single_value = 0;    // single-valued subslice ('+', '-', '=', '.')
    std::uint64_t flat_hits = 0;       // answered from a flat 2-bit array
    std::uint64_t block_lookups = 0;   // answered by decoding inside a compressed block
    std::uint64_t checkpoint_hits = 0; // ... whose checkpoint line was already built
    std::uint64_t checkpoint_builds = 0;  // checkpoint lines built by this thread (one full block scan each)
    std::uint64_t bytes_scanned = 0;   // code bytes scanned (lookups + checkpoint builds)
    std::uint64_t not_cheap = 0;       // lookup_if_cheap() refusals
    std::uint64_t cursor_values = 0;   // values produced by sequential decoding
};
bool stats_enabled();
// "portable", "native" (compiled with BMI2 + AVX2), plus "+stats" when EGDB_STATS=1.
const char* build_variant();
Stats& thread_stats();  // this thread's counters (modifiable: reset with = {})

// ---------------------------------------------------------------- index
struct Material {
    int bm = 0, bk = 0, wm = 0, wk = 0;
    friend bool operator==(const Material&, const Material&) = default;
};

// Where a position lives: normalised slice and colour (FORMATO 3.3) and the
// 64-bit index in the slice (FORMATO 4.3).
struct Rank {
    Material material;                        // normalised
    egdb_raw::Color color = egdb_raw::Color::Black;  // normalised side to move
    std::uint64_t index = 0;                  // < slice size
    bool reversed = false;                    // colours were swapped by the normalisation
};

// A probe started by Database::prepare(); finished by Database::finish().
struct Probe {
    const void* sub = nullptr;  // internal: subslice descriptor (nullptr: `value` is final)
    std::uint32_t index = 0;    // index inside the subslice
    Value value = Value::Invalid;
};

class Database;

// Sequential access to a normalised slice and colour in index order.
// Positions come in the normalised orientation (the one stored in the files).
//
//   egdb::Cursor c(db, m, color);           // whole slice, or [begin, end)
//   while (c.next()) use(c.index(), c.position(), c.value());
//
// position() is maintained incrementally (no unranking per step); value() is
// decoded in chunks of kChunk values straight from the compressed stream.
class Cursor {
public:
    static constexpr std::size_t kChunk = 4096;
    Cursor(const Database& db, const Material& normalised, egdb_raw::Color color, std::uint64_t begin = 0,
           std::uint64_t end = ~std::uint64_t{0});
    inline bool next();
    std::uint64_t index() const { return index_; }
    Value value() const { return static_cast<Value>(values_[index_ - chunk_begin_]); }
    dama::Position position() const;        // core layout, side = normalised colour
    egdb_raw::Position raw_position() const {  // egdb layout
        egdb_raw::Position p;
        p.black = bm_ | bk_;
        p.white = wm_ | wk_;
        p.kings = bk_ | wk_;
        p.to_move = color_;
        return p;
    }

    // Internal: state of the sequential decoder (one compressed stream).
    struct Stream {
        const void* sub = nullptr;  // current subslice descriptor
        std::uint64_t sub_base = 0; // index64 of its first position
        std::uint32_t k = 0;        // block
        std::uint32_t i = 0;        // byte of the current code in the block
        std::uint32_t code_first = 0;  // subslice index of the first position of that code
        std::uint32_t next = 0;     // next subslice index to produce
    };

private:
    static std::uint32_t pdep(std::uint32_t x, std::uint32_t mask) {
#if defined(__BMI2__)
        return _pdep_u32(x, mask);
#else
        std::uint32_t r = 0;
        for (std::uint32_t bit = 1; mask != 0; bit <<= 1) {
            if (x & bit) r |= mask & (0u - mask);
            mask &= mask - 1;
        }
        return r;
#endif
    }
    bool next_slow();
    void refill();
    void unrank_all(std::uint64_t index);
    void unrank_men(std::uint64_t men);
    void place_kings();
    void advance();
    const Database& db_;
    Material m_;
    egdb_raw::Color color_;
    std::uint64_t index_, end_, chunk_begin_ = 0, chunk_end_ = 0;
    bool started_ = false;
    std::vector<std::uint8_t> values_;
    Stream stream_;
    // incremental position state (egdb layout)
    std::uint64_t men_ = 0, men_end_ = 0;  // men index and end of the current bm0 block
    int bm0_ = 0;
    std::uint32_t c_bm0_ = 0, c_bm_ = 0, c_wm_ = 0, c_bk_ = 0, c_wk_ = 0;  // compressed combinations
    std::uint32_t bm_ = 0, wm_ = 0, bk_ = 0, wk_ = 0;
    std::uint64_t lim_bk_ = 1, lim_wk_ = 1;  // 1 << number of free squares
    std::uint32_t free_wk_ = 0;              // squares free for the white kings
};

// Fast path of Cursor::next(): the next white-king combination inside the
// current chunk (most steps); everything else in next_slow().
inline bool Cursor::next() {
    if (__builtin_expect(started_ && index_ + 1 < chunk_end_ && m_.wk > 0, 1)) {
        const std::uint32_t x = c_wk_, low = x & (0u - x), r = x + low;
        const std::uint32_t c = (((r ^ x) >> 2) >> __builtin_ctz(x)) | r;  // next combination (colex)
        if (c < lim_wk_) {
            c_wk_ = c;
            wk_ = pdep(c, free_wk_);
            ++index_;
            return true;
        }
    }
    return next_slow();
}

// ---------------------------------------------------------------- database
class Database {
public:
    static std::unique_ptr<Database> open(const std::string& directory, const Options& options = {});
    ~Database();
    Database(const Database&) = delete;
    Database& operator=(const Database&) = delete;

    // 1. Single lookup. Same answer as egdb_raw::Database::lookup (raw value).
    Value lookup(const dama::Position& p) const;
    Value lookup(const egdb_raw::Position& p) const;  // egdb layout (tests, tools)

    // 1b. lookup() plus the exclusion test: Value::Excluded if the side to move
    // has a capture or the other side would have one (core::has_capture on p
    // and on p with the side flipped). Only WIN/LOSS/DRAW/UNKNOWN answers are
    // tested; NotCovered / NotStored / Invalid pass through.
    Value lookup_checked(const dama::Position& p) const;

    // 2. Two-phase lookup: prepare() computes slice, subslice and index and
    // prefetches the first cache line on the path; finish() completes it.
    Probe prepare(const dama::Position& p) const;
    Value finish(const Probe& probe) const;
    // Batch: all positions, with a 4-stage software pipeline that keeps the
    // cache misses of different positions in flight together.
    void lookup_batch(const dama::Position* ps, std::size_t n, Value* out) const;

    // 3. Conditional lookup: answers only if cheap, i.e. without a block scan
    // and without touching a data page this process has not decoded before
    // (early returns, single values, flat arrays, or a block whose checkpoint
    // line is already built). Otherwise Value::NotCheap. See README.
    Value lookup_if_cheap(const dama::Position& p) const;

    // 4. Ranking. rank() follows FORMATO 3.3 / 4.3; it requires a position
    // with both sides present and at most 5 pieces per side (false otherwise).
    bool rank(const dama::Position& p, Rank& out) const;
    // Inverse of the index function on a normalised slice: the position of
    // `index` (< slice_size(m)) in core layout, side = `color`.
    static dama::Position unrank(const Material& normalised, egdb_raw::Color color, std::uint64_t index);
    static egdb_raw::Position unrank_raw(const Material& normalised, egdb_raw::Color color, std::uint64_t index);
    static std::uint64_t slice_size(const Material& normalised);
    // Is (slice, colour) stored? (Coverage::Stored of egdb_raw for the normalised key.)
    bool stored(const Material& normalised, egdb_raw::Color color) const;
    // Values of indices [begin, end) of a stored normalised slice and colour,
    // one byte per position (0 UNKNOWN, 1 WIN, 2 LOSS, 3 DRAW). Sequential decode.
    void decode_values(const Material& normalised, egdb_raw::Color color, std::uint64_t begin, std::uint64_t end,
                       std::uint8_t* out) const;

    // Builds every checkpoint line now (threads > 0). Idempotent.
    void prebuild_checkpoints(int threads) const;

    // Build once, before starting workers. Atomic publication; never modifies
    // the database. target_codes controls the mean interval in code bytes
    // (32/64/128); 0 shares just the original tables and packed values.
    // This is an index of the original code bytes, not a decoded value copy.
    void build_accelerator(const std::string& path, int threads = 1, int target_codes = 32) const;

    int max_pieces_loaded() const;
    struct MemoryReport {
        std::uint64_t mapped_data = 0;       // bytes of .cpr1 mapped
        std::uint64_t blocks = 0;            // compressed 4096-byte blocks
        std::uint64_t index_bytes = 0;       // block starts, catalog/vmap, buckets (resident)
        std::uint64_t checkpoint_bytes = 0;  // checkpoint table (virtual; pages appear on first use)
        std::uint64_t flat_bytes = 0;        // flat 2-bit arrays
        std::uint64_t flat_subslices = 0;
        double open_seconds = 0;
        std::uint64_t accelerator_bytes = 0; // shared mapping, including directory
        std::uint64_t direct_bytes = 0;      // directory alone (part of above)
        std::uint64_t copied_bytes = 0;      // optional private THP copies
        // Options::index_image: 0 not requested, 1 mapped (index_bytes then counts only the
        // private subslice table), 2 built by this open, 3 not usable and not written.
        int image_state = 0;
        std::uint64_t image_bytes = 0;       // size of the mapped image (shared)
    };
    MemoryReport memory() const;
    // SHA-256 of egdb_raw's manifest of the files opened (Manifest::sha256_hex).
    const std::string& manifest_sha256() const;

    struct Impl;
    const Impl& impl() const { return *impl_; }

private:
    explicit Database(std::unique_ptr<Impl> impl);
    std::unique_ptr<Impl> impl_;
};

}  // namespace egdb
