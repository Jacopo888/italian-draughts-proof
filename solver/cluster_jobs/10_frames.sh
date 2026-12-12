set -euo pipefail
export HOME="$BUILD/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
tar -cf "$OUT/solver-source.tar" solver
mkdir -p "$BUILD/frames-final-src"
cp -a "$SRC"/{solver,core,egdb_raw,egdb,docs,ref,corpus} "$BUILD/frames-final-src/"
cmake -S "$BUILD/frames-final-src/solver" -B "$BUILD/frames-final" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$BUILD/verify/dama_verify"
cmake --build "$BUILD/frames-final" -j "$NCPUS"
"$BUILD/frames-final/dama_solver" selftest "$SRC/egdb_raw/tests/data/vectors.tsv"
python3 -I -B solver/tests/test_contatori_benchmark.py --solver "$BUILD/frames-final/dama_solver" --verify "$BUILD/verify/dama_verify" --root "$SRC" > "$OUT/contatori.txt" 2>&1
python3 -I -B solver/tests/benchmark_ab.py --base "$BUILD/final/dama_solver" --nuovo "$BUILD/frames-final/dama_solver" --ripetizioni 5 --tsv "$OUT/ab.tsv"
python3 -I -B solver/tests/benchmark_ab.py --base "$BUILD/final/dama_solver" --nuovo "$BUILD/frames-final/dama_solver" --lista solver/tests/benchmark_campagna.txt --ripetizioni 3 --tsv "$OUT/campaign.tsv"
