#!/usr/bin/env bash
# docs/CAMPAGNA.md 32.4: memory of stage 1 with 26 single jobs at once and a limit of 2e8 expansions (the audit's
# proposal, docs/RAGGI_X_CAMPAGNA.md 2.4: 9-17 GB per job at 2e8, never measured as a sum).  ONE short job, NOT the
# campaign: 52 Black exits with 24 pieces (two waves of 26), state _libro_carico/campagna/misurafase1 (git-ignored;
# CONFIG budget1 2e8, processi1 24 since 37574), the campaign's own `esegui --fase 1` and serial worker, the unmodified verifier.
# Every 5 s: the sum of the RSS of the workers, their number, the job's cgroup memory and the node's free memory.
# The guide is stopped if the workers' RSS sum passes LIMITE_GB (default 420: the phase-A size, 440 GB, under
# sol_grande.sh, docs/CAMPAGNA.md 36).  Run it to the end: the last rows give the wall time.
#   SOL_FULLDB=1 SOL_HOST=<node> scripts/cluster/sol_grande.sh misurafase1 28 60 440 campagna/cluster/misura_fase1_nero.sh \
#       solver core egdb egdb_raw verify ref manager scripts tools docs campagna _libro_carico
set -uo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$SCRATCH/bin"
: "${DAMA_EGDB_FULL:?serve il database completo}"
{
  cmake -S "$SRC/verify" -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release
  cmake --build "$SCRATCH/b-verify" --target dama_verify
  cmake -S "$SRC/egdb_raw" -B "$SCRATCH/b-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release
  cmake --build "$SCRATCH/b-egdb" --target egdb_tool
  cmake -S "$SRC/solver" -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$SCRATCH/b-verify/dama_verify"
  cmake --build "$SCRATCH/b-solver" --target dama_solver
} > "$OUT/build.log" 2>&1 || { echo "compilazione fallita"; exit 3; }
B="$SCRATCH/bin"
cp "$SCRATCH/b-verify/dama_verify" "$SCRATCH/b-egdb/egdb_tool" "$SCRATCH/b-solver/dama_solver" "$B/"
sha256sum "$B"/* > "$OUT/binari.sha256"
# docs/CAMPAGNA.md 34 (two-node design): can a compute node read the other nodes' local disks?
{ for n in 1 2 3 4 5; do printf 'cpu0%s ' "$n"; timeout 20 ls -d "/scratch_cpu0$n/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}" 2>&1 | head -1; done
  timeout 20 df -h /scratch_cpu0* 2>&1; } > "$OUT/dischi_altri_nodi.txt"
S="$SCRATCH/stato"
cp -r "$SRC/_libro_carico/campagna/misurafase1" "$S"
# the job's cgroup: memory.current includes the page cache (database files, reclaimable: 168 GB at the start of 37571),
# so the guard and the figure that matters are the cgroup's anonymous memory (memory.stat anon) and the workers' RSS
CGD=/sys/fs/cgroup$(cut -d: -f3 /proc/self/cgroup)
[ -f "$CGD/memory.stat" ] || CGD=/sys/fs/cgroup
python3 -I -B "$SRC/campagna/campagna.py" esegui "$S" --fase 1 --risolutore "$B/dama_solver" --verificatore "$B/dama_verify" \
    --egdb-tool "$B/egdb_tool" --db "$DAMA_EGDB_FULL" --core-lavoro "$NCPUS" > "$OUT/esegui.log" 2>&1 &
E=$!
echo -e "t\tlavori\trss_somma_gb\trss_max_gb\tcgroup_anon_gb\tcgroup_totale_gb\tlibera_nodo_gb" > "$OUT/memoria.tsv"
T0=$(date +%s)
while kill -0 "$E" 2>/dev/null; do
  r=$(for p in $(pgrep -x dama_solver); do awk '/VmRSS/ {print $2}' /proc/$p/status 2>/dev/null; done | \
      awk '{s += $1; if ($1 > m) m = $1; n++} END {printf "%d\t%.2f\t%.2f", n, s / 1048576, m / 1048576}')
  cg=$(awk '$1 == "anon" {printf "%.2f", $2 / 1073741824}' "$CGD/memory.stat" 2>/dev/null); cg=${cg:--}
  tot=$(awk '{printf "%.2f", $1 / 1073741824}' "$CGD/memory.current" 2>/dev/null || echo -)
  lib=$(awk '/MemAvailable/ {printf "%.1f", $2 / 1048576}' /proc/meminfo)
  echo -e "$(( $(date +%s) - T0 ))\t$r\t$cg\t$tot\t$lib" >> "$OUT/memoria.tsv"
  if awk -v c="$(echo "$r" | cut -f2)" -v l="${LIMITE_GB:-420}" 'BEGIN {exit !(c > l)}'; then
    echo "somma RSS dei lavoratori oltre ${LIMITE_GB:-420} GB: guida fermata"; kill -TERM "$E"; break
  fi
  sleep 5
done
wait "$E"; echo "esegui codice $? in $(( $(date +%s) - T0 )) s"
python3 -I -B "$SRC/campagna/campagna.py" stato "$S" --uscite > "$OUT/uscite.txt" 2>&1
cp "$S/registro.log" "$S/lanci.log" "$S/riassunto.txt" "$OUT/" 2>/dev/null
for f in "$S"/lavori/*/u/statistiche.txt; do
  [ -f "$f" ] && echo "$(basename "$(dirname "$(dirname "$f")")") $(awk '$1=="espansioni" || $1=="memoria_picco_rss" {printf "%s %s ", $1, $2}' "$f")"
done > "$OUT/per_lavoro.txt" 2>/dev/null
sort -t$'\t' -k5 -g "$OUT/memoria.tsv" | tail -1 | sed 's/^/picco della memoria anonima del cgroup: /'
sort -t$'\t' -k3 -g "$OUT/memoria.tsv" | tail -1 | sed 's/^/picco della somma RSS: /'
grep -c "ESITO" "$S/registro.log" | sed 's/^/righe ESITO: /'
awk '$2=="ESITO" {print $5}' "$S/registro.log" | sort | uniq -c
