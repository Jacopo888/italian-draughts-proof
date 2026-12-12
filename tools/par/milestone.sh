#!/bin/bash
# Frozen L20 job, matched legacy and fixed parallel teams on the same host.
set -euo pipefail
: "${DAMA_EGDB_FULL:?full 2-10 DB required}"
[[ ( $NCPUS == 7 || $NCPUS == 28 ) && -s $SRC/tools/par/_privati/job.json ]]
for project in solver verify; do
    cmake -S "$SRC/$project" -B "$BUILD/$project" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
done
cmake --build "$BUILD/solver" -j7 --target dama_solver dama_solver_par >> "$OUT/build.log" 2>&1
cmake --build "$BUILD/verify" -j7 --target dama_verify >> "$OUT/build.log" 2>&1
python3 -IB tools/par/pilot.py "$BUILD/solver/dama_solver" "$BUILD/solver/dama_solver_par" \
    "$BUILD/verify/dama_verify" "$DAMA_EGDB_FULL" "$OUT" "$SCRATCH" "$BUILD/milestone-1"
