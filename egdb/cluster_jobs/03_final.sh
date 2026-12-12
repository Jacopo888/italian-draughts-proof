set -euo pipefail
cmake -S "$SRC/egdb" -B "$BUILD/final" -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build "$BUILD/final" -j "$NCPUS"
export DAMA_EGDB_FAST_DIFF_N=5000000 DAMA_EGDB_FAST_CURSOR_6=1
ctest --test-dir "$BUILD/final" -j1 --output-on-failure | tee "$OUT/ctest-final.log"
# Identical updated measurement harness, linked to the unchanged frozen reader.
BASE="$BUILD/frozen-20261113"
g++ -O3 -DNDEBUG -std=c++20 -march=native -Wall -Wextra -Wpedantic \
  -I "$BASE/egdb/include" -I "$BASE/egdb/src" -I "$BASE/core/include" \
  -I "$BASE/egdb_raw/include" -I "$BASE/egdb_raw/src" \
  "$SRC/egdb/tool/egdb_bench.cpp" "$BUILD/baseline/libegdb_native.a" \
  "$BUILD/baseline/egdb_raw/libegdb_raw.a" "$BUILD/baseline/libegdb_core_lib.a" \
  -pthread -o "$BUILD/baseline-harness"
for rep in 1 2 3 4 5; do
  if [ "$((rep % 2))" = 0 ]; then names='final baseline'; else names='baseline final'; fi
  for name in $names; do
    exe="$BUILD/final/egdb_bench_native"
    [ "$name" != baseline ] || exe="$BUILD/baseline-harness"
    "$exe" --db "$DAMA_EGDB_DIR" --n 1000000 --raw-n 2000000 --reps 3 --pieces 2-8 --workloads random,search > "$OUT/$name-$rep.tsv"
  done
done
for rep in 1 2 3; do
  if [ "$rep" = 2 ]; then names='final baseline'; else names='baseline final'; fi
  for name in $names; do
    exe="$BUILD/final/egdb_bench_native"
    [ "$name" != baseline ] || exe="$BUILD/baseline-harness"
    "$exe" --db "$DAMA_EGDB_DIR" --n 1000000 --raw-n 2000000 --reps 3 --pieces 8-8 --workloads random,search > "$OUT/eight-$name-$rep.tsv"
  done
done
for name in baseline final baseline final; do
  exe="$BUILD/final/egdb_bench_native"
  [ "$name" != baseline ] || exe="$BUILD/baseline-harness"
  stamp=$(date +%s)
  "$exe" --db "$DAMA_EGDB_DIR" --n 300000 --raw-n 400000 --cursor-n 3000000 --reps 3 --pieces 2-8 --workloads breakdown,cursor,scan > "$OUT/other-$name-$stamp.tsv"
done
"$BUILD/final/egdb_bench_native_stats" --db "$DAMA_EGDB_DIR" --n 1000000 --raw-n 20000 --reps 3 --pieces 2-8 --workloads random,search > "$OUT/stats.tsv"
"$BUILD/final/egdb_bench_native" --db "$DAMA_EGDB_DIR" --n 300000 --raw-n 400000 --reps 3 --pieces 2-8 --prebuild 2 --workloads random,search > "$OUT/prebuild.tsv"
sha256sum "$SRC/egdb/src/"*.cpp "$SRC/egdb/src/internal.hpp" > "$OUT/final-sha256.txt"
