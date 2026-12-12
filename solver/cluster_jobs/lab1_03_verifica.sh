# Laboratory 1, job 3 (label lab1, launched with SOL_FULLDB=1): binary of job 1.
#  A. last combinations on the TUNING half (epsilon with and without mobility,
#     larger archive, evaluation with epsilon);
#  B. the HELD-OUT half (parte=V) for the reference and the finalists chosen
#     on the tuning half (jobs 1-2) plus the combinations of A;
#  C. the near-database and middle-game strata with the full 2-10 database
#     ($DAMA_EGDB_FULL), both halves, reference and finalists.
# Budget 10^8, 4 GiB table, 28 pinned processes.
set -euo pipefail
export HOME="$SCRATCH/home"; mkdir -p "$HOME"
X="$BUILD/bin/lab1"; V="$BUILD/bin/dama_verify"
B=solver/tests/lab1_banco.py; L=solver/tests/lab1_insieme.txt
echo "DAMA_EGDB_FULL=${DAMA_EGDB_FULL:-assente}"
M="--iniz mobilita"; E="--lab-mobilita entrambi"
Q="$E --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4"
NEW=(--variante "eps=$X;--epsilon 1/4"
     --variante "tcalim2_eps=$X;--lab-tca-limite 2 --epsilon 1/4"
     --variante "mob_eps_arch2g=$X;$M --epsilon 1/4 --mib-archivio 2048"
     --variante "quiete_eps=$X;$Q --epsilon 1/4"
     --variante "mob_eps_tcalim2=$X;$M --epsilon 1/4 --lab-tca-limite 2")
FIN=(--variante "base=$X"
     --variante "mobilita=$X;$M"
     --variante "tcalim2=$X;--lab-tca-limite 2"
     --variante "mob_eps=$X;$M --epsilon 1/4"
     --variante "materiale=$X;$E --lab-valutazione materiale --lab-val-a 8 --lab-val-b 2"
     --variante "quiete_a32b4=$X;$Q")
set +e
python3 -I -B $B --lista $L --parti T --verify "$V" --variante "base=$X" "${NEW[@]}" \
  --paralleli 28 --json "$OUT/taratura3.json" --tmp "$SCRATCH" > "$OUT/taratura3.log" 2>&1
echo "A taratura rc=$? $(date)"
python3 -I -B $B --riassunto "$OUT/taratura3.json" --riferimento base > "$OUT/taratura3.tsv" 2>&1
grep TUTTI "$OUT/taratura3.tsv"
python3 -I -B $B --lista $L --parti V --verify "$V" "${FIN[@]}" "${NEW[@]}" \
  --paralleli 28 --json "$OUT/verifica.json" --tmp "$SCRATCH" > "$OUT/verifica.log" 2>&1
echo "B verifica rc=$? $(date)"
python3 -I -B $B --riassunto "$OUT/verifica.json" --riferimento base > "$OUT/verifica.tsv" 2>&1
grep TUTTI "$OUT/verifica.tsv"
if [ -n "${DAMA_EGDB_FULL:-}" ]; then
  grep -E "gruppo=(vicino|r3vicino|medio) " $L | sed -e 's/^/F/' -e 's/ kingsrow2 / completo /' \
    -e 's/gruppo=\([a-z0-9]*\)/gruppo=\1_10/' > "$OUT/lab1_completo.txt"
  python3 -I -B $B --lista "$OUT/lab1_completo.txt" --verify "$V" \
    --variante "base=$X" --variante "mobilita=$X;$M" --variante "mob_eps=$X;$M --epsilon 1/4" \
    --variante "quiete_a32b4=$X;$Q" --variante "tcalim2=$X;--lab-tca-limite 2" \
    --paralleli 28 --json "$OUT/completo.json" --tmp "$SCRATCH" > "$OUT/completo.log" 2>&1
  echo "C completo rc=$? $(date)"
  python3 -I -B $B --riassunto "$OUT/completo.json" --riferimento base > "$OUT/completo.tsv" 2>&1
  grep TUTTI "$OUT/completo.tsv"
fi
set -e
