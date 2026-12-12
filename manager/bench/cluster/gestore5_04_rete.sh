#!/bin/bash
# Full original net, unchanged, plus all checks of this pass. Extra independent
# checks run first and together so PBS does not truncate the final ASan suite.
set -uo pipefail
[ "$NCPUS" = 28 ] || exit 2
sha256sum manager/gestore/*.py solver/src/{main.cpp,output.cpp,libro_guida.cpp,job.hpp} > "$OUT/sorgenti.sha256"
sha256sum manager/bench/asan_libro.py solver/tests/test_libro.py manager/tests/test_spreco_review.py >> "$OUT/sorgenti.sha256"
sha256sum manager/bench/{analizza.py,lavoro_sprecato.py,riassunto_spreco.py} manager/bench/cluster/gestore5_04_rete.sh >> "$OUT/sorgenti.sha256"
export HOME="$SCRATCH/home_spreco" DAMA_GESTORE_TMP="$SCRATCH/spreco" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
# Prepare private binaries before any test process starts. The original net
# below still performs its own builds and all five original sanitizer tests.
for pair in verify:dama_verify egdb_raw:egdb_tool solver:dama_solver; do
    d=${pair%%:*}; t=${pair##*:}
    cmake -S "$SRC/$d" -B "$SCRATCH/extra-$d" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/extra_build_$d.log" 2>&1 &&
    cmake --build "$SCRATCH/extra-$d" --target "$t" >> "$OUT/extra_build_$d.log" 2>&1 || exit 1
done
cp "$SCRATCH/extra-verify/dama_verify" "$BUILD/bin/rete-verify"
export DAMA_SOLVER="$SCRATCH/extra-solver/dama_solver" DAMA_VERIFY="$BUILD/bin/rete-verify" DAMA_EGDB_TOOL="$SCRATCH/extra-egdb_raw/egdb_tool"
SAN_RUN=()
if command -v setarch >/dev/null && setarch "$(uname -m)" -R true 2>/dev/null; then SAN_RUN=(setarch "$(uname -m)" -R); fi
cmake -S solver -B "$SCRATCH/asan" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$DAMA_VERIFY" \
    -DCMAKE_CXX_FLAGS_RELEASE="-O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -fno-pie" \
    -DCMAKE_EXE_LINKER_FLAGS=-no-pie > "$OUT/extra_build_asan.log" 2>&1 &&
"${SAN_RUN[@]}" cmake --build "$SCRATCH/asan" --target dama_solver >> "$OUT/extra_build_asan.log" 2>&1 || exit 1
mkdir -p "$SCRATCH/spreco-base"
tar -xf manager/bench/cluster/gestore5_worker_base.tar -C "$SCRATCH/spreco-base"
for d in core egdb egdb_raw docs; do cp -r "$SRC/$d" "$SCRATCH/spreco-base/$d"; done
cmake -S "$SCRATCH/spreco-base/solver" -B "$SCRATCH/spreco-base-build" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/spreco_build_base.log" 2>&1 &&
cmake --build "$SCRATCH/spreco-base-build" --target dama_solver >> "$OUT/spreco_build_base.log" 2>&1 || exit 1
ok=1
python3 -I -B manager/tests/test_spreco_review.py > "$OUT/spreco_review.log" 2>&1 || ok=0
python3 -I -B manager/tests/test_spreco_contabilita.py > "$OUT/spreco_contabilita.log" 2>&1 || ok=0
for test in worker_rejects_malformed_metadata server_book_cache_checks_ctime; do
    DAMA_SOLVER="$SCRATCH/spreco-base-build/dama_solver" python3 -I -B manager/tests/test_spreco_review.py "RevisioneSpreco.test_$test" > "$OUT/spreco_neg_$test.log" 2>&1
    rc=$?
    [ "$rc" -ne 0 ] && grep -q AssertionError "$OUT/spreco_neg_$test.log" || ok=0
done
ASAN_OPTIONS=detect_leaks=0 UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1 DAMA_SOLVER="$SCRATCH/asan/dama_solver" \
    "${SAN_RUN[@]}" python3 -I -B manager/tests/test_spreco_review.py \
    RevisioneSpreco.test_worker_rejects_malformed_metadata RevisioneSpreco.test_server_book_cache_checks_ctime \
    > "$OUT/spreco_asan_worker.log" 2>&1 || ok=0
cat > "$SCRATCH/spreco_modo11.sh" <<'SH'
#!/bin/bash
set -euo pipefail
export DAMA_GESTORE_CREA="--politica pn --finestra 4 --continuazione si --resoconto leggero --ferma-anticipi si"
export DAMA_GESTORE_ESEGUI="--esecutore servizio --sessioni 20 --anticipa si --gestione-sessioni costo"
exec bash manager/tests/run_all.sh grafi reali invarianti interruzioni continuazione punta catena_unica
SH
echo "== controlli aggiuntivi completi $(date +%T)"
# At most 12 serial searches, or 24 checkers, plus the manager's two workers.
# The Python supervisor retains every process-group leader until cleanup.
ASAN_OPTIONS=detect_leaks=0 UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1 \
    "${SAN_RUN[@]}" python3 -I -B manager/bench/asan_libro.py --root "$SRC" \
    --solver "$SCRATCH/asan/dama_solver" --verify "$DAMA_VERIFY" --logs "$OUT/asan_libro_parti" --parts 12 \
    --sidecar "$SCRATCH/spreco_modo11.sh" --sidecar-log "$OUT/spreco_modo11.log" \
    > "$OUT/spreco_asan_libro.log" 2>&1 || ok=0
if [ "$ok" != 1 ]; then
    cat "$OUT/spreco_review.log" "$OUT/spreco_contabilita.log" "$OUT/spreco_asan_libro.log"
    echo 'SPRECO ROSSO: controlli aggiuntivi falliti; rete originale non avviata'
    exit 1
fi
echo "== rete originale completa $(date +%T)"
bash tools/libro/cluster/libro_03_rete.sh
cat "$OUT/spreco_review.log" "$OUT/spreco_contabilita.log" "$OUT/spreco_asan_libro.log"
grep -q '^RETE VERDE$' "$OUT/rete_driver.log" || ok=0
grep -q '^REVISIONE VERDE$' "$OUT/job.log" || ok=0
grep -q 'test_libro rc=0' "$OUT/gestore_libro.log" || ok=0
grep -q '^ASAN_LIBRO_VERDE:' "$OUT/spreco_asan_libro.log" || ok=0
[ "$ok" = 1 ] && echo 'SPRECO VERDE' || echo 'SPRECO ROSSO'
