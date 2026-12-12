// selfcheck.hpp - self-check of a written certificate (RISOLUTORE 6.8), with
// core/ and classifica only. Not trusted, and not a substitute for dama_verify.
#pragma once

#include "certio.hpp"
#include "lemmas.hpp"

namespace solver {

// Re-reads `bytes` (text or binary) and checks points 1-4 of 6.8. Returns ""
// when everything holds, otherwise a diagnosis (record, condition, context).
std::string self_check(const std::string& bytes, bool binary, Instance& inst, const Lemmas* lemmas, bool np, int goal,
                       const Key& root, u64& records_checked
#ifdef SOLVER_PARALLEL
                       , unsigned threads = 1  // local conditions checked by this many threads
#endif
                       );
#ifdef SOLVER_PARALLEL
// A binary certificate re-read from its file while it was being written, by a reader that also
// computed the file hash over the bytes it read (file_hash_ok: that hash equals the file's
// trailer). The checks of self_check, in the same order and with the same first failure; the
// file hash is not computed a second time.
std::string self_check_binary_reread(const std::string& bytes, bool file_hash_ok, Instance& inst, const Lemmas* lemmas,
                                     bool np, int goal, const Key& root, u64& records_checked, unsigned threads);
#endif

}  // namespace solver
