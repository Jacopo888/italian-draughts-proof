set -euo pipefail
sha256sum "$BUILD/frozen-20261113/egdb/src/"*.cpp "$BUILD/frozen-20261113/egdb/src/internal.hpp" > "$OUT/frozen-sha256.txt"
lscpu > "$OUT/lscpu.txt"
cat /sys/kernel/mm/transparent_hugepage/enabled > "$OUT/thp.txt"
build_variant() {
  local name=$1 flags=$2
  # Reset every switch explicitly: future default changes must not silently
  # turn this individual experiment into a combination of optimisations.
  local all='EGDB_LINE_META=1 EGDB_BYTE_COLEX=0 EGDB_SMALL_COLEX=0 EGDB_PREFETCH4=0 EGDB_BATCH_GROUP=32 EGDB_FUSED_LAYOUT=0 EGDB_BUCKET_BITS=1 EGDB_SCAN_PAIR=0'
  for flag in $flags; do
    local key=${flag#-D}; key=${key%%=*}
    local clean='' item
    for item in $all; do [[ $item == "$key="* ]] || clean="$clean $item"; done
    all="$clean ${flag#-D}"
  done
  flags=''
  for flag in $all; do flags="$flags -D$flag"; done
  cmake -S "$SRC/egdb" -B "$BUILD/$name" -G Ninja -DCMAKE_BUILD_TYPE=Release "-DCMAKE_CXX_FLAGS=$flags" > "$OUT/build-$name.log"
  cmake --build "$BUILD/$name" -j "$NCPUS" --target egdb_bench_native egdb_unit_tests_native egdb_raw_synthetic_writer >> "$OUT/build-$name.log" 2>&1
  ctest --test-dir "$BUILD/$name" -R '^unit_native$' --output-on-failure > "$OUT/unit-$name.log"
}
build_variant meta '-DEGDB_LINE_META=1'
build_variant control '-DEGDB_LINE_META=0'
build_variant bytes '-DEGDB_BYTE_COLEX=1'
build_variant small '-DEGDB_SMALL_COLEX=1'
build_variant prefetch4 '-DEGDB_PREFETCH4=1'
build_variant group8 '-DEGDB_BATCH_GROUP=8'
build_variant fused '-DEGDB_FUSED_LAYOUT=1'
build_variant buckets2 '-DEGDB_BUCKET_BITS=2'
for rep in 1 2 3; do
  if [ "$rep" = 2 ]; then names='buckets2 fused group8 prefetch4 small bytes meta control baseline'; else names='baseline control meta bytes small prefetch4 group8 fused buckets2'; fi
  for name in $names; do
    echo "$name $rep load $(cut -d' ' -f1-3 /proc/loadavg) $(date --iso-8601=seconds)"
    "$BUILD/$name/egdb_bench_native" --db "$DAMA_EGDB_DIR" --n 1000000 --raw-n 20000 --reps 3 --pieces 2-8 --workloads random,search > "$OUT/$name-$rep.tsv"
  done
done
