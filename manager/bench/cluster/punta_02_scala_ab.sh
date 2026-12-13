# docs/worklog/ENGINE_DIAGNOSIS.md, job 2 (label punta, SOL_FULLDB=1, 28 cores, idle node): before/after
# on the manager runs.
#   base   solver before this pass ($BUILD/bin/punta-base, job punta_01), the configuration
#          recommended before it: pn, window 168, chains of factor 4, every attempt reports in full;
#   nuovo  solver of the working copy, the same plus `--resoconto leggero --perdite indizio`.
# Targets: the large mini-pilot targets that close (ABBA), l2, then the `medi` rungs of the
# ladder (manager/bench/minipilota_scala.txt), each target with base then nuovo.
set -uo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
X="$BUILD/bin"
V="$X/punta-verify"; E="$X/punta-egdb_tool"; S0="$X/punta-base"
[ -x "$V" ] && [ -x "$E" ] && [ -x "$S0" ] || { echo "mancano i binari di punta_01_diagnosi.sh"; exit 1; }
cmake -S solver -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > "$OUT/b_solver.log" 2>&1 &&
cmake --build "$SCRATCH/b-solver" --target dama_solver >> "$OUT/b_solver.log" 2>&1 || { echo "build solver fallita"; tail -30 "$OUT/b_solver.log"; exit 1; }
cp "$SCRATCH/b-solver/dama_solver" "$X/punta-nuovo"
S1="$X/punta-nuovo"
sha256sum "$S0" "$S1" "$V" | tee "$OUT/binari.sha256"
grep -nE 'warning:' "$OUT"/b_*.log | head -5
"$S1" selftest egdb_raw/tests/data/vectors.tsv | tail -1
MP=(python3 -I -B manager/bench/minipilota.py --verify "$V" --egdb-tool "$E" --db "$FULL"
    --processi "$NCPUS" --mib-tabella 0 --opzioni-lavoratore "--mib-tabella-max 4096" --tmp "$SCRATCH/mp"
    --compatta --budget-max-fattore 32)
CB="--politica pn --finestra 168 --continuazione si --catena 4"
CN="$CB --resoconto leggero --perdite indizio"
G="--esecutore servizio --istantanea 20000 --memoria-gb 180 --sessioni 400"
corsa() {  # <conf> <etichetta> <lista> <solo> <uscita>
  local conf=$1 et=$2 lista=$3 solo=$4 usc=$5 s c
  if [ "$conf" = base ]; then s=$S0; c=$CB; else s=$S1; c=$CN; fi
  echo "== $et $solo $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg)"
  "${MP[@]}" --solver "$s" --lista "$lista" --solo "$solo" --crea-opzioni "$c" --esegui-opzioni "$G" \
    --etichetta "$et" --uscita "$usc" > "$usc.log" 2>&1
  grep -E "codice" "$usc.log" | cut -c1-160
}
# ---- 1. the mini-pilot targets that close, ABBA
for et in base1 nuovo1 nuovo2 base2; do
  corsa "${et%?}" "$et" manager/bench/minipilota_pilota_grandi.txt l1,l3,x1,x2 "$OUT/grandi_$et"
done
# ---- 2. l2 (lost for the goal's side): only with the new configuration, twice
for et in nuovo1 nuovo2; do
  corsa nuovo "$et" manager/bench/minipilota_pilota_l2.txt l2 "$OUT/l2_$et"
done
# ---- 3. the ladder, 14-18 pieces: per target base then nuovo
for t in P14_0W P14_2B P16_0W P16_1B P16_2B P16_3W P18_0W P18_4W; do
  corsa base base manager/bench/minipilota_scala.txt $t "$OUT/scala_${t}_base"
  corsa nuovo nuovo manager/bench/minipilota_scala.txt $t "$OUT/scala_${t}_nuovo"
done
CONFRONTO_CONTINUAZIONE=1 python3 -I -B manager/bench/confronto.py "$OUT"/grandi_base1 "$OUT"/grandi_nuovo1 "$OUT"/grandi_nuovo2 "$OUT"/grandi_base2 \
  "$OUT"/l2_nuovo1 "$OUT"/l2_nuovo2 "$OUT"/scala_*_base "$OUT"/scala_*_nuovo > "$OUT/confronto.md" 2>&1
cat "$OUT/confronto.md"
pgrep -fa "punta-base|punta-nuovo|punta-verify" | head -3 || echo "nessun processo rimasto"
du -sh "$OUT"
echo FINITO
