# Resume with the already built binaries; no change to the candidate of 36819.
# cpu04, 8 CPU, 20 min, 32 GiB.
set -euo pipefail
trap 'rm -rf "$SCRATCH"' EXIT
export HOME="$SCRATCH/home"
mkdir -p "$HOME"
sha256sum "$BUILD/bin/costo-"{base-rel,coverage-rel,coverage-prof} > "$OUT/binari.sha256"
python3 -I -B solver/cluster_jobs/costo_confronto.py "$BUILD/bin/costo-base-rel" "$BUILD/bin/costo-coverage-rel" "$BUILD/bin/costo-coverage-prof"
python3 -I -B solver/cluster_jobs/costo_identico.py "$BUILD/bin/costo-base-rel" "$BUILD/bin/costo-coverage-rel" > "$OUT/identico.log" 2>&1
echo 'COSTO BANCO COMPLETATO'
