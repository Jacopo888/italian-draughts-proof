# Review baseline, immutable input databases. Run with SOL_FULLDB=1, label apri2.
set -euo pipefail
export CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
FULL=${DAMA_EGDB_FULL:?}
mkdir -p "$BUILD/apri2-base"
mkdir -p "$SCRATCH/base"
tar -xzf egdb/cluster_jobs/apri2_base.tar.gz -C "$SCRATCH/base"
{
cmake -S "$SCRATCH/base/egdb" -B "$SCRATCH/egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build "$SCRATCH/egdb" --target egdb_apertura egdb_bench_native
cmake -S "$SCRATCH/base/egdb_raw" -B "$SCRATCH/raw" -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build "$SCRATCH/raw" --target egdb_tool
} > "$OUT/build.log" 2>&1
cp "$SCRATCH/egdb/egdb_apertura" "$SCRATCH/egdb/egdb_bench_native" "$SCRATCH/raw/egdb_tool" "$BUILD/apri2-base/"
sha256sum "$BUILD/apri2-base/"* > "$OUT/binari.sha256"
A="$SCRATCH/egdb/egdb_apertura"
for rep in 1 2 3; do
  echo "ripetizione $rep carico $(cut -d' ' -f1-3 /proc/loadavg)"
  "$A" passi "$FULL"
  for k in 1 3 51; do
    echo "fette $k"
    "$A" raw "$FULL" --pigra --posizioni 1000 --fette "$k" --seme 7
  done
  "$A" egdb "$FULL" --indice "$SCRATCH/image" --posizioni 1000 --fette 3
done
for rep in 1 2; do
  for variant in private image copy; do
    opts=(); [ "$variant" = private ] || opts=(--index-image "$SCRATCH/image")
    [ "$variant" != copy ] || opts+=(--index-image-huge-copy)
    "$SCRATCH/egdb/egdb_bench_native" --db "$FULL" "${opts[@]}" --n 1000000 --raw-n 20000 --reps 3 --pieces 9-10 --workloads random,search > "$OUT/bench_${variant}_${rep}.tsv"
  done
done
uname -r
cat /sys/kernel/mm/transparent_hugepage/{enabled,shmem_enabled}
grep -E 'HugePages|Hugepagesize|ShmemHugePages|FileHugePages' /proc/meminfo || true
cat /proc/sys/vm/hugetlb_shm_group
findmnt -t hugetlbfs,tmpfs
echo "carico finale $(cut -d' ' -f1-3 /proc/loadavg)"
