# Complete correctness net after the review fixes. SOL_FULLDB=1, label apri2.
set -euo pipefail
export CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
FULL=${DAMA_EGDB_FULL:?}; DB28=$DAMA_EGDB_DIR
failed=0
mkdir -p "$SCRATCH/correzioni"
tar -xzf egdb/cluster_jobs/apri2_correzioni.tar.gz -C "$SCRATCH/correzioni"
run() {
  local name=$1; shift
  if "$@" > "$OUT/$name.log" 2>&1; then echo "ESITO $name OK";
  else echo "ESITO $name FALLITO"; tail -40 "$OUT/$name.log"; failed=1; fi
}
{
for component in egdb_raw egdb verify; do
  cmake -S "$SCRATCH/correzioni/$component" -B "$SCRATCH/$component" -G Ninja -DCMAKE_BUILD_TYPE=Release
  cmake --build "$SCRATCH/$component"
done
} > "$OUT/build.log" 2>&1 || { tail -60 "$OUT/build.log"; exit 1; }
if grep -n 'warning:' "$OUT/build.log"; then failed=1; fi
mkdir -p "$BUILD/apri2-fix"
cp "$SCRATCH/egdb/egdb_apertura" "$SCRATCH/egdb/egdb_bench_native" "$SCRATCH/egdb_raw/egdb_tool" "$BUILD/apri2-fix/"
cp -r /work/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/scan/rapporti "$SCRATCH/rapporti"
export DAMA_SCAN_REPORTS="$SCRATCH/rapporti" DAMA_SCAN_TEST_THREADS="$NCPUS"
export DAMA_EGDB_LAZY_EXH=5 DAMA_EGDB_LAZY_THREADS="$NCPUS"
for level in 28 full; do
  export DAMA_EGDB_DIR="$DB28"; [ "$level" = 28 ] || export DAMA_EGDB_DIR="$FULL"
  run "raw_$level" ctest --test-dir "$SCRATCH/egdb_raw" -j 2 --output-on-failure
  run "egdb_$level" ctest --test-dir "$SCRATCH/egdb" -j 2 --output-on-failure
  run "image_$level" env DAMA_EGDB_INDEX_IMAGE="$SCRATCH/image_$level" ctest --test-dir "$SCRATCH/egdb" -j 2 --output-on-failure
  run "verify_$level" ctest --test-dir "$SCRATCH/verify" -j 2 --output-on-failure
  run "verifica_base_$level" "$BUILD/apri2-base/egdb_tool" verifica "$DAMA_EGDB_DIR"
  run "verifica_new_$level" "$SCRATCH/egdb_raw/egdb_tool" verifica "$DAMA_EGDB_DIR"
  run "verifica_diff_$level" diff "$OUT/verifica_base_$level.log" "$OUT/verifica_new_$level.log"
done
for image in without built mapped; do
  args=(); [ "$image" = without ] || args=(DAMA_EGDB_INDEX_IMAGE="$SCRATCH/full_extra")
  run "full_$image" env DAMA_EGDB_DIR="$FULL" "${args[@]}" "$SCRATCH/egdb/egdb_db_tests_native" full
done
# Sanitizers: synthetic unit tests include first-use races, load_all and failures.
for san in address,undefined thread; do
  dir="$SCRATCH/san_${san//,/}"
  {
    cmake -S egdb_raw -B "$dir" -G Ninja -DCMAKE_BUILD_TYPE=RelWithDebInfo \
      -DCMAKE_CXX_FLAGS="-fsanitize=$san -fno-omit-frame-pointer" -DCMAKE_EXE_LINKER_FLAGS="-fsanitize=$san"
    cmake --build "$dir" --target egdb_unit_tests
  } > "$OUT/build_san_${san//,/}.log" 2>&1 || { echo "SANITIZER $san build failed"; continue; }
  run "san_${san//,/}" env ASAN_OPTIONS=detect_leaks=1 TSAN_OPTIONS=halt_on_error=1 "$dir/egdb_unit_tests" "$SRC/egdb_raw/tests/data" "$dir/unit_work"
done
echo "carico finale $(cut -d' ' -f1-3 /proc/loadavg)"
echo "fallimenti $failed"
