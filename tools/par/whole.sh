#!/bin/bash
# One frozen whole exit with one fixed 28-core grant.
set -euo pipefail
: "${DAMA_EGDB_FULL:?full 2-10 DB required}"
[[ $NCPUS == 28 && -s $SRC/tools/par/_privati/whole.json ]]
for project in solver verify; do
    cmake -S "$SRC/$project" -B "$BUILD/$project" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
done
cmake --build "$BUILD/solver" -j7 --target dama_solver_par >> "$OUT/build.log" 2>&1
cmake --build "$BUILD/verify" -j7 --target dama_verify >> "$OUT/build.log" 2>&1
solver="$BUILD/solver/dama_solver_par"
python3 -IB tools/par/whole.py "$solver" "$solver" "$BUILD/verify/dama_verify" "$DAMA_EGDB_FULL" \
    "$OUT" "$SCRATCH" "$BUILD/whole-exits"
