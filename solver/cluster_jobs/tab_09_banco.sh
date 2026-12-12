set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME"
cmake -S solver -B "$SCRATCH/b" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/build.log" 2>&1
cmake --build "$SCRATCH/b" --target dama_solver >> "$OUT/build.log" 2>&1
python3 -I -B solver/tests/tab_banco.py --solver "$SCRATCH/b/dama_solver" --verify "$BUILD/bin/rete-verify" --root "$SRC" > "$OUT/banco.log" 2>&1
cat "$OUT/banco.log"
