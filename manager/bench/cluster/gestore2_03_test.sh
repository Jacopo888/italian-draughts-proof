# docs/worklog/MANAGER_FOR_THE_PILOT.md, job 3 (label gestore2): manager/tests/run_all.sh in
# several modes at once (each suite at most 2 workers, its own HOME and scratch), and the
# restart benchmark (bench/riavvio.py) on a large synthetic log.  Binaries of job 1.
set -uo pipefail
X="$BUILD/bin"
export DAMA_SOLVER="$X/g2-solver" DAMA_VERIFY="$X/g2-verify" DAMA_EGDB_TOOL="$X/g2-egdb_tool"
export DAMA_EGDB_DIR
sha256sum "$DAMA_SOLVER" "$DAMA_VERIFY" "$DAMA_EGDB_TOOL" | tee "$OUT/binari.sha256"
modo() {
  local nome=$1 crea=$2 esegui=$3; shift 3
  (
    export HOME="$SCRATCH/home_$nome"; mkdir -p "$HOME"
    export DAMA_GESTORE_CREA="$crea" DAMA_GESTORE_ESEGUI="$esegui" DAMA_GESTORE_TMP="$SCRATCH/t_$nome"
    inizio=$(date +%s)
    bash manager/tests/run_all.sh "$@" > "$OUT/test_$nome.log" 2>&1
    echo "run_all $nome rc=$? $(( $(date +%s) - inizio )) s" >> "$OUT/test_$nome.log"
    mkdir -p "$OUT/log_$nome"; cp "$HOME"/dama-build/manager-logs/*.log "$OUT/log_$nome/" 2>/dev/null
    for f in "$OUT/log_$nome"/*.log; do grep -v '^lavoro \|^esito ' "$f" > "$f.f" && mv "$f.f" "$f"; done
  ) &
}
echo "== test $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
modo onde "" "" grafi reali iniezioni invarianti interruzioni continuo
modo onde_servizio "" "--esecutore servizio" grafi reali invarianti interruzioni
modo pn "--politica pn --finestra 4" "" grafi reali iniezioni invarianti interruzioni
modo pn_servizio "--politica pn --finestra 4" "--esecutore servizio" grafi reali invarianti interruzioni
modo pn_libera "--politica pn --sequenza libera --finestra 3" "" grafi reali iniezioni
modo pn_istantanee "--politica pn --finestra 4" "--istantanea 25 --compatta si" grafi reali iniezioni interruzioni
wait
for f in "$OUT"/test_*.log; do echo "== $f"; grep -E "^== |: OK|FALLITO|ERRORE|falliti|run_all" "$f" | head -30; done
echo "== riavvio $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
export HOME="$SCRATCH/home"; mkdir -p "$HOME"
for pol in onde pn; do
  python3 -I -B manager/bench/riavvio.py --verify "$DAMA_VERIFY" --solver "$DAMA_SOLVER" --tmp "$SCRATCH/riavvio" \
    --lavori 200000 --byte 5000 --politica $pol 2>&1 | tee "$OUT/riavvio_$pol.txt"
done
pgrep -fa "dama_solver|dama_verify|dama_gestore" || echo "nessun processo rimasto"
du -sh "$OUT"
