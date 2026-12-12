// Audit 3: plain interface to the reader of commit 0cc0683 (old_wrap.cpp). No egdb_raw types here.
#pragma once
#include <cstdint>

struct OldPos {
    std::uint32_t black = 0, white = 0, kings = 0;  // egdb_raw bit order
    bool white_to_move = false;
};
struct OldReader;
// result codes: 0 Win, 1 Loss, 2 Draw, 3 Unknown, 4 NotCovered, 5 NotStored
OldReader* old_open(const char* dir, int threads);
const char* old_manifest(OldReader* r);
void old_keep_flat(OldReader* r, int bm, int bk, int wm, int wk, bool white, int threads);
void old_drop_flat(OldReader* r, int bm, int bk, int wm, int wk, bool white);
int old_lookup_flat(const OldReader* r, const OldPos& p);  // the scan's path for the slice in hand
int old_lookup_cp(const OldReader* r, const OldPos& p);    // the scan's path for every other slice
bool old_locate(const OldReader* r, const OldPos& p, int m[4], bool& white, std::uint64_t& index);
