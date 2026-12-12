# Opening the database, job 4 (label apri): lookup speed with the index image,
# (job 36625; the options --senza-huge / --no-index-image-huge used here were
# removed afterwards: MADV_COLLAPSE is refused on these nodes),
# 4 KiB file pages vs huge pages (MADV_COLLAPSE) vs a private THP copy.
# Run with SOL_FULLDB=1. Baseline binaries from job 1 in $BUILD/bin.
set -euo pipefail
export HOME="$SCRATCH/home"; mkdir -p "$HOME"
export CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
FULL=${DAMA_EGDB_FULL:?}; DB28=$DAMA_EGDB_DIR; X="$BUILD/bin"
uname -r; cat /sys/kernel/mm/transparent_hugepage/enabled /sys/kernel/mm/transparent_hugepage/defrag
cat /sys/kernel/mm/transparent_hugepage/shmem_enabled 2>/dev/null || true
grep -i -E "CONFIG_READ_ONLY_THP_FOR_FS|CONFIG_TRANSPARENT_HUGEPAGE=" /boot/config-$(uname -r) 2>/dev/null || true
df -h "$SCRATCH" | tail -1
{
cmake -S egdb -B "$SCRATCH/n-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build "$SCRATCH/n-egdb" --target egdb_apertura egdb_bench_native egdb_db_tests_native
} > "$OUT/build.log" 2>&1 || { tail -40 "$OUT/build.log"; exit 1; }
NA="$SCRATCH/n-egdb/egdb_apertura"; NB="$SCRATCH/n-egdb/egdb_bench_native"; BB="$X/base-egdb_bench_native"
IMG="$SCRATCH/indice-2-10"; IMG28="$SCRATCH/indice-2-8"
"$NA" egdb "$FULL" --indice "$IMG" --posizioni 10 --senza-huge | grep apertura
"$NA" egdb "$DB28" --indice "$IMG28" --posizioni 10 --pezzi 7-8 --senza-huge | grep apertura
echo "== apertura con l'immagine: senza huge, con huge (collapse), con copia THP; poi 28 insieme con huge"
for v in senza-huge huge huge copia-thp; do
  F=(); [ $v = senza-huge ] && F=(--senza-huge); [ $v = copia-thp ] && F=(--copia-thp)
  echo "-- $v"; "$NA" egdb "$FULL" --indice "$IMG" --posizioni 1000 --fette 3 "${F[@]}" | grep -v letture_2
done
rm -f "$SCRATCH"/g_*
t0=$(date +%s.%N)
for i in $(seq 1 28); do ( "$NA" egdb "$FULL" --indice "$IMG" --posizioni 1000 --fette 3 --seme $i > "$SCRATCH/g_$i" ) & done; wait
t1=$(date +%s.%N)
echo "28 insieme (huge): $(python3 -c "print(round($t1 - $t0, 3))") s; $(grep -h 'fase apertura' "$SCRATCH"/g_* | awk '{w+=$4;a+=$20;n++} END {printf "media wall %.4f anonima_mib %.1f", w/n, a/n}')"
grep -E "AnonHugePages|FilePmdMapped|FileHugePages|ShmemHugePages" /proc/meminfo || true
echo "== egdb_bench_native 9-10 e 2-8: prima / immagine senza huge / immagine huge / immagine copia THP / senza immagine (alternati)"
for rep in 1 2 3; do
  for v in prima dopo immagine_4k immagine_huge immagine_copia; do
    for s in 910 28; do
      D="$FULL"; P=9-10; I="$IMG"; [ $s = 28 ] && D="$DB28" && P=2-8 && I="$IMG28"
      case $v in prima) B=("$BB");; dopo) B=("$NB");; immagine_4k) B=("$NB" --index-image "$I" --no-index-image-huge);;
        immagine_huge) B=("$NB" --index-image "$I");; immagine_copia) B=("$NB" --index-image "$I" --index-image-huge-copy);; esac
      "${B[@]}" --db "$D" --n 1000000 --raw-n 20000 --reps 3 --pieces $P --workloads random,search > "$OUT/b${s}_${v}_$rep.tsv"
    done
  done
done
for s in 910 28; do echo "== $s (cpu ns per lookup, mediane delle ripetizioni)"; for v in prima dopo immagine_4k immagine_huge immagine_copia; do
  awk -F'\t' -v v=$v '$5=="median" && $2!="egdb_raw" {k=$1" "$2; a[k]=a[k]" "$12} END {for (k in a) print k, v, a[k]}' "$OUT"/b${s}_${v}_*.tsv; done | sort; done
grep -h "index image" "$OUT"/b910_immagine_*_1.tsv "$OUT"/b28_immagine_*_1.tsv || true
echo "== egdb full test through the image (huge pages)"
DAMA_EGDB_DIR="$FULL" DAMA_EGDB_INDEX_IMAGE="$IMG" "$SCRATCH/n-egdb/egdb_db_tests_native" full 2>&1 | tail -3
echo "carico: $(cut -d' ' -f1-3 /proc/loadavg)"
