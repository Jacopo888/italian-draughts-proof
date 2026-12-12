set -euo pipefail
export HOME="$BUILD/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$BUILD/frames-src"
cp -a "$SRC"/{solver,core,egdb_raw,egdb,docs,ref,corpus} "$BUILD/frames-src/"
cmake -S "$BUILD/frames-src/solver" -B "$BUILD/frames" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$BUILD/verify/dama_verify"
cmake --build "$BUILD/frames" -j "$NCPUS"
"$BUILD/frames/dama_solver" selftest
for variant in incremental mobility; do
  if [ "$variant" = incremental ]; then opt='--stati-incrementali si'; else opt='--iniz mobilita'; fi
  printf '#!/bin/sh\ncmd=$1; shift\nexec "%s/frames/dama_solver" "$cmd" %s "$@"\n' "$BUILD" "$opt" > "$BUILD/frames-$variant"
  chmod +x "$BUILD/frames-$variant"
  python3 -I -B solver/tests/test_grafi.py --solver "$BUILD/frames-$variant" --verify "$BUILD/verify/dama_verify" --root "$SRC" --insieme obbligatori > "$OUT/grafi_$variant.txt" 2>&1
done
python3 -I -B solver/tests/test_contatori_benchmark.py --solver "$BUILD/frames/dama_solver" --verify "$BUILD/verify/dama_verify" --root "$SRC" > "$OUT/contatori.txt" 2>&1
for depth in 0 1; do
  printf '#!/bin/sh\ncmd=$1; shift\nexec "%s/frames/dama_solver" "$cmd" --cache-profondita %s "$@"\n' "$BUILD" "$depth" > "$BUILD/depth$depth"
  chmod +x "$BUILD/depth$depth"
done
python3 -I -B solver/tests/benchmark_ab.py --base "$BUILD/db/dama_solver" --nuovo "$BUILD/depth0" --ripetizioni 5 --tsv "$OUT/loop.tsv"
python3 -I -B solver/tests/benchmark_ab.py --base "$BUILD/depth0" --nuovo "$BUILD/frames/dama_solver" --ripetizioni 5 --tsv "$OUT/cache2.tsv"
python3 -I -B solver/tests/benchmark_ab.py --base "$BUILD/depth1" --nuovo "$BUILD/frames/dama_solver" --ripetizioni 3 --tsv "$OUT/cache1.tsv"
cmake -S "$BUILD/frames-src/solver" -B "$BUILD/simd" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSOLVER_TT_SIMD=ON
cmake --build "$BUILD/simd" -j "$NCPUS"
"$BUILD/simd/dama_solver" selftest
python3 -I -B solver/tests/test_contatori_benchmark.py --solver "$BUILD/simd/dama_solver" --verify "$BUILD/verify/dama_verify" --root "$SRC" > "$OUT/contatori_simd.txt" 2>&1
python3 -I -B solver/tests/benchmark_ab.py --base "$BUILD/frames/dama_solver" --nuovo "$BUILD/simd/dama_solver" --ripetizioni 3 --tsv "$OUT/simd.tsv"
VERIFY_EXE="$BUILD/verify/dama_verify" sh "$BUILD/frames-src/solver/tools/build_ottimizzato.sh" "$BUILD/native" cascadelake lto
VERIFY_EXE="$BUILD/verify/dama_verify" sh "$BUILD/frames-src/solver/tools/build_ottimizzato.sh" "$BUILD/pgo" cascadelake lto pgo
for variant in native pgo; do
  "$BUILD/$variant/dama_solver" selftest
  python3 -I -B solver/tests/test_contatori_benchmark.py --solver "$BUILD/$variant/dama_solver" --verify "$BUILD/verify/dama_verify" --root "$SRC" > "$OUT/contatori_$variant.txt" 2>&1
  python3 -I -B solver/tests/benchmark_ab.py --base "$BUILD/frames/dama_solver" --nuovo "$BUILD/$variant/dama_solver" --ripetizioni 3 --tsv "$OUT/$variant.tsv"
done
for variant in incremental mobility; do
  if [ "$variant" = incremental ]; then opt='--stati-incrementali si'; else opt='--iniz mobilita'; fi
  printf '#!/bin/sh\ncmd=$1; shift\nexec "%s/frames/dama_solver" "$cmd" %s "$@"\n' "$BUILD" "$opt" > "$BUILD/frames-$variant"
  chmod +x "$BUILD/frames-$variant"
done
python3 -I -B solver/tests/benchmark_varianti.py --variante "default=$BUILD/frames/dama_solver" --variante "incremental=$BUILD/frames-incremental" --variante "mobility=$BUILD/frames-mobility" --lista solver/tests/benchmark_posizioni.txt --verify "$BUILD/verify/dama_verify" --ripetizioni 3 --json "$OUT/algorithm.json" > "$OUT/algorithm.txt"
python3 -I -B solver/tests/benchmark_varianti.py --variante "round1=$BUILD/round1/dama_solver" --variante "default=$BUILD/frames/dama_solver" --variante "incremental=$BUILD/frames-incremental" --variante "mobility=$BUILD/frames-mobility" --lista solver/tests/benchmark_campagna.txt --verify "$BUILD/verify/dama_verify" --ripetizioni 3 --json "$OUT/campaign.json" > "$OUT/campaign.txt"
