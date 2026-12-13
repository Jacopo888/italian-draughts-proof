# docs/worklog/BOOK_EXITS.md, "Pilot test on the hard exits" (label uscite, SOL_FULLDB=1,
# SOL_HOST=cpu03 (first job cpu05), 28 cores, 120 minutes, 190 GB): the manager with the configuration recommended
# for the pilot (docs/worklog/SINGLE_CHAIN.md 5 of the dama-insieme copy: catena 0, growing table,
# --memoria-gb 160; no --catena-unica, no --libro) on the hard exits, one target at a time, in
# the order of tools/libro/_carico_uscite/pilota.txt (the remaining fixed queue; book-derived,
# git-ignored).
#   - binaries are kept in $BUILD/bin/pilota-* with the sha256 of their sources: rebuilt only if
#     the sources changed;
#   - the first target runs up to PRIMO minutes (100); when a target closes and at least 25
#     minutes are left before FINE_CORSE, the next one starts with the time left (a "partial" run
#     if it does not close);
#   - beside each run, tools/libro/pilota_uscite.py traiettoria samples every 180 s the CPU
#     received by our process tree, the load, the manager's graph and jobs;
#   - after an open run: size of the state folder (by part), of `dama_gestore esporta` with and
#     without packs (and compressed), and a 90 s restart of the exported copy (can a later job
#     resume it?); then everything big is deleted.
set -uo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
T0=$(date +%s)
FINE_CORSE=$((T0 + 103 * 60))      # no target run ends after this (post-processing follows)
PRIMO=100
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
L=tools/libro/_carico_uscite/pilota.txt
sha256sum "$S" "$V" "$E" "$L" | tee "$OUT/binari.sha256"
du -sh "$X"
MP=(python3 -I -B manager/bench/minipilota.py --solver "$S" --verify "$V" --egdb-tool "$E" --db "$FULL"
    --processi "$NCPUS" --mib-tabella 0 --tmp "$SCRATCH/mp" --budget-max-fattore 256 --tieni
    --opzioni-lavoratore "--mib-tabella-max 4096 --tabella-crescente 500000 --lab-pezzi 3/2 --lab-pezzi-dn 3/2")
CREA="--politica pn --finestra 168 --continuazione si --catena 0 --resoconto leggero --perdite indizio --dividi utile"
ESEGUI="--esecutore servizio --sessioni 400 --istantanea 20000 --memoria-gb 160 --anticipa si --gestione-sessioni costo"
G=(python3 -I -B manager/dama_gestore.py)
# Continuation across jobs (decided by the coordinator): a target that ends a full run (>= 95 min)
# open keeps its compressed export without packs in $BUILD/ripresa/<target>/exp.tgz (at most 3
# targets and 3 GB there; skipped if /work is above 40 GB used). A target listed in
# tools/libro/_carico_uscite/riprendi with a saved export is continued from it, not created anew.
# Targets listed in tools/libro/_carico_uscite/abbandona lose their saved export.
R="$BUILD/ripresa"; mkdir -p "$R"
for t in $(cat tools/libro/_carico_uscite/abbandona 2>/dev/null); do rm -rf "$R/$t" && echo "export di $t tolto"; done
du -sb "$R"/* 2>/dev/null
usato_gb() { quota -s 2>/dev/null | awk '$1 == "/dev/sdc" {v=$2; u=substr(v, length(v)); n=v+0; if (u=="G") n*=1024; if (u=="T") n*=1048576; print int(n/1024)}'; }
primo=1
for t in $(awk 'NF && $1 !~ /^#/ {print $1}' "$L"); do
  ora=$(date +%s); resto=$(( (FINE_CORSE - ora) / 60 ))
  if [ $primo = 1 ]; then m=$(( resto < PRIMO ? resto : PRIMO )); else
    [ "$resto" -ge 25 ] || { echo "== $t non lanciato: restano $resto min"; break; }
    m=$(( resto < PRIMO ? resto : PRIMO )); fi
  primo=0
  mkdir -p "$OUT/$t"
  ST="$SCRATCH/mp/$t"
  if grep -qx "$t" tools/libro/_carico_uscite/riprendi 2>/dev/null && [ -f "$R/$t/exp.tgz" ]; then
    mkdir -p "$SCRATCH/mp" && tar -xzf "$R/$t/exp.tgz" -C "$SCRATCH/mp" && mv "$SCRATCH/mp/exp_$t" "$ST"
    echo "== $t RIPRESA da $R/$t/exp.tgz ($(du -sb "$R/$t/exp.tgz" | cut -f1) byte) $(date +%T) minuti $m carico $(cut -d' ' -f1-3 /proc/loadavg)"
    "${G[@]}" stato "$ST" > "$OUT/$t/stato_alla_ripresa.txt" 2>&1
    python3 -I -B tools/libro/pilota_uscite.py misura --uscita "$OUT/$t/$t.cpu.txt" \
      python3 -I -B tools/libro/pilota_uscite.py riprendi --nome "$t" --tmp "$SCRATCH/mp" --uscita "$OUT/$t" \
      --solver "$S" --verify "$V" --egdb-tool "$E" --db "$FULL" --esegui-opzioni "$ESEGUI" --processi "$NCPUS" \
      --minuti "$m" > "$OUT/$t.log" 2>&1 &
  else
    echo "== $t $(date +%T) minuti $m carico $(cut -d' ' -f1-3 /proc/loadavg)"
    python3 -I -B tools/libro/pilota_uscite.py misura --uscita "$OUT/$t/$t.cpu.txt" "${MP[@]}" --lista "$L" --solo "$t" \
      --etichetta pilota --minuti "$m" --crea-opzioni "$CREA" --esegui-opzioni "$ESEGUI" --uscita "$OUT/$t" > "$OUT/$t.log" 2>&1 &
  fi
  MPP=$!
  python3 -I -B tools/libro/pilota_uscite.py traiettoria --pid $MPP --stato "$ST" \
    --traccia "$SCRATCH/mp/$t.traccia" --uscita "$OUT/$t/$t.traiettoria.tsv" --ogni 180 2> "$OUT/$t/traiettoria.err" &
  TP=$!
  wait $MPP
  kill -TERM $TP 2>/dev/null; wait $TP 2>/dev/null
  grep -E "codice|isolata|ripresa " "$OUT/$t.log" | cut -c1-240
  echo "   carico $(cut -d' ' -f1-3 /proc/loadavg)"
  chiuso=0; grep -q "esito NON_PERDE\|esito PERDE" "$OUT/$t.log" && chiuso=1
  if [ -d "$ST" ]; then
    { echo "stato_totale $(du -sb "$ST" | cut -f1)"
      for p in "$ST"/*; do echo "parte_$(basename "$p") $(du -sb "$p" | cut -f1)"; done
    } > "$OUT/$t/$t.disco.txt"
    if [ $chiuso = 0 ] && [ $(( $(date +%s) + 240 )) -lt $((T0 + 117 * 60)) ]; then
      "${G[@]}" esporta "$ST" "$SCRATCH/exp_$t" > /dev/null 2>&1; echo "esporta_rc $?" >> "$OUT/$t/$t.disco.txt"
      echo "esporta_senza_pacchi $(du -sb "$SCRATCH/exp_$t" | cut -f1)" >> "$OUT/$t/$t.disco.txt"
      tar -czf "$SCRATCH/exp_$t.tgz" -C "$SCRATCH" "exp_$t"
      z=$(stat -c %s "$SCRATCH/exp_$t.tgz"); echo "esporta_senza_pacchi_tgz $z" >> "$OUT/$t/$t.disco.txt"
      altri=$(ls -d "$R"/*/ 2>/dev/null | grep -v "/$t/$" | wc -l)
      altri_b=0; for q in $(ls -d "$R"/*/ 2>/dev/null | grep -v "/$t/$"); do altri_b=$((altri_b + $(du -sb "$q" | cut -f1))); done
      w=$(usato_gb)
      if [ "$m" -ge 95 ] && [ "$altri" -lt 3 ] && [ $((altri_b + z)) -le 3000000000 ] && [ -n "$w" ] && [ "$w" -lt 40 ]; then
        mkdir -p "$R/$t" && cp "$SCRATCH/exp_$t.tgz" "$R/$t/exp.tgz.tmp" && mv "$R/$t/exp.tgz.tmp" "$R/$t/exp.tgz"
        echo "salvato $R/$t/exp.tgz ($z byte; /work usato ${w} GB; altri salvati $altri, $altri_b byte)" | tee -a "$OUT/$t/$t.disco.txt"
      else
        echo "non salvato (minuti $m, altri salvati $altri / $altri_b byte, /work usato ${w:-?} GB)" | tee -a "$OUT/$t/$t.disco.txt"
      fi
      rm -rf "$SCRATCH/exp_$t" "$SCRATCH/exp_$t.tgz"
    fi
    cat "$OUT/$t/$t.disco.txt" | tr '\n' ' '; echo
  fi
  [ $chiuso = 1 ] && [ -d "$R/$t" ] && rm -rf "$R/$t" && echo "   export di $t tolto (chiuso)"
  rm -rf "$ST" "$ST".*
  if [ $chiuso = 0 ]; then echo "   $t aperto: la coda si ferma qui"; break; fi
done
du -sb "$R"/* 2>/dev/null; echo "/work usato $(usato_gb) GB"
python3 -I -B manager/bench/riassunto_punta.py "$OUT"/*/ > "$OUT/riassunto.md" 2>&1
head -30 "$OUT/riassunto.md"
python3 -I -B tools/libro/pilota_uscite.py analizza "$OUT"/*/ > "$OUT/pilota.md" 2>&1
cat "$OUT/pilota.md" | head -80
pgrep -fa "$X/pilota-solver|$X/pilota-verify" | head -3 || echo "nessun processo rimasto"
du -sh "$OUT"
echo FINITO
