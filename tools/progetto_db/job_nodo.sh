# Probe 3: what a compute node sees of the other nodes' disks (read-only), and what two threads on one
# core give: the same run (every slice with 2-6 pieces) with 28 threads on 28 cores and on 14 cores.
#   SOL_FULLDB=1 SOL_HOST=cpu04 scripts/cluster/sol_lungo.sh progetto-db 28 40 100 tools/progetto_db/job_nodo.sh verify egdb_raw docs tools
. "$SRC/tools/progetto_db/comune.sh"
echo "== dischi visti dal nodo $(hostname -s)"
mount | grep -i -e scratch -e beegfs -e ' /work' | cut -c1-170
df -h /beegfs /work /scratch_local 2>&1 | cut -c1-120
for d in /beegfs/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md} /scratch_cpu03 /scratch_cpu05 /net; do
  if [ -e "$d" ]; then echo "$d: esiste, scrivibile: $([ -w "$d" ] && echo si || echo no)"; else echo "$d: non esiste"; fi
done
for n in cpu03 cpu05; do
  [ "$(hostname -s)" = "$n" ] && continue
  echo "ssh $n: $(timeout 10 ssh -o BatchMode=yes -o ConnectTimeout=5 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR "$n" hostname 2>&1 | tail -1 | cut -c1-120)"
done
echo "carico: $(cut -d' ' -f1-3 /proc/loadavg)"
for cpus in 0-27 0-13,56-69 0-27; do
  d="$OUT/ht_$(echo "$cpus" | tr ',' '_')_$RANDOM"
  mkdir -p "$d"
  echo "== 28 thread sulle CPU $cpus"
  taskset -c "$cpus" "$T" risolvi --db "$DAMA_EGDB_FULL" --uscita "$d" --tutte 6 --thread "$NCPUS" --db-pezzi 8 2>&1 | tail -1
  totali "$d/denso.tsv"
done
echo "carico: $(cut -d' ' -f1-3 /proc/loadavg)"
