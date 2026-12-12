set -euo pipefail
export HOME="$BUILD/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
tar -cf "$OUT/solver-source.tar" solver
mkdir -p "$BUILD/control-src"
cp -a "$SRC"/{solver,core,egdb_raw,egdb,docs,ref,corpus} "$BUILD/control-src/"
for variant in scan control; do
  if [ "$variant" = control ]; then control=ON; else control=OFF; fi
  cmake -S "$BUILD/control-src/solver" -B "$BUILD/$variant" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSOLVER_TT_CONTROL=$control -DVERIFY_EXE="$BUILD/verify/dama_verify"
  cmake --build "$BUILD/$variant" -j "$NCPUS"
  "$BUILD/$variant/dama_solver" selftest "$SRC/egdb_raw/tests/data/vectors.tsv"
  python3 -I -B solver/tests/test_contatori_benchmark.py --solver "$BUILD/$variant/dama_solver" --verify "$BUILD/verify/dama_verify" --root "$SRC" > "$OUT/contatori_$variant.txt" 2>&1
done
printf '#!/bin/sh\ncmd=$1; shift\nexec "%s/control/dama_solver" "$cmd" --cache-profondita 2 "$@"\n' "$BUILD" > "$BUILD/control-cache2"
chmod +x "$BUILD/control-cache2"
python3 -I -B solver/tests/test_contatori_benchmark.py --solver "$BUILD/control-cache2" --verify "$BUILD/verify/dama_verify" --root "$SRC" > "$OUT/contatori_cache2.txt" 2>&1
python3 -I -B solver/tests/benchmark_ab.py --base "$BUILD/final/dama_solver" --nuovo "$BUILD/scan/dama_solver" --ripetizioni 5 --tsv "$OUT/frames.tsv"
python3 -I -B solver/tests/benchmark_ab.py --base "$BUILD/scan/dama_solver" --nuovo "$BUILD/control/dama_solver" --ripetizioni 5 --tsv "$OUT/control.tsv"
python3 -I -B solver/tests/benchmark_ab.py --base "$BUILD/scan/dama_solver" --nuovo "$BUILD/control/dama_solver" --lista solver/tests/benchmark_campagna.txt --ripetizioni 3 --tsv "$OUT/campaign.tsv"
