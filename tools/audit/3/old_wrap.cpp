// Audit 3: the reader of the scan executable, i.e. egdb_raw at commit 0cc0683, behind a
// plain interface. This file and the old sources are compiled with -Degdb_raw=egdb_raw_old
// so that they link next to the current egdb_raw (the checker's) in one program.
#include "egdb_raw/fast.hpp"
#include "egdb_raw/format.hpp"

#include "old_wrap.hpp"

#include <memory>

namespace {
int code_of(egdb_raw::Result r) {
    switch (r) {
        case egdb_raw::Result::Win: return 0;
        case egdb_raw::Result::Loss: return 1;
        case egdb_raw::Result::Draw: return 2;
        case egdb_raw::Result::Unknown: return 3;
        case egdb_raw::Result::NotCovered: return 4;
        case egdb_raw::Result::NotStored: return 5;
    }
    return 9;
}
egdb_raw::Position pos(const OldPos& p) {
    egdb_raw::Position e;
    e.black = p.black;
    e.white = p.white;
    e.kings = p.kings;
    e.to_move = p.white_to_move ? egdb_raw::Color::White : egdb_raw::Color::Black;
    return e;
}
}  // namespace

struct OldReader {
    std::unique_ptr<egdb_raw::Database> db;
    std::unique_ptr<egdb_raw::FastReader> flat, cp;  // flat: slices kept flat on request; cp: checkpoints only
};

OldReader* old_open(const char* dir, int threads) {
    auto r = new OldReader;
    r->db = egdb_raw::Database::open(dir, 10);
    r->flat = std::make_unique<egdb_raw::FastReader>(*r->db, 8, threads);
    r->cp = std::make_unique<egdb_raw::FastReader>(*r->db, 8, threads);
    return r;
}
const char* old_manifest(OldReader* r) { return r->db->manifest().sha256_hex.c_str(); }
void old_keep_flat(OldReader* r, int bm, int bk, int wm, int wk, bool white, int threads) {
    r->flat->keep_flat(egdb_raw::Material{bm, bk, wm, wk}, white ? egdb_raw::Color::White : egdb_raw::Color::Black, threads);
}
void old_drop_flat(OldReader* r, int bm, int bk, int wm, int wk, bool white) {
    r->flat->drop_flat(egdb_raw::Material{bm, bk, wm, wk}, white ? egdb_raw::Color::White : egdb_raw::Color::Black);
}
int old_lookup_flat(const OldReader* r, const OldPos& p) { return code_of(r->flat->lookup(pos(p))); }
int old_lookup_cp(const OldReader* r, const OldPos& p) { return code_of(r->cp->lookup(pos(p))); }
bool old_locate(const OldReader* r, const OldPos& p, int m[4], bool& white, std::uint64_t& index) {
    egdb_raw::Locus at;
    egdb_raw::Result early;
    if (!r->cp->locate(pos(p), at, early)) return false;
    m[0] = at.material.bm;
    m[1] = at.material.bk;
    m[2] = at.material.wm;
    m[3] = at.material.wk;
    white = at.color == egdb_raw::Color::White;
    index = at.index;
    return true;
}
