# Worker per job (docs/worklog/WORKER_PER_JOB_COST.md), job 4, label lavoratore, SOL_FULLDB=1:
# the manager's suite (manager/tests/run_all.sh, the committed manager) with the final
# worker in the three modes of CHAIN_PROFILE job 36609, then the base mini-pilot
# (manager/bench/minipilota.txt) before (HEAD worker, table 4096 MiB) and after (this
# worker, table from the budget) with the fork server, end to end.
set -uo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
X="$BUILD/bin"
T="$SCRATCH/tree"; mkdir -p "$T"; tar -xf solver/cluster_jobs/lavoratore_base.tar -C "$T"
V="$X/lav-verify"; B0="$X/lav-solver-base"; S3="$X/lav-solver-3"
[ -x "$V" ] && [ -x "$B0" ] && [ -x "$S3" ] || { echo "mancano i binari dei job 1 e 3"; exit 1; }
if [ ! -x "$X/lav-egdb_tool" ]; then
  cmake -S "$T/egdb_raw" -B "$SCRATCH/b-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release > /dev/null
  cmake --build "$SCRATCH/b-egdb" --target egdb_tool > "$OUT/b_egdb.log" 2>&1
  cp "$SCRATCH/b-egdb/egdb_tool" "$X/lav-egdb_tool"
fi
E="$X/lav-egdb_tool"
sha256sum "$B0" "$S3" "$V" "$E" | tee "$OUT/binari.sha256"

export DAMA_SOLVER="$S3" DAMA_VERIFY="$V" DAMA_EGDB_TOOL="$E"
export DAMA_EGDB_DIR
for modo in nuovo servizio vecchio; do
  case $modo in
    nuovo) export DAMA_GESTORE_ESEGUI=""; TT=();;
    vecchio) export DAMA_GESTORE_ESEGUI="--verifica seriale --figli tutti"; TT=();;
    servizio) export DAMA_GESTORE_ESEGUI="--esecutore servizio"; TT=(grafi reali invarianti interruzioni);;
  esac
  echo "== gestore, modo $modo ($DAMA_GESTORE_ESEGUI) $(date)"
  (cd "$T" && bash manager/tests/run_all.sh "${TT[@]}") > "$OUT/test_$modo.log" 2>&1
  echo "run_all $modo rc=$?"
  grep -E "^== |: OK|FALLITO|ERRORE|falliti" "$OUT/test_$modo.log" | head -40
done
unset DAMA_GESTORE_ESEGUI

echo "== mini-pilota $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
# the committed minipilota.py always passes --mib-tabella; --mib-tabella 0 = none (the
# one-line change of this work, applied to the committed copy)
sed -i 's|    opz = "--mib-tabella %d" % a.mib_tabella$|    opz = "--mib-tabella %d" % a.mib_tabella if a.mib_tabella else ""|' "$T/manager/bench/minipilota.py"
grep -n 'if a.mib_tabella else' "$T/manager/bench/minipilota.py"
for conf in prima dopo; do
  case $conf in
    prima) MP=(--solver "$B0" --mib-tabella 4096);;
    dopo) MP=(--solver "$S3" --mib-tabella 0 --opzioni-lavoratore "--mib-tabella-max 4096");;
  esac
  python3 -I -B "$T/manager/bench/minipilota.py" --lista "$T/manager/bench/minipilota.txt" "${MP[@]}" --verify "$V" \
    --egdb-tool "$E" --db "$FULL" --processi "$NCPUS" --tmp "$SCRATCH/mp" --uscita "$OUT/mp_$conf" \
    --esegui-opzioni "--esecutore servizio" --etichetta $conf > "$OUT/mp_$conf.log" 2>&1 || echo "minipilota $conf rc=$?"
  tail -8 "$OUT/mp_$conf.log"
  echo "carico: $(cut -d' ' -f1-3 /proc/loadavg)"
done
python3 -I -B "$T/manager/bench/tabelle.py" "$OUT/mp_prima" "$OUT/mp_dopo" > "$OUT/mp_tabelle.txt" 2>&1 || echo "tabelle rc=$?"
head -60 "$OUT/mp_tabelle.txt"
echo "== fine $(date)"
pgrep -fa "dama_solver|dama_verify" || echo "nessun processo rimasto"
du -sh "$OUT"
