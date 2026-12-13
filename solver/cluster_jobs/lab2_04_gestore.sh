# docs/worklog/LAB_2_LEARNED_ESTIMATES.md, job 4 (label lab2, SOL_FULLDB=1, SOL_HOST=cpu04, 28 cores,
# idle node): the learned model inside the manager, against the recommended configuration of
# docs/worklog/ENGINE_DIAGNOSIS.md 7.3, on the ladder targets for the manager (template:
# manager/bench/cluster/punta_09_finale.sh, punta_08_grana.sh).
#   finale   ENGINE_DIAGNOSIS 7.3: worker options --lab-pezzi 3/2 --lab-pezzi-dn 3/2; manager
#            --resoconto leggero --perdite indizio --dividi utile, largest budget 256 B0,
#            --memoria-gb 160;
#   modello  the same, with the worker options --lab2-modello solver/lab2/modello.txt
#            --lab2-tau TAU instead of the guide by pieces.
# GIRO=1: the targets of up to 22 pieces that close in minutes (ENGINE_DIAGNOSIS 7.1, with P18_0W, the
#         one the guide by pieces made slower), per target finale then modello;
# GIRO=2: the targets that do not close (P20_0W, 20 minutes; P22_3B, 25 minutes).
# Second iteration: MODELLO / TAU choose the model; ORDINE the order of the two configurations
# per target (A B in one job, B A in the next: ABBA over two jobs); ETI suffixes the folders.
set -uo pipefail
GIRO=2
TAU=3/8
MODELLO=solver/lab2/modello.txt
ORDINE="finale modello"
ETI="_lungo"
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
X="$BUILD/bin"; V="$X/lab2-verify"; E="$X/lab2-egdb_tool"
[ -x "$V" ] || { echo "manca $V (lab2_01_dati.sh)"; exit 1; }
if [ ! -x "$E" ]; then
  cmake -S egdb_raw -B "$SCRATCH/b-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/b_egdb.log" 2>&1 &&
  cmake --build "$SCRATCH/b-egdb" --target egdb_tool >> "$OUT/b_egdb.log" 2>&1 || { echo "build egdb_tool fallita"; exit 1; }
  cp "$SCRATCH/b-egdb/egdb_tool" "$E"
fi
cmake -S solver -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > "$OUT/b_solver.log" 2>&1 &&
cmake --build "$SCRATCH/b-solver" --target dama_solver >> "$OUT/b_solver.log" 2>&1 || { echo "build solver fallita"; tail -30 "$OUT/b_solver.log"; exit 1; }
cp "$SCRATCH/b-solver/dama_solver" "$X/lab2-solver"
S="$X/lab2-solver"
sha256sum "$S" "$V" "$E" "$MODELLO" | tee "$OUT/binari.sha256"
grep -nE 'warning:' "$OUT"/b_*.log | head -5
MP=(python3 -I -B manager/bench/minipilota.py --verify "$V" --egdb-tool "$E" --db "$FULL"
    --processi "$NCPUS" --mib-tabella 0 --tmp "$SCRATCH/mp" --compatta --budget-max-fattore 256 --solver "$S")
C="--politica pn --finestra 168 --continuazione si --catena 4 --resoconto leggero --perdite indizio --dividi utile"
G="--esecutore servizio --istantanea 20000 --memoria-gb 160 --sessioni 400"
corsa() {  # <conf> <list> <target>
  local conf=$1 l=$2 t=$3 w="--mib-tabella-max 4096"
  if [ "$conf" = finale ]; then w="$w --lab-pezzi 3/2 --lab-pezzi-dn 3/2"
  else w="$w --lab2-modello $SRC/$MODELLO --lab2-tau $TAU"; fi
  echo "== $conf $t $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg)"
  "${MP[@]}" --opzioni-lavoratore "$w" --lista manager/bench/minipilota_$l.txt --solo "$t" --crea-opzioni "$C" \
    --esegui-opzioni "$G" --etichetta "$conf" --uscita "$OUT/${t}_$conf$ETI" > "$OUT/${t}_$conf$ETI.log" 2>&1
  grep -E "codice|isolata" "$OUT/${t}_$conf$ETI.log" | cut -c1-170
}
if [ "$GIRO" = 1 ]; then
  B="scala:P18_0W scala_dure:P16_0W scala_dure:P16_1B scala_dure:P18_4W scala:P18_5W scala:P22_0B scala:P18_2B scala:P22_2W scala:P16_2B scala:P16_3W"
else
  B="scala_lunga:P20_0W scala_lunga:P22_3B"
fi
for lt in ${LAB2_BERSAGLI:-$B}; do
  for conf in $ORDINE; do corsa $conf ${lt%%:*} ${lt##*:}; done
done
python3 -I -B manager/bench/riassunto_punta.py "$OUT"/P*_finale$ETI "$OUT"/P*_modello$ETI > "$OUT/riassunto.md" 2>&1
cat "$OUT/riassunto.md"
pgrep -fa "lab2-solver|lab2-verify" | head -3 || echo "nessun processo rimasto"
du -sh "$OUT"
echo FINITO
