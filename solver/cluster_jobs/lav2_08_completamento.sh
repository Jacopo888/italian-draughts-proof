#!/bin/bash
# Follow-up only when a previous allocation ended before the long tests.
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME"
V="$BUILD/bin/lav2-verify"
S="$BUILD/bin/lav2-final"
export DAMA_SOLVER_PROCESSI=2 DAMA_CONTINUA_DB="${DAMA_EGDB_FULL:?}"
export DAMA_CONTINUA_ELENCO="$SRC/manager/bench/candidati.txt"
# In job 36672 this was 1: 36671 had tested that exact source already. The
# current default reruns sanitizers, including the later cold-page change.
: "${LAV2_SAN_COMPLETATO:=0}"

# Isolate the parent-death race: keep the deterministic injector, remove only
# its fix. All files and binaries of this negative test remain on scratch.
H="$SCRATCH/senza_guardia"
mkdir -p "$H/docs"
cp -r solver "$H/"
cp docs/REGOLE.md "$H/docs/"
for x in core egdb egdb_raw; do ln -s "$SRC/$x" "$H/$x"; done
python3 - "$H/solver/src/main.cpp" <<'PY'
import pathlib, sys
p = pathlib.Path(sys.argv[1])
s = p.read_text()
line = '            if (getppid() != parent) _exit(99);'
assert s.count(line) == 1
p.write_text(s.replace(line, '            // Negative test: the reporter may miss its parent death.'))
PY
cmake -S "$H/solver" -B "$SCRATCH/negativo" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > "$OUT/build_negativo.log" 2>&1
cmake --build "$SCRATCH/negativo" --target dama_solver >> "$OUT/build_negativo.log" 2>&1
if DAMA_CONTINUA_SOLO_BORDI=1 python3 -I -B solver/tests/test_continuazione.py \
    --solver "$SCRATCH/negativo/dama_solver" --verify "$V" --root "$SRC" > "$OUT/orfano_prima.log" 2>&1; then
  echo 'missing parent guard unexpectedly passed'; exit 1
fi
grep 'relatore sopravvissuto alla sessione' "$OUT/orfano_prima.log"
DAMA_CONTINUA_SOLO_BORDI=1 python3 -I -B solver/tests/test_continuazione.py \
  --solver "$S" --verify "$V" --root "$SRC" > "$OUT/orfano_dopo.log" 2>&1

# Restore the parent guard and disable only scratch release. Compare the same
# large component before/after, including resident private memory and files.
python3 - "$H/solver/src/main.cpp" <<'PY'
import pathlib, sys
p = pathlib.Path(sys.argv[1])
s = p.read_text().replace('            // Negative test: the reporter may miss its parent death.',
                          '            if (getppid() != parent) _exit(99);')
line = '        const u64 released_scratch = s.release_pause_scratch();'
assert s.count(line) == 1
p.write_text(s.replace(line, '        const u64 released_scratch = 0;'))
PY
cmake --build "$SCRATCH/negativo" --target dama_solver >> "$OUT/build_negativo.log" 2>&1
if python3 -I -B solver/tests/banco_memoria_scratch.py --solver "$SCRATCH/negativo/dama_solver" \
    --verify "$V" --root "$SRC" > "$OUT/scratch_prima.log" 2>&1; then
  echo 'unreleased scratch unexpectedly passed'; exit 1
fi
grep 'scratch della componente non liberato' "$OUT/scratch_prima.log"
python3 -I -B solver/tests/banco_memoria_scratch.py --solver "$S" \
  --verify "$V" --root "$SRC" > "$OUT/scratch_dopo.log" 2>&1
tail -18 "$OUT/scratch_prima.log"
tail -18 "$OUT/scratch_dopo.log"

# Skip only if the preceding allocation already completed the full sanitizer
# continuation test. It is never replaced by a scaled-down test.
if [ "${LAV2_SAN_COMPLETATO:-0}" != 1 ]; then
  cmake -S solver -B "$SCRATCH/san" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" \
    -DCMAKE_CXX_FLAGS_RELEASE='-O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -fno-pie' \
    -DCMAKE_EXE_LINKER_FLAGS=-no-pie > "$OUT/build_san.log" 2>&1
  cmake --build "$SCRATCH/san" --target dama_solver >> "$OUT/build_san.log" 2>&1
  (cd "$SCRATCH/san" && ASAN_OPTIONS=detect_leaks=0 UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1 \
    ctest -V -R '^(selftest|grafi_obbligatori|grafi_corpus|raccomandate|continuazione)$') > "$OUT/sanitizers.log" 2>&1
  tail -24 "$OUT/sanitizers.log"
fi
if [ "${LAV2_LUNGO_COMPLETATO:-0}" != 1 ]; then
  DAMA_CONTINUA_SOLO_LUNGO=1 python3 -I -B solver/tests/test_continuazione.py \
    --solver "$S" --verify "$V" --root "$SRC" > "$OUT/cento_milioni.log" 2>&1
  tail -24 "$OUT/cento_milioni.log"
fi
grep -nE 'warning:|error:' "$OUT"/build*.log || true
echo FINITO
