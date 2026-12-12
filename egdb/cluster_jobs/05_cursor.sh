set -euo pipefail
cmake -S "$SRC/egdb" -B "$BUILD/cursor-offset" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_FLAGS=
cmake --build "$BUILD/cursor-offset" -j "$NCPUS" --target egdb_bench_native
# Reproduce the discarded output-pointer experiment outside production code.
EXP="$BUILD/cursor-experiment-src"
mkdir -p "$EXP"
cp -a "$SRC/core" "$SRC/egdb_raw" "$SRC/egdb" "$EXP/"
sed -i \
  -e 's/const std::uint32_t output_begin = next;/std::uint8_t* dest = out;/' \
  -e 's/out + (next - output_begin)/dest/g' \
  -e 's/out + (lo - output_begin)/dest + (lo - next)/g' \
  -e 's/        next = b;/        dest += b - next;\n        next = b;/' \
  "$EXP/egdb/src/cursor.cpp"
grep -q 'dest += b - next' "$EXP/egdb/src/cursor.cpp"
cmake -S "$EXP/egdb" -B "$BUILD/cursor-direct-repro" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_FLAGS=
cmake --build "$BUILD/cursor-direct-repro" -j "$NCPUS"
export DAMA_EGDB_FAST_DIFF_N=5000000 DAMA_EGDB_FAST_CURSOR_6=1
ctest --test-dir "$BUILD/cursor-direct-repro" -j1 --output-on-failure | tee "$OUT/ctest-cursor-direct.log"
for rep in 1 2 3; do
  if [ "$rep" = 2 ]; then names='direct control baseline'; else names='baseline control direct'; fi
  for name in $names; do
    case "$name" in
      baseline) exe="$BUILD/baseline-harness" ;;
      control) exe="$BUILD/cursor-offset/egdb_bench_native" ;;
      direct) exe="$BUILD/cursor-direct-repro/egdb_bench_native" ;;
    esac
    "$exe" --db "$DAMA_EGDB_DIR" --n 300000 --raw-n 100000 --cursor-n 30000000 --reps 5 --pieces 2-8 --workloads cursor > "$OUT/cursor-$name-$rep.tsv"
    "$exe" --db "$DAMA_EGDB_DIR" --n 1000000 --raw-n 20000 --reps 3 --pieces 2-8 --workloads random,search > "$OUT/lookup-$name-$rep.tsv"
  done
done
sha256sum "$SRC/egdb/src/"*.cpp "$SRC/egdb/src/internal.hpp" > "$OUT/source-sha256.txt"
