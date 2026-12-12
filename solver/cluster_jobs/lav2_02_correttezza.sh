#!/bin/bash
set -uo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
V="$BUILD/bin/lav2-verify"
cmake -S solver -B "$SCRATCH/suite" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > "$OUT/build.log" 2>&1 &&
cmake --build "$SCRATCH/suite" >> "$OUT/build.log" 2>&1 || exit 1
S="$SCRATCH/suite/dama_solver"
cp "$S" "$BUILD/bin/lav2-corretto"
cmake -S egdb_raw -B "$SCRATCH/egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/build_egdb.log" 2>&1 &&
cmake --build "$SCRATCH/egdb" --target egdb_tool >> "$OUT/build_egdb.log" 2>&1 || exit 1
cp "$SCRATCH/egdb/egdb_tool" "$BUILD/bin/lav2-egdb_tool"
export DAMA_SOLVER_PROCESSI=4 DAMA_SOLVER_A_PROCESSI=2
export DAMA_CONTINUA_ELENCO="$SRC/manager/bench/candidati.txt" DAMA_CONTINUA_DB="${DAMA_EGDB_FULL:?}"
(cd "$SCRATCH/suite" && ctest -j4 --output-on-failure) > "$OUT/ctest.log" 2>&1
echo "ctest rc=$?"
grep -E 'tests passed|Failed|Passed|ERRORI|strato|risolt' "$OUT/ctest.log" | tail -45
export DAMA_SOLVER="$S" DAMA_VERIFY="$V" DAMA_EGDB_TOOL="$BUILD/bin/lav2-egdb_tool"
modo() {
  local nome=$1 crea=$2 esegui=$3; shift 3
  (
    export HOME="$SCRATCH/home_$nome" DAMA_GESTORE_CREA="$crea" DAMA_GESTORE_ESEGUI="$esegui" DAMA_GESTORE_TMP="$SCRATCH/t_$nome"
    mkdir -p "$HOME"
    bash manager/tests/run_all.sh "$@" > "$OUT/gestore_$nome.log" 2>&1
    echo "run_all $nome rc=$?" >> "$OUT/gestore_$nome.log"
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
for f in "$OUT"/gestore_*.log; do echo "$f"; grep -E 'falliti:|run_all|ERRORE|FALLITO' "$f" | tail -12; done
# Sanitizers: private build on node-local disk; no database copied.
cmake -S solver -B "$SCRATCH/san" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" \
  -DCMAKE_CXX_FLAGS_RELEASE='-O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer' > "$OUT/build_san.log" 2>&1 &&
cmake --build "$SCRATCH/san" --target dama_solver >> "$OUT/build_san.log" 2>&1
if [ -x "$SCRATCH/san/dama_solver" ]; then
  (cd "$SCRATCH/san" && ASAN_OPTIONS=detect_leaks=0 DAMA_SOLVER_PROCESSI=2 ctest -V -R '^(selftest|continuazione)$') > "$OUT/sanitizers.log" 2>&1
  echo "sanitizers rc=$?"
  tail -12 "$OUT/sanitizers.log"
fi
sha256sum "$S" "$V" > "$OUT/binari.sha256"
grep -nE 'warning:|error:' "$OUT"/build*.log || true
