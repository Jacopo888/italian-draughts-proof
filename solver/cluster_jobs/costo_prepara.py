"""Reconstruct the measured pre-closure tree in scratch, optionally the discarded coverage experiment."""
from pathlib import Path
import shutil
import sys

src, target = map(Path,sys.argv[1:3])
# Instrumentation and the independent feature test; no production speed change.
for name in ('CMakeLists.txt','src/instance_dama.cpp','src/prof.hpp','src/prof.cpp','src/selftest.cpp'):
    shutil.copyfile(src/'solver'/name,target/'solver'/name)
if len(sys.argv)==3: sys.exit(0)
p=target/'solver/src/instance_dama.cpp'
s=p.read_text()
def insert(anchor, extra):
    global s
    assert s.count(anchor)==1,anchor
    s=s.replace(anchor,anchor+extra)
s='#include "egdb_raw/format.hpp"\n'+s
insert('fast_ = egdb::Database::open(cfg.path, opts);', '''
                    for (int bm=0; bm<=5; ++bm) for (int bk=0; bk+bm<=5; ++bk)
                        for (int wm=0; wm<=5; ++wm) for (int wk=0; wk+wm<=5; ++wk)
                            for (int c=0; c<2; ++c) {
                                egdb_raw::Color nc;
                                const auto m=egdb_raw::format::normalized_material(
                                    egdb_raw::Material{bm,bk,wm,wk},static_cast<egdb_raw::Color>(c),&nc);
                                quiet_stored_[c][bm][bk][wm][wk]=fast_->stored({m.bm,m.bk,m.wm,m.wk},nc);
                            }''')
anchor='        dama::Position opponent = p;'
assert s.count(anchor)==1
s=s.replace(anchor,'''        const int nb=std::popcount(p.black), nw=std::popcount(p.white);
        if (nb>5 || nw>5) return material_class(p,goal);
        const int bk=std::popcount(p.black & p.kings), wk=std::popcount(p.white & p.kings);
        if (!quiet_stored_[p.side==dama::WHITE ? 1 : 0][nb-bk][bk][nw-wk][wk]) return material_class(p,goal);
'''+anchor)
insert('    u64 qnodes_ = 0;', '\n    bool quiet_stored_[2][6][6][6][6]{};')
p.write_text(s)
