# Pinned-CPU control: array alignment inside the shared image. SOL_FULLDB=1.
set -euo pipefail
trap 'rm -rf -- "$SCRATCH"' EXIT
export CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
FULL=${DAMA_EGDB_FULL:?}
cpu=$(awk '/^Cpus_allowed_list:/{split($2,a,/[-,]/);print a[1]}' /proc/self/status)
PIN=(taskset -c "$cpu")
echo "CPU misure $cpu"
g++ -std=c++20 -O2 -Wall -Wextra egdb/cluster_jobs/apri2_shmem.cpp -o "$SCRATCH/shmem"
mkdir -p "$SCRATCH/v"
for d in egdb egdb_raw core; do cp -r "$SRC/$d" "$SCRATCH/v/$d"; done
python3 - "$SCRATCH/v/egdb/src/image.cpp" <<'PY'
import pathlib,re,sys
p=pathlib.Path(sys.argv[1]);s=p.read_text()
s=re.sub(r'^std::uint64_t rounded_huge[^\n]*\n','',s,flags=re.M)
for name in ('starts_at','meta_at','buckets_at','size'):
    s=s.replace('h.'+name+' = rounded_huge(', 'h.'+name+' = rounded(')
p.write_text(s)
PY
build() {
  local v=$1
  cmake -S "$SCRATCH/v/egdb" -B "$SCRATCH/$v" -G Ninja -DCMAKE_BUILD_TYPE=Release
  cmake --build "$SCRATCH/$v" --target egdb_apertura egdb_bench_native egdb_db_tests_native egdb_unit_tests egdb_raw_synthetic_writer
  "$SCRATCH/$v/egdb_raw_synthetic_writer" --write-synthetic "$SCRATCH/synthetic_$v"
  "$SCRATCH/$v/egdb_unit_tests" --synthetic "$SCRATCH/synthetic_$v"
}
build base > "$OUT/build_base.log" 2>&1
python3 - "$SCRATCH/v/egdb/src/image.cpp" <<'PY'
import pathlib,sys
p=pathlib.Path(sys.argv[1]);s=p.read_text()
at='std::uint64_t rounded(std::uint64_t x) { return (x + kAlign - 1) / kAlign * kAlign; }'
assert s.count(at)==1
s=s.replace(at, at+'\nstd::uint64_t rounded_huge(std::uint64_t x) { constexpr std::uint64_t a = 2u << 20; return (x + a - 1) / a * a; }')
for name in ('starts_at','meta_at','buckets_at','size'):
    a='h.'+name+' = rounded(';assert s.count(a)==1;s=s.replace(a,'h.'+name+' = rounded_huge(')
p.write_text(s)
PY
build aligned > "$OUT/build_aligned.log" 2>&1
for v in base aligned; do
  "${PIN[@]}" "$SCRATCH/$v/egdb_apertura" egdb "$FULL" --indice "$SCRATCH/image_$v" --posizioni 1000 > "$OUT/image_$v.log"
done
for attempt in $(seq 1 24); do awk '{exit !($1 <= 2)}' /proc/loadavg && break; sleep 5; done
if ! awk '{exit !($1 <= 2)}' /proc/loadavg; then echo 'nodo occupato: misure da ripetere'; exit 0; fi
for rep in 1 2 3; do
  echo "ripetizione $rep carico $(cut -d' ' -f1-3 /proc/loadavg)"
  for v in private disk_base shared_base disk_aligned shared_aligned; do
    variant=base; [[ $v != *aligned ]] || variant=aligned
    B="$SCRATCH/$variant/egdb_bench_native"; I="$SCRATCH/image_$variant"; opts=()
    [ "$v" = private ] || opts=(--index-image "$I")
    if [[ $v == shared* ]]; then
      opts=(--index-image @IMAGE@)
      "${PIN[@]}" "$SCRATCH/shmem" "$I" 1 serial "$B" --db "$FULL" "${opts[@]}" --n 1000000 --raw-n 20000 --reps 5 --pieces 9-10 --workloads random,search > "$OUT/bench_${v}_$rep.tsv" 2> "$OUT/${v}_$rep.log"
    else
      "${PIN[@]}" "$B" --db "$FULL" "${opts[@]}" --n 1000000 --raw-n 20000 --reps 5 --pieces 9-10 --workloads random,search > "$OUT/bench_${v}_$rep.tsv"
    fi
  done
done
"$SCRATCH/shmem" "$SCRATCH/image_aligned" 8 parallel "$SCRATCH/aligned/egdb_apertura" egdb "$FULL" --indice @IMAGE@ --posizioni 10000 > "$OUT/otto.log" 2> "$OUT/otto_memoria.log"
DAMA_EGDB_DIR="$FULL" "${PIN[@]}" "$SCRATCH/shmem" "$SCRATCH/image_aligned" 1 serial "$SCRATCH/aligned/egdb_db_tests_native" full > "$OUT/full_aligned.log" 2>&1
echo "carico finale $(cut -d' ' -f1-3 /proc/loadavg)"
