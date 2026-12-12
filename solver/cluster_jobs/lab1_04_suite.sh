# Laboratory 1, job 4 (label lab1): the whole solver suite on the lab1 sources
# (Release build on $SCRATCH, options off: every default test, including
# contatori_benchmark), plus the behavioural suite again with the options
# recommended for the pilot (CMake SOLVER_TEST_LAB1_OPZIONI: tests lab1_*).
# DAMA_SOLVER_PROCESSI=4, DAMA_SOLVER_A_PROCESSI=2, ctest -j4 as in round 3.
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME"
V="$BUILD/bin/dama_verify"
OPZ=${LAB1_OPZ:-"--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4"}
SEL=${LAB1_SEL:-.*}
export DAMA_SOLVER_PROCESSI=4 DAMA_SOLVER_A_PROCESSI=2
b="$SCRATCH/b-suite"
cmake -S solver -B "$b" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" -DSOLVER_TEST_LAB1_OPZIONI="$OPZ" > "$OUT/cmake.log" 2>&1
cmake --build "$b" > "$OUT/build.log" 2>&1
ctest --test-dir "$b" -N | tail -3
set +e
ctest --test-dir "$b" --output-on-failure -R "$SEL" --output-junit "$OUT/ctest.xml" -j4 > "$OUT/ctest.log" 2>&1
echo "ctest rc=$?"
set -e
grep -E "Test +#|tests passed|risolti m=|k=5" "$OUT/ctest.log" | head -80
cp -r "$b/ablazione_report_default" "$OUT/ablazione_default" 2>/dev/null || true
cp -r "$b/ablazione_report_lab1" "$OUT/ablazione_lab1" 2>/dev/null || true
python3 solver/cluster_jobs/check_ctest.py "$OUT/ctest.xml" || echo "check_ctest FALLITO"
