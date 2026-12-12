#!/bin/bash
# Investigation of the parallel time floor: ablation on the frozen L20 job + hardware control.
set -euo pipefail
: "${DAMA_EGDB_FULL:?full 2-10 DB required}"
[[ $NCPUS == 28 && -s $SRC/tools/par/_privati/job.json ]]
echo "== hardware"; lscpu | grep -E 'Model name|Socket|Core|Thread|NUMA|L3' || true
numactl -H 2>/dev/null | head -4 || true
cat /sys/kernel/mm/transparent_hugepage/enabled || true
echo "affinity: $(python3 -c 'import os;print(sorted(os.sched_getaffinity(0)))')"
for d in "" -ind; do
    extra=(); [[ $d == -ind ]] && extra=(-DCMAKE_CXX_FLAGS=-DIND_EXP)
    cmake -S "$SRC/solver" -B "$BUILD/solver$d" -G Ninja -DCMAKE_BUILD_TYPE=Release "${extra[@]}" >> "$OUT/build.log" 2>&1
    cmake --build "$BUILD/solver$d" -j28 --target dama_solver dama_solver_par >> "$OUT/build.log" 2>&1
done
cmake -S "$SRC/verify" -B "$BUILD/verify" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
cmake --build "$BUILD/verify" -j28 --target dama_verify >> "$OUT/build.log" 2>&1
sha256sum "$BUILD/solver/dama_solver_par" "$BUILD/solver-ind/dama_solver_par" "$BUILD/solver/dama_solver"
echo "== runs $(date)"
python3 -IB tools/par/ind_ablation.py "$BUILD/solver/dama_solver_par" "$BUILD/solver-ind/dama_solver_par" \
    "$BUILD/solver/dama_solver" "$BUILD/verify/dama_verify" "$DAMA_EGDB_FULL" "$OUT" "$SCRATCH"
