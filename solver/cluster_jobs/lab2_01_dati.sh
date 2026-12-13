# docs/worklog/LAB_2_LEARNED_ESTIMATES.md, job 1 (label lab2, SOL_FULLDB=1, SOL_HOST=cpu04, 28 cores):
#  1. builds the checker and the solver of the working copy (Release) -> $BUILD/bin;
#  2. TRAINING positions: campiona-gioco with NEW seeds (333400 + pieces), 30 positions per rung
#     from 12 to 22 pieces, both goals; positions of the two test ladders excluded;
#     one job each with the guidance of ENGINE_DIAGNOSIS (laboratory 1 + --lab-pezzi 3/2 3/2),
#     3*10^7 expansions, table 4 GiB, database 2-10, training rows dumped (--lab2-dump);
#  3. VALIDATION positions (seeds 444400 + pieces, 12 per rung, 14-22 pieces, both goals),
#     with the two baselines at 3*10^7: the reference for the choices of the model (never the
#     ladders).
# Counters are deterministic; the times are of 26 processes on one node.
set -uo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
X="$BUILD/bin"
python3 -c "import numpy; print('numpy', numpy.__version__)" 2>&1 | head -1
cmake -S verify -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/b_verify.log" 2>&1 &&
cmake --build "$SCRATCH/b-verify" --target dama_verify >> "$OUT/b_verify.log" 2>&1 || { echo "build verify fallita"; exit 1; }
cp "$SCRATCH/b-verify/dama_verify" "$X/lab2-verify"
cmake -S solver -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$X/lab2-verify" > "$OUT/b_solver.log" 2>&1 &&
cmake --build "$SCRATCH/b-solver" --target dama_solver >> "$OUT/b_solver.log" 2>&1 || { echo "build solver fallita"; tail -30 "$OUT/b_solver.log"; exit 1; }
cp "$SCRATCH/b-solver/dama_solver" "$X/lab2-solver"
S="$X/lab2-solver"; V="$X/lab2-verify"
sha256sum "$S" "$V" | tee "$OUT/binari.sha256"
grep -nE 'warning:' "$OUT"/b_*.log | head -5
"$S" selftest egdb_raw/tests/data/vectors.tsv | tail -1
RACC="--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 --mib-archivio 2048"
P32="$RACC --lab-pezzi 3/2 --lab-pezzi-dn 3/2"
LADDERS=solver/tests/scala_posizioni.txt,solver/tests/scala_tenuta_da_parte.txt

lista() {  # lista <prefix> <seed base> <positions per rung> <budget> <rungs...>
  local pre=$1 base=$2 n=$3 budget=$4; shift 4
  for spec in "$@"; do
    case $spec in 12) pl="30 120";; 14) pl="30 100";; 16) pl="20 80";; 18) pl="16 60";; 20) pl="12 40";; 22) pl="8 30";; 24) pl="4 10";; esac
    "$S" campiona-gioco $n $pl $((base + spec)) $spec $spec 4 0 > "$SCRATCH/cand_${pre}_$spec.txt" || echo "campiona-gioco $pre $spec: meno di $n posizioni" >&2
    i=0
    while read -r fen plies pieces dw dk; do
      for g in W B; do echo "${pre}${spec}_$i$g $fen $g indizi completo - $budget tabella=4096 secondi=900 gruppo=p$spec"; done
      i=$((i + 1))
    done < "$SCRATCH/cand_${pre}_$spec.txt"
  done
}
lista A 333400 30 30000000 12 14 16 18 20 22 > "$OUT/addestramento.txt"
lista V 444400 12 30000000 14 16 18 20 22 > "$OUT/validazione.txt"
wc -l "$OUT/addestramento.txt" "$OUT/validazione.txt"

echo "== addestramento $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg)"
python3 -I -B solver/lab2/banco.py --lista "$OUT/addestramento.txt" --escludi "$LADDERS" --verify "$V" \
  --variante "p32=$S;$P32" --paralleli 26 --json "$OUT/addestramento.json" --tmp "$SCRATCH" \
  --dump "$OUT/righe" --dump-gruppi 400 > "$OUT/addestramento.log" 2>&1
echo "addestramento rc=$? $(date +%T)"
python3 -I -B solver/lab2/banco.py --riassunto "$OUT/addestramento.json"

echo "== validazione $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg)"
python3 -I -B solver/lab2/banco.py --lista "$OUT/validazione.txt" --escludi "$LADDERS" --verify "$V" \
  --variante "racc=$S;$RACC" --variante "p32=$S;$P32" --paralleli 26 --json "$OUT/validazione.json" \
  --tmp "$SCRATCH" > "$OUT/validazione.log" 2>&1
echo "validazione rc=$? $(date +%T)"
python3 -I -B solver/lab2/banco.py --riassunto "$OUT/validazione.json" --riferimento p32
pgrep -fa "lab2-solver|lab2-verify" | head -3 || echo "nessun processo rimasto"
du -sh "$OUT" "$OUT"/righe/*
echo FINITO
