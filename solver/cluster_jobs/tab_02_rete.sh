set -uo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME"
python3 -I -B solver/tests/tab_lab2_repro.py --solver "$BUILD/bin/tab-prima" --verify /bin/false --root "$SRC" > "$OUT/lab2-prima.log" 2>&1
echo "riproduttore lab2 prima rc=$?"
# The ownership exception is tested only in a disposable scratch copy.
mkdir -p "$SCRATCH/proposta"
cp -r solver core egdb egdb_raw docs "$SCRATCH/proposta/"
(cd "$SCRATCH/proposta" && patch -p1 < solver/lab2_proposta.patch) > "$OUT/patch.log" 2>&1
cmake -S "$SCRATCH/proposta/solver" -B "$SCRATCH/b-proposta" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/build_proposta.log" 2>&1 &&
cmake --build "$SCRATCH/b-proposta" --target dama_solver >> "$OUT/build_proposta.log" 2>&1 &&
python3 -I -B solver/tests/tab_lab2_repro.py --solver "$SCRATCH/b-proposta/dama_solver" --verify /bin/false --root "$SRC" > "$OUT/lab2-dopo.log" 2>&1
echo "riproduttore lab2 proposta rc=$?"
export ASAN_OPTIONS=detect_leaks=0 UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1
# Keep the original net and its verdict; the extra adversarial test also runs under sanitizers.
source solver/cluster_jobs/punta_03_rete.sh
ASAN_OPTIONS=detect_leaks=0 UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1 \
"${RUN[@]}" python3 -I -B solver/tests/test_tabella_review.py --solver "$SCRATCH/asan/dama_solver" --verify "$BUILD/bin/rete-verify" --root "$SRC" > "$OUT/review_asan.log" 2>&1
echo "revisione ASan+UBSan rc=$?"
