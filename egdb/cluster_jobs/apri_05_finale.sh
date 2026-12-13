# Opening the database, job 5 (label apri): the final tree, every test again
# (docs/worklog/DATABASE_OPENING.md, section 4). Run with SOL_FULLDB=1.
set -euo pipefail
export HOME="$SCRATCH/home"; mkdir -p "$HOME"
export CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
FULL=${DAMA_EGDB_FULL:?}; DB28=$DAMA_EGDB_DIR
ok() { echo "ESITO $1: $2"; }
{
cmake -S egdb_raw -B "$SCRATCH/n-raw" -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build "$SCRATCH/n-raw"
cmake -S egdb -B "$SCRATCH/n-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build "$SCRATCH/n-egdb"
cmake -S verify -B "$SCRATCH/n-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build "$SCRATCH/n-verify"
cmake -S solver -B "$SCRATCH/n-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build "$SCRATCH/n-solver" --target dama_solver
} > "$OUT/build.log" 2>&1 || { tail -60 "$OUT/build.log"; exit 1; }
echo "avvisi di compilazione nei file di egdb_raw/egdb: $(grep -c -E 'egdb(_raw)?/.*warning' "$OUT/build.log" || true)"
if DAMA_EGDB_DIR="$DB28" DAMA_EGDB_LAZY_EXH=5 DAMA_EGDB_LAZY_THREADS=$NCPUS ctest --test-dir "$SCRATCH/n-raw" -j 4 --output-on-failure > "$OUT/ctest_raw.log" 2>&1; then ok egdb_raw OK; else ok egdb_raw FALLITO; fi
tail -3 "$OUT/ctest_raw.log"
if DAMA_EGDB_DIR="$FULL" DAMA_EGDB_LAZY_EXH=4 DAMA_EGDB_LAZY_THREADS=$NCPUS "$SCRATCH/n-raw/egdb_lazy_tests" 10000000 > "$OUT/lazy_full.log" 2>&1; then ok lazy_full OK; else ok lazy_full FALLITO; fi
cat "$OUT/lazy_full.log"
if DAMA_EGDB_DIR="$DB28" ctest --test-dir "$SCRATCH/n-egdb" -j 6 --output-on-failure > "$OUT/ctest_egdb.log" 2>&1; then ok egdb OK; else ok egdb FALLITO; fi
tail -3 "$OUT/ctest_egdb.log"
if DAMA_EGDB_DIR="$DB28" DAMA_EGDB_INDEX_IMAGE="$SCRATCH/img28" ctest --test-dir "$SCRATCH/n-egdb" -j 6 -R db_ --output-on-failure > "$OUT/ctest_egdb_img.log" 2>&1; then ok egdb_immagine OK; else ok egdb_immagine FALLITO; fi
tail -3 "$OUT/ctest_egdb_img.log"
for r in 1 2; do
  if DAMA_EGDB_DIR="$FULL" DAMA_EGDB_INDEX_IMAGE="$SCRATCH/imgfull" "$SCRATCH/n-egdb/egdb_db_tests_native" full > "$OUT/full_$r.log" 2>&1; then ok egdb_full_immagine_$r OK; else ok egdb_full_immagine_$r FALLITO; fi
done
if DAMA_EGDB_DIR="$DB28" DAMA_SCAN_TEST_THREADS=$NCPUS ctest --test-dir "$SCRATCH/n-verify" -j 6 --output-on-failure > "$OUT/ctest_verify.log" 2>&1; then ok verify OK; else ok verify FALLITO; fi
tail -4 "$OUT/ctest_verify.log"
NS="$SCRATCH/n-solver/dama_solver"
"$NS" selftest egdb_raw/tests/data/vectors.tsv | tail -1 || true
for v in senza img img2; do
  I=(); [ $v != senza ] && I=(--indice-db "$SCRATCH/img_s")
  "$NS" risolvi --obiettivo B --fen "W:W22,24,25,28,30,31:B1,2,3,4,8,14" --db kingsrow2 "$FULL" "${I[@]}" --max-espansioni 10000000 --mib-tabella 4096 --iniz mobilita --certificati-figli --uscita "$SCRATCH/e_$v" > /dev/null || true
done
for v in img img2; do
  if diff -r -x statistiche.txt -x configurazione.txt "$SCRATCH/e_senza" "$SCRATCH/e_$v" > /dev/null; then ok risolvi_$v UGUALE; else ok risolvi_$v DIVERSO; fi
done
ls "$SCRATCH/e_senza"
echo "carico: $(cut -d' ' -f1-3 /proc/loadavg)"
grep "^ESITO" "$OUT/job.log" || true
