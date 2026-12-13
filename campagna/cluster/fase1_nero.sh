#!/usr/bin/env bash
# docs/CAMPAIGN.md 36: PHASE A of the Black campaign on one node: stage 1 only (`esegui --fase 1`) on that node's shard
# state, CONFIG budget1 2e8 and processi1 24, in ONE big-memory job (scripts/cluster/sol_grande.sh, up to 440 GB) with
# nothing else of ours on the node; no helper.  At 2e8 a single job peaks at ~17 GB (table and archive capped): 24 x 17 =
# 408 GB in the worst case, which a 200 GB job does not hold (§34.4).
#   SOL_FULLDB=1 SOL_HOST=<node> scripts/cluster/sol_grande.sh fase1b-a 28 1800 440 campagna/cluster/fase1_nero_a.sh \
#       solver core egdb egdb_raw verify ref manager scripts tools docs campagna _libro_carico
# While it runs, $S/FASE1_IN_CORSO exists and the phase-B guide (campagna_nero.sh) refuses to start; it is removed only
# when every exit of the shard has its stage-1 outcome and every stage-1 certificate its verdict (the single jobs'
# certificates are checked by the unmodified verifier as they are collected, as always).  A job killed half-way leaves
# the mark: relaunch this same command (finished single jobs are kept, killed ones rerun).
# Memory: every 10 s the sum of the workers' RSS and the node's free memory go to OUT/memoria_fase1.tsv; the guide's own
# stop for low node memory (memoria_libera_min_gb) stays on.
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME"
: "${DAMA_EGDB_FULL:?serve il database completo}"
: "${PARTE:?PARTE a|b (fase1_nero_a.sh / fase1_nero_b.sh)}"
export ARCHIVIO="${ARCHIVIO:-/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagnaB}"
case "$ARCHIVIO" in
  /scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagnaB|/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/provanero|/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/provanero2) ;;
  *) echo "ARCHIVIO non ammesso"; exit 2;;
esac
S="$ARCHIVIO/B"
STATO0=${STATO0:-$SRC/_libro_carico/campagna/B_$PARTE}
[ -d "$S" ] || { mkdir -p "$ARCHIVIO"; cp -r "$STATO0" "$S"; }
grep -q "^parte $PARTE " "$S/parte.txt" || { echo "lo stato in $S non e' la parte $PARTE"; exit 2; }
[ -d "$S/aiuto" ] && [ -n "$(ls "$S/aiuto/unita" 2>/dev/null)" ] && { echo "prese di un aiutante in $S/aiuto: fase B gia' avviata?"; exit 2; }
touch "$S/FASE1_IN_CORSO"
if [ -n "${BIN_PRONTI:-}" ]; then
  B="$BIN_PRONTI"
else
  mkdir -p "$BUILD/bin"
  {
    cmake -S "$SRC/verify" -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release
    cmake --build "$SCRATCH/b-verify" --target dama_verify
    cmake -S "$SRC/egdb_raw" -B "$SCRATCH/b-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release
    cmake --build "$SCRATCH/b-egdb" --target egdb_tool
    cmake -S "$SRC/solver" -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$SCRATCH/b-verify/dama_verify"
    cmake --build "$SCRATCH/b-solver" --target dama_solver
  } > "$OUT/build.log" 2>&1
  B="$BUILD/bin"
  cp "$SCRATCH/b-verify/dama_verify" "$SCRATCH/b-egdb/egdb_tool" "$SCRATCH/b-solver/dama_solver" "$B/"
fi
sha256sum "$B/dama_solver" "$B/dama_verify" > "$OUT/binari.sha256"
C=(python3 -I -B "$SRC/campagna/campagna.py")
(
  echo -e "t\tlavori\trss_somma_gb\trss_max_gb\tlibera_nodo_gb"
  T0=$(date +%s)
  while sleep 10; do
    r=$(for p in $(pgrep -x dama_solver); do awk '/VmRSS/ {print $2}' /proc/$p/status 2>/dev/null; done | \
        awk '{s += $1; if ($1 > m) m = $1; n++} END {printf "%d\t%.2f\t%.2f", n, s / 1048576, m / 1048576}')
    echo -e "$(( $(date +%s) - T0 ))\t$r\t$(awk '/MemAvailable/ {printf "%.1f", $2 / 1048576}' /proc/meminfo)"
  done
) > "$OUT/memoria_fase1.tsv" &
SORV=$!
trap 'kill $SORV 2>/dev/null || true' EXIT
rc=0
"${C[@]}" esegui "$S" --fase 1 --risolutore "$B/dama_solver" --verificatore "$B/dama_verify" --egdb-tool "$B/egdb_tool" \
    --db "$DAMA_EGDB_FULL" --specchio "$OUT" --core-lavoro "$NCPUS" || rc=$?
"${C[@]}" stato "$S" --aperte > "$OUT/aperte.txt" 2>&1 || true
cp "$S/riassunto.txt" "$S/lanci.log" "$OUT/" 2>/dev/null || true
sort -t$'\t' -k3 -g "$OUT/memoria_fase1.tsv" | tail -1 | sed 's/^/picco della somma RSS (t lavori somma max libera): /'
if [ "$rc" -eq 5 ] || [ -f "$S/ARRESTO.txt" ]; then echo "ARRESTO AUTOMATICO: $(cat "$S/ARRESTO.txt" 2>/dev/null)"; exit 5; fi
# complete only if no exit is still without its stage-1 outcome and no certificate waits for its verdict
if "${C[@]}" stato "$S" --uscite | awk '$2 == "non_provata" || $2 == "da_verificare" {n++} END {exit n > 0}'; then
  rm -f "$S/FASE1_IN_CORSO"
  echo "FASE A COMPLETA: $(grep quadro "$S/riassunto.txt"); avviare la fase B (avvia_fase_b_nero.sh)"
else
  echo "fase A non completa: rilanciare lo stesso comando"
fi
