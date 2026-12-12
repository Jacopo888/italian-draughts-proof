# Baseline and subsequent complete correctness net, cpu05 only.
export HOME="$SCRATCH/home"
mkdir -p "$HOME"
bash "$SRC/solver/cluster_jobs/punta_03_rete.sh" > "$OUT/rete_driver.log" 2>&1
cat "$OUT/rete_driver.log"
grep -qx 'RETE VERDE' "$OUT/rete_driver.log" || exit 1
export DAMA_SOLVER="$BUILD/bin/rete-solver" DAMA_VERIFY="$BUILD/bin/rete-verify"
export DAMA_EGDB_TOOL="$BUILD/bin/rete-egdb_tool" DAMA_GESTORE_TMP="$SCRATCH/revisione"
bash manager/tests/run_all.sh revisione protocollo_gestore > "$OUT/revisione.log" 2>&1 || { cat "$OUT/revisione.log"; exit 1; }
cat "$OUT/revisione.log"
echo 'REVISIONE VERDE'
