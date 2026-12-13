#!/usr/bin/env bash
# docs/CAMPAIGN.md 31: a HELPER job for the BLACK campaign, on the SAME node as the guide, on socket 1 (docs/CAMPAIGN.md
# 26, 29).  Modelled on aiutante_bianco.sh: it never writes the ledger; it runs the threshold jobs the guide publishes
# (aiuto/coda.txt) into the guide's own folders; the guide collects and checks them.  It prepares its own Kingsrow
# (kingsrow_nero.sh) for the Kingsrow attempts it runs; the exit's lists, once computed by either job, are shared in
# $ARCHIVIO/B/kingsrow.  Stopping it (qdel) is safe at any time.  NOT authorized until the user's go.
#
#   SOL_FULLDB=1 SOL_HOST=<node of the Black campaign> scripts/cluster/sol_lungo.sh aiutanteb 28 1800 200 \
#       campagna/cluster/aiutante_nero.sh solver core egdb egdb_raw verify ref corpus scripts docs tools campagna
#
# Path test only: ARCHIVIO (test folder), BIN_PRONTI, CORE_LAVORO, ATTESA_FINE, CHI as in campagna_nero.sh.
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME"
: "${DAMA_EGDB_FULL:?serve il database completo}"
export ARCHIVIO="${ARCHIVIO:-/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagnaB}"
case "$ARCHIVIO" in
  /scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagnaB|/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/provanero|/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/provanero2) ;;
  *) echo "ARCHIVIO non ammesso"; exit 2;;
esac
S="$ARCHIVIO/B"
[ -f "$S/CONFIG.json" ] || { echo "nessuna campagna in $S: l'aiutante va sul nodo della guida"; exit 2; }
mkdir -p "$S/aiuto/unita"          # from now on a (re)started guide shares its threshold jobs (--con-aiuto)
echo "cartella dell'aiuto pronta: $S/aiuto"
T0=$(date +%s)
MINUTI_LAVORO=${MINUTI_LAVORO:-1800}
FINE=$((T0 + (MINUTI_LAVORO - 10) * 60))
CORE_LAVORO=${CORE_LAVORO:-$NCPUS}
if [ -n "${BIN_PRONTI:-}" ]; then
  B="$BIN_PRONTI"
else
  mkdir -p "$BUILD/bin"
  {
    cmake -S "$SRC/verify" -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release
    cmake --build "$SCRATCH/b-verify" --target dama_verify
    cmake -S "$SRC/solver" -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$SCRATCH/b-verify/dama_verify"
    cmake --build "$SCRATCH/b-solver" --target dama_solver_par
  } > "$OUT/build.log" 2>&1
  B="$BUILD/bin"
  cp "$SCRATCH/b-solver/dama_solver_par" "$B/"
fi
sha256sum "$B/dama_solver_par" > "$OUT/binari.sha256"
# docs/CAMPAIGN.md 31: a CONFIG asking for the lever or Kingsrow needs a worker that reads them (opus/gara-satura, merged
# into main): an older dama_solver_par would ignore the variables silently, so the job refuses to start instead
if python3 -I -c 'import json,sys; c=json.load(open(sys.argv[1])); sys.exit(not (int(c.get("rimpiazzo2p",0)) or int(c.get("kr_tentativo",0)) or int(c.get("cancello2p",0))))' "$S/CONFIG.json"; then
  for v in DAMA_SATURA_RIMPIAZZO DAMA_TT_BUCKET_GATE DAMA_GARA_KR DAMA_GARA_ELENCO DAMA_GARA_LIVELLO2; do
    grep -aq "$v" "$B/dama_solver_par" || { echo "dama_solver_par non legge $v: unire prima opus/gara-satura"; exit 2; }
  done
fi
source "$SRC/campagna/cluster/kingsrow_nero.sh"
C=(python3 -I -B "$SRC/campagna/campagna.py")
CHI=${CHI:-aiutante-${PBS_JOBID%%.*}}
KR=()
[ -n "$KR_COMANDO" ] && KR=(--kr-comando "$KR_COMANDO")
(
  while sleep "${OSSERVA_S:-300}"; do
    cp "$S/aiuto/lanci-$CHI.log" "$OUT/" 2>/dev/null || true
    python3 -I -B "$SRC/campagna/strumenti/vivi_insieme.py" "$S/aiuto/lanci-$CHI.log" > "$OUT/vivi_insieme.txt" 2>&1 || true
    { date; cut -d' ' -f1-3 /proc/loadavg; free -g | head -2; ls "$S/aiuto/unita" | wc -l; } > "$OUT/nodo.txt"
  done
) &
SORV=$!
trap 'kill $SORV 2>/dev/null || true' EXIT
rc=0
timeout --signal=TERM $((FINE - $(date +%s))) "${C[@]}" aiuta "$S" --risolutore-par "$B/dama_solver_par" \
    --db "$DAMA_EGDB_FULL" --indice-db "$ARCHIVIO/indice-db/indice.img" --core-totali "$CORE_LAVORO" \
    --core-lavoro "$CORE_LAVORO" --socket 1 --chi "$CHI" --attesa-fine "${ATTESA_FINE:-300}" "${KR[@]}" || rc=$?
cp "$S/aiuto/lanci-$CHI.log" "$OUT/" 2>/dev/null || true
exit $rc
