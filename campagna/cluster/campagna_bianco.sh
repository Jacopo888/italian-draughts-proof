#!/usr/bin/env bash
# FUTURE COMMAND ONLY, NOT RUN (when written) (docs/CAMPAIGN.md 21.4, 22): the White campaign on ONE node, one PBS job
# at a time, restartable.  NOT authorized: run only after the user's go.
#
#   SOL_FULLDB=1 SOL_HOST=<node of the campaign> scripts/cluster/sol_lungo.sh campagna2 28 1800 200 \
#       campagna/cluster/campagna_bianco.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
#
# State: $ARCHIVIO/W on the node's disk (persistent between jobs: ledger, skeletons, pool, parallel job
# folders, background checks).  The first job copies the initial state prepared on the laptop
# (_libro_carico/campagna/W: CONFIG, skeleton, empty ledger); every later job resumes it.
# One round = stage 1 + stage 2 (parallel, then the manager) + the threshold planner (the book copy in
# _libro_carico/libro, numpy is on the nodes); rounds until nothing changes; then the single certificate.
# docs/CAMPAIGN.md 28 (CONFIG ordine_ripiego soglie): the planner changes no move; each round runs the exits due
# at their next threshold (15, then 30, then 60 minutes); exits open beyond the last threshold are listed
# (aperte.txt, aperte.tsv) and the job ends without composing.
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME"
: "${DAMA_EGDB_FULL:?serve il database completo}"
# Persistent folder of the node (sol_lungo.sh does not export it, sol_campagna.sh allows only 120 min):
# the only path allowed for the label campagna2; never deleted by the wrapper.
export ARCHIVIO="${ARCHIVIO:-/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagna2}"
case "$ARCHIVIO" in /scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagna2) ;; *) echo "ARCHIVIO non ammesso"; exit 2;; esac
T0=$(date +%s)
MINUTI_LAVORO=${MINUTI_LAVORO:-1800}
FINE=$((T0 + (MINUTI_LAVORO - 20) * 60))
S="$ARCHIVIO/W"
L="$SRC/_libro_carico/libro"
[ -d "$S" ] || cp -r "$SRC/_libro_carico/campagna/W" "$S"     # cp -r: the scratch disk does not keep permissions (cp -a fails)
mkdir -p "$ARCHIVIO/indice-db" "$BUILD/bin"
{
  cmake -S "$SRC/verify" -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release
  cmake --build "$SCRATCH/b-verify" --target dama_verify
  cmake -S "$SRC/egdb_raw" -B "$SCRATCH/b-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release
  cmake --build "$SCRATCH/b-egdb" --target egdb_tool
  cmake -S "$SRC/solver" -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$SCRATCH/b-verify/dama_verify"
  cmake --build "$SCRATCH/b-solver" --target dama_solver dama_solver_par
} > "$OUT/build.log" 2>&1
B="$BUILD/bin"
cp "$SCRATCH/b-verify/dama_verify" "$SCRATCH/b-egdb/egdb_tool" "$SCRATCH/b-solver/dama_solver" "$SCRATCH/b-solver/dama_solver_par" "$B/"
sha256sum "$B"/* > "$OUT/binari.sha256"
C=(python3 -I -B "$SRC/campagna/campagna.py")
G="python3 -I -B $SRC/manager/dama_gestore.py"
R="python3 -I -B $SRC/campagna/scheletro_libro.py --cache $L/grafo_compatto.npz --succ $L/fuori.npz --risultati $L/r36863_singoli_a.json $L/r36874_singoli_b.json --popolazione $L/uscite.tsv --obiettivo W"
ESE=(--risolutore "$B/dama_solver" --verificatore "$B/dama_verify" --gestore "$G" --egdb-tool "$B/egdb_tool"
     --db "$DAMA_EGDB_FULL" --risolutore-par "$B/dama_solver_par" --core-totali "$NCPUS"
     --indice-db "$ARCHIVIO/indice-db/indice.img" --parcheggio "$ARCHIVIO/parcheggio" --specchio "$OUT"
     --core-lavoro "$NCPUS" --socket 0)          # docs/CAMPAIGN.md 29: the guide owns socket 0
# docs/CAMPAIGN.md 26: once a helper job has been started on this state (campagna/cluster/aiutante_bianco.sh
# creates $S/aiuto), the guide shares the threshold jobs with it; without $S/aiuto nothing changes
if [ "${CON_AIUTO:-0}" = 1 ] || [ -d "$S/aiuto" ]; then ESE+=(--con-aiuto); echo "con aiutante"; fi
# Watcher (read only): every 5 minutes the state's summary, launch log, stop and refusal files and the
# count of parallel jobs alive together go to OUT, so that sol_ritira.sh brings them home while it runs.
(
  while sleep 300; do
    "${C[@]}" stato "$S" --soglie > "$OUT/stato.txt.tmp" 2>&1 && mv "$OUT/stato.txt.tmp" "$OUT/stato.txt"
    for f in lanci.log ARRESTO.txt rifiutati.txt aperte.tsv; do [ -f "$S/$f" ] && cp "$S/$f" "$OUT/$f"; done
    python3 -I -B "$SRC/campagna/strumenti/vivi_insieme.py" "$S/lanci.log" > "$OUT/vivi_insieme.txt" 2>&1 || true
    { date; cut -d' ' -f1-3 /proc/loadavg; df -h "$ARCHIVIO" | tail -1; du -sh "$S" 2>/dev/null; } > "$OUT/nodo.txt"
  done
) &
SORV=$!
trap 'kill $SORV 2>/dev/null || true' EXIT
# docs/CAMPAIGN.md 25: certificates recorded as refused while the checker gave no verdict (killed by a
# qdel before the correction) are checked again in full; a real refusal stays (idempotent)
"${C[@]}" riverifica "$S" --verificatore "$B/dama_verify" --db "$DAMA_EGDB_FULL" || true
giro=0
while [ "$(date +%s)" -lt "$FINE" ]; do
  giro=$((giro + 1))
  prima=$(wc -l < "$S/registro.log")
  rc=0
  timeout $((FINE - $(date +%s))) "${C[@]}" esegui "$S" --fase 12 --processi 24 "${ESE[@]}" || rc=$?
  if [ "$rc" -eq 5 ] || [ -f "$S/ARRESTO.txt" ]; then
    # automatic stop (docs/CAMPAIGN.md 21.6): nothing else runs; the state stays as it is, readable
    echo "ARRESTO AUTOMATICO: $(cat "$S/ARRESTO.txt" 2>/dev/null)"
    cp "$S/ARRESTO.txt" "$OUT/" 2>/dev/null || true
    "${C[@]}" stato "$S" --uscite --soglie > "$OUT/stato.txt" || true
    exit 5
  fi
  "${C[@]}" soglia "$S" --comando-mosse "$R --mosse {nodo} --uscita {uscita}" \
      --comando-forza "$R --scelte {scelte} --forzate {forzate} --vietate {vietate} --dimostrate {dimostrate} --uscita {uscita}" || true
  dopo=$(wc -l < "$S/registro.log")
  echo "giro $giro: righe del registro $prima -> $dopo"
  [ "$dopo" -ne "$prima" ] || break          # nothing changed: every exit proved, or only blocked ones left
done
"${C[@]}" stato "$S" --soglie > "$OUT/stato.txt" || true
"${C[@]}" stato "$S" --aperte > "$OUT/aperte.txt" || true
[ -f "$S/aperte.tsv" ] && cp "$S/aperte.tsv" "$OUT/"
if grep -q "OLTRE SOGLIA" "$OUT/aperte.txt"; then
  # docs/CAMPAIGN.md 28: no automatic move change; the coordinator decides (cambia-mossa or a CONFIG change)
  echo "USCITE APERTE OLTRE L'ULTIMA SOGLIA: $(grep -c "OLTRE SOGLIA" "$OUT/aperte.txt") (elenco in aperte.txt); nessuna composizione"
  grep "OLTRE SOGLIA" "$OUT/aperte.txt"
  exit 0
fi
if "${C[@]}" componi "$S" --verificatore "$B/dama_verify" --db "$DAMA_EGDB_FULL" --esporta "$ARCHIVIO/finale"; then
  SHA=$(awk '$2=="COMPOSIZIONE" {s=$3} END {print s}' "$S/registro.log")
  /usr/bin/time -v -o "$OUT/controllo_finale.time" "$B/dama_verify" cert --richiesta NON_PERDE W \
    "W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12" --db kingsrow2 "$DAMA_EGDB_FULL" \
    --memoria 4096 --pacchetto "$ARCHIVIO/finale" "$ARCHIVIO/finale/$SHA.txt" > "$OUT/controllo_finale.log" 2>&1
fi
