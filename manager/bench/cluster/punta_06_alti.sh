# docs/worklog/ENGINE_DIAGNOSIS.md, job 6 (SOL_FULLDB=1, 28 cores, a node with no other job of ours): how far
# does the manager reach with the recommended configuration?  Long runs on the upper rungs of
# the ladder (manager/bench/minipilota_scala_lunga.txt: 20-24 pieces, targets that one job of
# 10^8 expansions does not solve, 20-40 minutes each).  The final configuration (see
# punta_09_finale.sh) with the largest budget of a job at each value of GRANE (in units of B0).
# and the chain factor at each value of CATENE (--catena; 0 = one chain up to the largest budget).
# Job 36716: GRANE="32 256", CATENE=4, targets P20_0W P22_3B.  Second run: GRANE=256,
# CATENE="16 0", target P20_0W.  PUNTA_BERSAGLI chooses the targets.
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
cp "$SCRATCH/b-solver/dama_solver" "$X/punta-alti"
S="$X/punta-alti"
sha256sum "$S" "$V" | tee "$OUT/binari.sha256"
GRANE="256"
CATENE="16 0"
MP=(python3 -I -B manager/bench/minipilota.py --verify "$V" --egdb-tool "$E" --db "$FULL"
    --processi "$NCPUS" --mib-tabella 0 --opzioni-lavoratore "--mib-tabella-max 4096 --lab-pezzi 3/2 --lab-pezzi-dn 3/2"
    --tmp "$SCRATCH/mp" --compatta)
CN="--politica pn --finestra 168 --continuazione si --resoconto leggero --perdite indizio --dividi utile"
G="--esecutore servizio --istantanea 20000 --memoria-gb 180 --sessioni 400"
for t in ${PUNTA_BERSAGLI:-P20_0W}; do
  for f in $GRANE; do
    for k in $CATENE; do
      e=f$f; [ "$k" = 4 ] || e=f${f}c$k
      echo "== $e $t $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg)"
      "${MP[@]}" --budget-max-fattore $f --solver "$S" --lista manager/bench/minipilota_scala_lunga.txt --solo $t --crea-opzioni "$CN --catena $k" --esegui-opzioni "$G" --etichetta $e --uscita "$OUT/alti_${t}_$e" > "$OUT/alti_${t}_$e.log" 2>&1
      grep -E "codice" "$OUT/alti_${t}_$e.log" | cut -c1-160
    done
  done
done
python3 -I -B manager/bench/riassunto_punta.py "$OUT"/alti_* > "$OUT/riassunto.md" 2>&1
cat "$OUT/riassunto.md"
pgrep -fa "punta-alti|punta-verify" | head -3 || echo "nessun processo rimasto"
du -sh "$OUT"
echo FINITO
