# docs/worklog/BOOK_EXITS.md 11: the pilot on the REPAIRED manager (stall remedies, docs/worklog/MANAGER_STALL.md
# of the dama-blocco copy), as one long job (scripts/cluster/sol_lungo.sh, label uscite, SOL_FULLDB=1,
# SOL_HOST=cpu05, 28 cores, up to 1800 minutes, 190 GB). Queue: tools/libro/_carico_uscite/pilota_nuovo.txt
# (pilot 3's 42 targets in the same order, then the stalled or open targets of pilots 1 and 2;
# book-derived, git-ignored). Manager: the configuration recommended for the pilot plus
# `crea --consumo stima --linea dividi`; --traccia (minipilota) carries the `radice` lines.
#   - pilota_uscite.py sorveglia2 beside each run: early stop after 30 minutes with no new `radice`
#     line (no change of the logical state); at 100 minutes the run goes on only if, in the last
#     third, closed nodes grew, or >= 10 more jobs were decided, or > 2 busy cores on average;
#   - the ceiling of a run is TETTO minutes (default 200; tools/libro/_carico_uscite/tetto_minuti
#     overrides it); a target starts only if at least 25 minutes are left;
#   - per target: isolated check of a closed root's certificate (minipilota), summary, trajectory,
#     CPU received, watchdog decisions in $OUT/<target>/; state deleted before the next target;
#   - $OUT/avanzamento.txt: a line at the start and the end of every target.
set -uo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
T0=$(date +%s)
MINUTI_LAVORO=${MINUTI_LAVORO:-1800}
FINE_CORSE=$((T0 + (MINUTI_LAVORO - 12) * 60))   # no target run ends after this
X="$BUILD/bin"
HS=$(find solver verify egdb_raw core egdb -type f \( -name '*.cpp' -o -name '*.cc' -o -name '*.c' -o -name '*.h' \
     -o -name '*.hpp' -o -name 'CMakeLists.txt' -o -name '*.cmake' \) | LC_ALL=C sort | xargs sha256sum | sha256sum | cut -c1-64)
if [ -x "$X/pilota-solver" ] && [ -x "$X/pilota-verify" ] && [ -x "$X/pilota-egdb_tool" ] && [ "$(cat "$X/pilota.sorgenti" 2>/dev/null)" = "$HS" ]; then
  echo "binari riusati: sorgenti $HS"
else
  echo "compilazione: sorgenti $HS"
  {
  cmake -S verify -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build "$SCRATCH/b-verify" --target dama_verify &&
  cmake -S egdb_raw -B "$SCRATCH/b-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build "$SCRATCH/b-egdb" --target egdb_tool &&
  cmake -S solver -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$X/pilota-verify" &&
  cmake --build "$SCRATCH/b-solver" --target dama_solver
  } > "$OUT/build.log" 2>&1 || { echo "build fallita"; tail -30 "$OUT/build.log"; exit 1; }
  cp "$SCRATCH/b-verify/dama_verify" "$X/pilota-verify"; cp "$SCRATCH/b-egdb/egdb_tool" "$X/pilota-egdb_tool"
  cp "$SCRATCH/b-solver/dama_solver" "$X/pilota-solver"; echo "$HS" > "$X/pilota.sorgenti"
  grep -nE 'warning:' "$OUT/build.log" | head -5
  echo "compilato in $(( $(date +%s) - T0 )) s"
fi
S="$X/pilota-solver"; V="$X/pilota-verify"; E="$X/pilota-egdb_tool"
# the queue depends on the label (BUILD=/work/.../sol/<label>/build): uscite -> pilota.txt (current
# skeleton), uscite2 -> pilota2.txt (cost-optimal skeleton, docs/worklog/BOOK_EXITS.md 9)
L=tools/libro/_carico_uscite/pilota_nuovo.txt
TETTO=$(cat tools/libro/_carico_uscite/tetto_minuti 2>/dev/null || echo 200)
echo "coda $L, tetto $TETTO minuti"
sha256sum "$S" "$V" "$E" "$L" | tee "$OUT/binari.sha256"
du -sh "$X"
MP=(python3 -I -B manager/bench/minipilota.py --solver "$S" --verify "$V" --egdb-tool "$E" --db "$FULL"
    --processi "$NCPUS" --mib-tabella 0 --tmp "$SCRATCH/mp" --budget-max-fattore 256 --tieni
    --opzioni-lavoratore "--mib-tabella-max 4096 --tabella-crescente 500000 --lab-pezzi 3/2 --lab-pezzi-dn 3/2")
CREA="--politica pn --finestra 168 --continuazione si --catena 0 --resoconto leggero --perdite indizio --dividi utile --consumo stima --linea dividi"
ESEGUI="--esecutore servizio --sessioni 400 --istantanea 20000 --memoria-gb 160 --anticipa si --gestione-sessioni costo"
G=(python3 -I -B manager/dama_gestore.py)
A="$OUT/avanzamento.txt"
echo "inizio lavoro $(date '+%F %T') nodo $(hostname) carico $(cut -d' ' -f1-3 /proc/loadavg)" >> "$A"
for t in $(awk 'NF && $1 !~ /^#/ {print $1}' "$L"); do
  ora=$(date +%s); resto=$(( (FINE_CORSE - ora) / 60 ))
  [ "$resto" -ge 25 ] || { echo "== $t non lanciato: restano $resto min" | tee -a "$A"; break; }
  m=$(( resto < TETTO ? resto : TETTO ))
  mkdir -p "$OUT/$t"
  ST="$SCRATCH/mp/$t"
  echo "== $t $(date +%T) fino a $m minuti carico $(cut -d' ' -f1-3 /proc/loadavg)"
  echo "inizio $t $(date '+%F %T') fino a $m min carico $(cut -d' ' -f1-3 /proc/loadavg)" >> "$A"
  python3 -I -B tools/libro/pilota_uscite.py misura --uscita "$OUT/$t/$t.cpu.txt" "${MP[@]}" --lista "$L" --solo "$t"     --etichetta pilota --minuti "$m" --crea-opzioni "$CREA" --esegui-opzioni "$ESEGUI" --uscita "$OUT/$t" > "$OUT/$t.log" 2>&1 &
  MPP=$!
  python3 -I -B tools/libro/pilota_uscite.py traiettoria --pid $MPP --stato "$ST"     --traccia "$SCRATCH/mp/$t.traccia" --uscita "$OUT/$t/$t.traiettoria.tsv" --ogni 180 2> "$OUT/$t/traiettoria.err" &
  TP=$!
  python3 -I -B tools/libro/pilota_uscite.py sorveglia2 --traccia "$SCRATCH/mp/$t.traccia"     --traiettoria "$OUT/$t/$t.traiettoria.tsv" --stato "$ST" --a-minuti 100 --fermo-minuti 30     --uscita "$OUT/$t/$t.decisione.txt" > /dev/null 2> "$OUT/$t/sorveglia.err" &
  SP=$!
  wait $MPP
  kill -TERM $TP 2>/dev/null; wait $TP 2>/dev/null
  kill -TERM $SP 2>/dev/null; wait $SP 2>/dev/null
  grep -E "codice|isolata" "$OUT/$t.log" | cut -c1-240
  dec=$(paste -sd ';' "$OUT/$t/$t.decisione.txt" 2>/dev/null || echo "-")
  echo "   sorveglianza: $dec; carico $(cut -d' ' -f1-3 /proc/loadavg)"
  if [ -d "$ST" ]; then
    { echo "stato_totale $(du -sb "$ST" | cut -f1)"
      for p in "$ST"/*; do echo "parte_$(basename "$p") $(du -sb "$p" | cut -f1)"; done
    } > "$OUT/$t/$t.disco.txt"
  fi
  # the `radice` lines alone, small and readable (the full trace is also in $OUT/$t/$t/traccia.tsv.gz)
  grep -a "radice" "$ST.traccia" 2>/dev/null | awk -F'\t' '$2 == "radice"' > "$OUT/$t/$t.radice.tsv"
  rm -rf "$ST" "$ST".*
  esito=$(grep -oE "esito [A-Z_-]+" "$OUT/$t.log" | tail -1)
  ver=$(grep -oE "sola chiusura: .*" "$OUT/$t.log" | grep -oE "VALIDO|NON_VALIDO|None" | head -1)
  echo "fine $t $(date '+%F %T') $esito certificato ${ver:--} sorveglianza $dec CPU $(cut -d' ' -f2 "$OUT/$t/$t.cpu.txt" 2>/dev/null) s" >> "$A"
done
echo "fine coda $(date '+%F %T')" >> "$A"
python3 -I -B manager/bench/riassunto_punta.py "$OUT"/*/ > "$OUT/riassunto.md" 2>&1
head -40 "$OUT/riassunto.md"
python3 -I -B tools/libro/pilota_uscite.py analizza "$OUT"/*/ > "$OUT/pilota.md" 2>&1
head -120 "$OUT/pilota.md"
pgrep -fa "$X/pilota-solver|$X/pilota-verify" | head -3 || echo "nessun processo rimasto"
du -sh "$OUT"
echo FINITO
