set -euo pipefail
build_variant() {
  local name=$1 flags=$2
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
flags='-DEGDB_PREFETCH4=1 -DEGDB_BYTE_COLEX=1 -DEGDB_SMALL_COLEX=1'
build_variant combo "$flags"
build_variant combo_fused "$flags -DEGDB_FUSED_LAYOUT=1"
build_variant combo_pair "$flags -DEGDB_SCAN_PAIR=1"
build_variant combo_g16 "$flags -DEGDB_BATCH_GROUP=16"
build_variant combo_buckets "$flags -DEGDB_BUCKET_BITS=2"
for pieces in 2-8 8-8; do
  for rep in 1 2 3; do
    if [ "$rep" = 2 ]; then names='combo_buckets combo_g16 combo_pair combo_fused combo prefetch4 baseline'; else names='baseline prefetch4 combo combo_fused combo_pair combo_g16 combo_buckets'; fi
    for name in $names; do
      echo "$pieces $name $rep load $(cut -d' ' -f1-3 /proc/loadavg) $(date --iso-8601=seconds)"
      "$BUILD/$name/egdb_bench_native" --db "$DAMA_EGDB_DIR" --n 1000000 --raw-n 20000 --reps 3 --pieces "$pieces" --workloads random,search > "$OUT/$pieces-$name-$rep.tsv"
    done
  done
done
