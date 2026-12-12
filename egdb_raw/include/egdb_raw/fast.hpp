// egdb_raw -- fast paths over an open Database (additive; the plain
// Database::lookup() is unchanged and stays the reference).
//
// FastReader answers exactly what Database::lookup() answers, faster:
//   * checkpoints: for every 4096-byte block of a compressed stream, the number
//     of positions that precede the bytes 256, 512, ..., 3840 of the block, so
//     that a lookup scans at most 256 bytes instead of the whole block prefix
//     (FORMATO 5.3: the scan is the same loop, it only starts later);
//   * flat slices: all values of a stored (normalised slice, colour), decoded
//     sequentially once into 2 bits per position (FORMATO 5.2-5.5), for the
//     slices the caller asks for.
// Both are built once, before concurrent use; afterwards a FastReader is
// immutable and lookups are safe from any number of threads. Over a Database
// opened Loading::OnFirstUse, the constructor reads the files of at most
// max_pieces pieces, and a lookup of a larger slice reads its file the first
// time, as Database::lookup() does.
//
// Equality with Database::lookup() is a tested property (tests/fast_tests.cpp:
// exhaustive on small slices, millions of random positions on the others).
// Building the checkpoints also re-checks what verify_decode() checks for
// the streams involved (codes of a block sum to the span the .idx1 declares).
#pragma once

#include "egdb_raw/egdb_raw.hpp"

#include <cstdint>
#include <memory>
#include <string>
#include <vector>

namespace egdb_raw {

// Where lookup() reads the value of a position: a stored normalised slice,
// its colour and the index in it (FORMATO 3.3, 4.3, 8).
struct Locus {
    Material material;  // normalised
    Color color = Color::Black;
    std::uint64_t index = 0;
};

class FastReader {
public:
    // Checkpoints for every compressed stream of the files with at most
    // `max_pieces` pieces (the others are read with the plain block scan).
    // `threads` only speeds up the construction. Throws FormatError if a
    // stream does not decode to the span its .idx1 declares.
    FastReader(const Database& db, int max_pieces, int threads = 1);
    ~FastReader();
    FastReader(const FastReader&) = delete;
    FastReader& operator=(const FastReader&) = delete;

    // Same answer as Database::lookup(p) for every position (same exceptions
    // for invalid positions).
    Result lookup(const Position& p) const;

    // The first part of lookup(): true and the locus when the answer comes
    // from the data; false and the early answer (Win/Loss for a side without
    // pieces, NotCovered, NotStored) otherwise.
    bool locate(const Position& p, Locus& at, Result& early) const;

    // Decodes every value of a stored (normalised slice, colour) into memory
    // (2 bits per position); afterwards lookup() reads them from there.
    // Must not run concurrently with lookups. Throws std::invalid_argument if
    // the slice is not stored for that colour. Returns the bytes used.
    std::uint64_t keep_flat(const Material& normalized, Color c, int threads = 1);
    // Releases a flat slice (lookup() goes back to the checkpoints). Must not
    // run concurrently with lookups.
    void drop_flat(const Material& normalized, Color c);
    bool is_flat(const Material& normalized, Color c) const;
    // Data exist for this normalised slice and colour.
    bool stored(const Material& normalized, Color c) const;
    const std::string& manifest_hex() const;  // identity of the database read
    // Bytes that keep_flat would use for that slice (2 bits per position).
    static std::uint64_t flat_bytes(const Material& normalized);
    // Value of index `i` in a flat slice (Win/Loss/Draw/Unknown), or
    // NotStored if the slice was not kept flat.
    Result flat_value(const Material& normalized, Color c, std::uint64_t i) const;

    std::uint64_t checkpoint_bytes() const;

private:
    struct Flat;
    const Database& db_;
    std::vector<std::uint32_t> cp_;         // 15 counts per block of the streams with checkpoints
    std::vector<std::vector<std::uint64_t>> cp_at_;  // per file, per subslice: its first count in cp_, or none
                                                     // (empty for a file without checkpoints)
    std::vector<std::unique_ptr<Flat>> flat_;  // per (slice, colour) key, or null
};

}  // namespace egdb_raw
