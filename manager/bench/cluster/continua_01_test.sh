# docs/worklog/JOB_CONTINUATION.md, job 1 (label continua): builds the checker, egdb_tool
# (core, egdb, egdb_raw, verify of commit 9e41bec: continua_base.tar, other agents are
# editing egdb*/) and the solver of the working copy over them: the production build
# (cascadelake, lto, pgo) into $BUILD/bin/c3-*, a Release tree for CTest.  Then the whole
# solver suite (with the new test `continuazione`, on the 2-10 database over the
# candidates of the mini-pilot) and the manager suite in seven modes.  SOL_FULLDB=1.
set -uo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
X="$BUILD/bin"
H="$SCRATCH/albero"; mkdir -p "$H"; tar -xf manager/bench/cluster/continua_base.tar -C "$H"
cp -r solver ref corpus "$H/"
cmake -S "$H/verify" -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/b_verify.log" 2>&1
cmake --build "$SCRATCH/b-verify" --target dama_verify >> "$OUT/b_verify.log" 2>&1 && cp "$SCRATCH/b-verify/dama_verify" "$X/c3-verify"
cmake -S "$H/egdb_raw" -B "$SCRATCH/b-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/b_egdb.log" 2>&1
cmake --build "$SCRATCH/b-egdb" --target egdb_tool >> "$OUT/b_egdb.log" 2>&1 && cp "$SCRATCH/b-egdb/egdb_tool" "$X/c3-egdb_tool"
V="$X/c3-verify"; E="$X/c3-egdb_tool"
DAMA_EGDB_DIR="$DAMA_EGDB_DIR" VERIFY_EXE="$V" sh "$H/solver/tools/build_ottimizzato.sh" "$SCRATCH/b-solver" cascadelake lto pgo > "$OUT/b_solver.log" 2>&1
cp "$SCRATCH/b-solver/dama_solver" "$X/c3-solver" || { echo "build del risolutore fallita"; tail -30 "$OUT/b_solver.log"; exit 1; }
S="$X/c3-solver"
sha256sum "$S" "$V" "$E" | tee "$OUT/binari.sha256"
"$S" selftest "$H/egdb_raw/tests/data/vectors.tsv" | tail -1
echo "== suite del risolutore $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
cmake -S "$H/solver" -B "$SCRATCH/b-suite" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > /dev/null
cmake --build "$SCRATCH/b-suite" > "$OUT/b_suite.log" 2>&1 || { echo "build della suite fallita"; tail -30 "$OUT/b_suite.log"; }
inizio=$(date +%s)
(cd "$SCRATCH/b-suite" && DAMA_SOLVER_PROCESSI=4 DAMA_SOLVER_A_PROCESSI=2 \
   DAMA_CONTINUA_ELENCO="$SRC/manager/bench/candidati.txt" DAMA_CONTINUA_DB="$FULL" \
   ctest -j6 --output-on-failure) > "$OUT/suite.log" 2>&1 || echo "suite rc=$?"
echo "suite: $(( $(date +%s) - inizio )) s"
grep -E "tests passed|Failed|\*\*\*|Passed|Test +#" "$OUT/suite.log" | tail -40
sed -n '/== continuazione/,/OK\|ERRORI/p' "$OUT/suite.log"
sed -n '/== ablazione/,$p' "$OUT/suite.log" | grep -iE "strato|risolt|k = 5|PERDE" | head -20
echo "== suite del gestore $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
export DAMA_SOLVER="$S" DAMA_VERIFY="$V" DAMA_EGDB_TOOL="$E"
export DAMA_EGDB_DIR
modo() {
  local nome=$1 crea=$2 esegui=$3; shift 3
  (
    export HOME="$SCRATCH/home_$nome"; mkdir -p "$HOME"
    export DAMA_GESTORE_CREA="$crea" DAMA_GESTORE_ESEGUI="$esegui" DAMA_GESTORE_TMP="$SCRATCH/t_$nome"
    inizio=$(date +%s)
    bash manager/tests/run_all.sh "$@" > "$OUT/gestore_$nome.log" 2>&1
    echo "run_all $nome rc=$? $(( $(date +%s) - inizio )) s" >> "$OUT/gestore_$nome.log"
    grep -v '^lavoro \|^esito ' "$OUT/gestore_$nome.log" > "$OUT/g.f" && mv "$OUT/g.f" "$OUT/gestore_$nome.log"
  ) &
}
modo onde "" "" grafi reali iniezioni invarianti interruzioni continuo continuazione
modo onde_servizio "" "--esecutore servizio" grafi reali invarianti interruzioni
modo pn "--politica pn --finestra 4" "" grafi reali iniezioni invarianti interruzioni
modo pn_servizio "--politica pn --finestra 4" "--esecutore servizio" grafi reali invarianti interruzioni
modo pn_libera "--politica pn --sequenza libera --finestra 3" "" grafi reali iniezioni
modo pn_istantanee "--politica pn --finestra 4" "--istantanea 25 --compatta si" grafi reali iniezioni interruzioni
modo pn_continua "--politica pn --finestra 4 --continuazione si" "--esecutore servizio --sessioni 20" grafi reali invarianti interruzioni
wait
for f in "$OUT"/gestore_*.log; do echo "== $f"; grep -E "^== |: OK|FALLITO|ERRORE|falliti|run_all" "$f" | head -40; done
pgrep -fa "dama_solver|dama_verify|dama_gestore" || echo "nessun processo rimasto"
du -sh "$OUT"
