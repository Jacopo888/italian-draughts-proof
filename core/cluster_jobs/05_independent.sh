set -euo pipefail
sha256sum core/src/{movegen.cpp,movegen_kernels.hpp,solver.cpp,solver_impl.hpp} core/include/dama/solver.hpp > "$OUT/sources.sha256"
cmake -S verify -B "$BUILD/verify" -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build "$BUILD/verify" --target dama_verify -j "$NCPUS"
for isa in native portable; do
  # The final builds are retained from job 04. Verify their source provenance
  # before testing; configure/build also detects any accidental source change.
  flag=OFF; [ "$isa" = portable ] || flag=ON
  cmake -S core -B "$BUILD/final-$isa" -G Ninja -DCMAKE_BUILD_TYPE=Release -DDAMA_NATIVE=$flag -DDAMA_ORDER_PDEP=ON -DDAMA_BASE_SOURCE="$BUILD/baseline-src/core"
  cmake --build "$BUILD/final-$isa" -j "$NCPUS"
  ctest --test-dir "$BUILD/final-$isa" --output-on-failure
  "$BUILD/final-$isa/solver_diff" 10000000 > "$OUT/solver-twin-$isa.txt"
  PYTHONDONTWRITEBYTECODE=1 python3 scripts/confronta.py --impls core,verify --core-exe "$BUILD/final-$isa/dama_core" --verify-exe "$BUILD/verify/dama_verify" --gens uniform:250000,playout:250000,capture:250000,stress:250000 --jobs "$NCPUS" --seed sol-core2-final --perft-frac 0.001 --deep-frac 0.01 --json "$OUT/confronta-$isa.json" > "$OUT/confronta-$isa.log"
  tail -n 5 "$OUT/confronta-$isa.log"
  PYTHONDONTWRITEBYTECODE=1 python3 scripts/confronta.py --impls core,verify,ref --core-exe "$BUILD/final-$isa/dama_core" --verify-exe "$BUILD/verify/dama_verify" --gens uniform:5000,playout:5000,capture:5000,stress:5000 --jobs "$NCPUS" --seed sol-core2-ref-final --perft-frac 0.01 --deep-frac 0.05 --json "$OUT/confronta-ref-$isa.json" > "$OUT/confronta-ref-$isa.log"
  tail -n 5 "$OUT/confronta-ref-$isa.log"
done
