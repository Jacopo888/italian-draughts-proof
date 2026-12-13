# docs/worklog/ENGINE_DIAGNOSIS.md, job 8 (label punta, SOL_FULLDB=1, 28 cores, idle node): the grain of the
# division and the guide by pieces inside the manager, on the hard rungs of 14-18 pieces
# (manager/bench/minipilota_scala_dure.txt, eight minutes each).
#   nuovo    --resoconto leggero --perdite indizio, largest budget of a job 32 B0;
#   pezzi    nuovo + worker options --lab-pezzi 3/2 --lab-pezzi-dn 3/2;
#   grossa   pezzi + largest budget of a job 256 B0 + --dividi utile;
#   grossa0  grossa without the guide by pieces (the missing cell: which of the two changes counts).
#   catena16, catena0  grossa with chains of factor 16, or one chain up to the largest budget
#            (--catena 0), instead of factor 4: fewer restarts from an empty table.
# GIRO=1: job 36714 (nuovo pezzi grossa).  GIRO=2: job 36717 (grossa0).  GIRO=3: catena16 catena0
# on the three rungs that close (job 36722).  GIRO=4: P18_0W (list minipilota_scala.txt), the one
# target where the final configuration is slower than before: nuovo pezzi grossa0 grossa.
# PUNTA_BERSAGLI / PUNTA_CONF choose targets and configurations (defaults below).
set -uo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
X="$BUILD/bin"
V="$X/punta-verify"; E="$X/punta-egdb_tool"
[ -x "$V" ] || V="$X/rete-verify"
[ -x "$E" ] || E="$X/rete-egdb_tool"
[ -x "$V" ] && [ -x "$E" ] || { echo "mancano i binari di punta_01_diagnosi.sh o di punta_03_rete.sh"; exit 1; }
cmake -S solver -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > "$OUT/b_solver.log" 2>&1 &&
cmake --build "$SCRATCH/b-solver" --target dama_solver >> "$OUT/b_solver.log" 2>&1 || { echo "build solver fallita"; tail -30 "$OUT/b_solver.log"; exit 1; }
cp "$SCRATCH/b-solver/dama_solver" "$X/punta-grana"
S1="$X/punta-grana"
sha256sum "$S1" "$V" | tee "$OUT/binari.sha256"
grep -nE 'warning:' "$OUT"/b_*.log | head -5
PEZZI="--lab-pezzi 3/2 --lab-pezzi-dn 3/2"
MP=(python3 -I -B manager/bench/minipilota.py --verify "$V" --egdb-tool "$E" --db "$FULL"
    --processi "$NCPUS" --mib-tabella 0 --tmp "$SCRATCH/mp" --compatta)
CB="--politica pn --finestra 168 --continuazione si --catena 4 --resoconto leggero --perdite indizio"
G="--esecutore servizio --istantanea 20000 --memoria-gb 180 --sessioni 400"
corsa() {  # <conf> <bersaglio>
  local conf=$1 t=$2 c="$CB" f=32 w="--mib-tabella-max 4096"
  case $conf in
    nuovo) ;;
    pezzi) w="$w $PEZZI";;
    grossa) w="$w $PEZZI"; f=256; c="$CB --dividi utile";;
    grossa0) f=256; c="$CB --dividi utile";;
    catena16) w="$w $PEZZI"; f=256; c="${CB/--catena 4/--catena 16} --dividi utile";;
    catena0) w="$w $PEZZI"; f=256; c="${CB/--catena 4/--catena 0} --dividi utile";;
    *) echo "configurazione sconosciuta $conf"; return;;
  esac
  echo "== $conf $t $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg)"
  "${MP[@]}" --budget-max-fattore $f --solver "$S1" --opzioni-lavoratore "$w" --lista "$LISTA" --solo "$t"     --crea-opzioni "$c" --esegui-opzioni "$G" --etichetta "$conf" --uscita "$OUT/${t}_$conf" > "$OUT/${t}_$conf.log" 2>&1
  grep -E "codice|isolata" "$OUT/${t}_$conf.log" | cut -c1-170
}
GIRO=4
LISTA=manager/bench/minipilota_scala_dure.txt
BERSAGLI="P14_0W P16_0W P16_1B P18_4W"
if [ "$GIRO" = 1 ]; then CONFS="nuovo pezzi grossa"; elif [ "$GIRO" = 2 ]; then CONFS="grossa0"; elif [ "$GIRO" = 3 ]; then CONFS="catena16 catena0"; BERSAGLI="P16_0W P16_1B P18_4W";
else CONFS="nuovo pezzi grossa0 grossa"; BERSAGLI="P18_0W"; LISTA=manager/bench/minipilota_scala.txt; fi
for t in ${PUNTA_BERSAGLI:-$BERSAGLI}; do
  for conf in ${PUNTA_CONF:-$CONFS}; do
    corsa $conf $t
  done
done
python3 -I -B manager/bench/riassunto_punta.py "$OUT"/P*_* > "$OUT/riassunto.md" 2>&1
cat "$OUT/riassunto.md"
pgrep -fa "punta-grana|punta-verify" | head -3 || echo "nessun processo rimasto"
du -sh "$OUT"
echo FINITO
