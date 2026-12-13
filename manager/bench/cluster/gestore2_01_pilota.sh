# docs/worklog/MANAGER_FOR_THE_PILOT.md, job 1 (label gestore2): builds solver, checker and
# egdb_tool of commit HEAD (head_gestore2.tar, made with the git archive command of
# the document: other agents are editing solver/, egdb*/ in the working copy) in the
# production build; then the mini-pilot base set with the recommended search options
# (minipilota_pilota.txt), the minimal manager (onde) against the continuous one (pn)
# in a few settings.  Run with SOL_FULLDB=1.
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
X="$BUILD/bin"
H="$SCRATCH/head"; mkdir -p "$H"; tar -xf manager/bench/cluster/head_gestore2.tar -C "$H"
if [ ! -x "$X/g2-solver" ] || [ ! -x "$X/g2-verify" ] || [ ! -x "$X/g2-egdb_tool" ]; then
  cmake -S "$H/verify" -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/b_verify.log" 2>&1
  cmake --build "$SCRATCH/b-verify" --target dama_verify >> "$OUT/b_verify.log" 2>&1
  cp "$SCRATCH/b-verify/dama_verify" "$X/g2-verify"
  cmake -S "$H/egdb_raw" -B "$SCRATCH/b-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/b_egdb.log" 2>&1
  cmake --build "$SCRATCH/b-egdb" --target egdb_tool >> "$OUT/b_egdb.log" 2>&1
  cp "$SCRATCH/b-egdb/egdb_tool" "$X/g2-egdb_tool"
  VERIFY_EXE="$X/g2-verify" sh "$H/solver/tools/build_ottimizzato.sh" "$SCRATCH/b-solver" cascadelake lto pgo > "$OUT/b_solver.log" 2>&1
  cp "$SCRATCH/b-solver/dama_solver" "$X/g2-solver"
fi
S="$X/g2-solver"; V="$X/g2-verify"; E="$X/g2-egdb_tool"
sha256sum "$S" "$V" "$E" | tee "$OUT/binari.sha256"
"$S" selftest "$H/egdb_raw/tests/data/vectors.tsv" | tail -1
echo "carico: $(cut -d' ' -f1-3 /proc/loadavg)"

MP=(python3 -I -B manager/bench/minipilota.py --solver "$S" --verify "$V" --egdb-tool "$E" --db "$FULL"
    --processi "$NCPUS" --mib-tabella 4096 --tmp "$SCRATCH/mp" --compatta)
for conf in onde pn pn_lungo pn_libera; do
  case $conf in
    onde) C=""; F="";;
    pn) C="--politica pn"; F="";;
    pn_lungo) C="--politica pn --crescita 2"; F="--budget-max-fattore 64";;
    pn_libera) C="--politica pn --sequenza libera"; F="--budget-max-fattore 64";;
  esac
  echo "== minipilota $conf ($C $F) $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
  "${MP[@]}" --lista manager/bench/minipilota_pilota.txt --crea-opzioni "$C" $F --esegui-opzioni "--esecutore servizio" \
    --etichetta $conf --uscita "$OUT/mp_$conf" > "$OUT/mp_$conf.log" 2>&1 || echo "minipilota $conf rc=$?"
  grep -E "codice|isolata|potatura" "$OUT/mp_$conf.log" | cut -c1-260 | head -20
done
echo "carico: $(cut -d' ' -f1-3 /proc/loadavg)"
python3 -I -B manager/bench/confronto.py "$OUT"/mp_onde "$OUT"/mp_pn "$OUT"/mp_pn_lungo "$OUT"/mp_pn_libera | tee "$OUT/confronto.md"
pgrep -fa "dama_solver|dama_verify" || echo "nessun processo rimasto"
du -sh "$OUT"
