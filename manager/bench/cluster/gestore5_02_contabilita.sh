#!/bin/bash
# Accounting first, on the recommended options; no search-policy experiment.
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin" "$SCRATCH/base"
tar -xf manager/bench/cluster/gestore5_base.tar -C "$SCRATCH/base"
tar -xf manager/bench/cluster/gestore5_worker_base.tar -C "$SCRATCH/base"
for d in core egdb egdb_raw docs; do cp -r "$SRC/$d" "$SCRATCH/base/$d"; done
cmake -S "$SCRATCH/base/solver" -B "$SCRATCH/base-build" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build_base.log" 2>&1
cmake --build "$SCRATCH/base-build" --target dama_solver >> "$OUT/build_base.log" 2>&1
cp "$SCRATCH/base-build/dama_solver" "$BUILD/bin/gestore5-base-solver"
for p in solver:dama_solver verify:dama_verify egdb_raw:egdb_tool; do
    d=${p%%:*}; t=${p##*:}
    cmake -S "$SRC/$d" -B "$SCRATCH/b-$d" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
    cmake --build "$SCRATCH/b-$d" --target "$t" >> "$OUT/build.log" 2>&1
    cp "$SCRATCH/b-$d/$t" "$BUILD/bin/$t"
done
export DAMA_SOLVER="$BUILD/bin/dama_solver" DAMA_VERIFY="$BUILD/bin/dama_verify"
export DAMA_EGDB_TOOL="$BUILD/bin/egdb_tool" DAMA_GESTORE_TMP="$SCRATCH/tests"
for test in manager_rejects_worker_invalid_hints manager_bounds_hint_file_before_read config_rejects_invalid_book_parameters \
            book_change_after_cached_guide_is_rejected growing_default_cap_counts_reporter_copy reservation_cannot_hide_current_reporter; do
    set +e
    DAMA_SPRECO_MANAGER="$SCRATCH/base/manager" python3 -I -B manager/tests/test_spreco_review.py "RevisioneSpreco.test_$test" > "$OUT/neg_$test.log" 2>&1
    rc=$?
    set -e
    [ "$rc" -ne 0 ] || { echo "RIPRODUTTORE NON NEGATIVO: $test"; exit 1; }
    grep -q 'AssertionError' "$OUT/neg_$test.log" || { cat "$OUT/neg_$test.log"; exit 1; }
done
for test in worker_rejects_malformed_metadata server_book_cache_checks_ctime; do
    set +e
    DAMA_SOLVER="$BUILD/bin/gestore5-base-solver" python3 -I -B manager/tests/test_spreco_review.py "RevisioneSpreco.test_$test" > "$OUT/neg_$test.log" 2>&1
    rc=$?
    set -e
    [ "$rc" -ne 0 ] && grep -q 'AssertionError' "$OUT/neg_$test.log" || { cat "$OUT/neg_$test.log"; exit 1; }
done
python3 -I -B manager/tests/test_spreco_review.py > "$OUT/pos_review.log" 2>&1
cat "$OUT/pos_review.log"
python3 -I -B manager/tests/test_spreco_contabilita.py > "$OUT/pos_contabilita.log" 2>&1
cat "$OUT/pos_contabilita.log"
export DAMA_GESTORE_CONTABILITA=1
awk 'NF && $1 !~ /^#/ && $1 ~ /^(P14_0W|P16_0W|P16_1B|P18_4W|P18_0W)$/ {$8=10; print}' \
    manager/bench/minipilota_scala.txt > "$SCRATCH/chiudono.txt"
python3 -I -B manager/bench/minipilota.py --lista "$SCRATCH/chiudono.txt" \
    --solver "$DAMA_SOLVER" --verify "$DAMA_VERIFY" --egdb-tool "$DAMA_EGDB_TOOL" --db "$DAMA_EGDB_FULL" \
    --processi 28 --mib-tabella 0 --tmp "$SCRATCH/mp" --uscita "$OUT/base" --budget-max-fattore 256 \
    --opzioni-lavoratore "--mib-tabella-max 4096 --tabella-crescente 500000 --lab-pezzi 3/2 --lab-pezzi-dn 3/2" \
    --crea-opzioni "--politica pn --finestra 168 --continuazione si --catena 0 --resoconto leggero --perdite indizio --dividi utile" \
    --esegui-opzioni "--esecutore servizio --istantanea 20000 --memoria-gb 160 --sessioni 400 --anticipa si --gestione-sessioni costo"
python3 - <<'PY'
import glob, json, os
for p in sorted(glob.glob(os.environ['OUT'] + '/base/*/spreco.json')):
    d = json.load(open(p))
    print(d['stato'], d['esito'], d['contabilita_completa'], d['espansioni_fisiche'], d['categorie'], d['non_misurati'])
PY
echo 'CONTABILITA COMPLETATA'
