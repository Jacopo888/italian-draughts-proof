#!/usr/bin/env bash
# docs/CAMPAIGN.md 35: copy of one node's Black state (pool and ledger) to the other node's disk, for the final import.
# Runs ON THE LOGIN NODE (the only machine that mounts every node's disk as /scratch_cpuNN; compute nodes do not, and
# /work is not for certificates).  Guide and helper of the SOURCE state must be finished (no sol-campagnab-* /
# sol-aiutanteb-* job of that node in qstat): the script refuses if the source ledger changes while it copies.
#   ssh <cluster> 'bash -s' < campagna/cluster/trasferisci_nero.sh -- cpu03 cpu05          # from cpu03 to cpu05
# Low priority (nice 19, ionice idle), bandwidth limit BWLIMIT (rsync --bwlimit, KiB/s; default 102400 = 100 MiB/s),
# resumable (run it again: rsync --partial skips what is complete), then a checksum pass (rsync -c dry run: nothing may
# differ) and the SHA-256 of the copied ledger.  Writes to /scratch_cpu<TO>/<user>/dama/campagna/campagnaB/da_<FROM>/.
set -euo pipefail
[ "${1:-}" = "--" ] && shift
DA=${1:?nodo di partenza, es. cpu03}; A=${2:?nodo di arrivo, es. cpu05}
BW=${BWLIMIT:-102400}
RADICE=${RADICE:-campagna/campagnaB}
case "$RADICE" in campagna/campagnaB|campagna/provanero|campagna/provanero2) ;; *) echo "RADICE non ammessa"; exit 2;; esac
SRC_S=${PERCORSO_DA:-/scratch_$DA/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/$RADICE/B}                 # PERCORSO_*: path test on one node only
DEST=${PERCORSO_A:-/scratch_$A/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/${RADICE##*/}/da_$DA}
[ -f "$SRC_S/registro.log" ] || { echo "nessuno stato in $SRC_S"; exit 2; }
mkdir -p "$DEST"
H0=$(sha256sum "$SRC_S/registro.log" | cut -c1-64)
echo "da $SRC_S a $DEST, limite ${BW} KiB/s, $(du -sh "$SRC_S/certificati" | cut -f1) di certificati; inizio $(date +%T)"
T0=$(date +%s)
nice -n 19 ionice -c3 rsync -a --partial --bwlimit="$BW" "$SRC_S/certificati" "$DEST/"
for f in registro.log CONFIG.json bersagli.txt parte.txt; do
  [ -f "$SRC_S/$f" ] && nice -n 19 rsync -a "$SRC_S/$f" "$DEST/"
done
echo "copia finita in $(( $(date +%s) - T0 )) s; controllo con le somme"
T1=$(date +%s)
DIFF=$(nice -n 19 ionice -c3 rsync -a -c --dry-run --itemize-changes "$SRC_S/certificati" "$DEST/" | grep -v '^\.d' || true)
[ -z "$DIFF" ] || { echo "DIFFERENZE dopo la copia:"; echo "$DIFF" | head; exit 3; }
H1=$(sha256sum "$SRC_S/registro.log" | cut -c1-64)
H2=$(sha256sum "$DEST/registro.log" | cut -c1-64)
[ "$H0" = "$H1" ] || { echo "il registro di partenza e' cambiato durante la copia: guida o aiutante ancora vivi? rifare"; exit 4; }
[ "$H0" = "$H2" ] || { echo "registro copiato diverso"; exit 3; }
echo "controllo finito in $(( $(date +%s) - T1 )) s: nessuna differenza; registro $H0"
echo "$H0 $(date +%s) $DA" > "$DEST/TRASFERITO"
