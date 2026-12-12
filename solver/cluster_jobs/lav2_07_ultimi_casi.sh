#!/bin/bash
set -euo pipefail
mkdir -p "$OUT/vaglio" "$OUT/rete"
export HOME="$SCRATCH/home_ultimi" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME"
V="$BUILD/bin/lav2-verify"
# Before/after reproducer of output-directory reuse, using the binary of 36663.
DAMA_CONTINUA_SOLO_PROTOCOLLO=1 python3 -I -B solver/tests/test_continuazione.py --solver "$BUILD/bin/lav2-after" \
  --verify "$V" --root "$SRC" > "$OUT/cartelle_prima.log" 2>&1 && { echo 'old directory guard unexpectedly passed'; exit 1; }
grep 'cartella di un tentativo precedente' "$OUT/cartelle_prima.log"
# New archive-limit unit tests against the original implementations.
H="$SCRATCH/old_archive"; mkdir -p "$H/docs"
tar -xf "$BUILD/lav2-base-solver.tar" -C "$H"
cp -r core egdb egdb_raw "$H/"
cp docs/REGOLE.md "$H/docs/"
cp solver/src/selftest.cpp solver/src/search.hpp solver/src/instance.hpp "$H/solver/src/"
cmake -S "$H/solver" -B "$SCRATCH/old_build" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/build_old.log" 2>&1
cmake --build "$SCRATCH/old_build" --target dama_solver >> "$OUT/build_old.log" 2>&1
"$SCRATCH/old_build/dama_solver" selftest > "$OUT/archivio_prima.log" 2>&1 && { echo 'old archive limit unexpectedly passed'; exit 1; }
tail -8 "$OUT/archivio_prima.log"
# The final source, including all late correctness fixes and scratch release.
(export OUT="$OUT/vaglio"; bash solver/cluster_jobs/lav2_04_fusione.sh)
(export OUT="$OUT/rete"; bash solver/cluster_jobs/lav2_05_rete.sh)
DAMA_CONTINUA_SOLO_LUNGO=1 DAMA_CONTINUA_DB="$DAMA_EGDB_FULL" DAMA_SOLVER_PROCESSI=2 \
  python3 -I -B solver/tests/test_continuazione.py --solver "$BUILD/bin/lav2-final" --verify "$V" --root "$SRC" \
  > "$OUT/cento_milioni.log" 2>&1
tail -18 "$OUT/cento_milioni.log"
