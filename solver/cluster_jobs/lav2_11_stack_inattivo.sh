#!/bin/bash
set -euo pipefail
export HOME="$SCRATCH/home_stack" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$OUT/rete"
V="$BUILD/bin/lav2-verify"
cmake -S solver -B "$SCRATCH/stack" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > "$OUT/build_stack.log" 2>&1
cmake --build "$SCRATCH/stack" --target dama_solver >> "$OUT/build_stack.log" 2>&1
S="$SCRATCH/stack/dama_solver"
# Fail early if active frames cannot survive the advised unused stack range.
DAMA_CONTINUA_SOLO_STACK=1 python3 -I -B solver/tests/test_continuazione.py \
  --solver "$S" --verify "$V" --root "$SRC" > "$OUT/stack_vivo.log" 2>&1
for state in prima dopo; do
  enable=1; [ "$state" = prima ] && enable=0
  DAMA_SOLVER_LIBERA_STACK=$enable python3 -I -B solver/tests/banco_memoria_scratch.py \
    --solver "$S" --verify "$V" --root "$SRC" > "$OUT/memoria_$state.log" 2>&1
  tail -18 "$OUT/memoria_$state.log"
done
(export OUT="$OUT/rete"; bash solver/cluster_jobs/lav2_05_rete.sh)
DAMA_CONTINUA_SOLO_LUNGO=1 DAMA_CONTINUA_DB="$DAMA_EGDB_FULL" DAMA_SOLVER_PROCESSI=2 \
  python3 -I -B solver/tests/test_continuazione.py --solver "$BUILD/bin/lav2-final" \
  --verify "$V" --root "$SRC" > "$OUT/cento_milioni.log" 2>&1
tail -24 "$OUT/cento_milioni.log"
grep -nE 'warning:|error:' "$OUT/build_stack.log" || true
echo FINITO
