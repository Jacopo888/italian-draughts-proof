#!/usr/bin/env bash
# docs/CAMPAGNA.md 32 (audit D2): the composition of the Black campaign and its ONE final check, in a small job of its
# own on the node holding the state (the state is on that node's local disk).  `campagna.py componi` writes the single
# certificate from the skeleton and the pool, exports its closure (hard links) to $ARCHIVIO/finale and runs the
# UNMODIFIED verifier once on it: `dama_verify cert --richiesta NON_PERDE B <root> --db kingsrow2 <db> --pacchetto
# <finale> <principal>`; the verdict goes to the ledger (COMPOSIZIONE) and verifica_finale.log.  No second check.
# Run only when the guide said «TUTTE LE USCITE CERTIFICATE» and neither guide nor helper is running (componi takes
# the state's lock and refuses otherwise).  The check is single-process (docs/CAMPAGNA.md 32.3): 2 cores are enough.
#
#   SOL_FULLDB=1 SOL_HOST=<node of the Black state> scripts/cluster/sol_lungo.sh componib 2 1800 200 \
#       campagna/cluster/componi_nero.sh solver core egdb egdb_raw verify ref corpus scripts docs tools campagna
# (if the measured or expected peak is above 190 GB: scripts/cluster/sol_grande.sh with up to 440 GB, one such job
#  in the whole project, on an otherwise empty node)
# ARCHIVIO may be the path-test folder (prova_nero.sh); production is the default.
set -uo pipefail
export HOME="$SCRATCH/home"
mkdir -p "$HOME"
: "${DAMA_EGDB_FULL:?serve il database completo}"
export ARCHIVIO="${ARCHIVIO:-/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagnaB}"
case "$ARCHIVIO" in
  /scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagnaB|/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/provanero|/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/provanero2) ;;
  *) echo "ARCHIVIO non ammesso"; exit 2;;
esac
S="$ARCHIVIO/B"
[ -f "$S/CONFIG.json" ] || { echo "nessuno stato in $S (nodo sbagliato?)"; exit 2; }
if [ -n "${BIN_PRONTI:-}" ]; then
  V="$BIN_PRONTI/dama_verify"
else
  { cmake -S "$SRC/verify" -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release
    cmake --build "$SCRATCH/b-verify" --target dama_verify; } > "$OUT/build.log" 2>&1 || { echo "compilazione fallita"; exit 3; }
  V="$SCRATCH/b-verify/dama_verify"
fi
sha256sum "$V" > "$OUT/verificatore.sha256"
C=(python3 -I -B "$SRC/campagna/campagna.py")
"${C[@]}" stato "$S" --aperte > "$OUT/aperte.txt" 2>&1
grep -q "da fare 0 " "$OUT/aperte.txt" || { echo "uscite ancora da certificare: nessuna composizione"; head -3 "$OUT/aperte.txt"; exit 1; }
[ -e "$ARCHIVIO/finale" ] && { echo "$ARCHIVIO/finale esiste gia': spostarlo prima (nessun file cancellato)"; exit 2; }
# memory of the check, sampled every 30 s (RSS and cgroup), next to /usr/bin/time's peak
(
  while sleep 30; do
    p=$(pgrep -n -x dama_verify) || continue
    echo "$(date +%s) $(awk '/VmRSS/ {print $2}' /proc/$p/status 2>/dev/null) $(cat /sys/fs/cgroup/memory.current 2>/dev/null || echo -)"
  done
) > "$OUT/memoria.tsv" 2>/dev/null &
SORV=$!
trap 'kill $SORV 2>/dev/null || true' EXIT
T0=$(date +%s)
/usr/bin/time -v -o "$OUT/componi.time" "${C[@]}" componi "$S" --verificatore "$V" --db "$DAMA_EGDB_FULL" \
    --esporta "$ARCHIVIO/finale" > "$OUT/componi.log" 2>&1
rc=$?
echo "componi: codice $rc in $(( $(date +%s) - T0 )) s"
cp "$S/verifica_finale.log" "$S/registro.log" "$S/riassunto.txt" "$OUT/" 2>/dev/null
cat "$OUT/componi.log"
grep -E "Elapsed|Maximum resident" "$OUT/componi.time"
du -sh "$ARCHIVIO/finale" 2>/dev/null
exit $rc
