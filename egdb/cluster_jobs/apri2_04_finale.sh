# Final complete net, including all retained optimisations. SOL_FULLDB=1.
set -euo pipefail
trap 'rm -rf -- "$SCRATCH"' EXIT
export CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
FULL=${DAMA_EGDB_FULL:?}; DB28=$DAMA_EGDB_DIR
failed=0
run() {
  local name=$1; shift
  if "$@" > "$OUT/$name.log" 2>&1; then echo "ESITO $name OK";
  else echo "ESITO $name FALLITO"; tail -40 "$OUT/$name.log"; failed=1; fi
}
{
for component in egdb_raw egdb verify; do
  cmake -S "$component" -B "$SCRATCH/$component" -G Ninja -DCMAKE_BUILD_TYPE=Release
  cmake --build "$SCRATCH/$component"
done
} > "$OUT/build.log" 2>&1 || { tail -60 "$OUT/build.log"; exit 1; }
if grep -n 'warning:' "$OUT/build.log"; then failed=1; fi
sha256sum "$SCRATCH/egdb_raw/egdb_tool" "$SCRATCH/egdb/egdb_bench_native" "$SCRATCH/verify/dama_verify" > "$OUT/binari.sha256"
g++ -O2 -std=c++20 -Wall -Wextra egdb/cluster_jobs/apri2_shmem.cpp -o "$SCRATCH/shmem"
cpu=$(awk '/^Cpus_allowed_list:/{split($2,a,/[-,]/);print a[1]}' /proc/self/status)
PIN=(taskset -c "$cpu")
echo "CPU misure finali $cpu"
for attempt in $(seq 1 24); do awk '{exit !($1 <= 2)}' /proc/loadavg && break; sleep 5; done
if awk '{exit !($1 <= 2)}' /proc/loadavg; then
  for rep in 1 2 3; do
    echo "misure finali $rep carico $(cut -d' ' -f1-3 /proc/loadavg)"
    for level in 28 full; do
      D="$DB28"; P=2-8; [ "$level" = 28 ] || { D="$FULL"; P=9-10; }
      for v in private disk shmem; do
        B="$SCRATCH/egdb/egdb_bench_native"; I="$SCRATCH/measure_$level"; opts=()
        [ "$v" = private ] || opts=(--index-image "$I")
        if [ "$v" = shmem ]; then
          opts=(--index-image @IMAGE@)
          "${PIN[@]}" "$SCRATCH/shmem" "$I" 1 serial "$B" --db "$D" "${opts[@]}" --n 1000000 --raw-n 20000 --reps 3 --pieces "$P" --workloads random,search > "$OUT/bench_${level}_${v}_$rep.tsv" 2> "$OUT/shmem_${level}_$rep.log"
        else
          "${PIN[@]}" "$B" --db "$D" "${opts[@]}" --n 1000000 --raw-n 20000 --reps 3 --pieces "$P" --workloads random,search > "$OUT/bench_${level}_${v}_$rep.tsv"
        fi
      done
      for v in base new; do
        A="$BUILD/apri2-base/egdb_apertura"; [ "$v" = base ] || A="$SCRATCH/egdb/egdb_apertura"
        "${PIN[@]}" "$A" raw "$D" --pigra --posizioni 1000000 --fette 0 --pezzi "2-${P#*-}" --seme 7 > "$OUT/raw_speed_${level}_${v}_$rep.log"
      done
    done
  done
else echo 'MISURE_SCARTATE nodo occupato'; fi
cp -r /work/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/scan/rapporti "$SCRATCH/rapporti"
export DAMA_SCAN_REPORTS="$SCRATCH/rapporti" DAMA_SCAN_TEST_THREADS="$NCPUS"
export DAMA_EGDB_LAZY_EXH=5 DAMA_EGDB_LAZY_THREADS="$NCPUS"
for level in 28 full; do
  export DAMA_EGDB_DIR="$DB28"; [ "$level" = 28 ] || export DAMA_EGDB_DIR="$FULL"
  run "raw_$level" ctest --test-dir "$SCRATCH/egdb_raw" -j 4 --output-on-failure
  cp "$SCRATCH/egdb_raw/Testing/Temporary/LastTest.log" "$OUT/raw_${level}_dettaglio.log"
  # The full ctest already runs egdb_tool verifica; save its exact output
  # instead of adding another complete CRC/decode pass over 126 GB.
  if python3 - "$OUT/raw_${level}_dettaglio.log" "$OUT/verifica_new_$level.log" <<'PY'
import pathlib,re,sys
s=pathlib.Path(sys.argv[1]).read_text()
m=re.search(r'\d+/\d+ Testing: db_tool_verifica\n.*?Output:\n-+\n(.*?)<end of output>',s,re.S)
if not m: raise SystemExit('missing egdb_tool verifica output')
pathlib.Path(sys.argv[2]).write_text(m[1])
PY
  then extracted=1; else extracted=0; fi
  run "egdb_$level" ctest --test-dir "$SCRATCH/egdb" -j 4 --output-on-failure
  run "image_build_$level" "$SCRATCH/egdb/egdb_apertura" egdb "$DAMA_EGDB_DIR" --indice "$SCRATCH/image_$level" --posizioni 10
  run "image_$level" env DAMA_EGDB_REQUIRE_IMAGE_MAPPED=1 DAMA_EGDB_INDEX_IMAGE="$SCRATCH/image_$level" ctest --test-dir "$SCRATCH/egdb" -j 4 --output-on-failure
  run "verify_$level" ctest --test-dir "$SCRATCH/verify" -j 4 --output-on-failure
  cp "$SCRATCH/verify/Testing/Temporary/LastTest.log" "$OUT/verify_${level}_dettaglio.log"
  run "verifica_base_$level" "$BUILD/apri2-base/egdb_tool" verifica "$DAMA_EGDB_DIR"
  if [ "$extracted" = 0 ] || ! cmp -s "$OUT/verifica_base_$level.log" "$OUT/verifica_new_$level.log"; then
    # CTest versions can truncate/format stored output differently. Recheck the
    # standalone command if the comparison has not yet established equality.
    run "verifica_new_$level" "$SCRATCH/egdb_raw/egdb_tool" verifica "$DAMA_EGDB_DIR"
  fi
  run "verifica_diff_$level" diff "$OUT/verifica_base_$level.log" "$OUT/verifica_new_$level.log"
done
for image in without built mapped; do
  args=(); [ "$image" = without ] || args=(DAMA_EGDB_INDEX_IMAGE="$SCRATCH/full_extra")
  [ "$image" != mapped ] || args+=(DAMA_EGDB_REQUIRE_IMAGE_MAPPED=1)
  run "full_$image" env DAMA_EGDB_DIR="$FULL" "${args[@]}" "$SCRATCH/egdb/egdb_db_tests_native" full
done
for level in 28 full; do
  D="$DB28"; [ "$level" = 28 ] || D="$FULL"
  # Direct exec preserves the memfd; the test now asserts image_state != fallback.
  run "shmem_diff_$level" env DAMA_EGDB_REQUIRE_IMAGE_MAPPED=1 DAMA_EGDB_DIR="$D" "$SCRATCH/shmem" "$SCRATCH/image_$level" 1 serial "$SCRATCH/egdb/egdb_db_tests_native" diff
  run "shmem_cursor_$level" env DAMA_EGDB_REQUIRE_IMAGE_MAPPED=1 DAMA_EGDB_DIR="$D" "$SCRATCH/shmem" "$SCRATCH/image_$level" 1 serial "$SCRATCH/egdb/egdb_db_tests_native" cursor
  run "shmem_threads_$level" env DAMA_EGDB_REQUIRE_IMAGE_MAPPED=1 DAMA_EGDB_DIR="$D" "$SCRATCH/shmem" "$SCRATCH/image_$level" 1 serial "$SCRATCH/egdb/egdb_db_tests_native" threads
done
run full_shmem env DAMA_EGDB_REQUIRE_IMAGE_MAPPED=1 DAMA_EGDB_DIR="$FULL" "$SCRATCH/shmem" "$SCRATCH/full_extra" 1 serial "$SCRATCH/egdb/egdb_db_tests_native" full
unset DAMA_EGDB_DIR
# Both readers, including first-use races, builder processes and failed reads.
for san in address,undefined thread; do
  for component in egdb_raw egdb; do
    dir="$SCRATCH/san_${san//,/}_$component"
    {
      cmake -S "$component" -B "$dir" -G Ninja -DCMAKE_BUILD_TYPE=RelWithDebInfo \
        -DCMAKE_CXX_FLAGS="-fsanitize=$san -fno-omit-frame-pointer" -DCMAKE_EXE_LINKER_FLAGS="-fsanitize=$san"
      cmake --build "$dir" --target egdb_unit_tests
    } > "$OUT/build_san_${san//,/}_$component.log" 2>&1 || { echo "SANITIZER $san $component build failed"; failed=1; continue; }
    log="san_${san//,/}_$component"
    args=("$SRC/egdb_raw/tests/data" "$dir/unit_work")
    if [ "$component" = egdb ]; then
      "$SCRATCH/egdb_raw/egdb_unit_tests" --write-synthetic "$dir/synthetic" > /dev/null
      args=(--synthetic "$dir/synthetic")
    fi
    if env ASAN_OPTIONS=detect_leaks=1 UBSAN_OPTIONS=halt_on_error=1 TSAN_OPTIONS=halt_on_error=1 "$dir/egdb_unit_tests" "${args[@]}" > "$OUT/$log.log" 2>&1; then
      echo "ESITO $log OK"
    elif grep -q 'ThreadSanitizer: unexpected memory mapping' "$OUT/$log.log"; then
      if ! command -v setarch >/dev/null; then
        echo "SANITIZER $san $component NON DISPONIBILE: runtime/ASLR, setarch assente"
      elif env TSAN_OPTIONS=halt_on_error=1 setarch "$(uname -m)" -R "$dir/egdb_unit_tests" "${args[@]}" > "$OUT/${log}_noaslr.log" 2>&1; then
        echo "ESITO ${log}_noaslr OK"
      elif grep -q -E 'unexpected memory mapping|Operation not permitted|failed to set personality' "$OUT/${log}_noaslr.log"; then
        echo "SANITIZER $san $component NON DISPONIBILE: runtime/ASLR"
      else echo "ESITO ${log}_noaslr FALLITO"; failed=1; fi
    else echo "ESITO $log FALLITO"; tail -40 "$OUT/$log.log"; failed=1; fi
  done
done
echo "carico finale $(cut -d' ' -f1-3 /proc/loadavg)"
echo "fallimenti $failed"
