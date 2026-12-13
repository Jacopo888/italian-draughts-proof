# Worker per job (docs/worklog/WORKER_PER_JOB_COST.md), job 3, label lavoratore, SOL_FULLDB=1:
# the final worker against the one before, interleaved under the same load, with
# the recommended options and the 2-10 database:
#   prima    HEAD c2236c1, --mib-tabella 4096 (the campaign configuration of CHAIN_PROFILE)
#   dopo     this work: --mib-tabella-max 4096 (table from the budget), pool of tables of
#            the server (reuse with generations), huge pages for the server's index
#   dopoNP   the same without the pool (DAMA_SOLVER_SERVIZIO_TABELLE_MIB=0): must give
#            the same files as `dopo`, job by job (--uguali)
# classes 10^4..10^7 on the 168 roots of manager/bench/candidati.txt, 10^6..10^8 on
# the 72 hard roots of tests/lab1_insieme.txt; every certificate checked by dama_verify
# (the `dopo` ones equal to `prima` through the `prima` copy). Then the whole solver suite.
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
X="$BUILD/bin"

echo "== compilazione $(date)"
T="$SCRATCH/tree"; mkdir -p "$T"; tar -xf solver/cluster_jobs/lavoratore_base.tar -C "$T"
N="$SCRATCH/treenew"; cp -r "$T" "$N"; rm -rf "$N/solver"; cp -r "$SRC/solver" "$N/solver"
sh "$N/solver/cluster_jobs/lav_solo_lavoratore.sh" "$N"  # only the changes of this work in solver/
rm -f "$N/solver/cluster_jobs/lavoratore_base.tar"
V="$X/lav-verify"; B0="$X/lav-solver-base"
[ -x "$V" ] && [ -x "$B0" ] || { echo "mancano i binari del job 1"; exit 1; }
VERIFY_EXE="$V" sh "$N/solver/tools/build_ottimizzato.sh" "$SCRATCH/b-new" cascadelake lto pgo > "$OUT/b_new.log" 2>&1
cp "$SCRATCH/b-new/dama_solver" "$X/lav-solver-3"
S3="$X/lav-solver-3"
sha256sum "$B0" "$S3" "$V" | tee "$OUT/binari.sha256"
"$S3" selftest "$T/egdb_raw/tests/data/vectors.tsv" | tail -1
echo "" | DAMA_SOLVER_SERVIZIO_PAGINE_GRANDI=1 "$S3" servizio --db kingsrow2 "$FULL" 2>&1 | grep -v "^fine"

echo "== test contatori_benchmark e lavoratore (build di produzione) $(date)"
(cd "$SCRATCH/b-new" && DAMA_SOLVER_PROCESSI=8 ctest -R "^(contatori_benchmark|lavoratore)$" --output-on-failure) > "$OUT/test_rapidi.log" 2>&1 || echo "test rc=$?"
grep -E "tests passed|Failed|ERRORE|^  [a-z]" "$OUT/test_rapidi.log" | tail -16

OPZ="--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 --mib-archivio 2048"
BANCO=(python3 -I -B solver/tests/banco_lavoratore.py --solver "$S3" --db "$FULL" --opzioni "$OPZ" --verify "$V" --memoria)
prove() {  # <class exponent> [np]: the trials prima, dopo (and dopoNP)
  PR+=(--prova "e$1_prima|1e$1|--mib-tabella 4096|SOLVER=$B0" --prova "e$1_dopo|1e$1|--mib-tabella-max 4096|")
  if [ "${2:-}" = np ]; then
    PR+=(--prova "e$1_dopoNP|1e$1|--mib-tabella-max 4096|DAMA_SOLVER_SERVIZIO_TABELLE_MIB=0")
    UG+=(--uguali "e$1_dopo=e$1_dopoNP")
  fi
}

echo "== H. candidati, 10^4..10^7 $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
PR=(); UG=()
for e in 4 5 6 7; do prove $e np; done
"${BANCO[@]}" --lista manager/bench/candidati.txt --obiettivi W,B --paralleli "$NCPUS" --tmp "$SCRATCH/h" \
  --tsv "$OUT/h_candidati.tsv" --verifica --riferimento _prima "${PR[@]}" "${UG[@]}" > "$OUT/h_candidati.log" 2>&1 || echo "H rc=$?"
grep -v "^DIVERSI" "$OUT/h_candidati.log" | tail -18
rm -rf "$SCRATCH/h"

L=solver/tests/lab1_insieme.txt
CP=$(grep -E "gruppo=(apertura|medio|vicino)( |$)" "$L" | awk '{printf "%s%s:%s", (n++ ? "," : ""), $1, $3}')
echo "== I. radici difficili, 10^6 e 10^7 $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
PR=(); UG=()
for e in 6 7; do prove $e np; done
"${BANCO[@]}" --lista "$L" --coppie "$CP" --paralleli "$NCPUS" --tmp "$SCRATCH/i" --tsv "$OUT/i_difficili.tsv" \
  --verifica --riferimento _prima "${PR[@]}" "${UG[@]}" > "$OUT/i_difficili.log" 2>&1 || echo "I rc=$?"
grep -v "^DIVERSI" "$OUT/i_difficili.log" | tail -10
rm -rf "$SCRATCH/i"

echo "== J. radici difficili, 10^8 $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
PR=(); UG=()
prove 8
"${BANCO[@]}" --lista "$L" --coppie "$CP" --paralleli 24 --tmp "$SCRATCH/j" --tsv "$OUT/j_e8.tsv" \
  --verifica --riferimento _prima "${PR[@]}" > "$OUT/j_e8.log" 2>&1 || echo "J rc=$?"
tail -5 "$OUT/j_e8.log"
rm -rf "$SCRATCH/j"

echo "== K. suite completa del risolutore $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
cmake -S "$N/solver" -B "$SCRATCH/b-suite" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > /dev/null
cmake --build "$SCRATCH/b-suite" > "$OUT/b_suite.log" 2>&1
(cd "$SCRATCH/b-suite" && DAMA_SOLVER_PROCESSI=4 DAMA_SOLVER_A_PROCESSI=2 ctest -j6 --output-on-failure) > "$OUT/suite.log" 2>&1 || echo "suite rc=$?"
grep -E "Test +#|tests passed|tests failed|\(Failed\)|Timeout" "$OUT/suite.log" | tail -40
for f in "$SCRATCH"/b-suite/ablazione_report_default/*; do [ -f "$f" ] && cp "$f" "$OUT/"; done
grep -A12 "== ablazione" "$OUT/suite.log" | head -40 || true
echo "== fine $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
pgrep -fa "dama_solver|dama_verify" || echo "nessun processo rimasto"
du -sh "$OUT"
