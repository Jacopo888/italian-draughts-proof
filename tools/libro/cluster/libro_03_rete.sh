# docs/worklog/BOOK_AS_GUIDE.md: the correctness net on the code of this pass (label libro,
# SOL_FULLDB=1, SOL_HOST=cpu04, 28 cores): manager/bench/cluster/gestore3_04_finale.sh unchanged
# (RETE VERDE ... REVISIONE VERDE; the solver suite includes the new CTest `libro`), then the
# manager test of the book hints (manager/tests/test_libro.py) with the net's binaries.
set -uo pipefail
bash manager/bench/cluster/gestore3_04_finale.sh
echo "== test_libro del gestore $(date +%T)"
(
  export HOME="$SCRATCH/home_libro" DAMA_GESTORE_TMP="$SCRATCH/g_libro"
  export DAMA_SOLVER="$BUILD/bin/rete-solver" DAMA_VERIFY="$BUILD/bin/rete-verify" DAMA_EGDB_TOOL="$BUILD/bin/rete-egdb_tool"
  mkdir -p "$HOME"
  python3 -I -B manager/tests/test_libro.py > "$OUT/gestore_libro.log" 2>&1
  echo "test_libro rc=$?" >> "$OUT/gestore_libro.log"
)
tail -16 "$OUT/gestore_libro.log"
grep -E "libro" "$OUT"/rete_driver.log | head -5
