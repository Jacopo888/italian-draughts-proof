# Historical job 36564, before SCRATCH was available. Use 25_final.sh.
set -euo pipefail
cmake -S "$SRC/egdb" -B "$BUILD/direct" -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build "$BUILD/direct" -j "$NCPUS"
echo "storage $(date -Iseconds)"
df -h "$BUILD"
if command -v quota >/dev/null; then timeout 15s quota -s || true; fi
find "$BUILD" -maxdepth 1 -name 'resume-*.tmp-*' -printf '%f %s\n'
# Sequential warmup avoids the cold random-I/O cost observed in job 36545.
cat "$DAMA_EGDB_DIR/"*.cpr1 > /dev/null
"$BUILD/direct/egdb_index_native" "$DAMA_EGDB_DIR" "$BUILD/resume-small-128" "$NCPUS" 128 > "$OUT/build-small.log"
"$BUILD/direct/egdb_index_native" "$DAMA_EGDB_FULL" "$BUILD/resume-full-128" "$NCPUS" 128 > "$OUT/build-full.log"
stat -c '%n %s' "$BUILD/resume-full-128" > "$OUT/index-sizes.txt"
export DAMA_EGDB_FAST_DIFF_N=5000000 DAMA_EGDB_FAST_CURSOR_6=1
DAMA_EGDB_ACCELERATOR="$BUILD/resume-small-128" DAMA_EGDB_ACCELERATOR_COPY=1 ctest --test-dir "$BUILD/direct" -j 8 --output-on-failure > "$OUT/ctest-shared.log"
for suffix in '' _native; do
 DAMA_EGDB_DIR="$DAMA_EGDB_FULL" DAMA_EGDB_ACCELERATOR="$BUILD/resume-full-128" DAMA_EGDB_ACCELERATOR_COPY=1 "$BUILD/direct/egdb_db_tests$suffix" full > "$OUT/full-shared$suffix.log"
done
echo "CORRECTNESS_COMPLETE $(date -Iseconds) load $(cut -d' ' -f1-3 /proc/loadavg)"
lscpu > "$OUT/lscpu.txt"
if ! awk -v cap="$((NCPUS * 3 / 2))" '{exit !($1 <= cap)}' /proc/loadavg; then echo TIMING_SKIPPED_HIGH_LOAD; exit 0; fi
for rep in 1 2 3; do
 for pieces in 9-10 2-8; do
  db="$DAMA_EGDB_FULL"; index="$BUILD/resume-full-128"
  if [ "$pieces" = 2-8 ]; then db="$DAMA_EGDB_DIR"; index="$BUILD/resume-small-128"; fi
  if [ "$rep" = 2 ]; then names='copy file baseline'; else names='baseline file copy'; fi
  for name in $names; do
   exe="$BUILD/baseline2-harness"; args=()
   if [ "$name" != baseline ]; then exe="$BUILD/direct/egdb_bench_native"; args=(--accelerator "$index"); fi
   [ "$name" != copy ] || args+=(--accelerator-huge-copy)
   echo "$name $pieces $rep load $(cut -d' ' -f1-3 /proc/loadavg)" >> "$OUT/loads.txt"
   "$exe" --db "$db" --n 1000000 --raw-n 20000 --reps 3 --pieces "$pieces" --workloads random,search,leaves "${args[@]}" > "$OUT/bench-$name-$pieces-$rep.tsv"
   "$exe" --db "$db" --n 8000000 --raw-n 20000 --reps 3 --pieces "$pieces" --threads 28 --workloads leaves_parallel "${args[@]}" > "$OUT/thread-$name-$pieces-$rep.tsv"
  done
 done
done
"$BUILD/direct/egdb_bench_native_stats" --db "$DAMA_EGDB_FULL" --n 1000000 --raw-n 20000 --reps 3 --pieces 9-10 --workloads breakdown,leaves --locality --accelerator "$BUILD/resume-full-128" --accelerator-huge-copy > "$OUT/profile.tsv"
sha256sum "$SRC/egdb/src/"*.cpp "$SRC/egdb/src/internal.hpp" > "$OUT/source-sha256.txt"
objdump -drwC "$BUILD/direct/libegdb_native.a" > "$OUT/direct-assembly.txt"
