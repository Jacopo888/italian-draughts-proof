#!/bin/bash
set -uo pipefail
export HOME="$SCRATCH/home_net" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
V="$BUILD/bin/lav2-verify"
cmake -S solver -B "$SCRATCH/final-suite" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > "$OUT/build.log" 2>&1 &&
cmake --build "$SCRATCH/final-suite" >> "$OUT/build.log" 2>&1 || exit 1
S="$SCRATCH/final-suite/dama_solver"
cp "$S" "$BUILD/bin/lav2-final"
export DAMA_SOLVER_PROCESSI=4 DAMA_SOLVER_A_PROCESSI=2
export DAMA_CONTINUA_ELENCO="$SRC/manager/bench/candidati.txt" DAMA_CONTINUA_DB="${DAMA_EGDB_FULL:?}"
(cd "$SCRATCH/final-suite" && ctest -j4 --output-on-failure) > "$OUT/ctest.log" 2>&1
echo "ctest rc=$?"
grep -E 'tests passed|Failed|Passed|ERRORI|strato|risolt' "$OUT/ctest.log" | tail -45
export DAMA_SOLVER="$S" DAMA_VERIFY="$V" DAMA_EGDB_TOOL="$BUILD/bin/lav2-egdb_tool"
modo() {
  local nome=$1 crea=$2 esegui=$3; shift 3
  (
    export HOME="$SCRATCH/home_final_$nome" DAMA_GESTORE_CREA="$crea" DAMA_GESTORE_ESEGUI="$esegui" DAMA_GESTORE_TMP="$SCRATCH/final_$nome"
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
RUN=()
if command -v setarch >/dev/null && setarch "$(uname -m)" -R true 2>/dev/null; then
  RUN=(setarch "$(uname -m)" -R)
fi
sanitizer() {
  local name=$1 flags=$2
  cmake -S solver -B "$SCRATCH/$name" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" \
    -DCMAKE_CXX_FLAGS_RELEASE="-O1 -g $flags -fno-omit-frame-pointer -fno-pie" \
    -DCMAKE_EXE_LINKER_FLAGS=-no-pie > "$OUT/build_$name.log" 2>&1 &&
  "${RUN[@]}" cmake --build "$SCRATCH/$name" --target dama_solver >> "$OUT/build_$name.log" 2>&1 || return 1
  (cd "$SCRATCH/$name" && ASAN_OPTIONS=detect_leaks=0 UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1 \
    DAMA_SOLVER_PROCESSI=2 "${RUN[@]}" ctest -V -R '^(selftest|lavoratore|raccomandate|continuazione)$') > "$OUT/$name.log" 2>&1
}
sanitizer asan_ubsan '-fsanitize=address,undefined'
rc=$?
echo "ASan+UBSan rc=$rc"
if [ "$rc" -ne 0 ]; then
  tail -12 "$OUT/asan_ubsan.log" 2>/dev/null
  sanitizer ubsan '-fsanitize=undefined'
  echo "UBSan rc=$?"
fi
sha256sum "$S" "$V" > "$OUT/binari.sha256"
grep -nE 'warning:|error:' "$OUT"/build*.log || true
