# Final manager measurements. 28 CPUs, 190 GiB; no changes to manager/.
# TAB_GRUPPO=brevi (default): the three closed hard targets, two pairs;
# alti20: P20_0W, one 20-minute pair; alti22: P22_3B, one 25-minute pair;
# bassi: P14_0W, one 8-minute pair. Set the group in tab_06/07/08 below.
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?}
V="$BUILD/bin/rete-verify"; E="$BUILD/bin/rete-egdb_tool"
cmake -S solver -B "$SCRATCH/b" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/build.log" 2>&1
cmake --build "$SCRATCH/b" --target dama_solver >> "$OUT/build.log" 2>&1
S="$SCRATCH/b/dama_solver"
sha256sum "$S" "$V" > "$OUT/binari.sha256"
if [ "${TAB_REVISIONE:-0}" = 1 ]; then
  python3 -I -B solver/tests/test_tabella_review.py --solver "$BUILD/bin/tab-prima" --verify "$V" --root "$SRC" > "$OUT/review-prima.log" 2>&1 || echo "controllo negativo finale rc=$?"
  python3 -I -B solver/tests/test_tabella_review.py --solver "$S" --verify "$V" --root "$SRC" > "$OUT/review-dopo.log" 2>&1
  python3 -I -B solver/tests/tab_lab2_repro.py --solver "$BUILD/bin/tab-prima" --verify "$V" --root "$SRC" > "$OUT/lab2-prima.log" 2>&1 || echo "controllo negativo lab2 esteso rc=$?"
  mkdir -p "$SCRATCH/proposta"
  cp -r solver core egdb egdb_raw docs "$SCRATCH/proposta/"
  (cd "$SCRATCH/proposta" && patch -p1 < solver/lab2_proposta.patch) > "$OUT/patch.log" 2>&1
  cmake -S "$SCRATCH/proposta/solver" -B "$SCRATCH/b-proposta" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/build_proposta.log" 2>&1
  cmake --build "$SCRATCH/b-proposta" --target dama_solver >> "$OUT/build_proposta.log" 2>&1
  python3 -I -B solver/tests/tab_lab2_repro.py --solver "$SCRATCH/b-proposta/dama_solver" --verify "$V" --root "$SRC" > "$OUT/lab2-dopo.log" 2>&1
fi
MP=(python3 -I -B manager/bench/minipilota.py --verify "$V" --egdb-tool "$E" --db "$FULL"
    --processi "$NCPUS" --mib-tabella 0 --tmp "$SCRATCH/mp" --compatta --budget-max-fattore 256)
C="--politica pn --finestra 168 --continuazione si --resoconto leggero --perdite indizio --dividi utile"
G="--esecutore servizio --istantanea 20000 --memoria-gb 160 --sessioni 400"
W="--mib-tabella-max 4096 --lab-pezzi 3/2 --lab-pezzi-dn 3/2"
LIST=manager/bench/minipilota_scala_dure.txt
TARGETS="P16_0W P16_1B P18_4W"; REPS=2
case ${TAB_GRUPPO:-brevi} in
  alti20) TARGETS=P20_0W; LIST=manager/bench/minipilota_scala_lunga.txt; REPS=1;;
  alti22) TARGETS=P22_3B; LIST=manager/bench/minipilota_scala_lunga.txt; REPS=1;;
  bassi) TARGETS=P14_0W; REPS=1;;
esac
TARGETS=${TAB_TARGETS:-$TARGETS}
run_one() {
  local t=$1 conf=$2 rep=$3 k=4 w="$W"
  local tag=${t}_${conf}_${rep}
  if [ "$conf" = cresce ]; then k=0; w="$w --tabella-crescente 500000"; fi
  local load
  load=$(cut -d' ' -f1 /proc/loadavg)
  echo "== $tag carico $(cut -d' ' -f1-3 /proc/loadavg)" | tee -a "$OUT/carichi.log"
  "${MP[@]}" --solver "$S" --lista "$LIST" --solo "$t" --opzioni-lavoratore "$w" \
    --crea-opzioni "$C --catena $k" --esegui-opzioni "$G" --etichetta "${conf}_${rep}" \
    --uscita "$OUT/$tag" > "$OUT/$tag.log" 2>&1
  # Repetition is recorded even when the node's load cannot be made low.
  if [[ $rep != carico* ]] && awk -v l="$load" -v n="$NCPUS" 'BEGIN {exit !(l>n)}'; then
    run_one "$t" "$conf" "carico$rep"
  fi
}
for t in $TARGETS; do
  for ((rep=1;rep<=REPS;rep++)); do
    if [ "$rep" = 1 ]; then CONFS="fissa cresce"; else CONFS="cresce fissa"; fi
    for conf in $CONFS; do run_one "$t" "$conf" "$rep"; done
  done
done
python3 -I -B manager/bench/riassunto_punta.py "$OUT"/P*_* > "$OUT/riassunto.md"
cat "$OUT/riassunto.md"
