# Round 3, job 2 (label solver3): single-process A/B of the portable builds (5
# repetitions) and section profiles of baseline and candidate (nothing else
# runs meanwhile); then the whole solver suite on the candidate (production
# build cascadelake lto pgo, test temporaries on $SCRATCH) and the behavioural
# suite on the SOLVER_HASH_INCREMENTALE build.
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME"
X="$BUILD/bin"; V="$X/dama_verify"
B="$SCRATCH/base-src"; mkdir -p "$B"; tar -xf "$BUILD/base_head.tar" -C "$B"
C="$SCRATCH/cand-src"; mkdir -p "$C"; cp -r solver core egdb egdb_raw docs ref corpus "$C/"
echo "carico del nodo: $(cut -d' ' -f1-3 /proc/loadavg)"

# ---- single-process measurements first
cd "$SCRATCH"
set +e
python3 -I -B "$SRC/solver/tests/benchmark_ab.py" --base "$X/base-port" --nuovo "$X/cand-port" --ripetizioni 5 --tsv "$OUT/ab_small_port5.tsv" > "$OUT/ab_small_port5.txt" 2>&1; echo "ab port rc=$?"
python3 -I -B "$SRC/solver/tests/benchmark_ab.py" --base "$X/base-opt" --nuovo "$X/cand-opt" --ripetizioni 5 --tsv "$OUT/ab_small_opt5.tsv" > "$OUT/ab_small_opt5.txt" 2>&1; echo "ab opt rc=$?"
set -e
for n in base cand; do
  r=$B; [ $n = cand ] && r=$C
  cmake -S "$r/solver" -B "$SCRATCH/b-$n-prof" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSOLVER_PROFILE=ON > /dev/null
  cmake --build "$SCRATCH/b-$n-prof" --target dama_solver > /dev/null
  python3 -I -B "$SRC/solver/tests/benchmark_profilo.py" --solver "$SCRATCH/b-$n-prof/dama_solver" > "$OUT/profilo_$n.txt" 2>&1 || echo "profilo $n fallito"
done
tail -n 3 "$OUT"/ab_small_*5.txt; tail -n 25 "$OUT"/profilo_*.txt
cd "$SRC"

# ---- suites (DAMA_SOLVER_PROCESSI / A_PROCESSI as in the brief)
export DAMA_SOLVER_PROCESSI=4 DAMA_SOLVER_A_PROCESSI=2
run_suite() {  # name selection
  local b="$SCRATCH/b-$1"
  set +e
  ctest --test-dir "$b" -R "$2" --output-on-failure --output-junit "$OUT/ctest_$1.xml" -j4 > "$OUT/ctest_$1.log" 2>&1
  echo "ctest $1 rc=$?"
  set -e
  grep -E "Test +#|tests passed|ERRORE|risolti m=" "$OUT/ctest_$1.log" | head -60
  python3 solver/cluster_jobs/check_ctest.py "$OUT/ctest_$1.xml" || echo "check_ctest $1 FALLITO"
}
cmake -S "$C/solver" -B "$SCRATCH/b-cand" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > /dev/null
VERIFY_EXE="$V" sh "$C/solver/tools/build_ottimizzato.sh" "$SCRATCH/b-cand" cascadelake lto pgo > "$OUT/build_cand.log" 2>&1
run_suite cand '.*'
cmake -S "$C/solver" -B "$SCRATCH/b-zob" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" -DSOLVER_HASH_INCREMENTALE=ON > /dev/null
cmake --build "$SCRATCH/b-zob" > "$OUT/build_zob.log" 2>&1
run_suite zob '^(selftest|figli_generatore|grafi_.*|differenziale|robustezza|reali_V|lettori_.*|classifica_database|ablazione_A)$'
cp -r "$SCRATCH/b-cand/ablazione_report_default" "$OUT/ablazione_cand" 2>/dev/null || true
cp -r "$SCRATCH/b-zob/ablazione_report_default" "$OUT/ablazione_zob" 2>/dev/null || true
