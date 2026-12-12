# Probe 2: composition and per-operation cost of every 9- and 10-piece slice on random positions; the dense
# prototype on the 9-piece slices 0405 (kings only) and 0414 (one man), with their closures;
# what the node gives a 28-core job (CPUs, scratch throughput).
#   SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_lungo.sh progetto-db 28 60 190 tools/progetto_db/job_nove.sh verify egdb_raw docs tools
. "$SRC/tools/progetto_db/comune.sh"
echo "== nodo"
grep -e Cpus_allowed_list -e Mems_allowed_list /proc/self/status
lscpu | grep -e '^CPU(s)' -e 'Thread(s)' -e 'Core(s)' -e 'Socket(s)' -e 'Model name' -e 'NUMA node'
lscpu -p=CPU,CORE,SOCKET | grep -v '^#' | awk -F, '{print $1 ":" $2 ":" $3}' | tr '\n' ' ' | cut -c1-900; echo
free -g | head -2
df -h /scratch_local | tail -1
ls -d /scratch_cpu0* 2>&1 | head -5
echo "== stima 9-10 pezzi (posizioni casuali)"
"$T" stima --db "$DAMA_EGDB_FULL" --uscita "$OUT/stima.tsv" --pezzi 9,10 --n "${STIMA_N:-100000}" --thread "$NCPUS" 2>&1 | tail -3
wc -l "$OUT/stima.tsv"
echo "== ${DENSO_BERSAGLI:-0405,0414}"
mkdir -p "$OUT/p9"
timeout "${DENSO_SECONDI:-2600}" "$T" risolvi --db "$DAMA_EGDB_FULL" --uscita "$OUT/p9" --bersagli "${DENSO_BERSAGLI:-0405,0414}" \
  --thread "$NCPUS" --db-pezzi 9 --campione 2000 --scrivi 0405,0414 --lavoro "$SCRATCH" 2>&1
echo "uscita $?"
confronta "$OUT/p9"; totali "$OUT/p9/denso.tsv"
for f in "$SCRATCH"/E_*.bin; do
  [ -f "$f" ] || continue
  echo "$(basename "$f") byte $(stat -c %s "$f") zstd-1 $(zstd -1 -T8 -c "$f" | wc -c) gzip-1 $(gzip -1 -c "$f" | wc -c)"
done
echo "== disco locale (scratch)"
dd if=/dev/zero of="$SCRATCH/t.bin" bs=1M count=20000 oflag=direct 2>&1 | tail -1
dd if="$SCRATCH/t.bin" of=/dev/null bs=1M iflag=direct 2>&1 | tail -1
python3 - "$SCRATCH/t.bin" <<'EOF'
import mmap, os, random, sys, time
f = sys.argv[1]
size = os.path.getsize(f)
fd = os.open(f, os.O_RDONLY | os.O_DIRECT)
m = mmap.mmap(-1, 1 << 16)
random.seed(1)
t0 = time.time()
n = 2000
for _ in range(n):
    os.preadv(fd, [m], random.randrange(0, size // 65536) * 65536)
dt = time.time() - t0
print("letture casuali dirette da 64 KiB: %d in %.2f s, %.3f ms l'una" % (n, dt, 1000 * dt / n))
EOF
rm -f "$SCRATCH/t.bin"
# Another node's scratch as seen from this node (read-only: 4 GB of the largest database file there).
for n in cpu04 cpu05; do
  d=/scratch_$n/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/db_2_10
  [ "$(hostname -s)" != "$n" ] && [ -d "$d" ] || continue
  big=$(ls -S "$d" | head -1)
  echo "da $n: $big"
  dd if="$d/$big" of=/dev/null bs=1M count=4000 2>&1 | tail -1
  break
done
(cd "$OUT" && find p9 stima.tsv -type f | sort | xargs sha256sum) > "$OUT/digest.txt"
sha256sum "$OUT/digest.txt"
