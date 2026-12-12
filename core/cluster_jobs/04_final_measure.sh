set -euo pipefail
CPU=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
sha256sum core/src/{movegen.cpp,movegen_kernels.hpp,solver.cpp,solver_impl.hpp} core/include/dama/solver.hpp > "$OUT/sources.sha256"
for isa in native portable; do
  flag=OFF; march=''; [ "$isa" = portable ] || { flag=ON; march=-march=native; }
  cmake -S core -B "$BUILD/final-$isa" -G Ninja -DCMAKE_BUILD_TYPE=Release -DDAMA_NATIVE=$flag -DDAMA_ORDER_PDEP=ON -DDAMA_BASE_SOURCE="$BUILD/baseline-src/core"
  cmake --build "$BUILD/final-$isa" -j "$NCPUS"
  ctest --test-dir "$BUILD/final-$isa" --output-on-failure
  "$BUILD/final-$isa/perft_check" core/PERFT.txt 18446744073709551615 > "$OUT/perft-$isa.txt"
  "$BUILD/final-$isa/core_diff" 10000000 > "$OUT/core-diff-$isa.tsv"
  "$BUILD/final-$isa/solver_diff" 10000000 > "$OUT/solver-diff-$isa.txt"
  g++ -O3 -DNDEBUG $march -std=c++20 -DDAMA_SOLVER_OLD=1 -I"$BUILD/baseline-src/core/include" -Icore/include core/tests/solver_benchmark.cpp "$BUILD/baseline-$isa/libdamacore.a" -o "$BUILD/baseline-$isa/solver_bench"
  taskset -c "$CPU" python3 core/tests/measure.py --old "$BUILD/baseline-$isa/core_bench" --new "$BUILD/final-$isa/core_bench" --pairs 7 --rounds 4096 --out "$OUT/core-$isa"
  taskset -c "$CPU" python3 core/tests/measure_solver.py "$BUILD/final-$isa/solver_bench" "$OUT/solver-$isa" "$BUILD/baseline-$isa/solver_bench"
done
g++ -O3 -march=native -std=c++20 -Icore/include core/tests/hash_quality.cpp "$BUILD/final-native/libdamacore.a" -o "$BUILD/hash_quality"
"$BUILD/hash_quality" > "$OUT/hash-quality.txt"
g++ -O3 -march=native -std=c++20 -Icore/include core/experiments/equality_test.cpp -o "$BUILD/equality_test"
"$BUILD/equality_test"
for variant in simd asm; do
  dest="$BUILD/final-equal-$variant-src"
  mkdir -p "$dest"
  cp -a core "$dest/"
  python3 - "$dest/core/src" <<'PY'
from pathlib import Path
import sys
d=Path(sys.argv[1])
for source in ['movegen.cpp','solver.cpp']:
    p=d/source
    p.write_text(p.read_text().replace('#include "geometry.hpp"', '#include "geometry.hpp"\n#include "../experiments/equality.hpp"'))
p=d/'movegen_kernels.hpp'
p.write_text(p.read_text().replace('if (list.pos[i] == r)', 'if (experiment::equal(list.pos[i], r))'))
PY
  flags=-DEQUAL_SIMD; [ "$variant" != asm ] || flags=-DEQUAL_ASM
  cmake -S "$dest/core" -B "$BUILD/final-equal-$variant" -G Ninja -DCMAKE_BUILD_TYPE=Release -DDAMA_NATIVE=ON -DCMAKE_CXX_FLAGS="$flags"
  cmake --build "$BUILD/final-equal-$variant" --target core_bench -j "$NCPUS"
  objdump -d -C -Mintel "$BUILD/final-equal-$variant/CMakeFiles/damacore.dir/src/movegen.cpp.o" > "$OUT/equal-$variant.asm"
done
taskset -c "$CPU" python3 core/tests/measure.py --old "$BUILD/final-equal-simd/core_bench" --new "$BUILD/final-equal-asm/core_bench" --pairs 7 --rounds 4096 --only list --out "$OUT/asm-vs-simd"
for unit in movegen solver; do
  objdump -d -C -Mintel "$BUILD/final-native/CMakeFiles/damacore.dir/src/$unit.cpp.o" > "$OUT/$unit.asm"
done
python3 core/tests/instruction_counts.py "$OUT/movegen.asm" "$OUT/equal-simd.asm" "$OUT/equal-asm.asm" > "$OUT/instructions.txt"
