# docs/worklog/MANAGER_FOR_THE_PILOT.md, job 4 (label gestore2): the continuous manager with its
# final code (convergence rule of 2.3) on l2 and x1 (minipilota_pilota_l2.txt): sequenza
# fissa with the window 2P and 6P, sequenza libera, against the minimal manager.  Long jobs
# (budget-max 32 B0).  Binaries of job 1 in $BUILD/bin.  Run with SOL_FULLDB=1.
set -euo pipefail
export HOME="$SCRATCH/home"; mkdir -p "$HOME"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
X="$BUILD/bin"; S="$X/g2-solver"; V="$X/g2-verify"; E="$X/g2-egdb_tool"
sha256sum "$S" "$V" "$E" | tee "$OUT/binari.sha256"
MP=(python3 -I -B manager/bench/minipilota.py --solver "$S" --verify "$V" --egdb-tool "$E" --db "$FULL"
    --processi "$NCPUS" --mib-tabella 4096 --tmp "$SCRATCH/mp" --compatta)
for conf in pn_f56 pn_f168 pn_libera onde; do
  case $conf in
    onde) C=""; F="";;
    pn_f56) C="--politica pn --finestra 56"; F="--budget-max-fattore 32";;
    pn_f168) C="--politica pn --finestra 168"; F="--budget-max-fattore 32";;
    pn_libera) C="--politica pn --sequenza libera --finestra 56"; F="--budget-max-fattore 32";;
  esac
  echo "== l2 x1 $conf ($C $F) $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
  "${MP[@]}" --lista manager/bench/minipilota_pilota_l2.txt --crea-opzioni "$C" $F \
    --esegui-opzioni "--esecutore servizio --istantanea 20000" \
    --etichetta $conf --uscita "$OUT/mpl_$conf" > "$OUT/mpl_$conf.log" 2>&1 || echo "minipilota $conf rc=$?"
  grep -E "codice" "$OUT/mpl_$conf.log" | cut -c1-200 | head -6
done
echo "carico: $(cut -d' ' -f1-3 /proc/loadavg)"
python3 -I -B manager/bench/confronto.py "$OUT"/mpl_* | tee "$OUT/confronto.md" || true
pgrep -fa "dama_solver|dama_verify" || echo "nessun processo rimasto"
du -sh "$OUT"
