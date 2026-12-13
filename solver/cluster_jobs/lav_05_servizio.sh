# Worker per job (docs/worklog/WORKER_PER_JOB_COST.md), job 5, label lavoratore, SOL_FULLDB=1:
# the final worker (job 3 plus: the server wakes on SIGCHLD instead of a 20 ms tick):
# counters test and worker test, the manager's suite in the three modes of job 36609, and
# the short classes (10^4, 10^5) before / job 3 / final, interleaved under the same load.
set -uo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
X="$BUILD/bin"
T="$SCRATCH/tree"; mkdir -p "$T"; tar -xf solver/cluster_jobs/lavoratore_base.tar -C "$T"
find "$T/manager" \( -name "*.py" -o -name "*.sh" \) -exec chmod +x {} +  # git keeps these as 100644
N="$SCRATCH/treenew"; cp -r "$T" "$N"; rm -rf "$N/solver"; cp -r "$SRC/solver" "$N/solver"
sh "$N/solver/cluster_jobs/lav_solo_lavoratore.sh" "$N" || exit 1
rm -f "$N/solver/cluster_jobs/lavoratore_base.tar"
V="$X/lav-verify"; B0="$X/lav-solver-base"; S3="$X/lav-solver-3"; E="$X/lav-egdb_tool"
VERIFY_EXE="$V" sh "$N/solver/tools/build_ottimizzato.sh" "$SCRATCH/b-new" cascadelake lto pgo > "$OUT/b_new.log" 2>&1
cp "$SCRATCH/b-new/dama_solver" "$X/lav-solver-5"
S5="$X/lav-solver-5"
sha256sum "$B0" "$S3" "$S5" "$V" "$E" | tee "$OUT/binari.sha256"
"$S5" selftest "$T/egdb_raw/tests/data/vectors.tsv" | tail -1

echo "== test contatori_benchmark e lavoratore $(date)"
(cd "$SCRATCH/b-new" && DAMA_SOLVER_PROCESSI=8 ctest -R "^(contatori_benchmark|lavoratore)$" --output-on-failure) > "$OUT/test_rapidi.log" 2>&1 || echo "test rc=$?"
grep -E "tests passed|Failed|ERRORE|^  [a-z]" "$OUT/test_rapidi.log" | tail -16

echo "== L. classi brevi: prima, job 3, finale $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
OPZ="--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 --mib-archivio 2048"
PR=()
for e in 4 5; do
  PR+=(--prova "e${e}_prima|1e$e|--mib-tabella 4096|SOLVER=$B0" --prova "e${e}_job3|1e$e|--mib-tabella-max 4096|SOLVER=$S3")
  PR+=(--prova "e${e}_finale|1e$e|--mib-tabella-max 4096|")
done
python3 -I -B solver/tests/banco_lavoratore.py --solver "$S5" --db "$FULL" --opzioni "$OPZ" --verify "$V" \
  --lista manager/bench/candidati.txt --obiettivi W,B --paralleli "$NCPUS" --tmp "$SCRATCH/l" --tsv "$OUT/l_brevi.tsv" \
  --uguali e4_finale=e4_job3 --uguali e5_finale=e5_job3 "${PR[@]}" > "$OUT/l_brevi.log" 2>&1 || echo "L rc=$?"
grep -v "^DIVERSI" "$OUT/l_brevi.log" | tail -10
rm -rf "$SCRATCH/l"

export DAMA_SOLVER="$S5" DAMA_VERIFY="$V" DAMA_EGDB_TOOL="$E" DAMA_EGDB_DIR
for modo in nuovo servizio vecchio; do
  case $modo in
    nuovo) export DAMA_GESTORE_ESEGUI=""; TT=();;
    vecchio) export DAMA_GESTORE_ESEGUI="--verifica seriale --figli tutti"; TT=();;
    servizio) export DAMA_GESTORE_ESEGUI="--esecutore servizio"; TT=(grafi reali invarianti interruzioni);;
  esac
  echo "== gestore, modo $modo ($DAMA_GESTORE_ESEGUI) $(date)"
  (cd "$T" && bash manager/tests/run_all.sh "${TT[@]}") > "$OUT/test_$modo.log" 2>&1
  echo "run_all $modo rc=$?"
  grep -E "^== |: OK|FALLITO|ERRORE|falliti" "$OUT/test_$modo.log" | head -40
done
echo "== fine $(date)"
pgrep -fa "dama_solver|dama_verify" || echo "nessun processo rimasto"
du -sh "$OUT"
