#!/bin/bash
set -euo pipefail
export HOME="$SCRATCH/home_retired" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$OUT/rete"
V="$BUILD/bin/lav2-verify"
# Job 36676 used the preceding binary. For repeatable negative tests after
# final is overwritten, rebuild the candidate with only the old comparison.
H="$SCRATCH/vecchio_percorso"
mkdir -p "$H/docs"
cp -r solver "$H/"
cp docs/REGOLE.md "$H/docs/"
for x in core egdb egdb_raw; do ln -s "$SRC/$x" "$H/$x"; done
python3 - "$H/solver/src/main.cpp" <<'PY'
import pathlib, sys
p = pathlib.Path(sys.argv[1])
s = p.read_text()
line = '            if (next_output == output_dir_)'
assert s.count(line) == 1
p.write_text(s.replace(line, '            if (next_output == std::filesystem::weakly_canonical(job_.opt.dir))'))
PY
cmake -S "$H/solver" -B "$SCRATCH/negative" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > "$OUT/build_negative.log" 2>&1
cmake --build "$SCRATCH/negative" --target dama_solver >> "$OUT/build_negative.log" 2>&1
DAMA_CONTINUA_SOLO_PROTOCOLLO=1 python3 -I -B solver/tests/test_continuazione.py \
  --solver "$SCRATCH/negative/dama_solver" --verify "$V" --root "$SRC" > "$OUT/cartella_prima.log" 2>&1 \
  && { echo 'old path resolution unexpectedly passed'; exit 1; }
grep 'cartella precedente non accessibile' "$OUT/cartella_prima.log"
(export OUT="$OUT/rete"; bash solver/cluster_jobs/lav2_05_rete.sh)
python3 -I -B solver/tests/banco_memoria_scratch.py --solver "$BUILD/bin/lav2-final" \
  --verify "$V" --root "$SRC" > "$OUT/scratch.log" 2>&1
DAMA_CONTINUA_SOLO_LUNGO=1 DAMA_CONTINUA_DB="$DAMA_EGDB_FULL" DAMA_SOLVER_PROCESSI=2 \
  python3 -I -B solver/tests/test_continuazione.py --solver "$BUILD/bin/lav2-final" \
  --verify "$V" --root "$SRC" > "$OUT/cento_milioni.log" 2>&1
tail -24 "$OUT/cento_milioni.log"
echo FINITO
