#!/usr/bin/env bash
# docs/CAMPAGNA.md 35: on the RECEIVING node, import the other node's proofs (copied by trasferisci_nero.sh into
# $ARCHIVIO/da_<other node>) into this node's state: `campagna.py unisci` re-checks EVERY imported closure with the
# unmodified verifier, 26 independent processes at a time, before it counts.  Guide and helper of this node finished.
# Then the composition runs as its own job (componi_nero.sh).
#   SOL_FULLDB=1 SOL_HOST=<receiving node> scripts/cluster/sol_lungo.sh importab 28 600 200 campagna/cluster/importa_nero.sh \
#       solver core egdb egdb_raw verify ref corpus scripts docs tools campagna
# DA=<other node> (default: the only da_* folder there).  ARCHIVIO: production, or a test folder.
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
I=${IMPORTA:-$(ls -d "$ARCHIVIO"/da_* 2>/dev/null | head -1)}
[ -f "$I/TRASFERITO" ] || { echo "nessuna copia completa da importare in $ARCHIVIO/da_* (TRASFERITO manca)"; exit 2; }
if [ -n "${BIN_PRONTI:-}" ]; then
  V="$BIN_PRONTI/dama_verify"
else
  { cmake -S "$SRC/verify" -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release
    cmake --build "$SCRATCH/b-verify" --target dama_verify; } > "$OUT/build.log" 2>&1 || { echo "compilazione fallita"; exit 3; }
  V="$SCRATCH/b-verify/dama_verify"
fi
C=(python3 -I -B "$SRC/campagna/campagna.py")
echo "importo $I in $S ($(cat "$I/TRASFERITO"))"
T0=$(date +%s)
/usr/bin/time -v -o "$OUT/unisci.time" "${C[@]}" unisci "$S" "$I/registro.log" --pozzo "$I/certificati" \
    --verificatore "$V" --db "$DAMA_EGDB_FULL" --paralleli "${PARALLELI:-26}" > "$OUT/unisci.log" 2>&1
rc=$?
echo "unisci codice $rc in $(( $(date +%s) - T0 )) s"; tail -3 "$OUT/unisci.log"
"${C[@]}" stato "$S" > "$OUT/stato.txt" 2>&1
cp "$S/riassunto.txt" "$S/registro.log" "$OUT/" 2>/dev/null
exit $rc
