# docs/worklog/BOOK_AS_GUIDE.md, part 4 (label libro, SOL_FULLDB=1, SOL_HOST=cpu04, 28 cores): the
# manager with the recommended configuration (docs/worklog/MANAGER_REVIEW.md), with and without the
# book hints, on targets of 20-24 pieces on book lines (_libro_carico/bersagli.txt; the hint file
# _libro_carico/suggerimenti.txt.gz is the book below those targets: book-derived, not committed).
#   base   the recommended configuration;
#   libro  the same + crea --libro (manager estimates and order, worker initial numbers) with
#          LIBRO_CREA (default: seed lines 6 levels).
# Load-independent quantities first: closed or not, jobs, expansions, X alternatives, jobs and
# expansions outside the final proof (tools/libro/analizza_corsa.py on the kept state folders).
# LIBRO_VARIANTI (default "base libro"), LIBRO_SOLO (targets, default all), LIBRO_MINUTI.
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
gunzip -c _libro_carico/suggerimenti.txt.gz > "$SCRATCH/suggerimenti.txt"
sha256sum "$S" "$V" "$SCRATCH/suggerimenti.txt" _libro_carico/bersagli.txt | tee "$OUT/binari.sha256"
L=${LIBRO_LISTA:-_libro_carico/bersagli.txt}
MP=(python3 -I -B manager/bench/minipilota.py --solver "$S" --verify "$V" --egdb-tool "$E" --db "$FULL"
    --processi "$NCPUS" --mib-tabella 0 --tmp "$SCRATCH/mp" ${LIBRO_COMPATTA---compatta} --tieni --budget-max-fattore 256
    --opzioni-lavoratore "--mib-tabella-max 4096 --lab-pezzi 3/2 --lab-pezzi-dn 3/2")
CREA="--politica pn --finestra 168 --continuazione si --catena 4 --resoconto leggero --perdite indizio --dividi utile"
ESEGUI="--esecutore servizio --istantanea 20000 --memoria-gb 160 --sessioni 400 --anticipa si --gestione-sessioni costo"
LIBRO="--libro $SCRATCH/suggerimenti.txt ${LIBRO_CREA:---libro-seme 6}"
for t in ${LIBRO_SOLO:-$(awk 'NF && $1 !~ /^#/ {print $1}' "$L")}; do
  for v in ${LIBRO_VARIANTI:-base libro}; do
    c="$CREA"; [ "$v" = base ] || c="$CREA $LIBRO"
    case $v in semplifica) c="$CREA $LIBRO --libro-semplifica 40";; senzaseme) c="$CREA --libro $SCRATCH/suggerimenti.txt";; esac
    echo "== $t $v $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg)"
    "${MP[@]}" --lista "$L" --solo "$t" --etichetta "$v" --minuti "${LIBRO_MINUTI:-11}" --crea-opzioni "$c" \
      --esegui-opzioni "$ESEGUI" --uscita "$OUT/${t}_$v" > "$OUT/${t}_$v.log" 2>&1
    grep -E "codice|isolata" "$OUT/${t}_$v.log" | cut -c1-200
    python3 -I -B tools/libro/analizza_corsa.py "$SCRATCH/mp/$t" | tee "$OUT/${t}_$v.forma.json"
    rm -rf "$SCRATCH/mp/$t" "$SCRATCH/mp/$t".*
  done
done
python3 -I -B manager/bench/riassunto_punta.py "$OUT"/L*_* > "$OUT/riassunto.md" 2>&1
cat "$OUT/riassunto.md" | head -60
pgrep -fa "dama_solver|dama_verify" | head -3 || echo "nessun processo rimasto"
du -sh "$OUT"
echo FINITO
