set -euo pipefail
export HOME="$BUILD/home"
mkdir -p "$HOME" "$BUILD/round1-src"
if [ ! -f "$BUILD/round1-src/FROZEN" ]; then
  cp -a "$SRC"/{solver,core,egdb_raw,egdb,verify,docs,ref,corpus} "$BUILD/round1-src/"
  touch "$BUILD/round1-src/FROZEN"
fi
cmake -S "$BUILD/round1-src/verify" -B "$BUILD/verify" -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build "$BUILD/verify" -j "$NCPUS"
cmake -S "$BUILD/round1-src/solver" -B "$BUILD/round1" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$BUILD/verify/dama_verify"
cmake --build "$BUILD/round1" -j "$NCPUS"
"$BUILD/round1/dama_solver" selftest
python3 -I -B solver/tests/test_contatori_benchmark.py --solver "$BUILD/round1/dama_solver" --verify "$BUILD/verify/dama_verify" --root "$SRC" > "$OUT/contatori.txt" 2>&1
python3 -I -B solver/tests/benchmark_ab.py --base "$BUILD/round1/dama_solver" --ripetizioni 3 --tsv "$OUT/baseline.tsv"
cmake -S "$BUILD/round1-src/solver" -B "$BUILD/round1-prof" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSOLVER_PROFILE=ON
cmake --build "$BUILD/round1-prof" -j "$NCPUS"
python3 -I -B solver/tests/benchmark_profilo.py --solver "$BUILD/round1-prof/dama_solver" --per-lavoro > "$OUT/profilo.txt" 2>&1
