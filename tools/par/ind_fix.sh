#!/bin/bash
# Corrections, one by one: build each commit's solver (tarballs in tools/par/_privati/v_*.tar),
# check the legacy binary is unchanged, TSan fixtures, self-check negative test, then the plan.
set -euo pipefail
: "${DAMA_EGDB_FULL:?full 2-10 DB required}"
[[ $NCPUS == 28 ]]
P=$SRC/tools/par/_privati
PLAN=${IND_PLAN:-$P/plan_fix.txt}
[[ -s $PLAN ]]
echo "kernel $(uname -r); THP enabled: $(cat /sys/kernel/mm/transparent_hugepage/enabled); defrag: $(cat /sys/kernel/mm/transparent_hugepage/defrag); khugepaged defrag: $(cat /sys/kernel/mm/transparent_hugepage/khugepaged/defrag)"
grep -E "MemFree|AnonHugePages" /proc/meminfo; cat /proc/buddyinfo
build() {  # name tarball profile(0/1)
    local n=$1 tarball=$2 prof=$3 src=$BUILD/vsrc_$1
    rm -rf "$src"; mkdir -p "$src"; tar -xf "$tarball" -C "$src"
    for d in core egdb egdb_raw docs; do ln -s "$SRC/$d" "$src/$d"; done
    cmake -S "$src/solver" -B "$BUILD/v_$n" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSOLVER_PAR_PROFILE=$([[ $prof == 1 ]] && echo ON || echo OFF) >> "$OUT/build.log" 2>&1
    cmake --build "$BUILD/v_$n" -j28 --target dama_solver dama_solver_par >> "$OUT/build.log" 2>&1
    echo "built $n: $(sha256sum < "$BUILD/v_$n/dama_solver_par" | cut -c1-16) legacy $(sha256sum < "$BUILD/v_$n/dama_solver" | cut -c1-16)"
}
for t in $P/v_*.tar; do
    n=$(basename "$t" .tar); n=${n#v_}
    case $n in *_prof) build "$n" "$t" 1 ;; *) build "$n" "$t" 0 ;; esac
done
cmake -S "$SRC/verify" -B "$BUILD/verify" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
cmake --build "$BUILD/verify" -j28 --target dama_verify >> "$OUT/build.log" 2>&1

echo "== legacy dama_solver: a93251a vs final, same source and build path"
for n in ref final; do
    rm -rf "$SCRATCH/lh"; mkdir -p "$SCRATCH/lh/src"; tar -xf "$P/v_$n.tar" -C "$SCRATCH/lh/src"
    for d in core egdb egdb_raw docs; do ln -s "$SRC/$d" "$SCRATCH/lh/src/$d"; done
    cmake -S "$SCRATCH/lh/src/solver" -B "$SCRATCH/lh/b" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
    cmake --build "$SCRATCH/lh/b" -j28 --target dama_solver >> "$OUT/build.log" 2>&1
    echo "legacy $n $(sha256sum < "$SCRATCH/lh/b/dama_solver")"
done

if [[ ${IND_TSAN:-1} == 1 ]]; then
    echo "== TSan fixtures (final) $(date)"
    tsrc=$BUILD/vsrc_final
    cmake -S "$tsrc/solver" -B "$BUILD/v_tsan" -G Ninja -DCMAKE_BUILD_TYPE=Release \
        "-DCMAKE_CXX_FLAGS_RELEASE=-g1 -O1 -fsanitize=thread -fno-omit-frame-pointer -fno-pie" \
        "-DCMAKE_EXE_LINKER_FLAGS=-no-pie" >> "$OUT/build.log" 2>&1
    setarch "$(uname -m)" -R cmake --build "$BUILD/v_tsan" -j28 --target dama_solver_par >> "$OUT/build.log" 2>&1
    TSAN_OPTIONS=halt_on_error=1:exitcode=66 setarch "$(uname -m)" -R \
        python3 -IB solver/tests/parallel_fixtures.py "$BUILD/v_tsan/dama_solver_par" "$BUILD/verify/dama_verify" \
        && echo "TSAN FIXTURES OK" || echo "TSAN FIXTURES FAILED rc=$?"
    python3 -IB tools/par/test_replay.py && echo "TEST_REPLAY OK"
    echo "== self-check negative test $(date)"
    python3 -IB tools/par/ind_fix.py negative "$BUILD/v_final/dama_solver_par" "$DAMA_EGDB_FULL" "$SCRATCH" || true
fi

echo "== runs $(date)"
sed -e "s#@B#$BUILD#g" "$PLAN" > "$SCRATCH/plan.txt"
python3 -IB tools/par/ind_fix.py "$OUT" "$SCRATCH" "$BUILD/verify/dama_verify" "$DAMA_EGDB_FULL" "$SCRATCH/plan.txt"
