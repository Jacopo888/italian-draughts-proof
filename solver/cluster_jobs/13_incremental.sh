set -euo pipefail
export HOME="$BUILD/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
cp "$(dirname "$BUILD")/pbs.out" "$OUT/previous_pbs.txt" 2>/dev/null || true
cp "$BUILD/final-opt/Testing/Temporary/LastTest.log.tmp" "$OUT/previous_tests.tmp" 2>/dev/null || true
tar -cf "$OUT/solver-source.tar" solver
mkdir -p "$BUILD/incremental-src"
cp -a "$SRC"/{solver,core,egdb_raw,egdb,docs,ref,corpus} "$BUILD/incremental-src/"
cmake -S "$BUILD/incremental-src/solver" -B "$BUILD/incremental-v2" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSOLVER_TT_CONTROL=OFF -DVERIFY_EXE="$BUILD/verify/dama_verify"
cmake --build "$BUILD/incremental-v2" -j "$NCPUS"
"$BUILD/incremental-v2/dama_solver" selftest "$SRC/egdb_raw/tests/data/vectors.tsv"
python3 -I -B solver/tests/test_contatori_benchmark.py --solver "$BUILD/incremental-v2/dama_solver" --verify "$BUILD/verify/dama_verify" --root "$SRC" > "$OUT/contatori.txt" 2>&1
printf '#!/bin/sh\ncmd=$1; shift\nexec "%s/incremental-v2/dama_solver" "$cmd" --stati-incrementali si "$@"\n' "$BUILD" > "$BUILD/incremental-new"
chmod +x "$BUILD/incremental-new"
python3 -I -B solver/tests/test_grafi.py --solver "$BUILD/incremental-new" --verify "$BUILD/verify/dama_verify" --root "$SRC" --insieme obbligatori > "$OUT/grafi.txt" 2>&1
python3 -I -B solver/tests/benchmark_varianti.py --variante "pure=$BUILD/incremental-v2/dama_solver" --variante "incremental=$BUILD/incremental-new" --lista solver/tests/benchmark_posizioni.txt --verify "$BUILD/verify/dama_verify" --ripetizioni 3 --json "$OUT/small.json" > "$OUT/small.txt"
python3 -I -B solver/tests/benchmark_varianti.py --variante "pure=$BUILD/incremental-v2/dama_solver" --variante "incremental=$BUILD/incremental-new" --lista solver/tests/benchmark_campagna.txt --verify "$BUILD/verify/dama_verify" --ripetizioni 3 --json "$OUT/campaign.json" > "$OUT/campaign.txt"
