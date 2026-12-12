# Chain profile, job 5 (label catena): manager/tests/run_all.sh with the final
# manager (the variant measured in job 36606 removed, the corrupted-line test
# made robust) in the new default mode and with the fork server.
set -uo pipefail
export HOME="$SCRATCH/home"; mkdir -p "$HOME"
X="$BUILD/bin"
export DAMA_SOLVER="$X/catena-solver-sv" DAMA_VERIFY="$X/catena-verify" DAMA_EGDB_TOOL="$X/catena-egdb_tool"
export DAMA_EGDB_DIR
for modo in nuovo servizio vecchio; do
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
