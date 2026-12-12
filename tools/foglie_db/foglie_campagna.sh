#!/bin/bash
# Runner of tools/foglie_db on a final closure of the campaign (docs/FOGLIE_9_10.md 3).
# Called by the job scripts job_*.sh inside scripts/cluster/sol_lungo.sh, where
# SRC, BUILD, OUT, SCRATCH, NCPUS and DAMA_EGDB_FULL are defined.
#
#   foglie_campagna.sh <campagna> <W|B> <campione per strato> [<limite file>]
#
# <campagna>: the campaign folder with finale/ and <X>/registro.log, e.g.
#   /scratch_local/<user>/dama/campagna/campagna2 (White, cpu03) or
#   /scratch_local/<user>/dama/campagna/campagnaB (Black, cpu05).
# Reads only: <campagna>/finale, <campagna>/<X>/registro.log, the database.
# Writes: $SCRATCH (removed at the end of the job) and $OUT (small results).
# Knobs (environment): FOGLIE_SOST_THREAD, FOGLIE_MAX_NODI, FOGLIE_SECONDI,
# FOGLIE_MAX_ESPANSIONE, FOGLIE_MEMO, FOGLIE_CERT_VERIFICA (certificates of
# support checked with the real checker), FOGLIE_SALTA_PROVE=1.
set -u
CAMP=$1
X=$2
K=$3
LIM=${4:-0}
[ -n "${DAMA_EGDB_FULL:-}" ] || { echo "DAMA_EGDB_FULL non definita: serve un nodo con il database 2-10"; exit 1; }
[ -d "$CAMP/finale" ] || { echo "manca $CAMP/finale"; exit 1; }

B=$BUILD/foglie
cmake -S "$SRC/tools/foglie_db" -B "$B" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/cmake.txt" 2>&1
cmake --build "$B" --target foglie_db dama_verify -j "$NCPUS" >> "$OUT/cmake.txt" 2>&1 || { tail -30 "$OUT/cmake.txt"; exit 1; }
T=$B/foglie_db
V=$B/verify/dama_verify
echo "foglie_db $(sha256sum "$T" | cut -c1-64)  dama_verify $(sha256sum "$V" | cut -c1-64)"

if [ "${FOGLIE_SALTA_PROVE:-0}" != 1 ]; then
  echo "== prove (tabelle finte e database 2-8 su /work)"
  timeout 3600 bash "$SRC/tools/foglie_db/prove/prove.sh" "$B" "${DAMA_EGDB_DIR:-}" > "$OUT/prove.txt" 2>&1; echo "prove: uscita $?"
  tail -1 "$OUT/prove.txt"
fi

# The principal: the certificate of the last COMPOSIZIONE ... VALIDO line of the register.
SHA=$(awk '{for (i = 1; i < NF; i++) if ($i == "COMPOSIZIONE") s = $(i + 1)} /VALIDO/ {v = s} END {print v}' "$CAMP/$X/registro.log")
P=""
for e in txt bin; do [ -f "$CAMP/finale/$SHA.$e" ] && P="$CAMP/finale/$SHA.$e"; done
[ -n "$P" ] || { echo "principale non trovato per $SHA"; exit 1; }
echo "principale $P"
echo "file nel finale: $(ls "$CAMP/finale" | wc -l)  byte: $(du -sb "$CAMP/finale" | cut -f1)"

echo "== conta ($NCPUS thread)"
LIMOPT=""
[ "$LIM" != 0 ] && LIMOPT="--limite-file $LIM"
/usr/bin/time -v -o "$OUT/conta.time" "$T" conta --principale "$P" --pacchetto "$CAMP/finale" \
  --db kingsrow2 "$DAMA_EGDB_FULL" --lavoro "$SCRATCH/conta" --uscita "$OUT/conta" --thread "$NCPUS" \
  --campione "$K" $LIMOPT 2> "$OUT/conta.log"
echo "uscita $?"
grep -e '^file_nel' -e '^riferimenti_non' -e '^TOTALE certificati' -e '^TOTALE record_per' -e '^TOTALE foglie' \
  -e '^TOTALE anomalie' -e '^foglie_database' -e '^distinte_conflitti' -e '^secondi' "$OUT/conta/conta.txt"
grep -e 'Elapsed' -e 'Maximum resident' "$OUT/conta.time"
du -sh "$SCRATCH/conta"

echo "== sostegno ($K + $K foglie da 9 e 10 pezzi)"
cat "$OUT/conta/campione_9.txt" "$OUT/conta/campione_10.txt" > "$SCRATCH/campione.txt"
mkdir -p "$SCRATCH/cert"
/usr/bin/time -v -o "$OUT/sostegno.time" "$T" sostegno --db kingsrow2 "$DAMA_EGDB_FULL" --obiettivo "$X" \
  --posizioni "$SCRATCH/campione.txt" --uscita "$OUT/sostegno" --lavoro "$SCRATCH/sost" --soglia 8 \
  --thread "${FOGLIE_SOST_THREAD:-$NCPUS}" --max-nodi "${FOGLIE_MAX_NODI:-2000000}" --secondi "${FOGLIE_SECONDI:-3600}" \
  --max-espansione "${FOGLIE_MAX_ESPANSIONE:-20000000}" --memo "${FOGLIE_MEMO:-10000000}" \
  --usate "$SCRATCH/conta/distinte_9_10.bin" --certificati "$SCRATCH/cert" --max-certificato 100000 \
  2> "$OUT/sostegno.log"
echo "uscita $?"
grep -v '^eseguibile' "$OUT/sostegno/sostegno.txt"
grep -e 'Elapsed' -e 'Maximum resident' "$OUT/sostegno.time"
grep '^VIOLAZIONE' "$OUT/sostegno.log" | head -20

echo "== certificati di sostegno controllati dal controllore (al piu' ${FOGLIE_CERT_VERIFICA:-20})"
n=0; nv=0; nalte=0
for C in $(ls "$SCRATCH/cert" | head -"${FOGLIE_CERT_VERIFICA:-20}"); do
  R=$(awk '$1 == "radice" {print $2}' "$SCRATCH/cert/$C")
  r=$("$V" cert --richiesta NON_PERDE "$X" "$R" --db kingsrow2 "$DAMA_EGDB_FULL" "$SCRATCH/cert/$C" | head -1)
  "$T" conta --principale "$SCRATCH/cert/$C" --db kingsrow2 "$DAMA_EGDB_FULL" --lavoro "$SCRATCH/cl" --uscita "$SCRATCH/co" 2> /dev/null
  alte=$(awk '$1 == "foglie_database" && $2 == "pezzi" && ($3 == 9 || $3 == 10) {s += $5} END {print s + 0}' "$SCRATCH/co/conta.txt")
  rec=$(awk '$1 == "TOTALE" && $2 == "certificati" {print $5}' "$SCRATCH/co/conta.txt")
  echo "$R record $rec esito $r foglie_db_9_10 $alte"
  n=$((n + 1)); [ "$r" = VALIDO ] && nv=$((nv + 1)); [ "$alte" -gt 0 ] && nalte=$((nalte + 1))
  rm -rf "$SCRATCH/cl" "$SCRATCH/co"
done
echo "certificati di sostegno: $n controllati, $nv VALIDO, $nalte con foglie del database a 9-10 pezzi"

echo "== impronte dei risultati"
(cd "$OUT" && find conta sostegno -type f | sort | xargs sha256sum) > "$OUT/digest.txt"
sha256sum "$OUT/digest.txt"
