# Full database: true shared THP and a faster checksum, only experimental copies.
set -euo pipefail
trap 'rm -rf -- "$SCRATCH"' EXIT
export CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
FULL=${DAMA_EGDB_FULL:?}
mkdir -p "$SCRATCH/prima"
tar -xzf egdb/cluster_jobs/apri2_prima_shmem.tar.gz -C "$SCRATCH/prima"
g++ -O2 -std=c++20 -Wall -Wextra egdb/cluster_jobs/apri2_shmem.cpp -o "$SCRATCH/shmem"
{
cmake -S "$SCRATCH/prima/egdb" -B "$SCRATCH/current" -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build "$SCRATCH/current" --target egdb_apertura egdb_bench_native egdb_unit_tests egdb_raw_synthetic_writer
"$SCRATCH/current/egdb_raw_synthetic_writer" --write-synthetic "$SCRATCH/synthetic"
"$SCRATCH/current/egdb_unit_tests" --synthetic "$SCRATCH/synthetic"
} > "$OUT/build_current.log" 2>&1
"$SCRATCH/current/egdb_apertura" egdb "$FULL" --indice "$SCRATCH/image" --posizioni 10 > "$OUT/image_build.log"
mkdir -p "$SCRATCH/v"
tar -xzf egdb/cluster_jobs/apri2_prima_shmem.tar.gz -C "$SCRATCH/v"
mkdir -p "$SCRATCH/v/egdb/cluster_jobs"
cp egdb/cluster_jobs/apri2_map_shared.inc egdb/cluster_jobs/apri2_crc_parallel.inc "$SCRATCH/v/egdb/cluster_jobs/"
python3 - "$SCRATCH/v/egdb/src/image.cpp" <<'PY'
import pathlib,sys
p=pathlib.Path(sys.argv[1]);s=p.read_text()
s=s.replace('#include <sys/stat.h>', '#include <sys/stat.h>\n#include <sys/vfs.h>\n#include <linux/magic.h>\n#include <limits>')
s=s.replace('void write_all(', '#include "../cluster_jobs/apri2_map_shared.inc"\n\nvoid write_all(')
a='    void* p = ::mmap(nullptr, h.size, PROT_READ, MAP_SHARED, fd, 0);'
b='''    struct statfs fs{};
    const bool large_shared = options.huge_pages && !options.index_image_huge_copy &&
        ::fstatfs(fd, &fs) == 0 && fs.f_type == TMPFS_MAGIC;
    void* p = large_shared ? map_shared_image(fd, h.size) : ::mmap(nullptr, h.size, PROT_READ, MAP_SHARED, fd, 0);'''
assert s.count(a)==1;s=s.replace(a,b)
a='    const auto* base = static_cast<const std::uint8_t*>(p);'
b='''    if (large_shared) {
        ::madvise(p, h.size, MADV_HUGEPAGE);
        ::madvise(p, h.size, 25);  // MADV_COLLAPSE (Linux 6.1+), ignores shmem_enabled=never
    }
'''+a
assert s.count(a)==1;s=s.replace(a,b)
p.write_text(s)
PY
build() {
  local v=$1
  cmake -S "$SCRATCH/v/egdb" -B "$SCRATCH/$v" -G Ninja -DCMAKE_BUILD_TYPE=Release
  cmake --build "$SCRATCH/$v" --target egdb_apertura egdb_bench_native egdb_unit_tests egdb_db_tests_native
  "$SCRATCH/$v/egdb_unit_tests" --synthetic "$SCRATCH/synthetic"
}
build shared > "$OUT/build_shared.log" 2>&1
python3 - "$SCRATCH/v/egdb/src/crc32c.hpp" <<'PY'
import pathlib,sys
p=pathlib.Path(sys.argv[1]);s=p.read_text()
a='#if defined(__x86_64__) || defined(__i386__)\n__attribute__'
assert s.count(a)==1
s=s.replace(a,'#include "../cluster_jobs/apri2_crc_parallel.inc"\n'+a)
a='''#if defined(__x86_64__)
    for (; n >= 8; n -= 8, p += 8) {'''
b='''#if defined(__x86_64__)
    if (n >= (1u << 20)) {
        const std::size_t part = n / 24 * 8;
        std::uint32_t a = c, b = ~0u, d = ~0u;
        for (std::size_t i = 0; i < part; i += 8) {
            std::uint64_t x, y, z;
            std::memcpy(&x, p + i, 8);
            std::memcpy(&y, p + part + i, 8);
            std::memcpy(&z, p + 2 * part + i, 8);
            a = static_cast<std::uint32_t>(_mm_crc32_u64(a, x));
            b = static_cast<std::uint32_t>(_mm_crc32_u64(b, y));
            d = static_cast<std::uint32_t>(_mm_crc32_u64(d, z));
        }
        c = ~image_crc_join(image_crc_join(~a, ~b, part), ~d, part);
        p += 3 * part;
        n -= 3 * part;
    }
    for (; n >= 8; n -= 8, p += 8) {'''
assert s.count(a)==1;p.write_text(s.replace(a,b))
PY
build parallel > "$OUT/build_parallel.log" 2>&1
for attempt in $(seq 1 24); do awk '{exit !($1 <= 2)}' /proc/loadavg && break; sleep 5; done
if ! awk '{exit !($1 <= 2)}' /proc/loadavg; then echo 'nodo occupato: misure da ripetere'; exit 0; fi
for rep in 1 2 3; do
  echo "ripetizione $rep carico $(cut -d' ' -f1-3 /proc/loadavg)"
  for v in current shared parallel; do
    A="$SCRATCH/$v/egdb_apertura"
    echo "variante $v disco"; "$A" egdb "$FULL" --indice "$SCRATCH/image" --posizioni 1000 --fette 3
    echo "variante $v shmem"; "$SCRATCH/shmem" "$SCRATCH/image" 3 serial "$A" egdb "$FULL" --indice @IMAGE@ --posizioni 1000 --fette 3
  done
  for v in private disk shmem copy; do
    B="$SCRATCH/parallel/egdb_bench_native"; opts=()
    case $v in disk) opts=(--index-image "$SCRATCH/image");; shmem) opts=(--index-image @IMAGE@);; copy) opts=(--index-image "$SCRATCH/image" --index-image-huge-copy);; esac
    if [ "$v" = shmem ]; then
      "$SCRATCH/shmem" "$SCRATCH/image" 1 serial "$B" --db "$FULL" "${opts[@]}" --n 2000000 --raw-n 20000 --reps 3 --pieces 9-10 --workloads random,search > "$OUT/bench_${v}_$rep.tsv" 2> "$OUT/shmem_$rep.log"
    else
      "$B" --db "$FULL" "${opts[@]}" --n 2000000 --raw-n 20000 --reps 3 --pieces 9-10 --workloads random,search > "$OUT/bench_${v}_$rep.tsv"
    fi
  done
done
# Instrumented separate runs: page sizes and actual sharing, not timings.
"$SCRATCH/shmem" "$SCRATCH/image" 8 parallel "$SCRATCH/parallel/egdb_apertura" egdb "$FULL" --indice @IMAGE@ --posizioni 10000 --fette 3 > "$OUT/otto.log" 2> "$OUT/otto_memoria.log"
DAMA_EGDB_DIR="$FULL" "$SCRATCH/shmem" "$SCRATCH/image" 1 serial "$SCRATCH/parallel/egdb_db_tests_native" full > "$OUT/full_shmem.log" 2>&1
echo "carico finale $(cut -d' ' -f1-3 /proc/loadavg)"
