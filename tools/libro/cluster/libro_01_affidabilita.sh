# docs/worklog/BOOK_AS_GUIDE.md, part 2 (label libro, SOL_FULLDB=1, 16 cores): how reliable are the
# scores of the Kingsrow book where our system can settle the question?
#   1. builds the checker and the solver of the working copy (Release);
#   2. runs the list _libro_carico/affidabilita.txt (book positions of 12-18 pieces, both goals,
#      plus parents / book child / non-book child; written by tools/libro/libro.py campione:
#      book-derived, never committed) as single jobs in mode indizi with the recommended worker
#      options, 3*10^7 expansions, database 2-10; NON_PERDE certificates to the unmodified checker.
# Only counters and outcomes matter here (load independent).
set -uo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
X="$BUILD/bin"
cmake -S verify -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/b_verify.log" 2>&1 &&
cmake --build "$SCRATCH/b-verify" --target dama_verify >> "$OUT/b_verify.log" 2>&1 || { echo "build verify fallita"; exit 1; }
cp "$SCRATCH/b-verify/dama_verify" "$X/libro-verify"
cmake -S solver -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$X/libro-verify" > "$OUT/b_solver.log" 2>&1 &&
cmake --build "$SCRATCH/b-solver" --target dama_solver >> "$OUT/b_solver.log" 2>&1 || { echo "build solver fallita"; tail -30 "$OUT/b_solver.log"; exit 1; }
cp "$SCRATCH/b-solver/dama_solver" "$X/libro-solver"
S="$X/libro-solver"; V="$X/libro-verify"
sha256sum "$S" "$V" _libro_carico/* | tee "$OUT/binari.sha256"
grep -nE 'warning:' "$OUT"/b_*.log | head -5
RACC="--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 --mib-archivio 2048"
P32="$RACC --lab-pezzi 3/2 --lab-pezzi-dn 3/2"
L=_libro_carico/affidabilita.txt
wc -l "$L"
echo "== affidabilita $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg)"
python3 -I -B solver/lab2/banco.py --lista "$L" --verify "$V" --variante "p32=$S;$P32" \
  --paralleli "$NCPUS" --lunghi-prima --json "$OUT/affidabilita.json" --tmp "$SCRATCH" > "$OUT/affidabilita.log" 2>&1
echo "affidabilita rc=$? $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg)"
tail -3 "$OUT/affidabilita.log"
pgrep -fa "libro-solver|libro-verify" | head -3 || echo "nessun processo rimasto"
du -sh "$OUT"
echo FINITO
