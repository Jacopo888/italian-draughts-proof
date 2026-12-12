# docs/CAMPAGNA.md 28: common body of ritorno_bianco_secco.sh (APPLICA=0: on a copy of the small files on the
# job's scratch) and ritorno_bianco.sh (APPLICA=1: on the live state).  Run on the node of the campaign with
# guide and helper STOPPED.  Order: the explicit CONFIG change (`configura`), then `ritorna` to the gen 1
# skeleton.  Nothing else is touched: certificates, job folders and the pool stay as they are.
set -euo pipefail
S=/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagna2/W
GEN1=799ed7e32c0d01d38f106484b51de1245b2e0f9477ef93c62d0235bc992505a0
[ -f "$S/CONFIG.json" ] || { echo "nessuno stato in $S (nodo sbagliato?)"; exit 2; }
if pgrep -u "$(id -u)" -f "campagna.py (esegui|aiuta) $S" > /dev/null; then echo "guida o aiutante vivi su $S: fermarli prima"; exit 2; fi
# the CONFIG of docs/CAMPAGNA.md 28.4 (one value per threshold: 15, 30, 60 minutes)
IMPOSTA=(--imposta ordine_ripiego=soglie --imposta soglie=15,30,60
         --imposta core2p=13,13,13 --imposta tabella2p=49152,49152,49152 --imposta archivio2p=20480,36864,65536
         --imposta secondi2p=900,1800,3600 --imposta picco2p_gb=105,130,165 --imposta memoria2p_gb=195)
C=(python3 -I -B "$SRC/campagna/campagna.py")
sha256sum "$S/CONFIG.json" "$S/registro.log" > "$OUT/prima.sha256"
cp "$S/CONFIG.json" "$OUT/CONFIG.prima.json"
cp "$S/registro.log" "$OUT/registro.prima.log"
if [ "$APPLICA" = 1 ]; then
  D="$S"
else
  D="$SCRATCH/W"                      # the small files only: CONFIG, ledger, skeletons, fallback files, aiuto/
  mkdir -p "$D/certificati"
  cp -r "$S/CONFIG.json" "$S/registro.log" "$S/scheletri" "$S/ripiego" "$D/"
  [ -d "$S/aiuto" ] && mkdir -p "$D/aiuto/unita" && cp -r "$S/aiuto/unita/." "$D/aiuto/unita/"
fi
"${C[@]}" configura "$D" "${IMPOSTA[@]}" | tee "$OUT/configura.txt"
"${C[@]}" ritorna "$D" --scheletro "$GEN1" | tee "$OUT/ritorna.txt"
"${C[@]}" stato "$D" --aperte > "$OUT/aperte.txt"
cp "$D/CONFIG.json" "$D/registro.log" "$D/riassunto.txt" "$OUT/"
sha256sum "$D/CONFIG.json" "$D/registro.log" > "$OUT/dopo.sha256"
if [ "$APPLICA" != 1 ]; then
  python3 -I -B "$SRC/campagna/strumenti/prova_a_secco.py" "$D" > "$OUT/prova_a_secco.txt" 2>&1 || true
  cmp -s "$S/registro.log" "$OUT/registro.prima.log" && cmp -s "$S/CONFIG.json" "$OUT/CONFIG.prima.json" \
    && echo "stato vivo non toccato (registro e CONFIG identici)"
fi
