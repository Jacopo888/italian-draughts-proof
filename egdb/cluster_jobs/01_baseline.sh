set -euo pipefail
BASE="$BUILD/frozen-20261113"
if [ ! -d "$BASE" ]; then
  mkdir -p "$BASE"
  cp -a "$SRC/core" "$SRC/egdb_raw" "$SRC/egdb" "$BASE/"
  if [ -f "$SRC/egdb/cluster_jobs/baseline.tar.gz" ]; then
    tar -xzf "$SRC/egdb/cluster_jobs/baseline.tar.gz" -C "$BASE"
  fi
fi
cmake -S "$BASE/egdb" -B "$BUILD/baseline" -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build "$BUILD/baseline" -j "$NCPUS"
ctest --test-dir "$BUILD/baseline" -j1 --output-on-failure | tee "$OUT/ctest-baseline.log"
for rep in 1 2 3; do
  "$BUILD/baseline/egdb_bench_native" --db "$DAMA_EGDB_DIR" --n 1000000 --raw-n 1000000 --reps 3 --pieces 2-8 --workloads random,search > "$OUT/baseline-$rep.tsv"
done
"$BUILD/baseline/egdb_bench_native" --db "$DAMA_EGDB_DIR" --n 1000000 --raw-n 100000 --cursor-n 3000000 --reps 3 --pieces 2-8 --workloads breakdown,cursor,scan > "$OUT/baseline-other.tsv"
