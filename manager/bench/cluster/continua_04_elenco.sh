# docs/worklog/JOB_CONTINUATION.md, job 4 (label continua): CTest `continuazione` again with
# the list of real jobs fixed (manager/bench/candidati.txt, "<id> <FEN> ..." lines) on the
# 2-10 database, and with the 2-8 database; the solver of the working copy over the tree of
# continua_base.tar.  SOL_FULLDB=1.
set -uo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
H="$SCRATCH/albero"; mkdir -p "$H"; tar -xf manager/bench/cluster/continua_base.tar -C "$H"
cp -r solver ref corpus "$H/"
V="$BUILD/bin/c3-verify"
cmake -S "$H/solver" -B "$SCRATCH/b-suite" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > /dev/null
cmake --build "$SCRATCH/b-suite" > "$OUT/b_suite.log" 2>&1 || { echo "build fallita"; tail -30 "$OUT/b_suite.log"; exit 1; }
sha256sum "$SCRATCH/b-suite/dama_solver" "$BUILD/bin/c3-solver"
inizio=$(date +%s)
(cd "$SCRATCH/b-suite" && DAMA_SOLVER_PROCESSI=12 DAMA_CONTINUA_ELENCO="$SRC/manager/bench/candidati.txt" \
   DAMA_CONTINUA_DB="$FULL" ctest -V -R '^continuazione$') > "$OUT/continuazione.log" 2>&1 || echo "rc=$?"
echo "continuazione: $(( $(date +%s) - inizio )) s"
sed -n '/== continuazione/,$p' "$OUT/continuazione.log" | head -40
grep -m 20 ERRORE "$OUT/continuazione.log"
pgrep -fa "dama_solver|dama_verify" || echo "nessun processo rimasto"
