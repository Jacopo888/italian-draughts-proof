# docs/worklog/LAB_2_LEARNED_ESTIMATES.md, second iteration, job "dati 2" (label lab2, SOL_FULLDB=1,
# SOL_HOST=cpu04, 28 cores): training rows collected under the guidance of the MODEL itself.
#   - the 240 training jobs of 12-18 pieces of the first iteration (solver/lab2/addestramento.txt),
#     3*10^7 expansions;
#   - NEW positions at 20 and 22 pieces (seeds 555400 + pieces, 40 per rung, both goals), 10^8;
#   - NEW positions at 24 pieces (seed 555424, 6, both goals), 10^9, table 4 GiB;
#   database 2-10, rows with G = 600; positions of the two test ladders excluded.
# GUIDA: the model that guides (the value left is the last launch).
set -uo pipefail
GUIDA="--lab2-modello $SRC/solver/lab2/modello.txt --lab2-tau 3/8"
NOME=m1
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
X="$BUILD/bin"; V="$X/lab2-verify"
[ -x "$V" ] || { echo "manca $V"; exit 1; }
cmake -S solver -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > "$OUT/b_solver.log" 2>&1 &&
cmake --build "$SCRATCH/b-solver" --target dama_solver >> "$OUT/b_solver.log" 2>&1 || { echo "build solver fallita"; tail -30 "$OUT/b_solver.log"; exit 1; }
S="$SCRATCH/b-solver/dama_solver"
cp "$S" "$X/lab2-solver"
sha256sum "$S" solver/lab2/*.txt | tee "$OUT/binari.sha256"
RACC="--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 --mib-archivio 2048"
L="$OUT/addestramento2.txt"
grep -E '^A1[2-8]_' solver/lab2/addestramento.txt > "$L"
for spec in "20 12 40 40 100000000 4096" "22 8 30 40 100000000 4096" "24 4 10 6 1000000000 4096"; do
  set -- $spec
  "$S" campiona-gioco $4 $2 $3 $((555400 + $1)) $1 $1 4 0 > "$SCRATCH/cand_$1.txt" || echo "campiona-gioco $1: meno di $4 posizioni"
  i=0
  while read -r fen plies pieces dw dk; do
    for g in W B; do echo "B$1_$i$g $fen $g indizi completo - $5 tabella=$6 secondi=6000 gruppo=p$1" >> "$L"; done
    i=$((i + 1))
  done < "$SCRATCH/cand_$1.txt"
done
wc -l "$L"
echo "== dati $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg)"
python3 -I -B solver/lab2/banco.py --lista "$L" --escludi solver/tests/scala_posizioni.txt,solver/tests/scala_tenuta_da_parte.txt \
  --verify "$V" --variante "$NOME=$S;$RACC $GUIDA" --paralleli 26 --lunghi-prima --json "$OUT/dati2.json" --tmp "$SCRATCH" \
  --dump "$OUT/righe" --dump-gruppi 600 > "$OUT/dati2.log" 2>&1
echo "dati rc=$? $(date +%T)"
python3 -I -B solver/lab2/banco.py --riassunto "$OUT/dati2.json"
grep -E '^B24' "$OUT/dati2.log" | cut -c1-120
pgrep -fa "dama_solver" | head -3 || echo "nessun processo rimasto"
du -sh "$OUT" "$OUT"/righe/*
echo FINITO
