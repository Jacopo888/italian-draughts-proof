# docs/worklog/MANAGER_FOR_THE_PILOT.md, job 2 (label gestore2): the large targets with the
# recommended search options (minipilota_pilota_grandi.txt), the minimal manager (onde)
# against the continuous one (pn with longer jobs).  Binaries of job 1 in $BUILD/bin.
# Run with SOL_FULLDB=1.  CONFS (environment of the job script, default "onde pn_lungo").
set -euo pipefail
export HOME="$SCRATCH/home"; mkdir -p "$HOME"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
X="$BUILD/bin"; S="$X/g2-solver"; V="$X/g2-verify"; E="$X/g2-egdb_tool"
sha256sum "$S" "$V" "$E" | tee "$OUT/binari.sha256"
MP=(python3 -I -B manager/bench/minipilota.py --solver "$S" --verify "$V" --egdb-tool "$E" --db "$FULL"
    --processi "$NCPUS" --mib-tabella 4096 --tmp "$SCRATCH/mp" --compatta)
for conf in ${CONFS:-onde pn_lungo}; do
  case $conf in
    onde) C=""; F="";;
    pn) C="--politica pn"; F="";;
    pn_lungo) C="--politica pn"; F="--budget-max-fattore 32";;
    pn_libera) C="--politica pn --sequenza libera"; F="--budget-max-fattore 32";;
  esac
  echo "== minipilota grandi $conf ($C $F) $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
  "${MP[@]}" --lista manager/bench/minipilota_pilota_grandi.txt --crea-opzioni "$C" $F \
    --esegui-opzioni "--esecutore servizio --istantanea 20000" \
    --etichetta $conf --uscita "$OUT/mpg_$conf" > "$OUT/mpg_$conf.log" 2>&1 || echo "minipilota $conf rc=$?"
  grep -E "codice|isolata|potatura" "$OUT/mpg_$conf.log" | cut -c1-260 | head -20
done
echo "carico: $(cut -d' ' -f1-3 /proc/loadavg)"
python3 -I -B manager/bench/confronto.py "$OUT"/mpg_* | tee "$OUT/confronto.md"
pgrep -fa "dama_solver|dama_verify" || echo "nessun processo rimasto"
du -sh "$OUT"
