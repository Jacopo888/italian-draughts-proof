set -euo pipefail
export HOME="$BUILD/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
tar -cf "$OUT/solver-source.tar" solver
mkdir -p "$BUILD/final-src"
cp -a "$SRC"/{solver,core,egdb_raw,egdb,docs,ref,corpus} "$BUILD/final-src/"
cmake -S "$BUILD/final-src/solver" -B "$BUILD/final" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$BUILD/verify/dama_verify"
cmake --build "$BUILD/final" -j "$NCPUS"
"$BUILD/final/dama_solver" selftest "$SRC/egdb_raw/tests/data/vectors.tsv"
python3 -I -B solver/tests/test_contatori_benchmark.py --solver "$BUILD/final/dama_solver" --verify "$BUILD/verify/dama_verify" --root "$SRC" > "$OUT/contatori_portable.txt" 2>&1
cmake -S "$BUILD/final-src/solver" -B "$BUILD/final-opt" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$BUILD/verify/dama_verify" -DSOLVER_TEST_INCREMENTAL=ON -DSOLVER_TEST_MOBILITY=ON -DSOLVER_TEST_AGING=ON -DSOLVER_TEST_PERIODIC=ON
VERIFY_EXE="$BUILD/verify/dama_verify" sh "$BUILD/final-src/solver/tools/build_ottimizzato.sh" "$BUILD/final-opt" cascadelake lto pgo
python3 -I -B solver/tests/test_contatori_benchmark.py --solver "$BUILD/final-opt/dama_solver" --verify "$BUILD/verify/dama_verify" --root "$SRC" > "$OUT/contatori_opt.txt" 2>&1
python3 -I -B solver/tests/benchmark_ab.py --base "$BUILD/round1/dama_solver" --nuovo "$BUILD/final/dama_solver" --ripetizioni 5 --tsv "$OUT/portable.tsv"
python3 -I -B solver/tests/benchmark_ab.py --base "$BUILD/round1/dama_solver" --nuovo "$BUILD/final-opt/dama_solver" --ripetizioni 5 --tsv "$OUT/optimized.tsv"
python3 -I -B solver/tests/benchmark_ab.py --base "$BUILD/round1/dama_solver" --nuovo "$BUILD/final-opt/dama_solver" --lista solver/tests/benchmark_campagna.txt --ripetizioni 3 --tsv "$OUT/campaign.tsv"
cmake -S "$BUILD/final-src/solver" -B "$BUILD/final-prof" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSOLVER_PROFILE=ON
cmake --build "$BUILD/final-prof" -j "$NCPUS"
python3 -I -B solver/tests/benchmark_profilo.py --solver "$BUILD/final-prof/dama_solver" --per-lavoro > "$OUT/profile.txt" 2>&1
python3 -I -B solver/tests/benchmark_apertura.py --solver "$BUILD/final-opt/dama_solver" --verify "$BUILD/verify/dama_verify" --json "$OUT/opening.json" > "$OUT/opening.txt"
python3 -I -B solver/tests/worker_load.py --solver "$BUILD/round1/dama_solver" --verify "$BUILD/verify/dama_verify" --workers 28 --out "$OUT/workers-round1"
python3 -I -B solver/tests/worker_load.py --solver "$BUILD/final-opt/dama_solver" --verify "$BUILD/verify/dama_verify" --workers 28 --out "$OUT/workers-final"
export DAMA_SOLVER_PROCESSI=4 DAMA_SOLVER_A_PROCESSI=2
set +e
ctest --test-dir "$BUILD/final-opt" --output-on-failure --output-junit "$OUT/ctest.xml" -j7 > "$OUT/ctest.log" 2>&1
rc=$?
set -e
echo "ctest exit $rc"
cat "$OUT/ctest.log"
for report in "$BUILD/final-opt"/ablazione_report_*; do
  [ ! -d "$report" ] || cp -a "$report" "$OUT/"
done
python3 solver/cluster_jobs/check_ctest.py "$OUT/ctest.xml"
