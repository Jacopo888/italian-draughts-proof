# Run only after the wrapper/storage problem documented in round 2 is resolved.
set -euo pipefail
export HOME="$BUILD/home" DAMA_SOLVER_PROCESSI=4 DAMA_SOLVER_A_PROCESSI=2
selection='^(grafi_casuali|incrementali_grafi_casuali|invecchiamento_(grafi_casuali|reali)|periodica_(grafi_casuali|reali|ablazione))$'
set +e
ctest --test-dir "$BUILD/release-opt" -R "$selection" --output-on-failure --output-junit "$OUT/ctest.xml" -j4 > "$OUT/ctest.log" 2>&1
rc=$?
set -e
echo "ctest exit $rc"
tail -n 80 "$OUT/ctest.log"
cp "$BUILD/release-opt/Testing/Temporary/LastTest.log" "$OUT/LastTest.log" 2>/dev/null || true
python3 solver/cluster_jobs/check_ctest.py "$OUT/ctest.xml"
