#!/bin/bash
set -euo pipefail
export HOME="$SCRATCH/home_cold" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$OUT/rete"
V="$BUILD/bin/lav2-verify"
# Job 36674 used the saved 36671 binary here. Reconstruct that memory behavior
# for future repetitions without depending on which binary is now in BUILD.
H="$SCRATCH/solo_free"
mkdir -p "$H/docs"
cp -r solver "$H/"
cp docs/REGOLE.md "$H/docs/"
for x in core egdb egdb_raw; do ln -s "$SRC/$x" "$H/$x"; done
python3 - "$H/solver/src/search.cpp" <<'PY'
import pathlib, sys
p = pathlib.Path(sys.argv[1])
s = p.read_text()
line = '        if (end > begin) (void)madvise(reinterpret_cast<void*>(begin), end - begin, MADV_DONTNEED);'
assert s.count(line) == 1
p.write_text(s.replace(line, '        (void)begin; (void)end;  // comparison: free capacity only'))
PY
cmake -S "$H/solver" -B "$SCRATCH/before" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > "$OUT/build_before.log" 2>&1
cmake --build "$SCRATCH/before" --target dama_solver >> "$OUT/build_before.log" 2>&1
python3 -I -B solver/tests/banco_memoria_scratch.py --solver "$SCRATCH/before/dama_solver" \
  --verify "$V" --root "$SRC" > "$OUT/scratch_prima.log" 2>&1
(export OUT="$OUT/rete"; bash solver/cluster_jobs/lav2_05_rete.sh)
python3 -I -B solver/tests/banco_memoria_scratch.py --solver "$BUILD/bin/lav2-final" \
  --verify "$V" --root "$SRC" > "$OUT/scratch_dopo.log" 2>&1
tail -18 "$OUT/scratch_prima.log"
tail -18 "$OUT/scratch_dopo.log"
DAMA_CONTINUA_SOLO_LUNGO=1 DAMA_CONTINUA_DB="$DAMA_EGDB_FULL" DAMA_SOLVER_PROCESSI=2 \
  python3 -I -B solver/tests/test_continuazione.py --solver "$BUILD/bin/lav2-final" \
  --verify "$V" --root "$SRC" > "$OUT/cento_milioni.log" 2>&1
tail -24 "$OUT/cento_milioni.log"
echo FINITO
