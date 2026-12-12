// egdb_raw -- trusted raw reader of the Kingsrow Italian WLD endgame database,
// version 2 (files .cpr1 / .idx1; type 10 of egdb64.dll).
//
// The format is described in docs/FORMATO_EGDB.md; section numbers below
// ("FORMATO 4.3") refer to that document. README.md has the review guide.
//
// TRUST BOUNDARY (read this first)
//   * This library contains NO move generation. It never decides whether a
//     position is a capture position. The database stores meaningless values
//     for positions where the side to move has a capture, or where the other
//     side would have one if it were to move (DESIGN.md 2.5). Excluding them
//     is the CALLER's job (CERTIFICATI.md 3.1, 3.3 steps 2-4).
//   * lookup() returns exactly what the stored data say for the side to move,
//     following FORMATO 8, including its early returns (a side without pieces
//     gives WIN/LOSS without reading any file).
//   * The library rejects malformed input (invalid positions, malformed or
//     truncated files, out-of-range offsets) by throwing; it never returns a
//     value derived from bytes it could not check.
//   * open() checks structure only. Whether the files are the ones the CRC
//     table of the DLL expects is checked by Database::verify_crc(); whether
//     every stream decodes to the expected number of positions by
//     Database::verify_decode(). A certificate premise that cites the manifest
//     is discharged only after both passed on that directory.
//   * With Loading::OnFirstUse the structural checks of a .idx1 file run when
//     one of its slices is first needed instead of in open() (see Loading);
//     the checks themselves and every answer are the same.
//
// No external dependencies, no global mutable state. Opened Eager, a Database
// is immutable after open(); opened OnFirstUse, the only change after open()
// is that the parsed index or failure of a file appears. Errors stay under the
// lock; indices use release/acquire. Lookups are safe from any number
// of threads in both modes. Source files must remain immutable while in use.
// Fork is supported from a single-threaded process with no call in progress;
// after a multithreaded fork the child must exec before using this library.
#pragma once

#include <cstdint>
#include <functional>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

namespace egdb_raw {

class FastReader;  // fast.hpp

// ------------------------------------------------------------ conventions
// Square -> bit (FORMATO 3.1, the EGDB_NORMAL layout of Kingsrow Italian):
// square s = 1..32 in FID numbering (docs/REGOLE.md 2.1), r = (s-1) div 4,
// c = (s-1) mod 4, bit(s) = 4r + (3 - c). Black men start on squares 1..12
// (bits 0..11) and promote on 29..32 (bits 28..31); White men promote on 1..4
// (bits 0..3).
constexpr int square_to_bit(int s) { return 4 * ((s - 1) / 4) + (3 - (s - 1) % 4); }
constexpr int bit_to_square(int b) { return 4 * (b / 4) + (3 - b % 4) + 1; }

enum class Color : std::uint8_t { Black = 0, White = 1 };  // EGDB_BLACK, EGDB_WHITE

// A position: three masks in the square->bit convention above, plus the side
// to move. kings is a subset of black | white; black & white == 0.
struct Position {
    std::uint32_t black = 0;
    std::uint32_t white = 0;
    std::uint32_t kings = 0;
    Color to_move = Color::Black;
};

// Valid = black and white disjoint, kings within the pieces, no black man on
// squares 29..32 (bits 28..31), no white man on squares 1..4 (bits 0..3).
// Nothing else (piece counts, captures) is checked.
bool is_valid(const Position& p, std::string* why = nullptr);

enum class Result : std::uint8_t {
    Win,         // the side to move wins (EGDB_WIN)
    Loss,        // the side to move loses (EGDB_LOSS)
    Draw,        // draw (EGDB_DRAW)
    Unknown,     // stored value is "unknown" (EGDB_UNKNOWN in the data or a '.' line)
    NotCovered,  // material outside the database (EGDB_SUBDB_UNAVAILABLE)
    NotStored,   // the material is stored, but not for this side to move
                 // (FORMATO 6: the DLL returns EGDB_UNKNOWN here)
};
const char* result_name(Result r);  // "WIN", "LOSS", "DRAW", "UNKNOWN", "NOT_COVERED", "NOT_STORED"

// Material: black men, black kings, white men, white kings.
struct Material {
    int bm = 0, bk = 0, wm = 0, wk = 0;
    friend bool operator==(const Material&, const Material&) = default;
};

// Answer of Database::coverage(): what lookup() would do for any position of
// this material and side to move, before reading the position itself.
enum class Coverage : std::uint8_t {
    Stored,      // data exist for this material and side to move
    NoPieces,    // a side has no pieces: lookup() returns WIN/LOSS without data (FORMATO 3.2)
    NotCovered,  // lookup() returns NotCovered
    NotStored,   // lookup() returns NotStored
};

// Structural error in the database files (or in a synthetic input given to
// the parsers). The message names the file and, when known, the line.
class FormatError : public std::runtime_error {
public:
    using std::runtime_error::runtime_error;
};

// ------------------------------------------------------------ identity
struct ManifestEntry {
    std::string name;            // e.g. "db8-4040.cpr1"
    std::uint64_t size = 0;      // bytes, as found by open()
    std::uint32_t crc32 = 0;     // the CRC the DLL table expects for this name
};
struct Manifest {
    std::vector<ManifestEntry> files;  // in the order of the DLL CRC table
    std::string text;                  // canonical text, see README "Manifest"
    std::string sha256_hex;            // SHA-256 of `text`, 64 lowercase hex digits
};

// ------------------------------------------------------------ verification
struct CrcReport {
    struct File {
        std::string name;
        std::uint32_t expected = 0, actual = 0;
        bool ok = false;
    };
    std::vector<File> files;
    bool ok = false;  // every loaded file has its expected CRC
};

struct DecodeReport {
    std::uint64_t compressed_subdbs = 0;   // subslices with data
    std::uint64_t single_value_subdbs = 0; // subslices given by '+', '-', '=', '.'
    std::uint64_t positions = 0;           // positions covered by all subslices
    std::uint64_t padded_subdbs = 0;       // last code goes past the end of the subslice
    std::uint64_t max_padding = 0;         // largest such excess (positions)
    std::uint64_t codes = 0;               // code bytes decoded
    std::vector<std::string> errors;       // empty = every stream is exactly as expected
    bool ok() const { return errors.empty(); }
};

// ------------------------------------------------------------ database
class Database {
public:
    // When the .idx1 files are read and checked (docs/APERTURA_DATABASE.md).
    enum class Loading : std::uint8_t {
        // open() reads and checks every .idx1 file: every structural error is
        // thrown by open().
        Eager,
        // open() checks the set of files (names, presence, the rules below),
        // maps every .cpr1 and computes the manifest from names and sizes, as
        // Eager does; it does not read any .idx1. The .idx1 of a file is read
        // and checked -- with exactly the checks of Eager -- the first time a
        // call needs one of its slices (lookup or coverage of a material that
        // the database stores, verify_*, load_all, FastReader). A malformed or
        // unreadable file makes that call throw (FormatError or
        // std::system_error) and every later call that needs it throw again;
        // it is never interpreted. Lookups that need no file (a side without
        // pieces, material not covered) read nothing, as with Eager.
        OnFirstUse,
    };

    // Opens the directory: maps every .cpr1 read-only and (Eager) parses every
    // .idx1. db2..db7 are required (if max_pieces >= 7). For N = 8, 9, 10
    // (N <= max_pieces) the files of N pieces must be either all present or
    // all absent, and N pieces may be present only if N-1 pieces are. Throws
    // FormatError (or std::system_error for I/O failures) with a clear message.
    static std::unique_ptr<Database> open(const std::string& directory, int max_pieces = 10,
                                          Loading loading = Loading::Eager);

    // Reads and checks every .idx1 not read yet. Afterwards nothing is read
    // any more. With unchanged files, throws what open(..., Eager) would have
    // thrown on the unread files. Failed reads/checks are remembered, even if
    // the source is later repaired; reopen the Database to retry.
    void load_all() const;
    ~Database();
    Database(const Database&) = delete;
    Database& operator=(const Database&) = delete;

    // FORMATO 8. Throws std::invalid_argument if !is_valid(p), FormatError if
    // the data needed for the answer are inconsistent (OnFirstUse: also if
    // the .idx1 file of the slice is malformed, std::system_error if it cannot
    // be read). Thread-safe.
    // Reminder: the result is meaningful only for positions where neither
    // side has a capture -- the caller must check that (see top of file).
    Result lookup(const Position& p) const;

    // Same decision as lookup() up to the point where the position itself is
    // needed. Throws std::invalid_argument for negative counts (OnFirstUse:
    // and what lookup() throws for the file of the slice).
    Coverage coverage(const Material& m, Color to_move) const;

    int max_pieces_loaded() const;      // largest N whose files are loaded
    const Manifest& manifest() const;
    const std::string& directory() const;

    // CRC-32 of every loaded file against the table compiled from the DLL.
    // `progress` (optional) is called after each file. Both verifications
    // first call load_all().
    CrcReport verify_crc(const std::function<void(const CrcReport::File&)>& progress = {}) const;
    // Decodes every stream completely (FORMATO 5.2, 10.2 point 2). See README.
    DecodeReport verify_decode() const;

    struct Impl;

private:
    friend class FastReader;  // fast.hpp: read-only access to the parsed index
    explicit Database(std::unique_ptr<Impl> impl);
    std::unique_ptr<Impl> impl_;
};

}  // namespace egdb_raw
