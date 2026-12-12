# docs/CAMPAGNA.md 29: common body of the explicit CONFIG changes of the White campaign (sourced; IMPOSTA and
# APPLICA set by the caller).  APPLICA=0: on a copy of the small files on the job's scratch (the live state is only
# read); APPLICA=1: on the live state.  Guide and helper STOPPED (configura refuses otherwise).
set -euo pipefail
S=/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagna2/W
[ -f "$S/CONFIG.json" ] || { echo "nessuno stato in $S (nodo sbagliato?)"; exit 2; }
if pgrep -u "$(id -u)" -f "campagna.py (esegui|aiuta) $S" > /dev/null; then echo "guida o aiutante vivi su $S: fermarli prima"; exit 2; fi
C=(python3 -I -B "$SRC/campagna/campagna.py")
sha256sum "$S/CONFIG.json" "$S/registro.log" > "$OUT/prima.sha256"
cp "$S/CONFIG.json" "$OUT/CONFIG.prima.json"
cp "$S/registro.log" "$OUT/registro.prima.log"
if [ "$APPLICA" = 1 ]; then
  D="$S"
else
  D="$SCRATCH/W"
  mkdir -p "$D/certificati"
  cp -r "$S/CONFIG.json" "$S/registro.log" "$S/scheletri" "$D/"
  for x in ripiego config_storia; do [ -d "$S/$x" ] && cp -r "$S/$x" "$D/"; done
  [ -d "$S/aiuto" ] && mkdir -p "$D/aiuto/unita" && cp -r "$S/aiuto/unita/." "$D/aiuto/unita/"
fi
"${C[@]}" configura "$D" "${IMPOSTA[@]}" | tee "$OUT/configura.txt"
"${C[@]}" stato "$D" --aperte > "$OUT/aperte.txt"
cp "$D/CONFIG.json" "$D/registro.log" "$D/riassunto.txt" "$OUT/"
sha256sum "$D/CONFIG.json" "$D/registro.log" > "$OUT/dopo.sha256"
if [ "$APPLICA" != 1 ]; then
  python3 -I -B "$SRC/campagna/strumenti/prova_a_secco.py" "$D" > "$OUT/prova_a_secco.txt" 2>&1 || true
  cmp -s "$S/registro.log" "$OUT/registro.prima.log" && cmp -s "$S/CONFIG.json" "$OUT/CONFIG.prima.json" \
    && echo "stato vivo non toccato (registro e CONFIG identici)"
fi
