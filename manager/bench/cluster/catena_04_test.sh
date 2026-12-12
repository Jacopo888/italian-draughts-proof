# Chain profile, job 4 (label catena): the manager's tests (manager/tests/run_all.sh)
# with the binaries of jobs 1-2 and the 2-8 database, in three modes:
# the new defaults (processes, checks in the pool, children only for G), the old
# behaviour (--verifica seriale --figli tutti) and the fork server (--esecutore servizio;
# without test_iniezioni, whose fake worker has no `servizio`).
set -uo pipefail
export HOME="$SCRATCH/home"; mkdir -p "$HOME"
X="$BUILD/bin"
# 1. the base set m1-m3 again with a variant of the manager (children of the nodes about to be
#    split checked during the wave; job 36606, then removed), configuration dopo; needs SOL_FULLDB=1
if [ -n "${DAMA_EGDB_FULL:-}" ]; then
  echo "== minipilota finale $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
  python3 -I -B manager/bench/minipilota.py --solver "$X/catena-solver-sv" --verify "$X/catena-verify"     --egdb-tool "$X/catena-egdb_tool" --db "$DAMA_EGDB_FULL" --processi 28 --mib-tabella 4096 --tmp "$SCRATCH/mp"     --lista manager/bench/minipilota.txt --solo m1,m2,m3 --esegui-opzioni "--esecutore servizio" --etichetta finale     --uscita "$OUT/mp_finale" > "$OUT/mp_finale.log" 2>&1 || echo "minipilota finale rc=$?"
  tail -4 "$OUT/mp_finale.log"
fi
# 2. tests
export DAMA_SOLVER="$X/catena-solver-sv" DAMA_VERIFY="$X/catena-verify" DAMA_EGDB_TOOL="$X/catena-egdb_tool"
export DAMA_EGDB_DIR
for modo in nuovo vecchio servizio; do
  case $modo in
    nuovo) export DAMA_GESTORE_ESEGUI=""; T=();;
    vecchio) export DAMA_GESTORE_ESEGUI="--verifica seriale --figli tutti"; T=();;
    servizio) export DAMA_GESTORE_ESEGUI="--esecutore servizio"; T=(grafi reali invarianti interruzioni);;
  esac
  echo "== $modo ($DAMA_GESTORE_ESEGUI) $(date)"
  manager/tests/run_all.sh "${T[@]}" > "$OUT/test_$modo.log" 2>&1
  echo "run_all $modo rc=$?"
  grep -E "^== |: OK|FALLITO|ERRORE|falliti" "$OUT/test_$modo.log" | head -40
  mkdir -p "$OUT/log_$modo"; cp "$HOME"/dama-build/manager-logs/*.log "$OUT/log_$modo/" 2>/dev/null
  for f in "$OUT/log_$modo"/*.log; do grep -v '^lavoro \|^esito ' "$f" > "$f.f" && mv "$f.f" "$f"; done
done
pgrep -fa "dama_solver|dama_verify" || echo "nessun processo rimasto"
