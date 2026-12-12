// dama_keys.hpp - conversions between solver keys, core positions and egdb_raw positions.
#pragma once

#include "common.hpp"
#include "dama/core.hpp"
#include "egdb_raw/egdb_raw.hpp"

namespace solver {
dama::Position key_to_pos(const Key& k);
Key pos_to_key(const dama::Position& p);
std::uint32_t core_mask_to_egdb(std::uint32_t m);
egdb_raw::Position key_to_egdb(const Key& k);
}  // namespace solver
