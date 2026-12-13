#!/bin/bash
# Tests of tools/foglie_db (docs/LEAVES_9_10.md 2.3). Usage:
#   tools/foglie_db/prove/prove.sh <build> [<folder of the 2-8 database>]
# <build>: the build folder of tools/foglie_db (with foglie_db and verify/dama_verify).
# Without the database only the tests on fake tables run.
set -u
B=$1
DB=${2:-}
T=$B/foglie_db
V=$B/verify/dama_verify
P=$(cd "$(dirname "$0")" && pwd)
W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT
FAIL=0
ok() { echo "ok   $*"; }
ko() { echo "FAIL $*"; FAIL=1; }

# 1. conta on the generated package: every expected line, checker VALIDO.
python3 -I "$P/genera.py" "$V" "$W/p" > /dev/null || { ko "genera.py"; exit 1; }
R=$(cat "$W/p/radice.txt")
if "$V" cert --richiesta NON_PERDE W "$R" --db finta "$W/p/tabella.txt" --pacchetto "$W/p/pacchetto" "$W/p/p.txt" | head -1 | grep -qx VALIDO; then
  ok "pacchetto di prova VALIDO per il controllore"; else ko "pacchetto di prova non VALIDO"; fi
"$T" conta --principale "$W/p/p.txt" --pacchetto "$W/p/pacchetto" --db finta "$W/p/tabella.txt" \
  --lavoro "$W/p/lav" --uscita "$W/p/out" --thread 2 --campione 2 2> /dev/null
while IFS= read -r line; do
  if grep -qxF "$line" "$W/p/out/conta.txt"; then ok "conta: $line"; else ko "conta: manca '$line'"; fi
done < "$W/p/atteso.txt"
[ "$(wc -l < "$W/p/out/campione_9.txt")" -eq 2 ] && ok "campione: 2 foglie da 9" || ko "campione da 9"
[ "$(wc -l < "$W/p/out/campione_10.txt")" -eq 1 ] && ok "campione: 1 foglia da 10" || ko "campione da 10"
# The same with one thread and a merge fan-in of 2.
"$T" conta --principale "$W/p/p.txt" --pacchetto "$W/p/pacchetto" --db finta "$W/p/tabella.txt" \
  --lavoro "$W/p/lav1" --uscita "$W/p/out1" --thread 1 --campione 2 --ventaglio 2 2> /dev/null
if diff <(grep -v -e '^secondi' -e '^file_distinte' "$W/p/out/conta.txt") <(grep -v -e '^secondi' -e '^file_distinte' "$W/p/out1/conta.txt") > /dev/null &&
   cmp -s "$W/p/out/fette.tsv" "$W/p/out1/fette.tsv"; then ok "1 thread e fusione a due livelli: stesso risultato"; else ko "risultato diverso con 1 thread"; fi

# 2. sostegno on fake tables (R2 of CERTIFICATE_SPEC 8.3: W:W30:BK22, White to move loses).
printf 'TABELLA-FINTA 1\ncopertura 1\nW:W30:BK22 V\nfine\n' > "$W/bugia.txt"
echo "W:W30:BK22" > "$W/r2.txt"
"$T" sostegno --db finta "$W/bugia.txt" --obiettivo W --posizioni "$W/r2.txt" --uscita "$W/s1" --soglia 1 2> /dev/null
grep -q '^esito violazione 1$' "$W/s1/sostegno.txt" && grep -q '^VIOLAZIONE W:W30:BK22 : W:W30:BK22 valore V' "$W/s1/sostegno.txt" &&
  ok "sostegno: etichetta bugiarda riportata come violazione" || ko "sostegno: bugia non vista"
printf 'TABELLA-FINTA 1\ncopertura 1\nW:W30:BK22 S\nfine\n' > "$W/vera.txt"
"$T" sostegno --db finta "$W/vera.txt" --obiettivo B --posizioni "$W/r2.txt" --uscita "$W/s2" --soglia 1 --certificati "$W/s2c" 2> /dev/null
grep -q '^esito ok 1$' "$W/s2/sostegno.txt" && ok "sostegno: etichetta vera, chiusura completa" || ko "sostegno: etichetta vera non chiusa"
C=$(ls "$W/s2c"/*.txt 2>/dev/null | head -1)
if [ -n "$C" ] && "$V" cert --richiesta NON_PERDE B W:W30:BK22 --db finta "$W/vera.txt" "$C" | head -1 | grep -qx VALIDO; then
  ok "sostegno: il certificato di sostegno e' VALIDO per il controllore"; else ko "certificato di sostegno (tabella finta)"; fi
"$T" sostegno --db finta "$W/vera.txt" --obiettivo W --posizioni "$W/r2.txt" --uscita "$W/s3" --soglia 1 2> /dev/null
grep -q '^esito non_foglia 1$' "$W/s3/sostegno.txt" && ok "sostegno: radice senza etichetta non_perde rifiutata" || ko "sostegno: non_foglia"

# 3. sostegno on the real 2-8 database.
#    (a) 3-piece leaves supported down to <= 2 pieces, with a node cap above
#        the size of the whole 3-piece space: every walk must end; every
#        supporting certificate must be VALIDO for the checker and must read
#        the database only at <= 2 pieces (conta on it).
#    (b) 6-piece men-only leaves down to <= 5 pieces, cap 300 000: information
#        only (how many walks end), the completed ones checked as in (a).
reale() {  # <tag> <positions> <soglia> <max-nodi> <pieces of the leaves> <must all end: 1/0>
  local tag=$1 pos=$2 n=$3 cap=$4 pz=$5 all=$6 X
  for X in W B; do
    "$T" sostegno --db kingsrow2 "$DB" --obiettivo $X --posizioni "$pos" --uscita "$W/r$tag$X" --soglia $n \
      --max-nodi $cap --secondi 1000000 --thread 2 --certificati "$W/r$tag${X}c" 2> /dev/null
    local s="$W/r$tag$X/sostegno.txt"
    local n_ok; n_ok=$(awk '$1 == "esito" && $2 == "ok" {print $3}' "$s"); n_ok=${n_ok:-0}
    grep -q '^esito violazione' "$s" && ko "database reale $tag, X=$X: violazioni (incoerenza?)"
    grep -q '^esito errore' "$s" && ko "database reale $tag, X=$X: errori"
    grep -e '^esito' -e '^nodi_alti tutte' "$s" | sed "s/^/info $tag X=$X /"
    if [ "$all" = 1 ]; then
      grep -q '^esito censurato' "$s" && ko "database reale $tag, X=$X: cammini censurati"
      [ "$n_ok" -gt 0 ] && ok "database reale $tag, X=$X: $n_ok foglie da $pz sostenute fino a $n pezzi" || ko "database reale $tag, X=$X: nessuna foglia"
    fi
    # The union with intermediate merges (fan-in 3) and 3 threads is the same.
    "$T" sostegno --db kingsrow2 "$DB" --obiettivo $X --posizioni "$pos" --uscita "$W/v$tag$X" --soglia $n \
      --max-nodi $cap --secondi 1000000 --thread 3 --ventaglio 3 2> /dev/null
    if diff <(grep -e '^unione' -e '^esito' -e '^nodi_alti' "$s") \
            <(grep -e '^unione' -e '^esito' -e '^nodi_alti' "$W/v$tag$X/sostegno.txt") > /dev/null; then
      ok "database reale $tag, X=$X: unione con fusioni intermedie e 3 thread uguale"; else ko "database reale $tag, X=$X: unione diversa"; fi
    local nv=0 nb=0 C R alte
    for C in "$W/r$tag${X}c"/*.txt; do
      [ -f "$C" ] || continue
      R=$(awk '$1 == "radice" {print $2}' "$C")
      if "$V" cert --richiesta NON_PERDE $X "$R" --db kingsrow2 "$DB" "$C" | head -1 | grep -qx VALIDO; then nv=$((nv + 1)); else ko "non VALIDO: $C"; fi
      "$T" conta --principale "$C" --db kingsrow2 "$DB" --lavoro "$W/cl" --uscita "$W/co" 2> /dev/null
      alte=$(awk -v n=$n '$1 == "foglie_database" && $2 == "pezzi" && $3 ~ /^[0-9]+$/ && $3 > n {s += $5} END {print s + 0}' "$W/co/conta.txt")
      [ "$alte" -eq 0 ] || { ko "foglie sopra $n pezzi nel certificato di sostegno $C"; nb=$((nb + 1)); }
      rm -rf "$W/cl" "$W/co"
    done
    [ "$nv" -eq "$n_ok" ] && [ "$nb" -eq 0 ] && ok "database reale $tag, X=$X: $nv certificati di sostegno VALIDI, nessuna foglia sopra $n pezzi" ||
      ko "database reale $tag, X=$X: certificati VALIDI $nv su $n_ok"
  done
}
if [ -n "$DB" ]; then
  { python3 -I "$P/posizioni.py" "$V" 8 2 1 5; python3 -I "$P/posizioni.py" "$V" 8 1 2 6; } > "$W/tre.txt"
  reale a "$W/tre.txt" 2 1000000 3 1
  python3 -I "$P/posizioni.py" "$V" 16 3 3 11 0 > "$W/sei.txt"
  reale b "$W/sei.txt" 5 300000 6 0
else
  echo "skip database reale (nessuna cartella data)"
fi
[ $FAIL -eq 0 ] && echo "TUTTE LE PROVE PASSATE" || echo "PROVE FALLITE"
exit $FAIL
