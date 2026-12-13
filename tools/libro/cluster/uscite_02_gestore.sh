# docs/worklog/BOOK_EXITS.md, manager part (label uscite, SOL_FULLDB=1, SOL_HOST=cpu04, 28 cores,
# 190 GB): exits and in-book controls of 20-22 pieces that a single job did not resolve, each run
# by the manager with the configuration recommended for the pilot (docs/worklog/SINGLE_CHAIN.md 5 of the
# dama-insieme copy: catena 0, growing table, no --catena-unica, no --libro) for a fixed time.
# List: tools/libro/_carico_uscite/gestore.txt (minipilota format; book-derived, git-ignored).
# Load-independent quantities: closed or not, outcome, expansions, jobs.
# USCITE_MINUTI (default 11) per target.
set -uo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
{
cmake -S verify -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build "$SCRATCH/b-verify" --target dama_verify &&
cmake -S egdb_raw -B "$SCRATCH/b-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build "$SCRATCH/b-egdb" --target egdb_tool &&
cmake -S solver -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$SCRATCH/b-verify/dama_verify" &&
cmake --build "$SCRATCH/b-solver" --target dama_solver
} > "$OUT/build.log" 2>&1 || { echo "build fallita"; tail -30 "$OUT/build.log"; exit 1; }
S="$SCRATCH/b-solver/dama_solver"; V="$SCRATCH/b-verify/dama_verify"; E="$SCRATCH/b-egdb/egdb_tool"
grep -nE 'warning:' "$OUT/build.log" | head -5
L=tools/libro/_carico_uscite/gestore.txt
sha256sum "$S" "$V" "$L" | tee "$OUT/binari.sha256"
MP=(python3 -I -B manager/bench/minipilota.py --solver "$S" --verify "$V" --egdb-tool "$E" --db "$FULL"
    --processi "$NCPUS" --mib-tabella 0 --tmp "$SCRATCH/mp" --budget-max-fattore 256
    --opzioni-lavoratore "--mib-tabella-max 4096 --tabella-crescente 500000 --lab-pezzi 3/2 --lab-pezzi-dn 3/2")
CREA="--politica pn --finestra 168 --continuazione si --catena 0 --resoconto leggero --perdite indizio --dividi utile"
ESEGUI="--esecutore servizio --sessioni 400 --istantanea 20000 --memoria-gb 160 --anticipa si --gestione-sessioni costo"
for t in $(awk 'NF && $1 !~ /^#/ {print $1}' "$L"); do
  echo "== $t $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg)"
  "${MP[@]}" --lista "$L" --solo "$t" --etichetta racc --minuti "${USCITE_MINUTI:-11}" --crea-opzioni "$CREA" \
    --esegui-opzioni "$ESEGUI" --uscita "$OUT/$t" > "$OUT/$t.log" 2>&1
  grep -E "codice|isolata" "$OUT/$t.log" | cut -c1-200
  rm -rf "$SCRATCH/mp/$t" "$SCRATCH/mp/$t".*
done
python3 -I -B manager/bench/riassunto_punta.py "$OUT"/[ABC][WB]_* > "$OUT/riassunto.md" 2>&1
head -60 "$OUT/riassunto.md"
pgrep -fa "dama_solver|dama_verify" | head -3 || echo "nessun processo rimasto"
du -sh "$OUT"
echo FINITO
