#!/bin/bash
# docs/worklog/MANAGER_STALL.md: final correctness net on the code kept.
#   1. test_blocco at full scale (trace lines measurement only; CONFIG 8 round trip; consumo
#      stima, linea dividi, both, alternative una through test_continuazione's scenario);
#   2. the previous pass's whole net, unchanged (gestore5_04_rete.sh: SPRECO VERDE needs
#      RETE VERDE, REVISIONE VERDE, test_libro rc=0 and the ASan book suite).
set -uo pipefail
[ "$NCPUS" = 28 ] || exit 2
export HOME="$SCRATCH/home_blocco" DAMA_GESTORE_TMP="$SCRATCH/blocco" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$DAMA_GESTORE_TMP"
sha256sum manager/gestore/*.py manager/tests/test_blocco.py manager/bench/cluster/gestore6_04_rete.sh > "$OUT/sorgenti_blocco.sha256"
for pair in verify:dama_verify egdb_raw:egdb_tool solver:dama_solver; do
    d=${pair%%:*}; t=${pair##*:}
    cmake -S "$SRC/$d" -B "$SCRATCH/blocco-$d" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/blocco_build_$d.log" 2>&1 &&
    cmake --build "$SCRATCH/blocco-$d" --target "$t" >> "$OUT/blocco_build_$d.log" 2>&1 || exit 1
done
ok=1
echo "== test_blocco $(date +%T)"
DAMA_SOLVER="$SCRATCH/blocco-solver/dama_solver" DAMA_VERIFY="$SCRATCH/blocco-verify/dama_verify" \
DAMA_EGDB_TOOL="$SCRATCH/blocco-egdb_raw/egdb_tool" DAMA_GESTORE_UCCIDI_N=12 \
    python3 -I -B manager/tests/test_blocco.py > "$OUT/blocco.log" 2>&1 || ok=0
tail -3 "$OUT/blocco.log"
echo "== rete del passaggio precedente $(date +%T)"
bash manager/bench/cluster/gestore5_04_rete.sh 2>&1 | tee "$OUT/rete5.log"

grep -q '^SPRECO VERDE$' "$OUT/rete5.log" || ok=0
grep -q '^blocco: OK$' "$OUT/blocco.log" || ok=0
[ "$ok" = 1 ] && echo 'BLOCCO VERDE' || echo 'BLOCCO ROSSO'
