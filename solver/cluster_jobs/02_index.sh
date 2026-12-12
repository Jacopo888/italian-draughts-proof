set -euo pipefail
export HOME="$BUILD/home"
mkdir -p "$BUILD/index-src"
cp -a "$SRC"/{solver,core,egdb_raw,egdb,docs} "$BUILD/index-src/"
cmake -S "$BUILD/index-src/solver" -B "$BUILD/index" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$BUILD/verify/dama_verify"
cmake --build "$BUILD/index" -j "$NCPUS"
"$BUILD/index/dama_solver" selftest
python3 -I -B solver/tests/test_contatori_benchmark.py --solver "$BUILD/index/dama_solver" --verify "$BUILD/verify/dama_verify" --root "$SRC" > "$OUT/contatori.txt" 2>&1
python3 -I -B solver/tests/benchmark_ab.py --base "$BUILD/round1/dama_solver" --nuovo "$BUILD/index/dama_solver" --ripetizioni 5 --tsv "$OUT/ab.tsv"
