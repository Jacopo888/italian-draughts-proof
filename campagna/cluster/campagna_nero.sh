#!/usr/bin/env bash
# docs/CAMPAGNA.md 31: the BLACK campaign on ONE node, one PBS job at a time, restartable (the guide).  NOT authorized
# until the user's go after the pipeline audit.  Modelled on campagna_bianco.sh (docs/CAMPAGNA.md 21-30):
#
#   SOL_FULLDB=1 SOL_HOST=<node of the Black campaign> scripts/cluster/sol_lungo.sh campagnab 28 1800 200 \
#       campagna/cluster/campagna_nero.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
#
# State: $ARCHIVIO/B on the node's disk (persistent between jobs).  The first job copies the initial state prepared on
# the laptop (_libro_carico/campagna/B: CONFIG, skeleton b74dd7e7..., empty ledger); every later job resumes it.  The
# White state (campagna2/W) is never read or written here.
# Differences from the White script: goal B (state B, reconstructor --obiettivo B, final check NON_PERDE B from the
# state's own root, read from CONFIG); Kingsrow prepared once per job (kingsrow_nero.sh) and passed as --kr-comando
# (if it cannot be prepared the Kingsrow attempts run the plain worker, logged per exit); stage-1 jobs at once from
# CONFIG processi1; no composition here (componi_nero.sh, docs/CAMPAGNA.md 32); the replacement lever and
# the Kingsrow attempts come from CONFIG (rimpiazzo2p, kr_*), nothing else changes.
# Path test only (campagna/cluster/prova_nero.sh): ARCHIVIO may be the test folder, STATO0 another initial state,
# BIN_PRONTI ready binaries, CORE_LAVORO fewer cores; the production values are the defaults.
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME"
: "${DAMA_EGDB_FULL:?serve il database completo}"
export ARCHIVIO="${ARCHIVIO:-/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagnaB}"
case "$ARCHIVIO" in
  /scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagnaB|/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/provanero|/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/provanero2) ;;
  *) echo "ARCHIVIO non ammesso"; exit 2;;
esac
T0=$(date +%s)
MINUTI_LAVORO=${MINUTI_LAVORO:-1800}
FINE=$((T0 + (MINUTI_LAVORO - 20) * 60))
CORE_LAVORO=${CORE_LAVORO:-$NCPUS}
S="$ARCHIVIO/B"
L="$SRC/_libro_carico/libro"
# docs/CAMPAGNA.md 35: two nodes = two shard states (campagna.py dividi): PARTE a|b, set by campagna_nero_a.sh /
# campagna_nero_b.sh; the first job copies _libro_carico/campagna/B_<parte>, every later job checks it is the same part
STATO0=${STATO0:-$SRC/_libro_carico/campagna/B${PARTE:+_$PARTE}}
[ -d "$S" ] || { mkdir -p "$ARCHIVIO"; cp -r "$STATO0" "$S"; }     # cp -r: the scratch keeps no permissions
python3 -I -c 'import json,sys; c=json.load(open(sys.argv[1])); sys.exit(c["obiettivo"] != "B")' "$S/CONFIG.json" \
  || { echo "lo stato in $S non e' del Nero"; exit 2; }
# docs/CAMPAGNA.md 36: phase A (fase1_nero.sh) not finished on this node: the slow stage does not start
[ -f "$S/FASE1_IN_CORSO" ] && { echo "fase A (primo stadio, fase1_nero.sh) non conclusa su questo nodo: rilanciare quella"; exit 2; }
if [ -n "${PARTE:-}" ]; then
  grep -q "^parte $PARTE " "$S/parte.txt" 2>/dev/null || { echo "lo stato in $S non e' la parte $PARTE: nodo sbagliato?"; cat "$S/parte.txt" 2>/dev/null; exit 2; }
  echo "parte $PARTE: $(cat "$S/parte.txt")"
fi
mkdir -p "$ARCHIVIO/indice-db"
if [ -n "${BIN_PRONTI:-}" ]; then
  B="$BIN_PRONTI"
else
  mkdir -p "$BUILD/bin"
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
fi
sha256sum "$B"/dama_verify "$B"/egdb_tool "$B"/dama_solver "$B"/dama_solver_par > "$OUT/binari.sha256"
# docs/CAMPAGNA.md 31: a CONFIG asking for the lever or Kingsrow needs a worker that reads them (opus/gara-satura, merged
# into main): an older dama_solver_par would ignore the variables silently, so the job refuses to start instead
if python3 -I -c 'import json,sys; c=json.load(open(sys.argv[1])); sys.exit(not (int(c.get("rimpiazzo2p",0)) or int(c.get("kr_tentativo",0)) or int(c.get("cancello2p",0))))' "$S/CONFIG.json"; then
  for v in DAMA_SATURA_RIMPIAZZO DAMA_TT_BUCKET_GATE DAMA_GARA_KR DAMA_GARA_ELENCO DAMA_GARA_LIVELLO2; do
    grep -aq "$v" "$B/dama_solver_par" || { echo "dama_solver_par non legge $v: unire prima opus/gara-satura"; exit 2; }
  done
fi
# docs/CAMPAGNA.md 31: Kingsrow once per job (KR_COMANDO, or empty: the plain worker for the Kingsrow attempts)
source "$SRC/campagna/cluster/kingsrow_nero.sh"
C=(python3 -I -B "$SRC/campagna/campagna.py")
G="python3 -I -B $SRC/manager/dama_gestore.py"
R="python3 -I -B $SRC/campagna/scheletro_libro.py --cache $L/grafo_compatto.npz --succ $L/fuori.npz --risultati $L/r36863_singoli_a.json $L/r36874_singoli_b.json --popolazione $L/uscite.tsv --obiettivo B"
ESE=(--risolutore "$B/dama_solver" --verificatore "$B/dama_verify" --gestore "$G" --egdb-tool "$B/egdb_tool"
     --db "$DAMA_EGDB_FULL" --risolutore-par "$B/dama_solver_par" --core-totali "$CORE_LAVORO"
     --indice-db "$ARCHIVIO/indice-db/indice.img" --parcheggio "$ARCHIVIO/parcheggio" --specchio "$OUT"
     --core-lavoro "$CORE_LAVORO" --socket 0)          # docs/CAMPAGNA.md 29: the guide owns socket 0
[ -n "$KR_COMANDO" ] && ESE+=(--kr-comando "$KR_COMANDO")
# docs/CAMPAGNA.md 40: the Black guide always shares its due attempts (helper mode on even before a helper exists): a
# helper job that starts later (waiting in the PBS queue for a slot) is picked up as soon as it runs; without a helper
# the guide runs everything itself.  CON_AIUTO=0 turns it off.
if [ "${CON_AIUTO:-1}" = 1 ] || [ -d "$S/aiuto" ]; then ESE+=(--con-aiuto); echo "con aiutante"; fi
# Watcher (read only), as for White: every 5 minutes the summary and the small files go to OUT
(
  while sleep "${OSSERVA_S:-300}"; do
    "${C[@]}" stato "$S" --soglie > "$OUT/stato.txt.tmp" 2>&1 && mv "$OUT/stato.txt.tmp" "$OUT/stato.txt"
    for f in lanci.log ARRESTO.txt rifiutati.txt aperte.tsv; do [ -f "$S/$f" ] && cp "$S/$f" "$OUT/$f"; done
    # docs/CAMPAGNA.md 42: root traces of the attempts (kr_traccia), kept in OUT even if a killed attempt's folder goes
    for t in "$S"/parallelo/*/u/traccia_gara.tsv; do
      if [ -f "$t" ]; then cp "$t" "$OUT/traccia_gara-$(basename "$(dirname "$(dirname "$t")")").tsv" || true; fi
    done
    python3 -I -B "$SRC/campagna/strumenti/vivi_insieme.py" "$S/lanci.log" > "$OUT/vivi_insieme.txt" 2>&1 || true
    { date; cut -d' ' -f1-3 /proc/loadavg; free -g | head -2; df -h "$ARCHIVIO" | tail -1; du -sh "$S" 2>/dev/null; } > "$OUT/nodo.txt"
  done
) &
SORV=$!
trap 'kill $SORV 2>/dev/null || true' EXIT
"${C[@]}" riverifica "$S" --verificatore "$B/dama_verify" --db "$DAMA_EGDB_FULL" || true
giro=0
while [ "$(date +%s)" -lt "$FINE" ]; do
  giro=$((giro + 1))
  prima=$(wc -l < "$S/registro.log")
  rc=0
  timeout $((FINE - $(date +%s))) "${C[@]}" esegui "$S" --fase 12 "${ESE[@]}" || rc=$?
  if [ "$rc" -eq 5 ] || [ -f "$S/ARRESTO.txt" ]; then
    echo "ARRESTO AUTOMATICO: $(cat "$S/ARRESTO.txt" 2>/dev/null)"
    cp "$S/ARRESTO.txt" "$OUT/" 2>/dev/null || true
    "${C[@]}" stato "$S" --uscite --soglie > "$OUT/stato.txt" || true
    exit 5
  fi
  "${C[@]}" soglia "$S" --comando-mosse "$R --mosse {nodo} --uscita {uscita}" \
      --comando-forza "$R --scelte {scelte} --forzate {forzate} --vietate {vietate} --dimostrate {dimostrate} --uscita {uscita}" || true
  dopo=$(wc -l < "$S/registro.log")
  echo "giro $giro: righe del registro $prima -> $dopo"
  [ "$dopo" -ne "$prima" ] || break
done
"${C[@]}" stato "$S" --soglie > "$OUT/stato.txt" || true
"${C[@]}" stato "$S" --aperte > "$OUT/aperte.txt" || true
[ -f "$S/aperte.tsv" ] && cp "$S/aperte.tsv" "$OUT/"
cp "$S/lanci.log" "$OUT/" 2>/dev/null || true
if grep -q "OLTRE SOGLIA" "$OUT/aperte.txt"; then
  # no automatic move change: the coordinator decides (configura, or cambia-mossa with $R)
  echo "USCITE APERTE OLTRE L'ULTIMA SOGLIA: $(grep -c "OLTRE SOGLIA" "$OUT/aperte.txt") (elenco in aperte.txt); nessuna composizione"
  grep "OLTRE SOGLIA" "$OUT/aperte.txt"
  exit 0
fi
[ "$(date +%s)" -lt "$FINE" ] || { echo "tempo del lavoro finito: si riprende con lo stesso comando"; exit 0; }
# docs/CAMPAGNA.md 32 (audit D2): no composition here.  The composition and its ONE check by the unmodified verifier
# run in their own small job (campagna/cluster/componi_nero.sh, 2 cores), not on the 28 cores of the guide.
if grep -q "da fare 0 " "$OUT/aperte.txt"; then
  echo "TUTTE LE USCITE CERTIFICATE: lanciare campagna/cluster/componi_nero.sh sullo stesso nodo"
fi
