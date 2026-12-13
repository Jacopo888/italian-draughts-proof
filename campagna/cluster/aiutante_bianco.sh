#!/usr/bin/env bash
# FUTURE COMMAND ONLY, NOT RUN (when written) (docs/CAMPAIGN.md 26): a HELPER job for the White campaign, on the SAME
# node as the guide, on the other socket (--socket 1; docs/CAMPAIGN.md 29).  It never writes
# the ledger: it runs the threshold jobs the guide publishes (aiuto/coda.txt) into the guide's own job
# folders; the guide (started with CON_AIUTO=1) collects and checks them.  Stopping it (qdel) is safe at
# any time: its unfinished jobs are deleted and done again by whoever comes next.
#
#   SOL_FULLDB=1 SOL_HOST=<node of the campaign> scripts/cluster/sol_lungo.sh aiutante2 28 1800 200 \
#       campagna/cluster/aiutante_bianco.sh solver core egdb egdb_raw verify ref corpus scripts docs tools campagna
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME"
: "${DAMA_EGDB_FULL:?serve il database completo}"
export ARCHIVIO="${ARCHIVIO:-/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagna2}"
case "$ARCHIVIO" in /scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagna2) ;; *) echo "ARCHIVIO non ammesso"; exit 2;; esac
S="$ARCHIVIO/W"
[ -f "$S/CONFIG.json" ] || { echo "nessuna campagna in $S: l'aiutante va sul nodo della guida"; exit 2; }
mkdir -p "$S/aiuto/unita"          # from now on a (re)started guide shares its threshold jobs (--con-aiuto)
echo "cartella dell'aiuto pronta: $S/aiuto"
T0=$(date +%s)
MINUTI_LAVORO=${MINUTI_LAVORO:-1800}
FINE=$((T0 + (MINUTI_LAVORO - 10) * 60))
mkdir -p "$BUILD/bin"
{
  cmake -S "$SRC/verify" -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release
  cmake --build "$SCRATCH/b-verify" --target dama_verify
  cmake -S "$SRC/solver" -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$SCRATCH/b-verify/dama_verify"
  cmake --build "$SCRATCH/b-solver" --target dama_solver_par
} > "$OUT/build.log" 2>&1
B="$BUILD/bin"
cp "$SCRATCH/b-solver/dama_solver_par" "$B/"
sha256sum "$B/dama_solver_par" > "$OUT/binari.sha256"
C=(python3 -I -B "$SRC/campagna/campagna.py")
CHI="aiutante-${PBS_JOBID%%.*}"
(
  while sleep 300; do
    cp "$S/aiuto/lanci-$CHI.log" "$OUT/" 2>/dev/null || true
    python3 -I -B "$SRC/campagna/strumenti/vivi_insieme.py" "$S/aiuto/lanci-$CHI.log" > "$OUT/vivi_insieme.txt" 2>&1 || true
    { date; cut -d' ' -f1-3 /proc/loadavg; free -g | head -2; ls "$S/aiuto/unita" | wc -l; } > "$OUT/nodo.txt"
  done
) &
SORV=$!
trap 'kill $SORV 2>/dev/null || true' EXIT
rc=0
timeout --signal=TERM $((FINE - $(date +%s))) "${C[@]}" aiuta "$S" --risolutore-par "$B/dama_solver_par" \
    --db "$DAMA_EGDB_FULL" --indice-db "$ARCHIVIO/indice-db/indice.img" --core-totali "$NCPUS" \
    --core-lavoro "$NCPUS" --socket 1 --chi "$CHI" --attesa-fine 3600 || rc=$?
cp "$S/aiuto/lanci-$CHI.log" "$OUT/" 2>/dev/null || true
exit $rc
