// Book hints as untrusted guidance (docs/worklog/BOOK_AS_GUIDE.md). Off by default.
//
// A hint file (written by tools/libro/libro.py suggerimenti from the Kingsrow opening book)
// gives, for some positions, Kingsrow's score v (positive good for Black, a man = 100).
// For the goal "X does not lose" the score seen from X is s = v (X = Black) or -v (X = White).
// A position found in the file gets its initial numbers scaled:
//     s >= passo:   dn *= fattore^k     (good for X: harder to disprove)
//     s <= -passo:  pn *= fattore^k     (bad for X: harder to prove)
// with k = min(livelli, |s| / passo). Integer arithmetic, results clamped to [1, MAXF]
// by the caller: the hint never says "solved", never enters a result, a classification
// or a certificate; it only changes the order in which the search tries the children.
#pragma once

#include "common.hpp"
#include "instance.hpp"

#include <memory>
#include <string>
#include <utility>
#include <vector>

namespace solver {

struct LibroGuida {
    std::string hash;      // sha256 of the file (configurazione.txt)
    u64 passo = 30, fattore = 4, livelli = 3;
    std::size_t voci = 0;
    // open addressing on key_hash, power-of-two capacity; value INT32_MIN = empty
    std::vector<Key> chiavi;
    std::vector<std::int32_t> valori;
    std::vector<std::uint64_t> filtro;  // one bit per slot group: quick rejection
    u64 maschera = 0;
    int min_pezzi = 33;                 // fewer pieces than any entry: not in the file

    // the score of k, or false when k is not in the file
    bool trova(const Key& k, std::int32_t& v) const;
    // (p, q) scaled for the goal; unchanged when the position is not in the file
    std::pair<u64, u64> applica(const Key& k, int goal, u64 p, u64 q) const;
};

// Reads "SUGGERIMENTI 1" files (format in docs/worklog/BOOK_AS_GUIDE.md). Throws UsageError.
std::shared_ptr<const LibroGuida> load_libro_guida(const std::string& path, const Instance& inst);

}  // namespace solver
