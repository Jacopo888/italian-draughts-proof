set -euo pipefail
if [ -e "$BUILD/baseline-src/core/src/movegen.cpp" ]; then
  echo 'Baseline already frozen; refusing to overwrite'
else
  mkdir -p "$BUILD/baseline-src"
  if [ -f "$SRC/core/baseline-core2.tar" ]; then
    tar -xf "$SRC/core/baseline-core2.tar" -C "$BUILD/baseline-src"
  else
    cp -a "$SRC/core" "$BUILD/baseline-src/core"
  fi
  sha256sum "$BUILD/baseline-src/core/src/movegen.cpp" > "$BUILD/baseline.sha256"
fi
cat "$BUILD/baseline.sha256"
for isa in native portable; do
  flag=OFF; [ "$isa" = portable ] || flag=ON
  cmake -S "$BUILD/baseline-src/core" -B "$BUILD/baseline-$isa" -G Ninja -DCMAKE_BUILD_TYPE=Release -DDAMA_NATIVE=$flag
  cmake --build "$BUILD/baseline-$isa" -j "$NCPUS"
  ctest --test-dir "$BUILD/baseline-$isa" --output-on-failure
done
CPU=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
taskset -c "$CPU" "$BUILD/baseline-native/core_bench" --repeats 5 --rounds 2048 > "$OUT/baseline.tsv"
objdump -d -C -Mintel "$BUILD/baseline-native/CMakeFiles/damacore.dir/src/movegen.cpp.o" > "$OUT/baseline.asm"
nm -S -C --size-sort "$BUILD/baseline-native/CMakeFiles/damacore.dir/src/movegen.cpp.o" > "$OUT/baseline.symbols"
