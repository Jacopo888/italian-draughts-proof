set -euo pipefail
F="$BUILD/frozen-egdb2-resume"
if [ ! -f "$F/READY" ]; then
 mkdir -p "$F"
 cp -a "$SRC/core" "$SRC/egdb_raw" "$F/"
 tar -xzf "$SRC/egdb/cluster_jobs/baseline2.tar.gz" -C "$F"
 touch "$F/READY"
fi
cmake -S "$F/egdb" -B "$BUILD/baseline2-resume" -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build "$BUILD/baseline2-resume" -j "$NCPUS" --target egdb_native
cmake -S "$SRC/egdb" -B "$BUILD/direct" -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build "$BUILD/direct" -j "$NCPUS"
for tool in egdb_bench egdb_campaign; do
 extra=(); [ "$tool" != egdb_bench ] || extra=(-I "$F/egdb/src" -I "$F/egdb_raw/src")
 g++ -O3 -DNDEBUG -march=native -DEGDB_FROZEN -std=c++20 -I "$F/egdb/include" -I "$F/core/include" -I "$F/egdb_raw/include" "${extra[@]}" \
  "$SRC/egdb/tool/$tool.cpp" "$BUILD/baseline2-resume/libegdb_native.a" "$BUILD/baseline2-resume/egdb_raw/libegdb_raw.a" "$BUILD/baseline2-resume/libegdb_core_lib.a" -pthread -o "$BUILD/frozen-$tool"
done
lscpu > "$OUT/lscpu.txt"
numactl --hardware > "$OUT/numa.txt"
cat "$DAMA_EGDB_DIR/"*.cpr1 > /dev/null
"$BUILD/frozen-egdb_bench" --db "$DAMA_EGDB_FULL" --n 200000 --raw-n 20000 --reps 1 --pieces 9-10 --workloads leaves > "$OUT/material-probe.tsv"
MEN=0
if awk '$1=="#" && $2=="men_share" {ok=($3/$4>=0.15)} END {exit !ok}' "$OUT/material-probe.tsv"; then MEN=1; fi
echo "men_conversion $MEN (threshold 15% of eligible leaves)" | tee "$OUT/selection.txt"
for scale in small full; do
 db="$DAMA_EGDB_FULL"; [ "$scale" != small ] || db="$DAMA_EGDB_DIR"
 "$BUILD/direct/egdb_index_native" "$db" "$SCRATCH/$scale" "$NCPUS" 64,512 > "$OUT/build-$scale.log"
 if [ "$MEN" = 1 ]; then
  "$BUILD/direct/egdb_index_native" "$db" "$SCRATCH/$scale-men" "$NCPUS" 0,64 men > "$OUT/build-$scale-men.log"
 fi
done
find "$SCRATCH" -maxdepth 1 -type f ! -name '*.manifest' -printf '%f %s\n' > "$OUT/index-sizes.txt"
export DAMA_EGDB_FAST_DIFF_N=5000000 DAMA_EGDB_FAST_CURSOR_6=1 DAMA_EGDB_PREFETCH_LINES=2
check_mode() {
 local mode=$1 small=$2 full=$3 copy=$4 men=$5 flat=$6 cp=$7
 export DAMA_EGDB_ACCELERATOR="$small" DAMA_EGDB_ACCELERATOR_COPY="$copy" DAMA_EGDB_FLAT_MEN="$men" DAMA_EGDB_FLAT_COPY="$flat" DAMA_EGDB_CHECKPOINT_COPY="$cp"
 ctest --test-dir "$BUILD/direct" -j 8 --output-on-failure > "$OUT/ctest-$mode.log"
 for suffix in '' _native; do
  DAMA_EGDB_DIR="$DAMA_EGDB_FULL" DAMA_EGDB_ACCELERATOR="$full" "$BUILD/direct/egdb_db_tests$suffix" full > "$OUT/full-$mode$suffix.log"
 done
}
check_mode dense "$SCRATCH/small-64" "$SCRATCH/full-64" 1 0 0 0
check_mode compact "$SCRATCH/small-512" "$SCRATCH/full-512" 0 0 0 0
if [ "$MEN" = 1 ]; then
 check_mode men "$SCRATCH/small-men-64" "$SCRATCH/full-men-64" 1 1 1 0
 check_mode mencompact "$SCRATCH/small-men-0" "$SCRATCH/full-men-0" 0 1 0 1
fi
unset DAMA_EGDB_ACCELERATOR DAMA_EGDB_ACCELERATOR_COPY DAMA_EGDB_FLAT_MEN DAMA_EGDB_FLAT_COPY DAMA_EGDB_CHECKPOINT_COPY DAMA_EGDB_PREFETCH_LINES
echo "CORRECTNESS_COMPLETE $(date -Iseconds) load $(cut -d' ' -f1-3 /proc/loadavg)"
if ! awk -v cap="$((NCPUS * 3 / 2))" '{exit !($1 <= cap)}' /proc/loadavg; then echo TIMING_SKIPPED_HIGH_LOAD; exit 0; fi
candidates='dense1 dense2 compact'; [ "$MEN" = 0 ] || candidates="$candidates men mencompact"
for rep in 1 2 3; do
 for scale in full small; do
  db="$DAMA_EGDB_FULL"; pieces=9-10
  if [ "$scale" = small ]; then db="$DAMA_EGDB_DIR"; pieces=2-8; fi
  for candidate in $candidates; do
   names="baseline $candidate"; [ "$rep" != 2 ] || names="$candidate baseline"
   for name in $names; do
    exe="$BUILD/frozen-egdb_bench"; args=()
    case "$name" in
     dense1|dense2) exe="$BUILD/direct/egdb_bench_native"; args=(--accelerator "$SCRATCH/$scale-64" --accelerator-huge-copy --direct-prefetch "${name#dense}");;
     compact) exe="$BUILD/direct/egdb_bench_native"; args=(--accelerator "$SCRATCH/$scale-512" --direct-prefetch 2);;
     men) exe="$BUILD/direct/egdb_bench_native"; args=(--accelerator "$SCRATCH/$scale-men-64" --flat-men --accelerator-huge-copy --accelerator-flat-huge-copy --direct-prefetch 2);;
     mencompact) exe="$BUILD/direct/egdb_bench_native"; args=(--accelerator "$SCRATCH/$scale-men-0" --flat-men --accelerator-checkpoint-huge-copy);;
    esac
    echo "$candidate $name $pieces $rep load $(cut -d' ' -f1-3 /proc/loadavg)" >> "$OUT/loads.txt"
    "$exe" --db "$db" --n 1000000 --raw-n 20000 --reps 3 --pieces "$pieces" --workloads random,search,leaves "${args[@]}" > "$OUT/bench-$candidate-$name-$scale-$rep.tsv"
    "$exe" --db "$db" --n 8000000 --raw-n 20000 --reps 3 --pieces "$pieces" --threads 28 --workloads leaves_parallel "${args[@]}" > "$OUT/thread-$candidate-$name-$scale-$rep.tsv"
   done
  done
 done
done
# A useful node-level contention check within the wrapper's 28-CPU limit.
# Every child warms its own PTEs before the barrier. No 112-CPU claim is made.
for workers in 28 112; do
 for round in 1 2 3; do
  names='baseline compact'; [ "$round" != 2 ] || names='compact baseline'
  for name in $names; do
   exe="$BUILD/frozen-egdb_campaign"; index=-; flags=()
   if [ "$name" = compact ]; then exe="$BUILD/direct/egdb_campaign"; index="$SCRATCH/full-512"; flags=(prefetch2); fi
   echo "processes $workers $name $round load $(cut -d' ' -f1-3 /proc/loadavg)" >> "$OUT/loads.txt"
   "$exe" "$DAMA_EGDB_FULL" "$index" "$workers" 8000000 3 "$NCPUS" "${flags[@]}" > "$OUT/process-$workers-$name-$round.tsv"
  done
 done
done
"$BUILD/direct/egdb_bench_native_stats" --db "$DAMA_EGDB_FULL" --n 1000000 --raw-n 20000 --reps 3 --pieces 9-10 --workloads breakdown,leaves --locality --accelerator "$SCRATCH/full-64" --accelerator-huge-copy --direct-prefetch 2 > "$OUT/profile.tsv"
sha256sum "$SRC/egdb/src/"*.cpp "$SRC/egdb/src/internal.hpp" > "$OUT/source-sha256.txt"
objdump -drwC "$BUILD/direct/libegdb_native.a" > "$OUT/final-assembly.txt"
