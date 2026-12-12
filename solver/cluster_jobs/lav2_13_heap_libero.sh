#!/bin/bash
set -euo pipefail
export HOME="$SCRATCH/home_heap" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS" DAMA_SOLVER_PROCESSI=2
mkdir -p "$HOME"
V="$BUILD/bin/lav2-verify"
# The heap-trim experiment was discarded. Reconstruct it only on scratch.
H="$SCRATCH/heap_trial"
mkdir -p "$H/docs"
cp -r solver "$H/"
cp docs/REGOLE.md "$H/docs/"
for x in core egdb egdb_raw; do ln -s "$SRC/$x" "$H/$x"; done
python3 - "$H/solver/src/main.cpp" <<'PY'
import pathlib, sys
p = pathlib.Path(sys.argv[1])
s = p.read_text().replace('#include <map>', '#include <map>\n#include <malloc.h>', 1)
line = '    return rc == 0 ? end - begin : 0;  // virtual advised bytes, not RSS saved'
assert s.count(line) == 1
s = s.replace(line, '''    if (rc != 0) return 0;
    const char* trim = std::getenv("DAMA_SOLVER_COMPATTA_HEAP");
    if (!trim || trim[0] != '0' || trim[1] != '\\0') (void)malloc_trim(0);
    return end - begin;''')
p.write_text(s)
PY
cmake -S "$H/solver" -B "$SCRATCH/heap" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > "$OUT/build_heap.log" 2>&1
cmake --build "$SCRATCH/heap" --target dama_solver >> "$OUT/build_heap.log" 2>&1
S="$SCRATCH/heap/dama_solver"
"$S" selftest egdb_raw/tests/data/vectors.tsv > "$OUT/selftest.log"
for state in prima dopo; do
  enable=1; [ "$state" = prima ] && enable=0
  DAMA_SOLVER_COMPATTA_HEAP=$enable python3 -I -B solver/tests/banco_memoria_scratch.py \
    --solver "$S" --verify "$V" --root "$SRC" > "$OUT/memoria_$state.log" 2>&1
  tail -18 "$OUT/memoria_$state.log"
done
DAMA_CONTINUA_SOLO_STACK=1 python3 -I -B solver/tests/test_continuazione.py \
  --solver "$S" --verify "$V" --root "$SRC" > "$OUT/stack_vivo_chiusura.log" 2>&1
tail -24 "$OUT/stack_vivo_chiusura.log"
grep -nE 'warning:|error:' "$OUT/build_heap.log" || true
echo FINITO
