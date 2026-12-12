#!/usr/bin/env bash
# docs/CAMPAGNA.md 30: REPEATED attempts at the same threshold (ripetizioni) with an expansion cap (espansioni2p, the real
# worker with --resoconto finale), guide on socket 0 and helper on socket 1 (14 cores each, sizes 6 / 12 / 12), fan C028,
# checked by the UNMODIFIED checker; then ONE measurement of the proposed retry size on a whole socket (26 cores, table
# 96 GiB, archive 32 GiB, 15 minutes or 8 G expansions) on the first exit of the White campaign still open.
# ONE bounded job, NOT the campaign.
# SOL_FULLDB=1 SOL_HOST=<empty node> scripts/cluster/sol_lungo.sh provariprove 28 100 200 \
#     campagna/cluster/prova_riprove.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME"
: "${DAMA_EGDB_FULL:?serve il database completo}"
T0=$(date +%s)
MINUTI_LAVORO=${MINUTI_LAVORO:-100}
V="$SRC/_libro_carico/ripiego_misura/C028"
[ -f "$V/sotto.txt" ] || { echo "manca $V/sotto.txt"; exit 2; }
export ARCHIVIO="${ARCHIVIO:-/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/provariprove}"
case "$ARCHIVIO" in /scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/provariprove) ;; *) exit 2;; esac
K="$SCRATCH/provariprove"
mkdir -p "$K" "$BUILD/bin" "$ARCHIVIO/indice-db"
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
sha256sum "$BUILD/bin/"* "$V/sotto.txt" > "$OUT/binari_ingressi.sha256"
rc=0
python3 -I -B "$SRC/campagna/cluster/composizione_ventaglio.py" --ventaglio "$V" --lavoro "$K" --out "$OUT" \
  --archivio "$ARCHIVIO/C028-riprove-${PBS_JOBID%%.*}" --parallelo --soglia 0.5 --soglie 0.5,0.5 --ripetizioni 1,3 \
  --espansioni2p 0,150000000,0 --soglie-dopo 0.5,0.5,20 --ripetizioni-dopo 1,3,1 --giri 6 --per-socket --aiutante \
  --sigterm-aiutante 60 --libro "$SRC/_libro_carico/libro" --indice-db "$ARCHIVIO/indice-db/indice.img" --bin "$BUILD/bin" \
  --db "$DAMA_EGDB_FULL" --fine $((T0 + (MINUTI_LAVORO - 30) * 60)) || rc=$?
echo "percorso: codice $rc"
mkdir -p "$OUT/misura"
python3 -I -B "$SRC/campagna/cluster/misura_soglie.py" --bin "$BUILD/bin" --db "$DAMA_EGDB_FULL" \
  --indice-db "$ARCHIVIO/indice-db/indice.img" --out "$OUT/misura" --lavoro "$SCRATCH/misura" --core 26 --socket 0 \
  --fase "W:W17,24,25,28,29,30,31,32:B1,2,3,4,6,7,9,14|98304|32768|900|8000000000"
rm -rf "$ARCHIVIO"
