# Round 3, job 3 (label solver3): load test with 1, 7, 14, 28 simultaneous
# workers, then the realistic set (tests/benchmark_realistico_3.txt) for the
# Task 1 build and every option behind a switch, 28 pinned processes (the
# campaign regime), 3 repetitions, shuffled order. Binaries of job r3_01 in $BUILD/bin.
set -euo pipefail
export HOME="$SCRATCH/home"; mkdir -p "$HOME"
X="$BUILD/bin"; V="$X/dama_verify"
R=solver/tests/benchmark_realistico_3.py
L=solver/tests/benchmark_realistico_3.txt
grep -E "MemTotal|MemAvailable" /proc/meminfo
P=${P_REAL:-28}
VAR=(--variante "base=$X/cand-opt"
     --variante "incrementali=$X/cand-opt;--stati-incrementali si"
     --variante "mobilita=$X/cand-opt;--iniz mobilita"
     --variante "invecchiamento=$X/cand-opt;--invecchiamento-tt si"
     --variante "periodica=$X/cand-opt;--chiusura-periodica 1000"
     --variante "zobrist=$X/zob-opt"
     --variante "pagine4k=$X/cand-opt;env:DAMA_SOLVER_PAGINE_GRANDI=0"
     --variante "righe=$X/righe-opt"
     --variante "compatta=$X/compatta-opt"
     --variante "controllo=$X/controllo-opt")
set +e
echo "carico del nodo: $(cut -d' ' -f1-3 /proc/loadavg)"
python3 -I -B $R --lista $L --verify "$V" --variante "base=$X/cand-opt" --solo a01g --carico 1,7,14,28 \
  --json "$OUT/carico.json" --tmp "$SCRATCH" > "$OUT/carico.log" 2>&1
echo "carico rc=$? $(date)"
python3 -I -B $R --riassunto "$OUT/carico.json" > "$OUT/carico.tsv"
cat "$OUT/carico.tsv"
echo "carico del nodo: $(cut -d' ' -f1-3 /proc/loadavg)"
python3 -I -B $R --lista $L --verify "$V" "${VAR[@]}" --paralleli "$P" --ripetizioni 3 \
  --json "$OUT/realistico.json" --tmp "$SCRATCH" > "$OUT/realistico.log" 2>&1
echo "realistico rc=$? $(date)"
python3 -I -B $R --riassunto "$OUT/realistico.json" --riferimento base > "$OUT/realistico.tsv"
echo "riassunto rc=$?"
echo "carico del nodo: $(cut -d' ' -f1-3 /proc/loadavg)"
set -e
tail -n 60 "$OUT/realistico.tsv"
