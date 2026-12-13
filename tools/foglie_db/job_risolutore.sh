# The project's serial solver on the 200 + 200 leaves sampled in job 37713, with the 2-8 piece database only
# (docs/LEAVES_9_10.md 5). On cpu03:
#   SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_lungo.sh foglie-w 28 360 190 tools/foglie_db/job_risolutore.sh solver core egdb egdb_raw verify docs tools
#
# Per leaf: dama_solver risolvi --obiettivo W (the goal of the NON_PERDE W certificate holding the leaf record) in
# mode indizi with the campaign's stage-1 options, --db kingsrow2 <copy of db_2_8 in $SCRATCH>, one thread,
# 26 leaves at a time. Pass 1: search capped at 60 s; pass 2 (leaves not closed in pass 1): 600 s.
# Every certificate: dama_verify cert with the same 2-8 database, and foglie_db conta (database leaves by pieces).
set -u
P1=${P1:-26}
S=/work/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/sol/foglie-w/out/37713/sostegno/sostegno.tsv
OPZ="--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 --lab-pezzi 3/2 --lab-pezzi-dn 3/2 --tabella-crescente 500000 --formato binario"

echo "== compilazione"
cmake -S "$SRC/tools/foglie_db" -B "$BUILD/foglie" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/cmake.txt" 2>&1
cmake --build "$BUILD/foglie" --target foglie_db dama_verify -j "$NCPUS" >> "$OUT/cmake.txt" 2>&1 || { tail -30 "$OUT/cmake.txt"; exit 1; }
V=$BUILD/foglie/verify/dama_verify
T=$BUILD/foglie/foglie_db
cmake -S "$SRC/solver" -B "$BUILD/solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" >> "$OUT/cmake.txt" 2>&1
cmake --build "$BUILD/solver" --target dama_solver -j "$NCPUS" >> "$OUT/cmake.txt" 2>&1 || { tail -30 "$OUT/cmake.txt"; exit 1; }
R=$BUILD/solver/dama_solver
for x in "$R" "$V" "$T"; do echo "$(basename "$x") $(sha256sum "$x" | cut -c1-64)"; done

echo "== database 2-8: copia locale di $DAMA_EGDB_DIR"
D=$SCRATCH/db_2_8
mkdir -p "$D" && cp "$DAMA_EGDB_DIR"/* "$D"/ && du -sh "$D" && ls "$D" | wc -l
ls "$D" | grep -c -E '^db(9|10)' || true

awk -F'\t' 'NR > 1 {print NR - 1 "\t" $1}' "$S" > "$SCRATCH/foglie.tsv"
wc -l < "$SCRATCH/foglie.tsv"

# One leaf: <pass> <index> <fen> <search seconds> <MiB table> <MiB archive>
uno() {
  local pass=$1 i=$2 fen=$3 sec=$4 tab=$5 arc=$6
  local u=$SCRATCH/r$pass/$i
  mkdir -p "$u"
  local t0; t0=$(date +%s.%N)
  timeout $((sec * 3 + 120)) "$R" risolvi --obiettivo W --fen "$fen" --db kingsrow2 "$D" --modo indizi \
    --max-espansioni 1000000000 --max-secondi "$sec" --max-secondi-totali $((sec * 2 + 60)) \
    --mib-tabella "$tab" --mib-archivio "$arc" $OPZ --uscita "$u/u" > "$u/stdout" 2> "$u/stderr"
  echo $? > "$u/codice"
  echo "$t0 $(date +%s.%N)" | awk '{printf "%.2f\n", $2 - $1}' > "$u/secondi"
}
export -f uno
export R D SCRATCH OPZ

# Verification and leaf count of one result folder: writes verifica.txt and foglie.txt in it.
controlla() {
  local u=$1 fen=$2
  local e; e=$(awk '$1 == "esito" {print $2}' "$u/u/esito.txt" 2>/dev/null)
  local c; c=$(ls "$u"/u/certificato.* 2>/dev/null | head -1)
  if [ -n "$c" ] && { [ "$e" = NON_PERDE ] || [ "$e" = PERDE ]; }; then
    "$V" cert --richiesta "$e" W "$fen" --db kingsrow2 "$D" "$c" > "$u/verifica.txt" 2>&1
    "$T" conta --principale "$c" --db kingsrow2 "$D" --lavoro "$u/cl" --uscita "$u/co" 2> /dev/null
    awk '$1 == "foglie_database" && $2 == "pezzi" && $3 ~ /^[0-9]+$/ {print $3, $5}' "$u/co/conta.txt" > "$u/foglie.txt"
    rm -rf "$u/cl"
  fi
}
export -f controlla
export V T

# One TSV row per leaf of a pass.
tabella() {
  local pass=$1
  printf 'i\tfen\tcodice\tesito\tmotivo\tsecondi\tespansioni\tstalli\tchiusure\tripetizioni\tprofondita_max\tcondizionali_creati\tnon_coperta\tletture_db\tfoglia_non_perde\trecord\tverifica\tfoglie_db_per_pezzi\n'
  while IFS=$'\t' read -r i fen; do
    local u=$SCRATCH/r$pass/$i
    [ -d "$u" ] || continue
    local st=$u/u/statistiche.txt es=$u/u/esito.txt
    g() { awk -v k="$1" '$1 == k {print $2; exit}' "$st" 2>/dev/null; }
    local esito motivo rec ver fog
    esito=$(awk '$1 == "esito" {print $2}' "$es" 2>/dev/null); motivo=$(awk '$1 == "motivo" {print $2}' "$es" 2>/dev/null)
    rec=$(awk '$1 == "certificato" {for (j = 1; j < NF; j++) if ($j == "record") print $(j + 1)}' "$es" 2>/dev/null)
    ver=$(head -1 "$u/verifica.txt" 2>/dev/null | cut -d' ' -f1-2)
    fog=$(awk '$2 > 0 {printf "%s%s:%s", s, $1, $2; s = ","}' "$u/foglie.txt" 2>/dev/null)
    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$i" "$fen" "$(cat "$u/codice")" \
      "${esito:--}" "${motivo:--}" "$(cat "$u/secondi")" "$(g espansioni)" "$(g stalli)" "$(g chiusure)" "$(g ripetizioni)" \
      "$(g profondita_max)" "$(g condizionali_creati)" "$(g non_foglia_non_coperta)" "$(g letture_database)" \
      "$(g foglia_non_perde)" "${rec:--}" "${ver:--}" "${fog:--}"
  done < "$SCRATCH/foglie.tsv"
}

mkdir -p "$OUT/risolutore"
for pass in 1 2; do
  if [ $pass = 1 ]; then SEC=60; TAB=2048; ARC=1024; LIST=$SCRATCH/foglie.tsv
  else
    SEC=600; TAB=2048; ARC=2048
    awk -F'\t' 'NR > 1 && $4 != "NON_PERDE" && $4 != "PERDE" {print $1 "\t" $2}' "$OUT/risolutore/passo1.tsv" > "$SCRATCH/aperte.tsv"
    LIST=$SCRATCH/aperte.tsv
  fi
  echo "== passo $pass: $(wc -l < "$LIST") foglie, $SEC s, tabella $TAB MiB, archivio $ARC MiB, $P1 alla volta ($(date +%T))"
  t0=$(date +%s)
  awk -F'\t' -v p=$pass -v s=$SEC -v t=$TAB -v a=$ARC '{print p, $1, $2, s, t, a}' "$LIST" |
    xargs -P "$P1" -L 1 bash -c 'uno "$@"' _
  echo "ricerca: $(( $(date +%s) - t0 )) s"
  awk -F'\t' '{print $1, $2}' "$LIST" | xargs -P "$P1" -L 1 bash -c 'controlla "$SCRATCH/r'$pass'/$1" "$2"' _
  tabella $pass > "$OUT/risolutore/passo$pass.tsv"
  echo "passo $pass finito $(date +%T)"
  awk -F'\t' 'NR > 1 {e[$4 " " $17]++} END {for (k in e) print "  ", k, e[k]}' "$OUT/risolutore/passo$pass.tsv" | sort
  # Configuration and statistics of one run, as evidence of the database actually opened.
  f=$(ls -d "$SCRATCH"/r$pass/*/u | head -1)
  grep -e '^database' -e '^modo' -e '^max_secondi' -e '^mib_' -e '^riga_di_comando' "$f/configurazione.txt" > "$OUT/risolutore/configurazione_passo$pass.txt"
  cat "$OUT/risolutore/configurazione_passo$pass.txt"
  # PERDE / PERDE_INDIZIO: keep the evidence (esito, indizio, statistics) of every such leaf.
  awk -F'\t' 'NR > 1 && ($4 == "PERDE" || $4 == "PERDE_INDIZIO") {print $1}' "$OUT/risolutore/passo$pass.tsv" | while read -r i; do
    mkdir -p "$OUT/risolutore/perde_passo$pass/$i"
    cp "$SCRATCH/r$pass/$i/u/"{esito.txt,statistiche.txt,indizio.txt,figli.txt} "$OUT/risolutore/perde_passo$pass/$i/" 2>/dev/null
    cp "$SCRATCH/r$pass/$i/verifica.txt" "$OUT/risolutore/perde_passo$pass/$i/" 2>/dev/null
  done
  # Database leaves by pieces over all certificates of the pass.
  cat "$SCRATCH"/r$pass/*/foglie.txt 2>/dev/null | awk '{s[$1] += $2} END {for (p in s) print "foglie_database pezzi", p, "record", s[p]}' | sort -k3n \
    > "$OUT/risolutore/foglie_passo$pass.txt"
  cat "$OUT/risolutore/foglie_passo$pass.txt"
done
(cd "$OUT" && find risolutore -type f | sort | xargs sha256sum) > "$OUT/digest.txt"
sha256sum "$OUT/digest.txt"
