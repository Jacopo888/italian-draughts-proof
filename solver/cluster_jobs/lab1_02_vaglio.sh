# Laboratory 1, job 2 (label lab1): second screening on the TUNING half of
# tests/lab1_insieme.txt (budget 10^8, 4 GiB, 28 pinned processes), binary
# of job 1 ($BUILD/bin/lab1, same sources). Variants of the TCA limit, of the
# mobility, of the evaluation (material / quiescence + database), depth and
# shuffle penalties, epsilon. The reference `base` is rerun (counters are
# deterministic) so that every table of this job has its own reference.
set -euo pipefail
export HOME="$SCRATCH/home"; mkdir -p "$HOME"
X="$BUILD/bin/lab1"; V="$BUILD/bin/dama_verify"
B=solver/tests/lab1_banco.py; L=solver/tests/lab1_insieme.txt
M="--iniz mobilita"
E="--lab-mobilita entrambi"
set +e
python3 -I -B $B --lista $L --parti T --verify "$V" \
  --variante "base=$X" \
  --variante "tcalim1=$X;--lab-tca-limite 1" \
  --variante "tcalim2=$X;--lab-tca-limite 2" \
  --variante "tcalim16=$X;--lab-tca-limite 16" \
  --variante "tcalim64=$X;--lab-tca-limite 64" \
  --variante "tcastretto=$X;--lab-tca-stretto si" \
  --variante "mob_tcalim1=$X;$M --lab-tca-limite 1" \
  --variante "mob_tcalim16=$X;$M --lab-tca-limite 16" \
  --variante "mob_or=$X;--lab-mobilita or" \
  --variante "mob_and=$X;--lab-mobilita and" \
  --variante "mob_tetto4=$X;$E --lab-mob-tetto 4" \
  --variante "mob_eps=$X;$M --epsilon 1/4" \
  --variante "mob_prof200=$X;$E --lab-profondita 200" \
  --variante "mob_rimescolo=$X;$E --lab-rimescolo 16 --lab-rimescolo-fattore 4" \
  --variante "materiale=$X;$E --lab-valutazione materiale --lab-val-a 8 --lab-val-b 2" \
  --variante "quiete_a2b1=$X;$E --lab-valutazione quiete --lab-val-a 2 --lab-val-b 1" \
  --variante "quiete_a32b4=$X;$E --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4" \
  --variante "quiete_tcalim4=$X;$E --lab-valutazione quiete --lab-val-a 8 --lab-val-b 2 --lab-tca-limite 4" \
  --paralleli 28 --json "$OUT/vaglio2.json" --tmp "$SCRATCH" > "$OUT/vaglio2.log" 2>&1
echo "vaglio2 rc=$? $(date)"
python3 -I -B $B --riassunto "$OUT/vaglio2.json" --riferimento base > "$OUT/vaglio2.tsv" 2>&1
set -e
grep -E "TUTTI|risolti da tutte|certificati" "$OUT/vaglio2.tsv"
