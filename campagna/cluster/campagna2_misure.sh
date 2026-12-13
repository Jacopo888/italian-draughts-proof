#!/usr/bin/env bash
# One bounded measurement job, NOT the campaign. See CAMPAIGN §12.
# sol_lungo.sh campagna2 28 420 190 ...; only the assigned SOL_HOST.
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME"
: "${DAMA_EGDB_FULL:?serve il database completo}"
export ARCHIVIO="${ARCHIVIO:-/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagna2}"
case "$ARCHIVIO" in /scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagna2) ;; *) exit 2;; esac
if [ -d "$ARCHIVIO" ]; then
  BYTES=$(du -sb "$ARCHIVIO" | cut -f1)
  [ "$BYTES" -lt 45000000000 ] || { echo "ARCHIVIO troppo pieno: $BYTES byte; nessun file cancellato"; exit 2; }
fi
K="$SCRATCH/review"
mkdir -p "$K" "$BUILD/bin"
trap 'rm -rf -- "$K"' EXIT
{
  cmake -S "$SRC/verify" -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release
  cmake --build "$SCRATCH/b-verify" --target dama_verify
  cmake -S "$SRC/egdb_raw" -B "$SCRATCH/b-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release
  cmake --build "$SCRATCH/b-egdb" --target egdb_tool
  cmake -S "$SRC/solver" -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$SCRATCH/b-verify/dama_verify"
  cmake --build "$SCRATCH/b-solver" --target dama_solver
} > "$OUT/build.log" 2>&1
cp "$SCRATCH/b-verify/dama_verify" "$SCRATCH/b-egdb/egdb_tool" "$SCRATCH/b-solver/dama_solver" "$BUILD/bin/"
sha256sum "$BUILD/bin/"* "$SRC/campagna/_privati/"*.json "$SRC/campagna/_privati/sotto.txt" > "$OUT/binari_ingressi.sha256"
find "$SRC/manager/gestore" "$SRC/solver/src" "$SRC/verify/src" -type f -print0 | sort -z | xargs -0 sha256sum > "$OUT/sorgenti.sha256"
python3 -I -B "$SRC/campagna/cluster/campagna2_misure.py" --lavoro "$K" --out "$OUT" \
  --archivio "$ARCHIVIO/review-${PBS_JOBID%%.*}" --bin "$BUILD/bin" --db "$DAMA_EGDB_FULL"
