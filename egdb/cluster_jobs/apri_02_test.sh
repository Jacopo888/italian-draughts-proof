# Opening the database, job 2 (label apri): builds of the new code and every
# test (docs/worklog/DATABASE_OPENING.md, "Prove"). Run with SOL_FULLDB=1.
# Needs the baseline binaries of job 1 in $BUILD/bin (base-*).
set -euo pipefail
export HOME="$SCRATCH/home"; mkdir -p "$HOME" "$BUILD/bin"
export CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
DB28=$DAMA_EGDB_DIR
X="$BUILD/bin"
echo "FULL=$FULL DB28=$DB28"
ok() { echo "ESITO $1: $2"; }

# ---- builds of the new code
{
cmake -S egdb_raw -B "$SCRATCH/n-raw" -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build "$SCRATCH/n-raw"
cmake -S egdb -B "$SCRATCH/n-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build "$SCRATCH/n-egdb"
cmake -S verify -B "$SCRATCH/n-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build "$SCRATCH/n-verify"
cmake -S solver -B "$SCRATCH/n-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build "$SCRATCH/n-solver" --target dama_solver
} > "$OUT/build_new.log" 2>&1 || { tail -60 "$OUT/build_new.log"; exit 1; }
grep -E "warning" "$OUT/build_new.log" | head -20 || true
cp "$SCRATCH/n-raw/egdb_tool" "$X/new-egdb_tool"
cp "$SCRATCH/n-egdb/egdb_apertura" "$X/new-apertura"
cp "$SCRATCH/n-egdb/egdb_bench_native" "$X/new-egdb_bench_native"
cp "$SCRATCH/n-verify/dama_verify" "$X/new-dama_verify"
cp "$SCRATCH/n-solver/dama_solver" "$X/new-dama_solver"
sha256sum "$X"/new-* | tee "$OUT/binari_new.sha256"
echo "carico: $(cut -d' ' -f1-3 /proc/loadavg) $(date)"

# ---- 1. egdb_raw: every test on 2-8 (unit, vectors, fast paths, verifica, lazy vs eager exhaustive up to 5 pieces)
echo "== egdb_raw ctest, 2-8"
if DAMA_EGDB_DIR="$DB28" DAMA_EGDB_LAZY_EXH=5 DAMA_EGDB_LAZY_THREADS=$NCPUS ctest --test-dir "$SCRATCH/n-raw" -j 4 --output-on-failure > "$OUT/ctest_raw_28.log" 2>&1; then ok egdb_raw_ctest_2_8 OK; else ok egdb_raw_ctest_2_8 FALLITO; fi
grep -E "tests passed|Passed|Failed|Skipped|\*\*\*" "$OUT/ctest_raw_28.log" | tail -20
echo "== egdb_raw: lazy vs eager on the full database (exhaustive up to 5 pieces, 10 000 000 random positions, $NCPUS threads)"
if DAMA_EGDB_DIR="$FULL" DAMA_EGDB_LAZY_EXH=5 DAMA_EGDB_LAZY_THREADS=$NCPUS "$SCRATCH/n-raw/egdb_lazy_tests" 10000000 > "$OUT/lazy_full.log" 2>&1; then ok lazy_full OK; else ok lazy_full FALLITO; fi
cat "$OUT/lazy_full.log"
echo "== egdb_raw: fast paths on the full database (checkpoints up to 8)"
if DAMA_EGDB_DIR="$FULL" DAMA_EGDB_FAST_MAXP=10 "$SCRATCH/n-raw/egdb_fast_tests" 5000000 > "$OUT/fast_full.log" 2>&1; then ok fast_full OK; else ok fast_full FALLITO; fi
tail -12 "$OUT/fast_full.log"
echo "carico: $(cut -d' ' -f1-3 /proc/loadavg) $(date)"

# ---- 2. egdb_tool verifica: before == after (eager) == after (--pigra)
echo "== verifica 2-8"
"$X/base-egdb_tool" verifica "$DB28" > "$SCRATCH/v_base.txt"; echo "rc base $?"
"$X/new-egdb_tool" verifica "$DB28" > "$SCRATCH/v_new.txt"; echo "rc new $?"
"$X/new-egdb_tool" --pigra verifica "$DB28" > "$SCRATCH/v_pigra.txt"; echo "rc pigra $?"
if cmp "$SCRATCH/v_base.txt" "$SCRATCH/v_new.txt" && cmp "$SCRATCH/v_base.txt" "$SCRATCH/v_pigra.txt"; then ok verifica_2_8_uguale OK; else ok verifica_2_8_uguale DIVERSO; fi
tail -5 "$SCRATCH/v_new.txt"; cp "$SCRATCH/v_new.txt" "$OUT/verifica_2_8.txt"
echo "== verifica 2-10 (prima, dopo)"
t0=$(date +%s); "$X/base-egdb_tool" verifica "$FULL" > "$SCRATCH/vf_base.txt" || true; t1=$(date +%s)
"$X/new-egdb_tool" verifica "$FULL" > "$SCRATCH/vf_new.txt" || true; t2=$(date +%s)
echo "tempi: prima $((t1 - t0)) s, dopo $((t2 - t1)) s"
if cmp "$SCRATCH/vf_base.txt" "$SCRATCH/vf_new.txt"; then ok verifica_2_10_uguale OK; else ok verifica_2_10_uguale DIVERSO; diff "$SCRATCH/vf_base.txt" "$SCRATCH/vf_new.txt" | head; fi
tail -6 "$SCRATCH/vf_new.txt"; cp "$SCRATCH/vf_new.txt" "$OUT/verifica_2_10.txt"
for d in "$DB28" "$FULL"; do
  "$X/base-egdb_tool" manifesto "$d" | tail -1; "$X/new-egdb_tool" manifesto "$d" | tail -1; "$X/new-egdb_tool" --pigra manifesto "$d" | tail -1
done
echo "carico: $(cut -d' ' -f1-3 /proc/loadavg) $(date)"

# ---- 3. egdb: every test on 2-8 without and with the index image; the full test with the image
echo "== egdb ctest, 2-8"
if DAMA_EGDB_DIR="$DB28" ctest --test-dir "$SCRATCH/n-egdb" -j 6 --output-on-failure > "$OUT/ctest_egdb_28.log" 2>&1; then ok egdb_ctest_2_8 OK; else ok egdb_ctest_2_8 FALLITO; fi
grep -E "tests passed|Passed|Failed|Skipped|\*\*\*" "$OUT/ctest_egdb_28.log" | tail -20
echo "== egdb ctest, 2-8, index image"
rm -f "$SCRATCH/img28"*
if DAMA_EGDB_DIR="$DB28" DAMA_EGDB_INDEX_IMAGE="$SCRATCH/img28" ctest --test-dir "$SCRATCH/n-egdb" -j 6 -R "db_" --output-on-failure > "$OUT/ctest_egdb_28_img.log" 2>&1; then ok egdb_ctest_2_8_immagine OK; else ok egdb_ctest_2_8_immagine FALLITO; fi
grep -E "tests passed|Passed|Failed|Skipped|\*\*\*" "$OUT/ctest_egdb_28_img.log" | tail -20
ls -la "$SCRATCH"/img28*
echo "== egdb full test (9-10 pieces, every entry point), index image: built, then mapped"
rm -f "$SCRATCH/imgfull"*
for round in costruita mappata; do
  if DAMA_EGDB_DIR="$FULL" DAMA_EGDB_INDEX_IMAGE="$SCRATCH/imgfull" "$SCRATCH/n-egdb/egdb_db_tests_native" full > "$OUT/egdb_full_$round.log" 2>&1; then ok egdb_full_$round OK; else ok egdb_full_$round FALLITO; fi
  tail -6 "$OUT/egdb_full_$round.log"
done
ls -la "$SCRATCH"/imgfull*
echo "carico: $(cut -d' ' -f1-3 /proc/loadavg) $(date)"

# ---- 4. verify: every test (checker, adapter, scan) with the 2-8 database
echo "== verify ctest, 2-8"
if DAMA_EGDB_DIR="$DB28" DAMA_SCAN_TEST_THREADS=$NCPUS ctest --test-dir "$SCRATCH/n-verify" -j 6 --output-on-failure > "$OUT/ctest_verify_28.log" 2>&1; then ok verify_ctest OK; else ok verify_ctest FALLITO; fi
grep -E "tests passed|Passed|Failed|Skipped|\*\*\*" "$OUT/ctest_verify_28.log" | tail -40

# ---- 5. checker and solver: the same outputs before and after
echo "== dama_verify cert: prima e dopo"
for g in piccolo grande; do
  case $g in piccolo) R="B:W19,22,25,29,32:B1,2,3,4,6,12";; grande) R="W:W22,24,25,28,30,31:B1,2,3,4,8,14";; esac
  "$X/base-dama_verify" cert --richiesta NON_PERDE B "$R" --db kingsrow2 "$FULL" "$BUILD/cert/$g.txt" > "$SCRATCH/c_base_$g.txt" 2>&1 || true
  "$X/new-dama_verify" cert --richiesta NON_PERDE B "$R" --db kingsrow2 "$FULL" "$BUILD/cert/$g.txt" > "$SCRATCH/c_new_$g.txt" 2>&1 || true
  # the INFO line with the checker's build identity differs (another binary); everything else must not
  if diff <(grep -v "^INFO verificatore" "$SCRATCH/c_base_$g.txt") <(grep -v "^INFO verificatore" "$SCRATCH/c_new_$g.txt"); then ok cert_$g OK; else ok cert_$g DIVERSO; fi
  cat "$SCRATCH/c_new_$g.txt"
done
echo "== dama_solver: selftest; risolvi with and without --indice-db, before and after"
"$X/new-dama_solver" selftest egdb_raw/tests/data/vectors.tsv | tail -2 || true
rm -f "$SCRATCH/img_solver"*
for v in base new new-img new-img2; do
  case $v in base) S="$X/base-dama_solver"; I=();; new) S="$X/new-dama_solver"; I=();; new-img*) S="$X/new-dama_solver"; I=(--indice-db "$SCRATCH/img_solver");; esac
  "$S" risolvi --obiettivo B --fen "B:W19,22,25,29,32:B1,2,3,4,6,12" --db kingsrow2 "$FULL" "${I[@]}" --max-espansioni 10000000 --mib-tabella 4096 --uscita "$SCRATCH/s_$v/p" > /dev/null || true
  "$S" risolvi --obiettivo B --fen "W:W22,24,25,28,30,31:B1,2,3,4,8,14" --db kingsrow2 "$FULL" "${I[@]}" --max-espansioni 10000000 --mib-tabella 4096 --iniz mobilita --uscita "$SCRATCH/s_$v/g" > /dev/null || true
  grep -E "^database_indice_byte" "$SCRATCH/s_$v/g/statistiche.txt" || true
done
for v in new new-img new-img2; do
  for g in p g; do
    if cmp "$SCRATCH/s_base/$g/certificato.txt" "$SCRATCH/s_$v/$g/certificato.txt" && cmp "$SCRATCH/s_base/$g/esito.txt" "$SCRATCH/s_$v/$g/esito.txt" && cmp "$SCRATCH/s_base/$g/figli.txt" "$SCRATCH/s_$v/$g/figli.txt"; then ok risolvi_${v}_$g UGUALE; else ok risolvi_${v}_$g DIVERSO; fi
  done
done
ls -la "$SCRATCH"/img_solver*
echo "== classifica: prima, dopo, dopo con indice"
FENS="$SCRATCH/fens.txt"
printf '%s\n' "B:W19,22,25,29,32:B1,2,3,4,6,12" "W:W22,24,25,28,30,31:B1,2,3,4,8,14" "B:W9,17,23,24,26,31:B1,6,7,8,11" "W:W21,25,30:B1,K5" "B:WK3:BK20" > "$FENS"
"$X/base-dama_solver" classifica --db kingsrow2 "$FULL" < "$FENS" > "$SCRATCH/cl_base.txt"
"$X/new-dama_solver" classifica --db kingsrow2 "$FULL" < "$FENS" > "$SCRATCH/cl_new.txt"
"$X/new-dama_solver" classifica --db kingsrow2 "$FULL" --indice-db "$SCRATCH/img_solver" < "$FENS" > "$SCRATCH/cl_img.txt"
if cmp "$SCRATCH/cl_base.txt" "$SCRATCH/cl_new.txt" && cmp "$SCRATCH/cl_base.txt" "$SCRATCH/cl_img.txt"; then ok classifica UGUALE; else ok classifica DIVERSO; fi
cat "$SCRATCH/cl_new.txt"
echo "carico: $(cut -d' ' -f1-3 /proc/loadavg) $(date)"
grep "^ESITO" "$OUT/job.log" || true
