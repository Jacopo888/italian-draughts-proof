set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
if [ ! -x "$BUILD/bin/tab-prima" ]; then
  cmake -S solver -B "$SCRATCH/review" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/build.log" 2>&1
  cmake --build "$SCRATCH/review" --target dama_solver >> "$OUT/build.log" 2>&1
  cp "$SCRATCH/review/dama_solver" "$BUILD/bin/tab-prima"
fi
python3 -I -B solver/tests/test_tabella_review.py --solver "$BUILD/bin/tab-prima" --verify /bin/false --root "$SRC" > "$OUT/review-prima.log" 2>&1 || echo "controllo negativo rc=$?"
cat "$OUT/review-prima.log"
