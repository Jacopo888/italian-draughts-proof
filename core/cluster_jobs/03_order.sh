set -euo pipefail
CPU=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
for isa in native portable; do
  flag=OFF; march=''; [ "$isa" = portable ] || { flag=ON; march=-march=native; }
  g++ -O3 -DNDEBUG $march -std=c++20 -DDAMA_SOLVER_OLD=1 -I"$BUILD/baseline-src/core/include" -Icore/include core/tests/solver_benchmark.cpp "$BUILD/baseline-$isa/libdamacore.a" -o "$BUILD/baseline-$isa/solver_bench"
  cmake -S core -B "$BUILD/order-$isa" -G Ninja -DCMAKE_BUILD_TYPE=Release -DDAMA_NATIVE=$flag -DDAMA_ORDER_PDEP=OFF -DDAMA_BASE_SOURCE="$BUILD/baseline-src/core"
  cmake --build "$BUILD/order-$isa" -j "$NCPUS"
  taskset -c "$CPU" python3 core/tests/measure_solver.py "$BUILD/order-$isa/solver_bench" "$OUT/branch-$isa" "$BUILD/baseline-$isa/solver_bench"
done
cmake -S core -B "$BUILD/order-pdep" -G Ninja -DCMAKE_BUILD_TYPE=Release -DDAMA_NATIVE=ON -DDAMA_ORDER_PDEP=ON -DDAMA_BASE_SOURCE="$BUILD/baseline-src/core"
cmake --build "$BUILD/order-pdep" -j "$NCPUS"
"$BUILD/order-pdep/solver_diff" 10000000 > "$OUT/pdep-diff.txt"
taskset -c "$CPU" python3 core/tests/measure_solver.py "$BUILD/order-pdep/solver_bench" "$OUT/pdep-native" "$BUILD/baseline-native/solver_bench"
taskset -c "$CPU" python3 core/tests/measure.py --old "$BUILD/baseline-native/core_bench" --new "$BUILD/order-pdep/core_bench" --pairs 7 --rounds 4096 --out "$OUT/core-native"
for variant in native pdep; do
  objdump -d -C -Mintel "$BUILD/order-$variant/CMakeFiles/damacore.dir/src/movegen.cpp.o" > "$OUT/order-$variant.asm"
done
g++ -O3 -march=native -std=c++20 -Icore/include core/experiments/equality_test.cpp -o "$BUILD/equality_test"
"$BUILD/equality_test"
