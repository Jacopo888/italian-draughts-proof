#!/usr/bin/env bash
# docs/CAMPAGNA.md 35: ONE bounded test of the two-node procedure, NOT the campaign, on one node with two folders standing
# for the two nodes (provanero = node A, provanero2 = node B).  The 14-exit Black sample (_libro_carico/campagna/provanero,
# Kingsrow from the first slow attempt) is divided (`dividi`), two not-started exits are moved from A to B (`cedi` /
# `ricevi`), then each half runs with the real guide script (campagna_nero.sh with PARTE a|b), A's state is copied to B
# by trasferisci_nero.sh (local paths here: compute nodes do not mount the others' disks; on the campaign it runs on the
# login node), imported by importa_nero.sh (every closure re-checked, 26 verifiers at a time), and composed by
# componi_nero.sh: single check VALIDO from the sample's opponent root.
#   SOL_FULLDB=1 SOL_HOST=<node> scripts/cluster/sol_job.sh provadue 28 120 200 campagna/cluster/prova_due_nodi.sh \
#       solver core egdb egdb_raw verify ref manager scripts tools docs campagna _libro_carico
set -uo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$SCRATCH/bin"
: "${DAMA_EGDB_FULL:?serve il database completo}"
T0=$(date +%s)
NA=/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/provanero
NB=/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/provanero2
rm -rf -- "$NA" "$NB"
{
  cmake -S "$SRC/verify" -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release
  cmake --build "$SCRATCH/b-verify" --target dama_verify
  cmake -S "$SRC/egdb_raw" -B "$SCRATCH/b-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release
  cmake --build "$SCRATCH/b-egdb" --target egdb_tool
  cmake -S "$SRC/solver" -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$SCRATCH/b-verify/dama_verify"
  cmake --build "$SCRATCH/b-solver" --target dama_solver dama_solver_par
} > "$OUT/build.log" 2>&1 || { echo "compilazione fallita"; tail -20 "$OUT/build.log"; exit 3; }
cp "$SCRATCH/b-verify/dama_verify" "$SCRATCH/b-egdb/egdb_tool" "$SCRATCH/b-solver/dama_solver" "$SCRATCH/b-solver/dama_solver_par" "$SCRATCH/bin/"
sha256sum "$SCRATCH/bin/"* > "$OUT/binari.sha256"
C=(python3 -I -B "$SRC/campagna/campagna.py")
# 1. the two halves and one manual rebalancing
"${C[@]}" dividi "$SRC/_libro_carico/campagna/provanero" --dest "$SCRATCH/parti" > "$OUT/dividi.txt" 2>&1; cat "$OUT/dividi.txt"
"${C[@]}" cedi "$SCRATCH/parti/B_a" --quante 2 --dest "$SCRATCH/cedute" > "$OUT/cedi.txt" 2>&1; cat "$OUT/cedi.txt"
"${C[@]}" ricevi "$SCRATCH/parti/B_b" "$SCRATCH/cedute" > "$OUT/ricevi.txt" 2>&1; cat "$OUT/ricevi.txt"
COMUNE=(env BIN_PRONTI="$SCRATCH/bin" CORE_LAVORO=14 OSSERVA_S=60)
nodo() {   # $1 = a|b, $2 = ARCHIVIO: the real guide script of that part, as a PBS job would run it
  mkdir -p "$OUT/guida_$1" "$SCRATCH/guida_$1"
  "${COMUNE[@]}" PARTE="$1" ARCHIVIO="$2" STATO0="$SCRATCH/parti/B_$1" MINUTI_LAVORO=40 SCRATCH="$SCRATCH/guida_$1" \
      OUT="$OUT/guida_$1" bash "$SRC/campagna/cluster/campagna_nero.sh" > "$OUT/guida_$1/job.log" 2>&1
  echo "guida $1 codice $? $(date +%T)"; tail -3 "$OUT/guida_$1/job.log"
  grep -h "quadro\|parte " "$2/B/riassunto.txt"
}
nodo a "$NA"
nodo b "$NB"
# 2. A's state to B (the login node does this on the campaign), checksum pass included
PERCORSO_DA="$NA/B" PERCORSO_A="$NB/da_nodoA" BWLIMIT=51200 bash "$SRC/campagna/cluster/trasferisci_nero.sh" nodoA nodoB \
    > "$OUT/trasferisci.txt" 2>&1
echo "trasferisci codice $?"; cat "$OUT/trasferisci.txt"
# 3. import on B (every closure re-checked, 26 at a time), then the single composition
mkdir -p "$OUT/importa" "$OUT/componi"
env BIN_PRONTI="$SCRATCH/bin" ARCHIVIO="$NB" IMPORTA="$NB/da_nodoA" SCRATCH="$SCRATCH" OUT="$OUT/importa" \
    bash "$SRC/campagna/cluster/importa_nero.sh" > "$OUT/importa/job.log" 2>&1
echo "importa codice $?"; cat "$OUT/importa/job.log"
env BIN_PRONTI="$SCRATCH/bin" ARCHIVIO="$NB" SCRATCH="$SCRATCH" OUT="$OUT/componi" \
    bash "$SRC/campagna/cluster/componi_nero.sh" > "$OUT/componi/job.log" 2>&1
echo "componi codice $?"; tail -6 "$OUT/componi/job.log"
cp "$NA/B/registro.log" "$OUT/registro_A.log"; cp "$NB/B/registro.log" "$OUT/registro_B.log"
cp "$NA/B/lanci.log" "$OUT/lanci_A.log"; cp "$NB/B/lanci.log" "$OUT/lanci_B.log"
rm -rf -- "$NA" "$NB"
echo "fine della prova in $(( $(date +%s) - T0 )) s"
