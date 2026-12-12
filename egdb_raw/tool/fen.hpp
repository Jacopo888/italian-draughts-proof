// FEN of docs/INTERFACCIA_CLI.md 1 <-> egdb_raw::Position (square -> bit as in
// egdb_raw.hpp). Used by egdb_tool and the tests; not part of the library.
#pragma once

#include "egdb_raw/egdb_raw.hpp"

#include <string>
#include <string_view>

namespace egdb_raw::fen {

// Accepts what INTERFACCIA_CLI.md 1 accepts (surrounding spaces, one final
// dot, the [FEN "..."] wrapper, pieces in any order, empty lists) and rejects
// the rest. On failure returns false and writes a reason to *error.
bool parse(std::string_view text, Position& out, std::string* error = nullptr);

// Canonical form. Precondition: is_valid(p).
std::string format(const Position& p);

}  // namespace egdb_raw::fen
