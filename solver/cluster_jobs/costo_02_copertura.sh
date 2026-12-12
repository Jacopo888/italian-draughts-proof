# Exact coverage experiment and closure attribution: cpu04, 8 CPU, 25 min, 32 GiB.
set -euo pipefail
trap 'rm -rf "$SCRATCH"' EXIT
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
test -x "$BUILD/bin/costo-base-rel"
sha256sum "$BUILD/bin/costo-base-rel" > "$OUT/base.sha256"
mkdir -p "$SCRATCH/base"
tar -xf solver/cluster_jobs/costo_base.tar -C "$SCRATCH/base"
python3 -I -B solver/cluster_jobs/costo_prepara.py "$SRC" "$SCRATCH/base" copertura
for kind in rel prof; do
  extra=(); [ "$kind" != prof ] || extra=(-DSOLVER_PROFILE=ON)
  cmake -S "$SCRATCH/base/solver" -B "$SCRATCH/$kind" -G Ninja -DCMAKE_BUILD_TYPE=Release "${extra[@]}" > "$OUT/build_$kind.log" 2>&1
  cmake --build "$SCRATCH/$kind" --target dama_solver >> "$OUT/build_$kind.log" 2>&1
  cp "$SCRATCH/$kind/dama_solver" "$BUILD/bin/costo-coverage-$kind"
done
if grep -n 'warning:' "$OUT"/build_*.log; then exit 1; fi
"$BUILD/bin/costo-coverage-rel" selftest egdb_raw/tests/data/vectors.tsv > "$OUT/selftest.log" 2>&1
if [ -f "$BUILD/../out/36815/profilo.json" ]; then
  python3 -I -B solver/cluster_jobs/costo_riassunto.py "$BUILD/../out/36815" > "$OUT/prima.txt"
fi
python3 -I -B solver/cluster_jobs/costo_confronto.py "$BUILD/bin/costo-base-rel" "$BUILD/bin/costo-coverage-rel" "$BUILD/bin/costo-coverage-prof"
python3 -I -B solver/cluster_jobs/costo_identico.py "$BUILD/bin/costo-base-rel" "$BUILD/bin/costo-coverage-rel" > "$OUT/identico.log" 2>&1
echo 'COSTO COPERTURA COMPLETATO'
