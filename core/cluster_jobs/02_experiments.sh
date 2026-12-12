set -euo pipefail
CPU=$(python3 -c 'import os; print(min(os.sched_getaffinity(0)))')
for isa in native portable; do
  flag=OFF; [ "$isa" = portable ] || flag=ON
  cmake -S core -B "$BUILD/candidate-$isa" -G Ninja -DCMAKE_BUILD_TYPE=Release -DDAMA_NATIVE=$flag -DDAMA_BASE_SOURCE="$BUILD/baseline-src/core"
  cmake --build "$BUILD/candidate-$isa" -j "$NCPUS"
  ctest --test-dir "$BUILD/candidate-$isa" --output-on-failure
  "$BUILD/candidate-$isa/perft_check" core/PERFT.txt 18446744073709551615 > "$OUT/perft-$isa.txt"
  "$BUILD/candidate-$isa/core_diff" 10000000 > "$OUT/diff-$isa.tsv"
  "$BUILD/candidate-$isa/solver_diff" 10000000 > "$OUT/solver-diff-$isa.txt"
  taskset -c "$CPU" python3 core/tests/measure.py --old "$BUILD/baseline-$isa/core_bench" --new "$BUILD/candidate-$isa/core_bench" --pairs 5 --rounds 2048 --out "$OUT/core-$isa"
  taskset -c "$CPU" python3 core/tests/measure_solver.py "$BUILD/candidate-$isa/solver_bench" "$OUT/solver-$isa"
done
g++ -O3 -march=native -std=c++20 -Icore/include core/experiments/equality_test.cpp -o "$BUILD/equality_test"
"$BUILD/equality_test"
for variant in cpp simd asm noclone; do
  dest="$BUILD/experiment-$variant-src"
  mkdir -p "$dest"
  cp -a core "$dest/"
  python3 - "$dest/core/src/movegen.cpp" "$variant" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]); variant=sys.argv[2]
header=p.with_name('movegen_kernels.hpp')
if header.exists():
    for source in [p,p.with_name('solver.cpp')]:
        source.write_text(source.read_text().replace('#include "geometry.hpp"', '#include "geometry.hpp"\n#include "../experiments/equality.hpp"'))
    p=header
s=p.read_text()
if variant=='noclone':
    s=s.replace('[[gnu::noinline]] void dfs', '[[gnu::noinline,gnu::noclone]] void dfs')
else:
    s=s.replace('#include "geometry.hpp"', '#include "geometry.hpp"\n#include "../experiments/equality.hpp"')
    s=s.replace('if (list.pos[i] == r)', 'if (experiment::equal(list.pos[i], r))')
p.write_text(s)
PY
  flags=''; [ "$variant" != simd ] || flags=-DEQUAL_SIMD
  [ "$variant" != asm ] || flags=-DEQUAL_ASM
  cmake -S "$dest/core" -B "$BUILD/experiment-$variant" -G Ninja -DDAMA_NATIVE=ON -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_FLAGS="$flags"
  cmake --build "$BUILD/experiment-$variant" --target core_bench -j "$NCPUS"
  taskset -c "$CPU" python3 core/tests/measure.py --old "$BUILD/candidate-native/core_bench" --new "$BUILD/experiment-$variant/core_bench" --pairs 7 --rounds 4096 --only list --out "$OUT/experiment-$variant"
  objdump -d -C -Mintel "$BUILD/experiment-$variant/CMakeFiles/damacore.dir/src/movegen.cpp.o" > "$OUT/$variant.asm"
done
objdump -d -C -Mintel "$BUILD/candidate-native/CMakeFiles/damacore.dir/src/movegen.cpp.o" > "$OUT/candidate.asm"
