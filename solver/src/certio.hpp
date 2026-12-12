// certio.hpp - certificates of CERTIFICATI 5.3 (text) and 5.5 (binary):
// data, writers and the solver's own readers (used by the self-check, 6.8).
#pragma once

#include "instance.hpp"

#include <array>
#ifdef SOLVER_PARALLEL
#include <functional>
#endif
#include <string>
#include <vector>

namespace solver {

enum class Genre : std::uint8_t { Scelta = 1, Tutte = 2, Foglia = 3 };

struct CertRecord {
    Genre genre = Genre::Tutte;
    Key key;
    Key witness;            // Scelta only
    std::uint32_t rank = 0; // PERDE only
};
struct CertExit {
    Key key;
    std::uint32_t ref = 0;  // index into refs (0-based)
};
struct CertRef {
    std::array<std::uint8_t, 32> hash{};
    bool np = true;
    int goal = W;
    Key root;
};
struct Certificate {
    bool abstract = true;
    bool np = true;
    int goal = W;
    Key root;
    std::string rules_hex;      // dama only
    std::string generator_hex;  // dama only (informative)
    DbIdentity db;
    std::vector<CertRef> refs;  // kept sorted by hash
    std::vector<CertExit> exits;
    std::vector<CertRecord> records;  // text: emission order
};

std::string write_text(const Certificate& c, const Instance& inst);
std::string write_binary(const Certificate& c);  // dama only; canonical form (5.5.5)
#ifdef SOLVER_PARALLEL
// The same bytes with `threads` threads (docs/TRATTO_SERIALE_INTERNO.md): records sorted in
// parallel (skipped when already in key order), blocks encoded and hashed in parallel, the
// file hash computed in order while the blocks are being produced.
// progress(data, n, total): the first n bytes of the file of `total` bytes at data are final (the 40
// bytes of the tail never are, before the function returns); called in order, from one thread.
using Progress = std::function<void(const char* data, std::uint64_t n, std::uint64_t total)>;
std::string write_binary(const Certificate& c, unsigned threads, const Progress& progress = {});
#endif
// Readers: false + message on any format problem.
bool read_text(const std::string& bytes, const Instance& inst, Certificate& c, std::string& err);
bool read_binary(const std::string& bytes, Certificate& c, std::string& err);
#ifdef SOLVER_PARALLEL
// read_binary in two parts, for the parallel self-check (docs/TRATTO_SERIALE_INTERNO.md):
// every check of read_binary in the same order but the last one (file hash), with block
// hashes and records handled by `threads` threads; and the last check alone, which the
// caller runs on its own thread meanwhile. read_binary(b) == read_binary_body(b) && file_hash_ok(b),
// with read_binary's first message.
bool read_binary_body(const std::string& bytes, Certificate& c, std::string& err, unsigned threads);
bool binary_file_hash_ok(const std::string& bytes);
#endif
// Content hash (5.1): text = SHA-256 after CR LF -> LF; binary = trailer field.
std::string content_hash(const std::string& bytes, bool binary);

}  // namespace solver
