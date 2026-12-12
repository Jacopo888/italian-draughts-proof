# Historical job 36545: hit /work quota. Use 25_final.sh for new runs.
set -euo pipefail
F="$BUILD/frozen-egdb2-resume"
if [ ! -f "$F/READY" ]; then
 mkdir -p "$F"
 cp -a "$SRC/core" "$SRC/egdb_raw" "$F/"
 tar -xzf "$SRC/egdb/cluster_jobs/baseline2.tar.gz" -C "$F"
 touch "$F/READY"
fi
cmake -S "$F/egdb" -B "$BUILD/baseline2-resume" -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build "$BUILD/baseline2-resume" -j "$NCPUS"
cmake -S "$SRC/egdb" -B "$BUILD/direct" -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build "$BUILD/direct" -j "$NCPUS"
g++ -O3 -DNDEBUG -march=native -DEGDB_FROZEN -std=c++20 \
 -I "$F/egdb/include" -I "$F/egdb/src" -I "$F/core/include" -I "$F/egdb_raw/include" -I "$F/egdb_raw/src" \
 "$SRC/egdb/tool/egdb_bench.cpp" "$BUILD/baseline2-resume/libegdb_native.a" \
 "$BUILD/baseline2-resume/egdb_raw/libegdb_raw.a" "$BUILD/baseline2-resume/libegdb_core_lib.a" -pthread -o "$BUILD/baseline2-harness"
lscpu > "$OUT/lscpu.txt"
numactl --hardware > "$OUT/numa.txt"
cat /sys/kernel/mm/transparent_hugepage/enabled > "$OUT/thp.txt"
export DAMA_EGDB_FAST_DIFF_N=5000000 DAMA_EGDB_FAST_CURSOR_6=1
ctest --test-dir "$BUILD/baseline2-resume" -j 8 --output-on-failure > "$OUT/ctest-baseline.log"
ctest --test-dir "$BUILD/direct" -j 8 --output-on-failure > "$OUT/ctest-plain.log"
for suffix in '' _native; do
 DAMA_EGDB_DIR="$DAMA_EGDB_FULL" "$BUILD/direct/egdb_db_tests$suffix" full > "$OUT/full-plain$suffix.log"
done
"$BUILD/direct/egdb_index_native" "$DAMA_EGDB_FULL" --inventory > "$OUT/inventory.tsv"
grep -q '98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985' "$OUT/inventory.tsv"
# CRC verification streams the source files; this is also the page-cache warmup.
"$BUILD/direct/egdb_index_native" "$DAMA_EGDB_DIR" "$BUILD/resume-small-32" "$NCPUS" 32 > "$OUT/build-small.log"
"$BUILD/direct/egdb_index_native" "$DAMA_EGDB_FULL" "$BUILD/resume-full" "$NCPUS" 32,128 > "$OUT/build-full.log"
stat -c '%n %s' "$BUILD/resume-full-32" "$BUILD/resume-full-128" > "$OUT/index-sizes.txt"
DAMA_EGDB_ACCELERATOR="$BUILD/resume-small-32" ctest --test-dir "$BUILD/direct" -j 8 --output-on-failure > "$OUT/ctest-shared.log"
for suffix in '' _native; do
 DAMA_EGDB_DIR="$DAMA_EGDB_FULL" DAMA_EGDB_ACCELERATOR="$BUILD/resume-full-32" "$BUILD/direct/egdb_db_tests$suffix" full > "$OUT/full-shared$suffix.log"
done
echo "CORRECTNESS_COMPLETE $(date -Iseconds) load $(cut -d' ' -f1-3 /proc/loadavg)"
sha256sum "$SRC/egdb/src/"*.cpp "$SRC/egdb/src/internal.hpp" > "$OUT/source-sha256.txt"
objdump -drwC "$BUILD/direct/libegdb_native.a" > "$OUT/direct-assembly.txt"
objdump -drwC "$BUILD/baseline2-resume/libegdb_native.a" > "$OUT/baseline-assembly.txt"
# Reject a heavily overloaded node; preserve test results and rebuild artifacts.
if ! awk -v cap="$((NCPUS * 3 / 2))" '{exit !($1 <= cap)}' /proc/loadavg; then
 echo TIMING_SKIPPED_HIGH_LOAD
 exit 0
fi
for rep in 1 2 3; do
 for candidate in direct32 huge128; do
  if [ "$rep" = 2 ]; then names="$candidate baseline"; else names="baseline $candidate"; fi
  for name in $names; do
   exe="$BUILD/baseline2-harness"; args=()
   case "$name" in
    direct32) exe="$BUILD/direct/egdb_bench_native"; args=(--accelerator "$BUILD/resume-full-32");;
    huge128) exe="$BUILD/direct/egdb_bench_native"; args=(--accelerator "$BUILD/resume-full-128" --accelerator-huge-copy);;
   esac
   echo "$candidate $name $rep load $(cut -d' ' -f1-3 /proc/loadavg)" >> "$OUT/loads.txt"
   "$exe" --db "$DAMA_EGDB_FULL" --n 1000000 --raw-n 20000 --reps 3 --pieces 9-10 --workloads search,leaves "${args[@]}" > "$OUT/bench-$candidate-$name-$rep.tsv"
   "$exe" --db "$DAMA_EGDB_FULL" --n 8000000 --raw-n 20000 --reps 3 --pieces 9-10 --threads 28 --workloads leaves_parallel "${args[@]}" > "$OUT/thread-$candidate-$name-$rep.tsv"
  done
 done
done
"$BUILD/direct/egdb_bench_native_stats" --db "$DAMA_EGDB_FULL" --n 1000000 --raw-n 20000 --reps 3 --pieces 9-10 --workloads breakdown,leaves --locality --accelerator "$BUILD/resume-full-32" > "$OUT/profile.tsv"
