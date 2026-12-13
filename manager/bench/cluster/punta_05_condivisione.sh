# docs/worklog/ENGINE_DIAGNOSIS.md, job 5 (label puntab or punta, SOL_FULLDB=1, 28 cores): how much work do
# the jobs of a target repeat?  manager/bench/condivisione.py on the targets of the ladder
# that one job does not solve: every node two plies below the root is one job of 8 10^6
# expansions, alone (`senza`) and loading what the jobs before it proved (`con`).
# Counters only (deterministic): the node may be shared.
set -uo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
X="$BUILD/bin"
V="$X/cond-verify"
if [ ! -x "$V" ]; then
  cmake -S verify -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/b_verify.log" 2>&1 &&
  cmake --build "$SCRATCH/b-verify" --target dama_verify >> "$OUT/b_verify.log" 2>&1 || { echo "build verify fallita"; exit 1; }
  cp "$SCRATCH/b-verify/dama_verify" "$V"
fi
cmake -S solver -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > "$OUT/b_solver.log" 2>&1 &&
cmake --build "$SCRATCH/b-solver" --target dama_solver >> "$OUT/b_solver.log" 2>&1 || { echo "build solver fallita"; tail -30 "$OUT/b_solver.log"; exit 1; }
cp "$SCRATCH/b-solver/dama_solver" "$X/cond-solver"
S="$X/cond-solver"
sha256sum "$S" "$V" | tee "$OUT/binari.sha256"
echo "== condivisione $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg)"
python3 -I -B manager/bench/condivisione.py --lista manager/bench/minipilota_scala.txt \
  --solo "${PUNTA_BERSAGLI:-P16_0W,P16_1B,P16_2B,P16_3W,P18_0W,P18_4W,P20_0W,P20_1B,P20_2W,P20_3B,P22_0W,P22_3B,P22_4W,P24_0W,P24_2B,P24_4W}" \
  --solver "$S" --verify "$V" --db "$FULL" --budget "${PUNTA_BUDGET:-8000000}" --profondita 2 --processi "$NCPUS" \
  --opzioni "${PUNTA_OPZIONI:-}" --tmp "$SCRATCH/cond" --uscita "$OUT/condivisione.json" > "$OUT/condivisione.log" 2>&1
echo "condivisione rc=$? $(date +%T)"
cat "$OUT/condivisione.log"
# the split of a node: the target with 32 10^6 expansions (as the last attempt before a split),
# then each of its successors with 8 10^6, alone and with the parent's file
python3 -I -B manager/bench/condivisione.py --lista manager/bench/minipilota_scala.txt \
  --solo "${PUNTA_BERSAGLI:-P16_0W,P16_1B,P16_2B,P16_3W,P18_0W,P18_4W,P20_0W,P20_1B,P20_2W,P20_3B,P22_0W,P22_3B,P22_4W,P24_0W,P24_2B,P24_4W}" \
  --solver "$S" --verify "$V" --db "$FULL" --budget "${PUNTA_BUDGET:-8000000}" --verticale 32000000 --processi "$NCPUS" \
  --opzioni "${PUNTA_OPZIONI:-}" --tmp "$SCRATCH/vert" --uscita "$OUT/verticale.json" > "$OUT/verticale.log" 2>&1
echo "verticale rc=$? $(date +%T)"
cat "$OUT/verticale.log"
pgrep -fa "cond-solver|cond-verify" | head -3 || echo "nessun processo rimasto"
du -sh "$OUT"
echo FINITO
