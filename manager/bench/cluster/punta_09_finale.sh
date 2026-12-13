# docs/worklog/ENGINE_DIAGNOSIS.md, job 9 (label punta, SOL_FULLDB=1, 28 cores, idle node): the final
# before/after of this pass on the manager runs.
#   base    solver before this pass ($BUILD/bin/punta-base, built by punta_01_diagnosi.sh on the
#           starting commit), the configuration recommended before it: pn, window 168, chains of
#           factor 4, largest budget of a job 32 B0, every attempt reports in full;
#   finale  solver of the working copy with the recommended configuration of docs/worklog/ENGINE_DIAGNOSIS.md 7:
#           worker options `--lab-pezzi 3/2 --lab-pezzi-dn 3/2`; manager options
#           `--resoconto leggero --perdite indizio --dividi utile`, largest budget F_FINALE B0.
# Parts: 1. the mini-pilot targets that close (base finale finale base); 2. l2, twice with finale;
# 3. the ladder, per target base then finale: three rungs at three minutes, the three hard rungs
# that close (manager/bench/minipilota_scala_dure.txt, eight minutes), the four `uno` targets
# (four minutes).
set -uo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
X="$BUILD/bin"
V="$X/punta-verify"; E="$X/punta-egdb_tool"; S0="$X/punta-base"
[ -x "$V" ] && [ -x "$E" ] && [ -x "$S0" ] || { echo "mancano i binari di punta_01_diagnosi.sh"; exit 1; }
cmake -S solver -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > "$OUT/b_solver.log" 2>&1 &&
cmake --build "$SCRATCH/b-solver" --target dama_solver >> "$OUT/b_solver.log" 2>&1 || { echo "build solver fallita"; tail -30 "$OUT/b_solver.log"; exit 1; }
cp "$SCRATCH/b-solver/dama_solver" "$X/punta-finale"
S1="$X/punta-finale"
sha256sum "$S0" "$S1" "$V" | tee "$OUT/binari.sha256"
grep -nE 'warning:' "$OUT"/b_*.log | head -5
"$S1" selftest egdb_raw/tests/data/vectors.tsv | tail -1
F_FINALE=256
MP=(python3 -I -B manager/bench/minipilota.py --verify "$V" --egdb-tool "$E" --db "$FULL"
    --processi "$NCPUS" --mib-tabella 0 --tmp "$SCRATCH/mp" --compatta)
CB="--politica pn --finestra 168 --continuazione si --catena 4"
CN="$CB --resoconto leggero --perdite indizio --dividi utile"
G="--esecutore servizio --istantanea 20000 --memoria-gb 180 --sessioni 400"
corsa() {  # <conf> <etichetta> <lista> <solo> <uscita>
  local conf=$1 et=$2 lista=$3 solo=$4 usc=$5 s c f w
  if [ "$conf" = base ]; then s=$S0; c=$CB; f=32; w="--mib-tabella-max 4096"
  else s=$S1; c=$CN; f=$F_FINALE; w="--mib-tabella-max 4096 --lab-pezzi 3/2 --lab-pezzi-dn 3/2"; fi
  echo "== $et $solo $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg)"
  "${MP[@]}" --budget-max-fattore $f --solver "$s" --opzioni-lavoratore "$w" --lista "$lista" --solo "$solo" --crea-opzioni "$c" --esegui-opzioni "$G" --etichetta "$et" --uscita "$usc" > "$usc.log" 2>&1
  grep -E "codice" "$usc.log" | cut -c1-160
}
# ---- 1. the mini-pilot targets that close, base finale finale base
for et in base1 finale1 finale2 base2; do
  corsa "${et%?}" "$et" manager/bench/minipilota_pilota_grandi.txt l1,l3,x1,x2 "$OUT/grandi_$et"
done
# ---- 2. l2 (lost for the goal's side): with the final configuration, twice
for et in finale1 finale2; do
  corsa finale "$et" manager/bench/minipilota_pilota_l2.txt l2 "$OUT/l2_$et"
done
# ---- 3. the ladder: per target base then finale
for lt in ${PUNTA_BERSAGLI:-scala:P16_2B scala:P16_3W scala:P18_0W scala_dure:P16_0W scala_dure:P16_1B scala_dure:P18_4W scala:P18_5W scala:P22_0B scala:P18_2B scala:P22_2W}; do
  l=${lt%%:*}; t=${lt##*:}
  corsa base base manager/bench/minipilota_$l.txt $t "$OUT/scala_${t}_base"
  corsa finale finale manager/bench/minipilota_$l.txt $t "$OUT/scala_${t}_finale"
done
python3 -I -B manager/bench/riassunto_punta.py "$OUT"/grandi_* "$OUT"/l2_* "$OUT"/scala_*_base "$OUT"/scala_*_finale > "$OUT/riassunto.md" 2>&1
cat "$OUT/riassunto.md"
pgrep -fa "punta-base|punta-finale|punta-verify" | head -3 || echo "nessun processo rimasto"
du -sh "$OUT"
echo FINITO
