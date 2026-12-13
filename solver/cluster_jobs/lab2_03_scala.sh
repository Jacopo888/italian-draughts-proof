# docs/worklog/LAB_2_LEARNED_ESTIMATES.md, job 3 (label lab2, SOL_FULLDB=1, SOL_HOST=cpu04, 28 cores):
# the TEST sets, used here for the first time with the learned model: the ladder
# (solver/tests/scala_posizioni.txt, 12-24 pieces) and the held-out ladder
# (solver/tests/scala_tenuta_da_parte.txt, 14-24 pieces), every job, one worker each, at 10^7
# and at 10^8 expansions (table 4 GiB, database 2-10), three guidances:
#   racc   laboratory 1 (--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32
#          --lab-val-b 4 --epsilon 1/4);
#   p32    racc + --lab-pezzi 3/2 --lab-pezzi-dn 3/2 (ENGINE_DIAGNOSIS 5);
#   MODEL  racc + --lab2-modello solver/lab2/modello.txt --lab2-tau TAU (chosen on validation).
# Counters are deterministic; times of 26 processes on one node (cost per expansion indicative).
set -uo pipefail
TAU=3/8
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
X="$BUILD/bin"; V="$X/lab2-verify"
[ -x "$V" ] || { echo "manca $V (lab2_01_dati.sh)"; exit 1; }
cmake -S solver -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > "$OUT/b_solver.log" 2>&1 &&
cmake --build "$SCRATCH/b-solver" --target dama_solver >> "$OUT/b_solver.log" 2>&1 || { echo "build solver fallita"; tail -30 "$OUT/b_solver.log"; exit 1; }
cp "$SCRATCH/b-solver/dama_solver" "$X/lab2-solver"
S="$X/lab2-solver"
sha256sum "$S" "$V" solver/lab2/modello.txt | tee "$OUT/binari.sha256"
grep -nE 'warning:' "$OUT"/b_*.log | head -5
RACC="--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 --mib-archivio 2048"
VAR=(--variante "racc=$S;$RACC" --variante "p32=$S;$RACC --lab-pezzi 3/2 --lab-pezzi-dn 3/2"
     --variante "modello=$S;$RACC --lab2-modello $SRC/solver/lab2/modello.txt --lab2-tau $TAU")
cat solver/tests/scala_posizioni.txt solver/tests/scala_tenuta_da_parte.txt > "$SCRATCH/scale.txt"
for B in 10000000 100000000; do
  echo "== scale $B $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg)"
  python3 -I -B solver/lab2/banco.py --lista "$SCRATCH/scale.txt" --max-espansioni $B --verify "$V" "${VAR[@]}" \
    --paralleli 26 --json "$OUT/scale_$B.json" --tmp "$SCRATCH" > "$OUT/scale_$B.log" 2>&1
  echo "scale $B rc=$? $(date +%T)"
  python3 -I -B solver/lab2/banco.py --riassunto "$OUT/scale_$B.json" --riferimento p32 --insieme
done
pgrep -fa "lab2-solver|lab2-verify" | head -3 || echo "nessun processo rimasto"
du -sh "$OUT"
echo FINITO
