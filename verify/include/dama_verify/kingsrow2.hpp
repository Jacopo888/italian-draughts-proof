// Raw reader of CERTIFICATI.md 3.2 for the Kingsrow Italian WLD database,
// version 2 (`--db kingsrow2 <dir>`), on top of egdb_raw/ (egdb_raw/README.md).
//
// The adapter only converts between the conventions of verify/ and of
// egdb_raw, and maps the answers:
//   copre(m, tratto)  = egdb_raw coverage == Stored (each side 1..5 pieces,
//                       material loaded, side to move stored);
//   valore(q)         = WIN -> V (vince), DRAW -> P (patta), LOSS -> S (sconfitta),
//                       UNKNOWN -> SCONOSCIUTO (CERTIFICATI.md 0: values for the side to move);
//                       NOT_COVERED / NOT_STORED break the precondition of 3.2
//                       (copre true) and throw std::logic_error (E_INTERNO);
//   sconfitta_certificata = always false (3.2: Kingsrow has no ranks);
//   identita()        = (kingsrow2, SHA-256 of the egdb_raw manifest).
// The structural part of the domain (no capture for either side) is checked
// by DamaInstance::leaf before copre/valore are called (3.3 steps 2-4).
#pragma once

#include "dama_verify/cert.hpp"
#include "egdb_raw/egdb_raw.hpp"

#include <memory>
#include <string>

namespace dv::cert {

// Opens the database directory. Throws UsageError (exit code 2) if it cannot
// be opened or is malformed. Does not compute the CRCs (egdb_tool verifica).
std::unique_ptr<RawReader> open_kingsrow2(const std::string& directory);

// Conversions, exposed for the tests.
//   verify/: Position::board[n - 1] = piece on square n (1..32), Side.
//   egdb_raw: bit 4 r + (3 - c) for square n, r = (n-1) div 4, c = (n-1) mod 4.
egdb_raw::Position to_egdb(const Position& p);
// Precondition: egdb_raw::is_valid(p). Returns false if not valid.
bool from_egdb(const egdb_raw::Position& p, Position& out);
egdb_raw::Material to_egdb(const Material& m);
egdb_raw::Color to_egdb(Player p);

}  // namespace dv::cert
