set -euo pipefail
CPU=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
lscpu > "$OUT/cpu.txt"
g++ -Q -march=native --help=target > "$OUT/compiler-target.txt"
for variant in cpp simd asm; do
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
  flags=''; [ "$variant" != simd ] || flags=-DEQUAL_SIMD
  [ "$variant" != asm ] || flags=-DEQUAL_ASM
  cmake -S "$dest/core" -B "$BUILD/final-equal-$variant" -G Ninja -DCMAKE_BUILD_TYPE=Release -DDAMA_NATIVE=ON -DCMAKE_CXX_FLAGS="$flags"
  cmake --build "$BUILD/final-equal-$variant" --target core_bench -j "$NCPUS"
  objdump -d -C -Mintel "$BUILD/final-equal-$variant/CMakeFiles/damacore.dir/src/movegen.cpp.o" > "$OUT/equal-$variant.asm"
  taskset -c "$CPU" python3 core/tests/measure.py --old "$BUILD/final-native/core_bench" --new "$BUILD/final-equal-$variant/core_bench" --pairs 7 --rounds 4096 --only list --out "$OUT/equal-$variant"
done
taskset -c "$CPU" python3 core/tests/measure.py --old "$BUILD/final-equal-simd/core_bench" --new "$BUILD/final-equal-asm/core_bench" --pairs 7 --rounds 4096 --only list --out "$OUT/asm-vs-simd"
g++ -O3 -march=native -std=c++20 -Icore/include core/experiments/equality_test.cpp -o "$BUILD/equality_test"
"$BUILD/equality_test"
for unit in movegen solver; do
  objdump -d -C -Mintel "$BUILD/final-native/CMakeFiles/damacore.dir/src/$unit.cpp.o" > "$OUT/$unit.asm"
done
python3 core/tests/instruction_counts.py "$OUT/movegen.asm" "$OUT/equal-cpp.asm" "$OUT/equal-simd.asm" "$OUT/equal-asm.asm" > "$OUT/instructions.txt"
