set -uo pipefail
source solver/cluster_jobs/punta_03_rete.sh
# continuazione includes growth boundaries, under sanitizers too.
ASAN_OPTIONS=detect_leaks=0 UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1 \
"${RUN[@]}" python3 -I -B solver/tests/test_tabella_review.py --solver "$SCRATCH/asan/dama_solver" --verify "$BUILD/bin/rete-verify" --root "$SRC" > "$OUT/review_asan.log" 2>&1
rc=$?
echo "revisione ASan+UBSan rc=$rc"
if [ "$rc" != 0 ] || ! grep -q '^RETE VERDE' "$OUT/job.log"; then exit 1; fi
# Only after the full net is green: CPU per expansion, split costs, three repetitions.
python3 -I -B solver/tests/tab_banco.py --solver "$SCRATCH/suite/dama_solver" --verify "$BUILD/bin/rete-verify" --root "$SRC" > "$OUT/banco.log" 2>&1
echo "banco CPU rc=$?"
