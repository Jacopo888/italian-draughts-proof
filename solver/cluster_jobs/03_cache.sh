set -euo pipefail
export HOME="$BUILD/home"
mkdir -p "$BUILD/cache-src"
cp -a "$SRC"/{solver,core,egdb_raw,egdb,docs} "$BUILD/cache-src/"
cmake -S "$BUILD/cache-src/solver" -B "$BUILD/cache" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$BUILD/verify/dama_verify"
cmake --build "$BUILD/cache" -j "$NCPUS"
"$BUILD/cache/dama_solver" selftest
python3 -I -B solver/tests/test_contatori_benchmark.py --solver "$BUILD/cache/dama_solver" --verify "$BUILD/verify/dama_verify" --root "$SRC" > "$OUT/contatori.txt" 2>&1
python3 -I -B solver/tests/benchmark_ab.py --base "$BUILD/index/dama_solver" --nuovo "$BUILD/cache/dama_solver" --ripetizioni 5 --tsv "$OUT/ab.tsv"
python3 -I -B solver/tests/benchmark_ab.py --base "$BUILD/round1/dama_solver" --nuovo "$BUILD/cache/dama_solver" --lista solver/tests/benchmark_campagna.txt --ripetizioni 3 --tsv "$OUT/campagna.tsv"
