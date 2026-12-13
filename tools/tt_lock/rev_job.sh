#!/bin/bash
# Review job of the TT bucket gate (docs/worklog/TABLE_LOCK.md, "Review and integration"), through
# scripts/cluster/sol_lungo.sh with the label `bloccorev`:
#   git archive <base> solver | gzip > tools/tt_lock/base-solver.tar.gz
#   SOL_FULLDB=1 SOL_HOST=cpuNN scripts/cluster/sol_lungo.sh bloccorev 28 <min> 200 tools/tt_lock/rev_job.sh \
#       core egdb egdb_raw docs solver verify tools manager
# Phases: build (Release, verifier, ThreadSanitizer; legacy dama_solver byte-identical to the base at the same
# paths); fixtures (parallel and gara, Release and TSan, gate off and on, without and with the campaign
# switches); stress of small cyclic graphs with 1-4 bucket tables; then the paired measurement (rev_pairs.py).
# Any failure stops the job before the measurement. REV_SKIP_PAIRS=1: checks only; REV_SKIP_STRESS=1: no stress.
# Pair options: REV_ONLY (configs, e.g. h178), REV_PAIRS, REV_SECS (search time cap, s), REV_ARCH (--mib-archivio),
# REV_FIRST_PAIR, REV_FIRST_SIDE (see rev_pairs.py). They can be set at the top of a copy of this file, since the
# wrapper does not forward the caller's environment.
set -euo pipefail
: "${DAMA_EGDB_FULL:?full 2-10 DB required}"
host=$(hostname -s)
case "$host" in cpu02|cpu03|cpu04|cpu05) ;; *) echo "unexpected node $host"; exit 2 ;; esac
echo "== node $host $(date)  load $(cat /proc/loadavg)"
bash -lc 'pbsnodes -aSj 2>/dev/null' | awk -v h="$host" '$1 == h'
free -g | head -2
T=$SRC/tools/tt_lock

echo "== build $(date)"
mkdir -p "$SCRATCH/src"
for d in core egdb egdb_raw docs tools; do ln -s "$SRC/$d" "$SCRATCH/src/$d"; done
tar -xzf "$T/base-solver.tar.gz" -C "$SCRATCH/src"
B=$SCRATCH/release
{
    cmake -S "$SCRATCH/src/solver" -B "$B" -G Ninja -DCMAKE_BUILD_TYPE=Release
    cmake --build "$B" -j28 --target dama_solver
    sha256sum < "$B/dama_solver" > "$OUT/legacy_base.sha256"
    rm -rf "$SCRATCH/src/solver"
    cp -R "$SRC/solver" "$SCRATCH/src/solver"
    find "$SCRATCH/src/solver" -type f -exec touch {} +
    cmake --build "$B" -j28 --target dama_solver dama_solver_par
    sha256sum < "$B/dama_solver" > "$OUT/legacy_candidate.sha256"
    cmake -S "$SRC/verify" -B "$BUILD/verify" -G Ninja -DCMAKE_BUILD_TYPE=Release
    cmake --build "$BUILD/verify" -j28 --target dama_verify
    cmake -S "$SRC/solver" -B "$BUILD/tsan" -G Ninja -DCMAKE_BUILD_TYPE=Release \
        '-DCMAKE_CXX_FLAGS_RELEASE=-g1 -O1 -fsanitize=thread -fno-omit-frame-pointer -fno-pie' \
        '-DCMAKE_EXE_LINKER_FLAGS=-no-pie'
    setarch "$(uname -m)" -R cmake --build "$BUILD/tsan" --clean-first -j28 --target dama_solver_par
} > "$OUT/build.log" 2>&1 || { echo "BUILD FAILED"; tail -40 "$OUT/build.log"; exit 1; }
if ! cmp -s "$OUT/legacy_base.sha256" "$OUT/legacy_candidate.sha256"; then echo 'LEGACY DIFFERS'; exit 1; fi
echo "LEGACY IDENTICAL $(cat "$OUT/legacy_base.sha256")"
P=$B/dama_solver_par
V=$BUILD/verify/dama_verify
sha256sum "$SRC"/solver/src/{parallel.cpp,parallel.hpp,tt.hpp,par_profile.hpp} > "$OUT/solver-sources.sha256"
sha256sum "$P" "$BUILD/tsan/dama_solver_par" > "$OUT/binaries.sha256"

echo "== fixtures $(date)"
CAMP_PAR="DAMA_SATURA_RIMPIAZZO=1 DAMA_GARA_MORBIDE=1 DAMA_GARA_DIVISA=1 DAMA_GARA_RIESAME=50"
CAMP_GARA="DAMA_SATURA_RIMPIAZZO=1 DAMA_GARA_MORBIDE=1"
for mode in Release TSan; do
    if [[ $mode == Release ]]; then S=$P; prefix=()
    else S=$BUILD/tsan/dama_solver_par; prefix=(env TSAN_OPTIONS=halt_on_error=1:exitcode=66 setarch "$(uname -m)" -R); fi
    for gate in 0 1; do
        for camp in 0 1; do
            par_env=(); gara_env=()
            if [[ $camp == 1 ]]; then read -ra par_env <<< "$CAMP_PAR"; read -ra gara_env <<< "$CAMP_GARA"; fi
            env DAMA_TT_BUCKET_GATE=$gate "${par_env[@]}" "${prefix[@]}" python3 -IB solver/tests/parallel_fixtures.py "$S" "$V" \
                > "$OUT/fx.$mode.g$gate.c$camp.parallel.log" 2>&1 || { echo "FAIL $mode gate=$gate camp=$camp parallel_fixtures"; tail -20 "$OUT/fx.$mode.g$gate.c$camp.parallel.log"; exit 1; }
            env DAMA_TT_BUCKET_GATE=$gate "${gara_env[@]}" "${prefix[@]}" python3 -IB tools/gara/test_gara.py "$S" "$V" \
                > "$OUT/fx.$mode.g$gate.c$camp.gara.log" 2>&1 || { echo "FAIL $mode gate=$gate camp=$camp test_gara"; tail -20 "$OUT/fx.$mode.g$gate.c$camp.gara.log"; exit 1; }
            echo "$mode gate=$gate campaign=$camp parallel+gara OK"
        done
    done
done
python3 -IB tools/par/test_replay.py > "$OUT/replay.log" 2>&1 || { echo "REPLAY FAILED"; tail -20 "$OUT/replay.log"; exit 1; }
echo "REPLAY OK"

if [[ ${REV_SKIP_STRESS:-0} != 1 ]]; then
echo "== stress $(date)"
python3 -IB "$T/stress_small.py" "$P" "$V" --reps 25 --threads 26 --seed 7 > "$OUT/stress.release.log" 2>&1 \
    || { echo "STRESS RELEASE FAILED"; grep -E 'FAIL|STRESS' "$OUT/stress.release.log" | head; exit 1; }
tail -1 "$OUT/stress.release.log"
env TSAN_OPTIONS=halt_on_error=1:exitcode=66 setarch "$(uname -m)" -R python3 -IB "$T/stress_small.py" \
    "$BUILD/tsan/dama_solver_par" "$V" --reps 4 --threads 26 --seed 8 --graphs 4 > "$OUT/stress.tsan.log" 2>&1 \
    || { echo "STRESS TSAN FAILED"; grep -E 'FAIL|STRESS' "$OUT/stress.tsan.log" | head; exit 1; }
tail -1 "$OUT/stress.tsan.log"
fi

[[ ${REV_SKIP_PAIRS:-0} == 1 ]] && { echo "== pairs skipped"; exit 0; }
echo "== pairs $(date)  load $(cat /proc/loadavg)"
mkdir -p /scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/bloccorev_certificati
python3 -IB "$T/rev_pairs.py" "$P" "$V" "$DAMA_EGDB_FULL" "$OUT" "$SCRATCH/runs" --cores 26 --pairs "${REV_PAIRS:-3}" \
    --keep-certs /scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/bloccorev_certificati ${REV_ONLY:+--only "$REV_ONLY"} \
    --secs "${REV_SECS:-0}" --mib-archivio "${REV_ARCH:-0}" --first-pair "${REV_FIRST_PAIR:-1}" \
    --first-side "${REV_FIRST_SIDE:-0}"
echo "== end $(date)"
