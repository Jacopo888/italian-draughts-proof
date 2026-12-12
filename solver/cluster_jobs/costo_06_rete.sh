# Final correctness net on the code kept. cpu04, 24 CPU, 60 min, 96 GiB.
# No timings inferred from this job, which deliberately runs the suites together.
set -euo pipefail
trap 'rm -rf "$SCRATCH"' EXIT
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME"
bash "$SRC/manager/bench/cluster/gestore3_04_finale.sh" > "$OUT/finale.log" 2>&1
cat "$OUT/finale.log"
grep -qx 'RETE VERDE' "$OUT/finale.log"
grep -qx 'REVISIONE VERDE' "$OUT/finale.log"
python3 -I -B solver/cluster_jobs/costo_identico.py "$BUILD/bin/costo-base-rel" "$BUILD/bin/rete-solver" > "$OUT/identico.log" 2>&1
if grep -n 'warning:' "$OUT"/build*.log; then exit 1; fi
echo 'COSTO RETE COMPLETATA'
