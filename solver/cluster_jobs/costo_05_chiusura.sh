# Closure graph experiment, full children certificates included. cpu04, 8 CPU, 20 min, 32 GiB.
set -euo pipefail
trap 'rm -rf "$SCRATCH"' EXIT
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
for kind in rel prof; do
  extra=(); [ "$kind" != prof ] || extra=(-DSOLVER_PROFILE=ON)
  cmake -S solver -B "$SCRATCH/$kind" -G Ninja -DCMAKE_BUILD_TYPE=Release "${extra[@]}" > "$OUT/build_$kind.log" 2>&1
  cmake --build "$SCRATCH/$kind" --target dama_solver >> "$OUT/build_$kind.log" 2>&1
  cp "$SCRATCH/$kind/dama_solver" "$BUILD/bin/costo-closure-$kind"
done
if grep -n 'warning:' "$OUT"/build_*.log; then exit 1; fi
"$BUILD/bin/costo-closure-rel" selftest egdb_raw/tests/data/vectors.tsv > "$OUT/selftest.log" 2>&1
export COSTO_CERTFIGLI=1 COSTO_SUBSET=V14_0W,V14_0B,V16_0W,V18_1W,V20_0W,V22_0W,P14_0B,P16_0W,P18_0W,P20_0W,P22_0W,P22_0B
python3 -I -B solver/cluster_jobs/costo_confronto.py "$BUILD/bin/costo-base-rel" "$BUILD/bin/costo-closure-rel" "$BUILD/bin/costo-closure-prof"
python3 -I -B solver/cluster_jobs/costo_identico.py "$BUILD/bin/costo-base-rel" "$BUILD/bin/costo-closure-rel" > "$OUT/identico.log" 2>&1
sha256sum "$BUILD/bin/costo-"{base-rel,closure-rel,closure-prof} > "$OUT/binari.sha256"
echo 'COSTO CHIUSURA COMPLETATA'
