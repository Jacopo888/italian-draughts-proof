# docs/worklog/LAB_2_LEARNED_ESTIMATES.md, job 2 (label lab2, SOL_FULLDB=1, SOL_HOST=cpu04, 28 cores):
# the candidate models on the VALIDATION positions (solver/lab2/validazione.txt: seeds 444400 +
# pieces, never the ladders), 3*10^7 expansions, against the guidance by pieces (p32; its
# counters are those of job 36727, rerun here as the reference of the same binary).
# LAB2_VARIANTI below: "name=model:tau ..." (models in solver/lab2/candidati/); the value left is the last launch.
set -uo pipefail
LAB2_VARIANTI="m1=c1l:3/8 n0=n0:3/8 n3=n3:3/8 a0=a0:3/8 a3=a3:3/8 o3=o3:3/8 a3t14=a3:1/4"
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
X="$BUILD/bin"; V="$X/lab2-verify"
[ -x "$V" ] || { echo "manca $V (lab2_01_dati.sh)"; exit 1; }
cmake -S solver -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > "$OUT/b_solver.log" 2>&1 &&
cmake --build "$SCRATCH/b-solver" --target dama_solver >> "$OUT/b_solver.log" 2>&1 || { echo "build solver fallita"; tail -30 "$OUT/b_solver.log"; exit 1; }
cp "$SCRATCH/b-solver/dama_solver" "$X/lab2-solver"
S="$X/lab2-solver"
sha256sum "$S" "$V" solver/lab2/candidati/*.txt | tee "$OUT/binari.sha256"
grep -nE 'warning:' "$OUT"/b_*.log | head -5
RACC="--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 --mib-archivio 2048"
P32="$RACC --lab-pezzi 3/2 --lab-pezzi-dn 3/2"
VAR=(--variante "p32=$S;$P32")
for v in $LAB2_VARIANTI; do
  n=${v%%=*}; r=${v#*=}; m=${r%%:*}; t=${r##*:}
  VAR+=(--variante "$n=$S;$RACC --lab2-modello $SRC/solver/lab2/candidati/$m.txt --lab2-tau $t")
done
echo "== validazione $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg)"
python3 -I -B solver/lab2/banco.py --lista solver/lab2/validazione.txt \
  --escludi solver/tests/scala_posizioni.txt,solver/tests/scala_tenuta_da_parte.txt --verify "$V" \
  "${VAR[@]}" --paralleli 26 --json "$OUT/validazione.json" --tmp "$SCRATCH" > "$OUT/validazione.log" 2>&1
echo "validazione rc=$? $(date +%T)"
python3 -I -B solver/lab2/banco.py --riassunto "$OUT/validazione.json" --riferimento p32
pgrep -fa "lab2-solver|lab2-verify" | head -3 || echo "nessun processo rimasto"
du -sh "$OUT"
echo FINITO
