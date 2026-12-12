# First measurements, before optimisation. cpu04, 4 CPU, 20 min, 16 GiB.
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
: "${DAMA_EGDB_FULL:?SOL_FULLDB=1 richiesto}"
mkdir -p "$SCRATCH/base"
tar -xf solver/cluster_jobs/costo_base.tar -C "$SCRATCH/base"
python3 -I -B solver/cluster_jobs/costo_prepara.py "$SRC" "$SCRATCH/base"
for kind in rel prof; do
  extra=(); [ "$kind" != prof ] || extra=(-DSOLVER_PROFILE=ON)
  cmake -S "$SCRATCH/base/solver" -B "$SCRATCH/$kind" -G Ninja -DCMAKE_BUILD_TYPE=Release "${extra[@]}" > "$OUT/build_$kind.log" 2>&1
  cmake --build "$SCRATCH/$kind" --target dama_solver >> "$OUT/build_$kind.log" 2>&1
  cp "$SCRATCH/$kind/dama_solver" "$BUILD/bin/costo-base-$kind"
done
sha256sum "$BUILD/bin/costo-base-rel" "$BUILD/bin/costo-base-prof" > "$OUT/binari.sha256"
if grep -n 'warning:' "$OUT"/build_*.log; then exit 1; fi
"$BUILD/bin/costo-base-rel" selftest egdb_raw/tests/data/vectors.tsv > "$OUT/selftest.log" 2>&1
DAMA_SOLVER_PROFILO_FOGLIE=1 python3 -I -B solver/cluster_jobs/costo_profilo.py "$BUILD/bin/costo-base-rel" "$BUILD/bin/costo-base-prof"
echo 'COSTO PROFILO COMPLETATO'
