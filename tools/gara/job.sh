#!/bin/bash
# Job of docs/worklog/X_MOVE_RACE.md, through scripts/cluster/sol_lungo.sh (label `gara`). Builds this tree's
# dama_solver_par and the verifier; checks that dama_solver is byte-identical to main's (same source and
# build paths); runs the release fixtures, the forced-root fixtures and the replay test (GARA_TSAN=1: also
# under ThreadSanitizer); then the plan GARA_PLAN (default tools/gara/plan1.txt) with two teams, one per
# socket (GARA_LANES, default s0:28,s1:28).
set -euo pipefail
: "${DAMA_EGDB_FULL:?full 2-10 DB required}"
G=$SRC/tools/gara
PLAN=${GARA_PLAN:-$G/plan1.txt}
host=$(hostname -s)
case "$host" in cpu02|cpu04|cpu05) ;; *) echo "unexpected node $host"; exit 2 ;; esac
echo "== node $host $(date)  load $(cat /proc/loadavg)"
bash -lc 'pbsnodes -aSj 2>/dev/null' | awk -v h="$host" '$1 == h'
free -g | head -2

echo "== build $(date)"
cmake -S "$SRC/solver" -B "$BUILD/g_rel" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
cmake --build "$BUILD/g_rel" -j28 --target dama_solver dama_solver_par >> "$OUT/build.log" 2>&1 || { echo "BUILD FAILED (dama_solver or dama_solver_par)"; exit 1; }
cmake -S "$SRC/verify" -B "$BUILD/g_verify" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
cmake --build "$BUILD/g_verify" -j28 --target dama_verify >> "$OUT/build.log" 2>&1
V=$BUILD/g_verify/dama_verify
P=$BUILD/g_rel/dama_solver_par
echo "par $(sha256sum < "$P" | cut -c1-16)"

# legacy dama_solver: main and this tree from the same source path and build path
rm -rf "$SCRATCH/lh"; mkdir -p "$SCRATCH/lh/src"
tar -xf "$G/_privati/v_main.tar" -C "$SCRATCH/lh/src"
for d in core egdb egdb_raw docs tools; do ln -s "$SRC/$d" "$SCRATCH/lh/src/$d"; done
cmake -S "$SCRATCH/lh/src/solver" -B "$SCRATCH/lh/b" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
cmake --build "$SCRATCH/lh/b" -j28 --target dama_solver >> "$OUT/build.log" 2>&1
sha256sum < "$SCRATCH/lh/b/dama_solver" > "$OUT/legacy_main.sha256"
rm -rf "$SCRATCH/lh/src/solver"; cp -R "$SRC/solver" "$SCRATCH/lh/src/solver"
cmake --build "$SCRATCH/lh/b" -j28 --target dama_solver >> "$OUT/build.log" 2>&1
sha256sum < "$SCRATCH/lh/b/dama_solver" > "$OUT/legacy_gara.sha256"
if cmp -s "$OUT/legacy_main.sha256" "$OUT/legacy_gara.sha256"; then echo "LEGACY IDENTICAL $(cut -c1-16 "$OUT/legacy_main.sha256")"
else echo "LEGACY DIFFERS"; exit 1; fi

echo "== fixtures $(date)"
python3 -IB solver/tests/parallel_fixtures.py "$P" "$V"; echo "RELEASE FIXTURES OK"
python3 -IB tools/gara/test_gara.py "$P" "$V"; echo "GARA FIXTURES OK"
python3 -IB tools/par/test_replay.py; echo "TEST_REPLAY OK"
if [[ ${GARA_TSAN:-0} == 1 ]]; then
    T=$BUILD/g_tsan
    cmake -S "$SRC/solver" -B "$T" -G Ninja -DCMAKE_BUILD_TYPE=Release \
        "-DCMAKE_CXX_FLAGS_RELEASE=-g1 -O1 -fsanitize=thread -fno-omit-frame-pointer -fno-pie" \
        "-DCMAKE_EXE_LINKER_FLAGS=-no-pie" >> "$OUT/build.log" 2>&1
    setarch "$(uname -m)" -R cmake --build "$T" -j28 --target dama_solver_par >> "$OUT/build.log" 2>&1
    export TSAN_OPTIONS=halt_on_error=1:exitcode=66
    setarch "$(uname -m)" -R python3 -IB solver/tests/parallel_fixtures.py "$T/dama_solver_par" "$V"; echo "TSAN FIXTURES OK"
    setarch "$(uname -m)" -R python3 -IB tools/gara/test_gara.py "$T/dama_solver_par" "$V"; echo "TSAN GARA FIXTURES OK"
    for e in ${GARA_TSAN_ENV:-}; do
        env ${e//;/ } setarch "$(uname -m)" -R python3 -IB solver/tests/parallel_fixtures.py "$T/dama_solver_par" "$V" \
            ; echo "TSAN FIXTURES OK $e"
    done
    unset TSAN_OPTIONS
fi

echo "== plan $PLAN $(date)"
cat "$PLAN"
python3 -IB "$G/gara.py" "$P" "$V" "$DAMA_EGDB_FULL" "$OUT" "$SCRATCH/runs" "$PLAN" --lanes "${GARA_LANES:-s0:28,s1:28}"
echo "== end $(date)"
