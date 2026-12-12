set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
V="$BUILD/bin/rete-verify"
g++ -std=c++20 -O2 -mlong-double-64 -Isolver/src -DTAB_VECCHIA solver/tests/tab_dimensione.cpp -o "$SCRATCH/dimensione-prima"
"$SCRATCH/dimensione-prima" && { echo "controllo negativo dimensione non fallisce"; exit 1; } || echo "dimensione: vecchia regola perde 16 MiB con long double a 64 bit"
g++ -std=c++20 -O2 -mlong-double-64 -Isolver/src solver/tests/tab_dimensione.cpp -o "$SCRATCH/dimensione-dopo"
"$SCRATCH/dimensione-dopo"
cmake -S solver -B "$SCRATCH/grow" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > "$OUT/build.log" 2>&1
cmake --build "$SCRATCH/grow" --target dama_solver >> "$OUT/build.log" 2>&1
cp "$SCRATCH/grow/dama_solver" "$BUILD/bin/tab-crescita"
python3 -I -B solver/tests/test_tabella_review.py --solver "$BUILD/bin/tab-prima" --verify "$V" --root "$SRC" > "$OUT/review-prima.log" 2>&1 || echo "controllo negativo esteso rc=$?"
python3 -I -B solver/tests/test_tabella_review.py --solver "$BUILD/bin/tab-crescita" --verify "$V" --root "$SRC" > "$OUT/review-dopo.log" 2>&1
export DAMA_SOLVER_PROCESSI=2 DAMA_CONTINUA_SOLO_CRESCITA=1
python3 -I -B solver/tests/test_continuazione.py --solver "$BUILD/bin/tab-crescita" --verify "$V" --root "$SRC" > "$OUT/crescita.log" 2>&1
cat "$OUT/crescita.log"
for layout in COMPATTA RIGHE CONTROL; do
  cmake -S solver -B "$SCRATCH/$layout" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSOLVER_TT_$layout=ON > "$OUT/build_$layout.log" 2>&1
  cmake --build "$SCRATCH/$layout" --target dama_solver >> "$OUT/build_$layout.log" 2>&1
  "$SCRATCH/$layout/dama_solver" selftest egdb_raw/tests/data/vectors.tsv > "$OUT/selftest_$layout.log" 2>&1
done
