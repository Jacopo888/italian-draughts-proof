# Riverifica, con il verificatore NON modificato, del certificato conservato in diagnosi/ dopo l'arresto
# delle 08:12:58 del 19 novembre (lavoro 37211 fermato con qdel mentre la verifica era in corso).
set -uo pipefail
D=/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagna2/W/diagnosi/3a129fe996f7b27a928c1f76-t1-a2fc6ccc36dc29ff/u
B=$BUILD/bin
: "${DAMA_EGDB_FULL:?serve il database completo}"
sha256sum "$B/dama_verify" "$D/certificato.bin"
ls -la "$D"
/usr/bin/time -v -o "$OUT/verifica.time" "$B/dama_verify" cert --richiesta NON_PERDE W \
  "W:W14,19,22,23,24,25,26,27,29,30,31,32:B1,2,3,4,5,6,7,8,9,12,13" --db kingsrow2 "$DAMA_EGDB_FULL" \
  --memoria 4096 "$D/certificato.bin" > "$OUT/verifica.log" 2> "$OUT/verifica.err"
echo "codice di uscita del verificatore: $?"
echo "prima riga: $(head -1 "$OUT/verifica.log")"
head -8 "$OUT/verifica.log" | cut -c1-200
grep -E "Elapsed|Maximum resident" "$OUT/verifica.time"
