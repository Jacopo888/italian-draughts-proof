#!/usr/bin/env bash
# docs/CAMPAIGN.md 31: ONE bounded path test of the Black campaign, NOT the campaign.  It runs the REAL launch scripts
# (campagna_nero.sh as the guide on socket 0, aiutante_nero.sh as the helper on socket 1, 14 cores each, both with their
# own Kingsrow) on a small Black sample: the sub-skeleton under an opponent node of scheletro_B.txt (14 exits, root with
# White to move), prepared on the laptop in _libro_carico/campagna/provanero (git-ignored).  Scaled sizes (6 / 12 cores,
# 8 / 16 GiB tables), first plain attempt 0.5 min, then up to 3 Kingsrow attempts of 5 min (12 cores, levels 2, lever on).
# Exercised: stage 1, a plain parallel attempt with the lever, Kingsrow attempts (both rounds, cached lists), background
# verification, helper claims, a clean stop of the guide during one of its Kingsrow rounds (SIGTERM to its whole session,
# as a qdel) and its resume with the same command, then the composition and its single check from the opponent's root
# as their own step (componi_nero.sh, docs/CAMPAIGN.md 32).
#   SOL_FULLDB=1 SOL_HOST=<node> scripts/cluster/sol_job.sh provanero 28 120 200 campagna/cluster/prova_nero.sh \
#       solver core egdb egdb_raw verify ref manager scripts tools docs campagna _libro_carico solver_par
# Writes only under its OUT, its SCRATCH and /scratch_local/<user>/dama/campagna/provanero (removed at the end).
set -uo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME"
: "${DAMA_EGDB_FULL:?serve il database completo}"
T0=$(date +%s)
export ARCHIVIO=/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/provanero
[ -d "$SRC/_libro_carico/campagna/provanero" ] || { echo "manca lo stato del campione"; exit 2; }
rm -rf -- "$ARCHIVIO"            # only the test folder of this label
mkdir -p "$ARCHIVIO" "$SCRATCH/bin"
{
  cmake -S "$SRC/verify" -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release
  cmake --build "$SCRATCH/b-verify" --target dama_verify
  cmake -S "$SRC/egdb_raw" -B "$SCRATCH/b-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release
  cmake --build "$SCRATCH/b-egdb" --target egdb_tool
  cmake -S "$SRC/solver" -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$SCRATCH/b-verify/dama_verify"
  # solver_par (if given): the worker of opus/gara-satura, whose serial target does not build at a6eae39; the serial
  # dama_solver of stage 1 then comes from this branch's solver
  if [ -d "$SRC/solver_par" ]; then
    cmake --build "$SCRATCH/b-solver" --target dama_solver
    cmake -S "$SRC/solver_par" -B "$SCRATCH/b-solver-par" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$SCRATCH/b-verify/dama_verify"
    cmake --build "$SCRATCH/b-solver-par" --target dama_solver_par
  else
    cmake --build "$SCRATCH/b-solver" --target dama_solver dama_solver_par
    mkdir -p "$SCRATCH/b-solver-par" && cp "$SCRATCH/b-solver/dama_solver_par" "$SCRATCH/b-solver-par/"
  fi
} > "$OUT/build.log" 2>&1 || { echo "compilazione fallita"; tail -20 "$OUT/build.log"; exit 3; }
cp "$SCRATCH/b-verify/dama_verify" "$SCRATCH/b-egdb/egdb_tool" "$SCRATCH/b-solver/dama_solver" "$SCRATCH/b-solver-par/dama_solver_par" "$SCRATCH/bin/"
sha256sum "$SCRATCH/bin/"* > "$OUT/binari.sha256"
echo "compilato in $(( $(date +%s) - T0 )) s"
COMUNE=(env BIN_PRONTI="$SCRATCH/bin" CORE_LAVORO=14 MINUTI_LAVORO=100 OSSERVA_S=60 STATO0="$SRC/_libro_carico/campagna/provanero")
guida() {   # $1 = name; the guide script in its own session (a process group, as a PBS job); its pid in GPID
  mkdir -p "$OUT/$1" "$SCRATCH/$1"
  "${COMUNE[@]}" MINUTI_LAVORO=$(( (T0 + 108 * 60 - $(date +%s)) / 60 )) SCRATCH="$SCRATCH/$1" OUT="$OUT/$1" CON_AIUTO=1 setsid bash "$SRC/campagna/cluster/campagna_nero.sh" \
      > "$OUT/$1/job.log" 2>&1 &
  GPID=$!
}
S="$ARCHIVIO/B"
guida guida1
G1=$GPID
echo "guida 1 pid $G1 $(date +%T)"
until [ -f "$S/CONFIG.json" ] || ! kill -0 "$G1" 2>/dev/null; do sleep 5; done
aiutante() {   # $1 = name; the helper script in its own session
  mkdir -p "$OUT/aiutante-$1" "$SCRATCH/aiutante-$1"
  "${COMUNE[@]}" SCRATCH="$SCRATCH/aiutante-$1" OUT="$OUT/aiutante-$1" CHI="aiutante-$1" ATTESA_FINE=120 \
      setsid bash "$SRC/campagna/cluster/aiutante_nero.sh" > "$OUT/aiutante-$1/job.log" 2>&1 &
  H=$!
  echo "aiutante $1 pid $H $(date +%T)"
}
fine_sessione() {   # every process of a session gone (a qdel ends them all; `timeout` makes its own group)
  for _ in $(seq 1 120); do pgrep -s "$1" > /dev/null || return 0; sleep 1; done
  echo "processi rimasti nella sessione $1:"; ps -o pid,args -s "$1"
}
# Stop during Kingsrow: the first time a Kingsrow round of the GUIDE is running (a scorer process in its session),
# SIGTERM to its whole session (as a qdel), then the same command again.  The helper starts only after that, so that
# the round is the guide's; the helper then shares the remaining attempts.
FERMATA=0
while kill -0 "$G1" 2>/dev/null; do
  kr=0                                   # the scorer runs in its own session: look at its parent's session; and
  ls "$S"/kingsrow/*.posizioni > /dev/null 2>&1 || { sleep 0.5; continue; }   # a round of an exit, not the setup's trial
  for q in $(pgrep -f kr_punteggi.py); do
    pp=$(ps -o ppid= -p "$q" | tr -d ' '); [ -n "$pp" ] && [ "$(ps -o sess= -p "$pp" | tr -d ' ')" = "$G1" ] && kr=1
  done
  if [ "$kr" = 1 ]; then
    sleep 1
    echo "SIGTERM alla sessione della guida 1 durante Kingsrow $(date +%T)"
    ls "$S/kingsrow" > "$OUT/kingsrow-alla-fermata.txt" 2>&1
    pkill -TERM -s "$G1"
    FERMATA=1
    break
  fi
  [ $(( $(date +%s) - T0 )) -lt $(( 60 * 60 )) ] || break
  sleep 0.5
done
wait "$G1"; echo "guida 1 codice $? $(date +%T)"
fine_sessione "$G1"
sleep 2; echo "processi di Kingsrow rimasti dopo la fermata: $(pgrep -f kr_punteggi.py | wc -l)"
[ -f "$S/ARRESTO.txt" ] && echo "ARRESTO dopo la fermata: $(cat "$S/ARRESTO.txt")"
cp "$S/registro.log" "$OUT/registro-dopo-fermata.log" 2>/dev/null
cp "$S/lanci.log" "$OUT/lanci-dopo-fermata.log" 2>/dev/null
aiutante a
if [ "$FERMATA" = 1 ]; then
  guida guida2
  G2=$GPID
  echo "guida 2 (ripresa, stesso comando) pid $G2 $(date +%T)"
  wait "$G2"; echo "guida 2 codice $? $(date +%T)"
  fine_sessione "$G2"
fi
for _ in $(seq 1 60); do kill -0 "$H" 2>/dev/null || break; sleep 5; done
pkill -TERM -s "$H" 2>/dev/null; wait "$H"; echo "aiutante codice $?"
# docs/CAMPAIGN.md 32: the composition and its single check, as their own step (componi_nero.sh)
mkdir -p "$OUT/componi" "$SCRATCH/componi"
env BIN_PRONTI="$SCRATCH/bin" SCRATCH="$SCRATCH/componi" OUT="$OUT/componi" bash "$SRC/campagna/cluster/componi_nero.sh" \
    > "$OUT/componi/job.log" 2>&1
echo "componi_nero.sh codice $?"; tail -6 "$OUT/componi/job.log"
# Results (small files; the Kingsrow lists are derived from Kingsrow: OUT is git-ignored)
mkdir -p "$OUT/stato"
cp "$S/registro.log" "$S/lanci.log" "$S/CONFIG.json" "$S/riassunto.txt" "$S/verifica_finale.log" "$OUT/stato/" 2>/dev/null
cp "$S"/aiuto/lanci-*.log "$OUT/stato/" 2>/dev/null
cp -r "$S/kingsrow" "$OUT/stato/" 2>/dev/null
for f in ARRESTO.txt rifiutati.txt aperte.tsv; do [ -f "$S/$f" ] && cp "$S/$f" "$OUT/stato/"; done
for d in "$S"/parallelo/*/; do
  n=$(basename "$d"); mkdir -p "$OUT/stato/parallelo/$n"
  cp "$d"/*.txt "$OUT/stato/parallelo/$n/" 2>/dev/null; cp "$d"/stderr "$OUT/stato/parallelo/$n/" 2>/dev/null
  cp "$d"/u/esito.txt "$d"/u/statistiche.txt "$OUT/stato/parallelo/$n/" 2>/dev/null
done
python3 -I -B "$SRC/campagna/strumenti/vivi_insieme.py" "$S/lanci.log" > "$OUT/vivi_insieme.txt" 2>&1
python3 -I -B "$SRC/campagna/campagna.py" stato "$S" --aperte > "$OUT/aperte.txt" 2>&1
du -sh "$S" > "$OUT/disco.txt" 2>&1
rm -rf -- "$ARCHIVIO"
echo "fine della prova in $(( $(date +%s) - T0 )) s"
