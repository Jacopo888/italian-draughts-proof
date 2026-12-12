set -euo pipefail
# Run only after 03_final.sh has built and tested the final candidate.
lscpu > "$OUT/lscpu.txt"
grep Cpus_allowed_list /proc/self/status > "$OUT/affinity.txt"
# Establish a resident data set without dropping any system caches.
cat "$DAMA_EGDB_DIR/"*.cpr1 > /dev/null
sha256sum "$BUILD/final/libegdb_native.a" > "$OUT/native-before.txt"
cmake -S "$SRC/egdb" -B "$BUILD/portable-byte-bench" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_FLAGS=-DEGDB_BYTE_COLEX=1
cmake --build "$BUILD/portable-byte-bench" -j8 --target egdb_bench
cmake -S "$SRC/egdb" -B "$BUILD/final" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_FLAGS=
cmake --build "$BUILD/final" -j8
sha256sum "$BUILD/final/libegdb_native.a" > "$OUT/native-after.txt"
export DAMA_EGDB_FAST_DIFF_N=5000000 DAMA_EGDB_FAST_CURSOR_6=1
ctest --test-dir "$BUILD/final" -j8 --output-on-failure | tee "$OUT/ctest-final.log"
BASE="$BUILD/frozen-20261113"
g++ -O3 -DNDEBUG -std=c++20 -Wall -Wextra -Wpedantic \
  -I "$BASE/egdb/include" -I "$BASE/egdb/src" -I "$BASE/core/include" \
  -I "$BASE/egdb_raw/include" -I "$BASE/egdb_raw/src" \
  "$SRC/egdb/tool/egdb_bench.cpp" "$BUILD/baseline/libegdb.a" \
  "$BUILD/baseline/egdb_raw/libegdb_raw.a" "$BUILD/baseline/libegdb_core_lib.a" \
  -pthread -o "$BUILD/baseline-portable-harness"
for rep in 1 2 3; do
  if [ "$rep" = 2 ]; then names='final portable-byte1 baseline'; else names='baseline portable-byte1 final'; fi
  for name in $names; do
    case "$name" in
      baseline) exe="$BUILD/baseline-portable-harness" ;;
      final) exe="$BUILD/final/egdb_bench" ;;
      *) exe="$BUILD/portable-byte-bench/egdb_bench" ;;
    esac
    "$exe" --db "$DAMA_EGDB_DIR" --n 1000000 --raw-n 20000 --reps 3 --pieces 2-8 --workloads random,search > "$OUT/portable-$name-$rep.tsv"
  done
done
for rep in 1 2 3; do
  if [ "$rep" = 2 ]; then names='final baseline'; else names='baseline final'; fi
  for name in $names; do
    exe="$BUILD/$name/egdb_bench_native"
    [ "$name" != baseline ] || exe="$BUILD/baseline-harness"
    "$exe" --db "$DAMA_EGDB_DIR" --n 8000000 --raw-n 20000 --reps 5 --pieces 2-8 --threads 28 --workloads parallel > "$OUT/threads-$name-$rep.tsv"
  done
done
sha256sum "$SRC/egdb/src/"*.cpp "$SRC/egdb/src/internal.hpp" > "$OUT/final-sha256.txt"
# Separate executables: each worker opens its own anonymous tables, while
# sharing the file page cache. Startup and raw reference samples are included
# in the envelope, so this is not a measurement of pure batch throughput.
for rep in 1 2 3; do
  if [ "$rep" = 2 ]; then names='final baseline'; else names='baseline final'; fi
  for name in $names; do
    exe="$BUILD/$name/egdb_bench_native"
    [ "$name" != baseline ] || exe="$BUILD/baseline-harness"
    begin=$(date +%s%N)
    pids=()
    for worker in $(seq 1 28); do
      if [ -x /usr/bin/time ]; then
        /usr/bin/time -v -o "$OUT/rss-$name-$rep-$worker.txt" "$exe" --db "$DAMA_EGDB_DIR" --n 500000 --raw-n 20000 --reps 7 --pieces 2-8 --seed "$((20261113 + worker))" --workloads random,search > "$OUT/process-$name-$rep-$worker.tsv" &
      else
        "$exe" --db "$DAMA_EGDB_DIR" --n 500000 --raw-n 20000 --reps 7 --pieces 2-8 --seed "$((20261113 + worker))" --workloads random,search > "$OUT/process-$name-$rep-$worker.tsv" &
      fi
      pids+=("$!")
    done
    failed=0
    for pid in "${pids[@]}"; do wait "$pid" || failed=1; done
    end=$(date +%s%N)
    echo "processes $name $rep elapsed_ns $((end - begin))" | tee -a "$OUT/envelope.txt"
    [ "$failed" = 0 ] || exit 1
  done
done
for rep in 1 2 3; do
  if [ "$rep" = 2 ]; then names='final baseline'; else names='baseline final'; fi
  for name in $names; do
    exe="$BUILD/$name/egdb_bench_native"
    [ "$name" != baseline ] || exe="$BUILD/baseline-harness"
    "$exe" --db "$DAMA_EGDB_DIR" --n 300000 --raw-n 400000 --reps 1 --pieces 2-8 --prebuild 28 --workloads random,search > "$OUT/prebuild-$name-$rep.tsv"
  done
done
