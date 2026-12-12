set -euo pipefail
export HOME="$BUILD/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
tar -cf "$OUT/solver-source.tar" solver
mkdir -p "$BUILD/release-src"
cp -a "$SRC"/{solver,core,egdb_raw,egdb,docs,ref,corpus} "$BUILD/release-src/"
cmake -S "$BUILD/release-src/solver" -B "$BUILD/release" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSOLVER_TT_CONTROL=OFF -DVERIFY_EXE="$BUILD/verify/dama_verify"
cmake --build "$BUILD/release" -j "$NCPUS"
python3 -I -B solver/tests/test_contatori_benchmark.py --solver "$BUILD/release/dama_solver" --verify "$BUILD/verify/dama_verify" --root "$SRC" > "$OUT/contatori_portable.txt" 2>&1
cmake -S "$BUILD/release-src/solver" -B "$BUILD/release-opt" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSOLVER_TT_CONTROL=OFF -DVERIFY_EXE="$BUILD/verify/dama_verify" -DSOLVER_TEST_INCREMENTAL=ON -DSOLVER_TEST_MOBILITY=ON -DSOLVER_TEST_AGING=ON -DSOLVER_TEST_PERIODIC=ON
VERIFY_EXE="$BUILD/verify/dama_verify" sh "$BUILD/release-src/solver/tools/build_ottimizzato.sh" "$BUILD/release-opt" cascadelake lto pgo
python3 -I -B solver/tests/test_contatori_benchmark.py --solver "$BUILD/release-opt/dama_solver" --verify "$BUILD/verify/dama_verify" --root "$SRC" > "$OUT/contatori_opt.txt" 2>&1
python3 -I -B solver/tests/benchmark_ab.py --base "$BUILD/round1/dama_solver" --nuovo "$BUILD/release-opt/dama_solver" --ripetizioni 5 --tsv "$OUT/small.tsv"
python3 -I -B solver/tests/benchmark_ab.py --base "$BUILD/round1/dama_solver" --nuovo "$BUILD/release-opt/dama_solver" --lista solver/tests/benchmark_campagna.txt --ripetizioni 3 --tsv "$OUT/campaign.tsv"
cmake -S "$BUILD/release-src/solver" -B "$BUILD/release-prof" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSOLVER_PROFILE=ON -DSOLVER_TT_CONTROL=OFF
cmake --build "$BUILD/release-prof" -j "$NCPUS"
python3 -I -B solver/tests/benchmark_profilo.py --solver "$BUILD/release-prof/dama_solver" --per-lavoro > "$OUT/profile.txt" 2>&1
export DAMA_SOLVER_PROCESSI=4 DAMA_SOLVER_A_PROCESSI=2
# Default suite again on the final physical layout; complete the changed
# incremental option and the five targets unfinished in 36527. The other
# mobility/aging/periodic targets already passed there, with identical logic.
selection='^(selftest|grafi_.*|differenziale|robustezza|reali_V|classifica_database|lettori_.*|ablazione_A|contatori_benchmark|incrementali_.*|invecchiamento_(grafi_casuali|reali)|periodica_(grafi_casuali|reali|ablazione))$'
set +e
ctest --test-dir "$BUILD/release-opt" -R "$selection" --output-on-failure --output-junit "$OUT/ctest.xml" -j7 > "$OUT/ctest.log" 2>&1
rc=$?
set -e
echo "ctest exit $rc"
tail -n 80 "$OUT/ctest.log"
for report in "$BUILD/release-opt"/ablazione_report_*; do
  [ ! -d "$report" ] || cp -a "$report" "$OUT/"
done
python3 solver/cluster_jobs/check_ctest.py "$OUT/ctest.xml"
