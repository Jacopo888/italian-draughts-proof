#!/bin/bash
# Saturation of the shared table (docs/worklog/TABLE_SATURATION.md). Run through scripts/cluster/sol_grande.sh (label
# `satura`): builds the measurement worker (-DSOLVER_PAR_PROFILE=ON) of this tree, the verifier, checks that the
# legacy dama_solver is byte-identical to main's (tools/saturazione/_privati/v_main.tar = git archive 9afbe45 solver),
# checks the registry (tools/saturazione/prova_piccola.py, release and ThreadSanitizer; parallel fixtures with the
# registry on), then runs the plan (SATURA_PLAN) with tools/saturazione/satura.py.
# SATURA_VARIANTI="name:cmake-option[,...] ..." adds builds as --bin name=; SATURA_TSAN=0 skips the TSan checks.
set -euo pipefail
: "${DAMA_EGDB_FULL:?full 2-10 DB required}"
P=$SRC/tools/saturazione
PLAN=${SATURA_PLAN:-$P/_privati/plan1.txt}
echo "== node $(hostname) $(date)"
lscpu | grep -E 'Model name|Socket|NUMA node' || true
free -g | head -2
echo "thp: $(cat /sys/kernel/mm/transparent_hugepage/enabled)  load: $(cat /proc/loadavg)"
bash -lc 'pbsnodes -aSj 2>/dev/null' | awk -v h="$(hostname -s)" '$1 == h'

echo "== build $(date)"
cmake -S "$SRC/solver" -B "$BUILD/s_prof" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSOLVER_PAR_PROFILE=ON >> "$OUT/build.log" 2>&1
cmake --build "$BUILD/s_prof" -j28 --target dama_solver_par >> "$OUT/build.log" 2>&1
cmake -S "$SRC/solver" -B "$BUILD/s_rel" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSOLVER_PAR_PROFILE=OFF >> "$OUT/build.log" 2>&1
cmake --build "$BUILD/s_rel" -j28 --target dama_solver_par >> "$OUT/build.log" 2>&1
EXTRA_BINS=()
for v in ${SATURA_VARIANTI:-}; do
    n=${v%%:*}; IFS=, read -ra o <<< "${v#*:}"
    cmake -S "$SRC/solver" -B "$BUILD/s_$n" -G Ninja -DCMAKE_BUILD_TYPE=Release "${o[@]}" >> "$OUT/build.log" 2>&1
    cmake --build "$BUILD/s_$n" -j28 --target dama_solver_par >> "$OUT/build.log" 2>&1
    EXTRA_BINS+=(--bin "$n=$BUILD/s_$n/dama_solver_par")
    echo "variant $n (${o[*]}): $(sha256sum < "$BUILD/s_$n/dama_solver_par" | cut -c1-16)"
done
cmake -S "$SRC/verify" -B "$BUILD/verify" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
cmake --build "$BUILD/verify" -j28 --target dama_verify >> "$OUT/build.log" 2>&1
echo "prof $(sha256sum < "$BUILD/s_prof/dama_solver_par" | cut -c1-16)  rel $(sha256sum < "$BUILD/s_rel/dama_solver_par" | cut -c1-16)"

# legacy dama_solver: main and this tree, same source path and build path
rm -rf "$SCRATCH/lh"; mkdir -p "$SCRATCH/lh/src"
tar -xf "$P/_privati/v_main.tar" -C "$SCRATCH/lh/src"
for d in core egdb egdb_raw docs tools; do ln -s "$SRC/$d" "$SCRATCH/lh/src/$d"; done
cmake -S "$SCRATCH/lh/src/solver" -B "$SCRATCH/lh/b" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
cmake --build "$SCRATCH/lh/b" -j28 --target dama_solver >> "$OUT/build.log" 2>&1
sha256sum < "$SCRATCH/lh/b/dama_solver" > "$OUT/legacy_main.sha256"
rm -rf "$SCRATCH/lh/src/solver"; cp -R "$SRC/solver" "$SCRATCH/lh/src/solver"
cmake --build "$SCRATCH/lh/b" -j28 --target dama_solver >> "$OUT/build.log" 2>&1
sha256sum < "$SCRATCH/lh/b/dama_solver" > "$OUT/legacy_satura.sha256"
if cmp -s "$OUT/legacy_main.sha256" "$OUT/legacy_satura.sha256"; then echo "LEGACY IDENTICAL $(cut -c1-16 "$OUT/legacy_main.sha256")"
else echo "LEGACY DIFFERS: main $(cat "$OUT/legacy_main.sha256") satura $(cat "$OUT/legacy_satura.sha256")"; exit 1; fi

echo "== registry checks $(date)"
python3 -IB "$P/prova_piccola.py" "$BUILD/s_prof/dama_solver_par" --threads 8 | tee "$OUT/prova_piccola.txt"
python3 -IB solver/tests/parallel_fixtures.py "$BUILD/s_rel/dama_solver_par" "$BUILD/verify/dama_verify" && echo "RELEASE FIXTURES OK"
DAMA_SATURA=1 DAMA_SATURA_BITS=0 python3 -IB solver/tests/parallel_fixtures.py "$BUILD/s_prof/dama_solver_par" \
    "$BUILD/verify/dama_verify" && echo "PROFILE FIXTURES (registry on, every key) OK"
python3 -IB tools/par/test_replay.py && echo "TEST_REPLAY OK"
# SATURA_LEVA=1: the same checks with the replacement lever on (DAMA_SATURA_RIMPIAZZO=1)
if [[ ${SATURA_LEVA:-0} == 1 ]]; then
    DAMA_SATURA_RIMPIAZZO=1 python3 -IB "$P/prova_piccola.py" "$BUILD/s_prof/dama_solver_par" --threads 8 | tee "$OUT/prova_piccola_leva.txt"
    DAMA_SATURA_RIMPIAZZO=1 python3 -IB solver/tests/parallel_fixtures.py "$BUILD/s_rel/dama_solver_par"         "$BUILD/verify/dama_verify" && echo "RELEASE FIXTURES (lever on) OK"
fi
if [[ ${SATURA_TSAN:-1} == 1 ]]; then
    for kind in prof rel; do
        prof=$([[ $kind == prof ]] && echo ON || echo OFF)
        cmake -S "$SRC/solver" -B "$BUILD/s_tsan_$kind" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSOLVER_PAR_PROFILE=$prof \
            "-DCMAKE_CXX_FLAGS_RELEASE=-g1 -O1 -fsanitize=thread -fno-omit-frame-pointer -fno-pie" \
            "-DCMAKE_EXE_LINKER_FLAGS=-no-pie" >> "$OUT/build.log" 2>&1
        setarch "$(uname -m)" -R cmake --build "$BUILD/s_tsan_$kind" -j28 --target dama_solver_par >> "$OUT/build.log" 2>&1
    done
    export TSAN_OPTIONS=halt_on_error=1:exitcode=66
    setarch "$(uname -m)" -R python3 -IB solver/tests/parallel_fixtures.py "$BUILD/s_tsan_rel/dama_solver_par" \
        "$BUILD/verify/dama_verify" && echo "TSAN FIXTURES OK"
    DAMA_SATURA=1 DAMA_SATURA_BITS=0 setarch "$(uname -m)" -R python3 -IB solver/tests/parallel_fixtures.py \
        "$BUILD/s_tsan_prof/dama_solver_par" "$BUILD/verify/dama_verify" && echo "TSAN PROFILE FIXTURES (registry on) OK"
    setarch "$(uname -m)" -R python3 -IB "$P/prova_piccola.py" "$BUILD/s_tsan_prof/dama_solver_par" --threads 8 \
        --nodes 100000 --cap 400000 | tee "$OUT/prova_piccola_tsan.txt"
    if [[ ${SATURA_LEVA:-0} == 1 ]]; then
        DAMA_SATURA_RIMPIAZZO=1 setarch "$(uname -m)" -R python3 -IB solver/tests/parallel_fixtures.py \
            "$BUILD/s_tsan_rel/dama_solver_par" "$BUILD/verify/dama_verify" && echo "TSAN FIXTURES (lever on) OK"
        DAMA_SATURA_RIMPIAZZO=1 setarch "$(uname -m)" -R python3 -IB "$P/prova_piccola.py" \
            "$BUILD/s_tsan_prof/dama_solver_par" --threads 8 --nodes 100000 --cap 400000 | tee "$OUT/prova_piccola_tsan_leva.txt"
    fi
    # SATURA_L20=1: L20 to its closure under TSan with the lever on, on socket-1 hyperthread twins, while the plan runs
    if [[ ${SATURA_L20:-0} == 1 ]]; then
        TW=$(python3 -IB -c "
import os
from pathlib import Path
c = {}
for x in sorted(os.sched_getaffinity(0)):
    d = Path(f'/sys/devices/system/cpu/cpu{x}/topology')
    c.setdefault((int((d / 'physical_package_id').read_text()), int((d / 'core_id').read_text())), []).append(x)
print(','.join([str(v[1]) for (s, _), v in sorted(c.items()) if s == 1 and len(v) > 1][:8]))")
        (DAMA_SATURA_RIMPIAZZO=1 timeout 150m taskset -c "$TW" setarch "$(uname -m)" -R python3 -IB tools/sera/tsan_l20.py             "$BUILD/s_tsan_rel/dama_solver_par" "$BUILD/verify/dama_verify" "$DAMA_EGDB_FULL" "$SCRATCH/tsan_l20"             > "$OUT/tsan_l20.log" 2>&1 && echo "TSAN L20 (lever on) OK" >> "$OUT/tsan_l20.log"             || echo "TSAN L20 FAILED rc=$?" >> "$OUT/tsan_l20.log") &
        L20_PID=$!
    fi
    unset TSAN_OPTIONS
fi

if [[ -s $PLAN ]]; then
    echo "== plan $PLAN $(date)"
    mkdir -p "$SCRATCH/pt"
    python3 -IB "$P/satura.py" "$OUT" "$SCRATCH/pt" "$BUILD/verify/dama_verify" "$DAMA_EGDB_FULL" "$PLAN" \
        --bin "prof=$BUILD/s_prof/dama_solver_par" --bin "rel=$BUILD/s_rel/dama_solver_par" "${EXTRA_BINS[@]}" \
        --reps "${SATURA_REPS:-1}"
    python3 -IB "$P/riassunto.py" --tratti "$OUT"/*_saturazione.tsv > "$OUT/riassunto.txt" 2>&1 || true
    cat "$OUT/riassunto.txt"
fi
if [[ -n ${L20_PID:-} ]]; then echo "== waiting for TSan L20 $(date)"; wait "$L20_PID" || true; tail -5 "$OUT/tsan_l20.log"; fi
echo "== end $(date)"
