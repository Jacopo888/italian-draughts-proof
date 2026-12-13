#!/usr/bin/env bash
# docs/CAMPAIGN.md 29: guide on socket 0 and helper on socket 1 (14 cores each), sizes 6 / 12 / 12 (the shape of 13 / 26 / 26),
# fan C028, the real worker, thresholds 0.5 / 1.5 min then an explicit CONFIG change to 0.5 / 1.5 / 20 min; layout read back
# from the processes (disposizione.json); checked by the UNMODIFIED checker. ONE bounded job, NOT the campaign.
# SOL_FULLDB=1 SOL_HOST=<empty node> scripts/cluster/sol_lungo.sh provasocket 28 120 200 #     campagna/cluster/prova_socket.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME"
: "${DAMA_EGDB_FULL:?serve il database completo}"
T0=$(date +%s)
MINUTI_LAVORO=${MINUTI_LAVORO:-120}
V="$SRC/_libro_carico/ripiego_misura/C028"
[ -f "$V/sotto.txt" ] || { echo "manca $V/sotto.txt"; exit 2; }
export ARCHIVIO="${ARCHIVIO:-/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/provasocket}"
case "$ARCHIVIO" in /scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/provasocket) ;; *) exit 2;; esac
if [ -d "$ARCHIVIO" ]; then
  BYTES=$(du -sb "$ARCHIVIO" | cut -f1)
  [ "$BYTES" -lt 20000000000 ] || { echo "ARCHIVIO troppo pieno: $BYTES byte; nessun file cancellato"; exit 2; }
fi
K="$SCRATCH/provasocket"
mkdir -p "$K" "$BUILD/bin"
trap 'rm -rf -- "$K"' EXIT
{
  cmake -S "$SRC/verify" -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release
  cmake --build "$SCRATCH/b-verify" --target dama_verify
  cmake -S "$SRC/egdb_raw" -B "$SCRATCH/b-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release
  cmake --build "$SCRATCH/b-egdb" --target egdb_tool
  cmake -S "$SRC/solver" -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$SCRATCH/b-verify/dama_verify"
  cmake --build "$SCRATCH/b-solver" --target dama_solver dama_solver_par
} > "$OUT/build.log" 2>&1
cp "$SCRATCH/b-verify/dama_verify" "$SCRATCH/b-egdb/egdb_tool" "$SCRATCH/b-solver/dama_solver" "$SCRATCH/b-solver/dama_solver_par" "$BUILD/bin/"
mkdir -p "$ARCHIVIO/indice-db"
sha256sum "$BUILD/bin/"* "$V/sotto.txt" > "$OUT/binari_ingressi.sha256"
python3 -I -B "$SRC/campagna/cluster/composizione_ventaglio.py" --ventaglio "$V" --lavoro "$K" --out "$OUT"   --archivio "$ARCHIVIO/C028-socket-${PBS_JOBID%%.*}" --parallelo --soglia 0.5 --soglie 0.5,1.5 --soglie-dopo 0.5,1.5,20 --giri 4 --per-socket --aiutante --sigterm-aiutante 60 --libro "$SRC/_libro_carico/libro" --indice-db "$ARCHIVIO/indice-db/indice.img" --bin "$BUILD/bin" --db "$DAMA_EGDB_FULL"   --fine $((T0 + (MINUTI_LAVORO - 6) * 60))
