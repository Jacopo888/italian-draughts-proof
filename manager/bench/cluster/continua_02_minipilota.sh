# docs/worklog/JOB_CONTINUATION.md, job 2 (label continua): the mini-pilot with the settings
# of docs/worklog/MANAGER_FOR_THE_PILOT.md 10 (pn, window 168, budget-max 32 B0, --memoria-gb 180,
# servizio, snapshots) and the worker of docs/worklog/WORKER_PER_JOB_COST.md 9 (table sized from
# the budget, recommended options): the manager as it is (attuale) against continuation
# with chains of factor 4 (cont4) and chains up to budget-max (cont0).  Targets: base set,
# large set without l2, then l2 with 15 minutes.  Binaries of job 1.  SOL_FULLDB=1.
# CONFS in the environment of the script (default "attuale cont4 cont0").
set -uo pipefail
export HOME="$SCRATCH/home"; mkdir -p "$HOME"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
X="$BUILD/bin"; S="$X/c3-solver"; V="$X/c3-verify"; E="$X/c3-egdb_tool"
sha256sum "$S" "$V" "$E" | tee "$OUT/binari.sha256"
MP=(python3 -I -B manager/bench/minipilota.py --solver "$S" --verify "$V" --egdb-tool "$E" --db "$FULL"
    --processi "$NCPUS" --mib-tabella 0 --opzioni-lavoratore "--mib-tabella-max 4096" --tmp "$SCRATCH/mp"
    --compatta --budget-max-fattore 32)
ES="--esecutore servizio --istantanea 20000 --memoria-gb 180"
for conf in ${CONFS:-attuale cont4 cont0}; do
  case $conf in
    attuale) C="--politica pn --finestra 168"; G="$ES";;
    cont4) C="--politica pn --finestra 168 --continuazione si --catena 4"; G="$ES --sessioni 400";;
    cont0) C="--politica pn --finestra 168 --continuazione si --catena 0"; G="$ES --sessioni 400";;
    cont2) C="--politica pn --finestra 168 --continuazione si --catena 2"; G="$ES --sessioni 400";;
  esac
  for parte in base grandi l2; do
    case $parte in
      base) L=manager/bench/minipilota_pilota.txt; SOLO="";;
      grandi) L=manager/bench/minipilota_pilota_grandi.txt; SOLO="--solo l1,l3,x1,x2";;
      l2) L=manager/bench/minipilota_pilota_l2.txt; SOLO="--solo l2";;
    esac
    echo "== $parte $conf ($C | $G) $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
    "${MP[@]}" --lista $L $SOLO --crea-opzioni "$C" --esegui-opzioni "$G" --etichetta $conf \
      --uscita "$OUT/${parte}_$conf" > "$OUT/${parte}_$conf.log" 2>&1 || echo "minipilota $parte $conf rc=$?"
    grep -E "codice|isolata|potatura" "$OUT/${parte}_$conf.log" | cut -c1-220 | head -12
  done
done
echo "carico: $(cut -d' ' -f1-3 /proc/loadavg)"
python3 -I -B manager/bench/confronto.py "$OUT"/base_* "$OUT"/grandi_* "$OUT"/l2_* | tee "$OUT/confronto.md"
CONFRONTO_CONTINUAZIONE=1 python3 -I -B manager/bench/confronto.py "$OUT"/base_* "$OUT"/grandi_* "$OUT"/l2_* \
  | tee "$OUT/continuazione.md"
pgrep -fa "dama_solver|dama_verify" || echo "nessun processo rimasto"
du -sh "$OUT"
