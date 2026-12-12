#!/bin/bash
# Tail after the parallel team (docs/TRATTO_SERIALE_INTERNO.md): build each solver version
# (tools/sera/_privati/v_<name>.tar = git archive of solver/; names ending in _prof get
# -DSOLVER_PAR_PROFILE=ON), optionally check the legacy binary and the fixtures, then run the plan.
# Plan placeholders: @B build dir, @D persistent node-local directory for archive dumps.
set -euo pipefail
: "${DAMA_EGDB_FULL:?full 2-10 DB required}"
[[ $NCPUS == 28 ]]
P=$SRC/tools/sera/_privati
PLAN=${SERA_PLAN:-$P/plan.txt}
[[ -s $PLAN ]]
DUMPS=/scratch_local/${USER:-${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}}/sol/sera/dump
mkdir -p "$DUMPS"
echo "cpu: $(grep -m1 'model name' /proc/cpuinfo)"
echo "flags: $(grep -m1 flags /proc/cpuinfo | tr ' ' '\n' | grep -E '^(sha_ni|avx512f|avx2|bmi2)$' | tr '\n' ' ')"
echo "thp: $(cat /sys/kernel/mm/transparent_hugepage/enabled)  dumps: $(ls -la "$DUMPS" | tail -n +2 | wc -l) files, $(df -h /scratch_local | tail -1)"
build() {  # name tarball profile(0/1)
    local n=$1 tarball=$2 prof=$3 src=$BUILD/ssrc_$1
    rm -rf "$src"; mkdir -p "$src"; tar -xf "$tarball" -C "$src"
    for d in core egdb egdb_raw docs tools; do ln -s "$SRC/$d" "$src/$d"; done
    cmake -S "$src/solver" -B "$BUILD/s_$n" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSOLVER_PAR_PROFILE=$([[ $prof == 1 ]] && echo ON || echo OFF) >> "$OUT/build.log" 2>&1
    cmake --build "$BUILD/s_$n" -j28 --target dama_solver dama_solver_par >> "$OUT/build.log" 2>&1
    echo "built $n: par $(sha256sum < "$BUILD/s_$n/dama_solver_par" | cut -c1-16) legacy $(sha256sum < "$BUILD/s_$n/dama_solver" | cut -c1-16)"
}
for t in $P/v_*.tar; do
    n=$(basename "$t" .tar); n=${n#v_}
    [[ -z ${SERA_BUILD:-} || " $SERA_BUILD " == *" $n "* ]] || continue
    case $n in *_prof) build "$n" "$t" 1 ;; *) build "$n" "$t" 0 ;; esac
done
cmake -S "$SRC/verify" -B "$BUILD/verify" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
cmake --build "$BUILD/verify" -j28 --target dama_verify >> "$OUT/build.log" 2>&1

if [[ -n ${SERA_LEGACY:-} ]]; then
    # legacy dama_solver of each listed version, built from the same path: must be byte-identical
    echo "== legacy dama_solver, same source path and build path"
    for n in $SERA_LEGACY; do
        rm -rf "$SCRATCH/lh"; mkdir -p "$SCRATCH/lh/src"; tar -xf "$P/v_$n.tar" -C "$SCRATCH/lh/src"
        for d in core egdb egdb_raw docs tools; do ln -s "$SRC/$d" "$SCRATCH/lh/src/$d"; done
        cmake -S "$SCRATCH/lh/src/solver" -B "$SCRATCH/lh/b" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
        cmake --build "$SCRATCH/lh/b" -j28 --target dama_solver >> "$OUT/build.log" 2>&1
        echo "legacy $n $(sha256sum < "$SCRATCH/lh/b/dama_solver")"
    done
fi
if [[ -n ${SERA_TSAN:-} ]]; then
    echo "== TSan fixtures ($SERA_TSAN) $(date)"
    tsrc=$BUILD/ssrc_$SERA_TSAN; rm -rf "$BUILD/s_tsan"
    cmake -S "$tsrc/solver" -B "$BUILD/s_tsan" -G Ninja -DCMAKE_BUILD_TYPE=Release \
        "-DCMAKE_CXX_FLAGS_RELEASE=-g1 -O1 -fsanitize=thread -fno-omit-frame-pointer -fno-pie" \
        "-DCMAKE_EXE_LINKER_FLAGS=-no-pie" >> "$OUT/build.log" 2>&1
    setarch "$(uname -m)" -R cmake --build "$BUILD/s_tsan" -j28 --target dama_solver_par >> "$OUT/build.log" 2>&1
    TSAN_OPTIONS=halt_on_error=1:exitcode=66 setarch "$(uname -m)" -R \
        python3 -IB solver/tests/parallel_fixtures.py "$BUILD/s_tsan/dama_solver_par" "$BUILD/verify/dama_verify" \
        && echo "TSAN FIXTURES OK" || echo "TSAN FIXTURES FAILED rc=$?"
    python3 -IB solver/tests/parallel_fixtures.py "$BUILD/s_$SERA_TSAN/dama_solver_par" "$BUILD/verify/dama_verify" \
        && echo "RELEASE FIXTURES OK" || echo "RELEASE FIXTURES FAILED rc=$?"
    python3 -IB tools/par/test_replay.py && echo "TEST_REPLAY OK"
    # every parallel path of the tail on a real job (L20, binary certificate of ~1.6 M records)
    if [[ ${SERA_TSAN_L20:-1} == 1 ]]; then echo "== TSan L20 at 7 threads (cap ${SERA_TSAN_MIN:-50} min) $(date)"
    TSAN_OPTIONS=halt_on_error=1:exitcode=66 timeout ${SERA_TSAN_MIN:-50}m setarch "$(uname -m)" -R         python3 -IB tools/sera/tsan_l20.py "$BUILD/s_tsan/dama_solver_par" "$BUILD/verify/dama_verify" "$DAMA_EGDB_FULL" "$SCRATCH/tsan_l20"         && echo "TSAN L20 OK" || echo "TSAN L20 FAILED rc=$?"; fi
fi

if [[ -n ${SERA_PROVA:-} ]]; then
    cmake --build "$BUILD/s_$SERA_PROVA" -j28 --target sera_prova_certio >> "$OUT/build.log" 2>&1
    "$BUILD/s_$SERA_PROVA/sera_prova_certio" | tail -n 3
fi
echo "== runs $(date)"
sed -e "s#@B#$BUILD#g" -e "s#@D#$DUMPS#g" "$PLAN" > "$SCRATCH/plan.txt"
python3 -IB tools/sera/sera_run.py "$OUT" "$SCRATCH" "$BUILD/verify/dama_verify" "$DAMA_EGDB_FULL" "$SCRATCH/plan.txt"
if [[ -n ${SERA_NEG:-} ]]; then
    echo "== self-check negative test and determinism ($SERA_NEG, replay of $DUMPS/s117.dump) $(date)"
    python3 -IB tools/sera/negativo.py "$BUILD/s_$SERA_NEG/dama_solver_par" "$DAMA_EGDB_FULL" "$SCRATCH"         whole.json "$DUMPS/s117.dump" || true
fi
echo "dumps kept: $(ls -la "$DUMPS")"
