# Round 3, job 4 (label solver3): follow-up on the realistic set. Mobility was
# the only option with a large effect in job r3_03: combinations with it, and
# scheduled closures with a larger first interval. 28 pinned processes, 2
# repetitions. Binaries of job r3_01 in $BUILD/bin.
set -euo pipefail
export HOME="$SCRATCH/home"; mkdir -p "$HOME"
X="$BUILD/bin"; V="$X/dama_verify"
R=solver/tests/benchmark_realistico_3.py
L=solver/tests/benchmark_realistico_3.txt
VAR=(--variante "base=$X/cand-opt"
     --variante "mobilita=$X/cand-opt;--iniz mobilita"
     --variante "mob+invecchiamento=$X/cand-opt;--iniz mobilita --invecchiamento-tt si"
     --variante "mob+incrementali=$X/cand-opt;--iniz mobilita --stati-incrementali si"
     --variante "mob+righe=$X/righe-opt;--iniz mobilita"
     --variante "periodica1e5=$X/cand-opt;--chiusura-periodica 100000")
set +e
echo "carico del nodo: $(cut -d' ' -f1-3 /proc/loadavg)"
python3 -I -B $R --lista $L --verify "$V" "${VAR[@]}" --paralleli 28 --ripetizioni 2 \
  --json "$OUT/combinazioni.json" --tmp "$SCRATCH" > "$OUT/combinazioni.log" 2>&1
echo "combinazioni rc=$? $(date)"
python3 -I -B $R --riassunto "$OUT/combinazioni.json" --riferimento base > "$OUT/combinazioni.tsv"
echo "carico del nodo: $(cut -d' ' -f1-3 /proc/loadavg)"
set -e
awk 'f; /^gruppo\tvariante\tlavori\t/{f=1}' "$OUT/combinazioni.tsv" | head -80
