#!/bin/bash
# Investigation: slow exits as one job (padded binary, DAMA_IND_EXP=1), then SAB_21_22_117 repeats.
set -euo pipefail
: "${DAMA_EGDB_FULL:?full 2-10 DB required}"
[[ $NCPUS == 28 && -s $SRC/tools/par/_privati/whole_061.json ]]
for d in "" -ind; do
    extra=(); [[ $d == -ind ]] && extra=(-DCMAKE_CXX_FLAGS=-DIND_EXP)
    cmake -S "$SRC/solver" -B "$BUILD/solver$d" -G Ninja -DCMAKE_BUILD_TYPE=Release "${extra[@]}" >> "$OUT/build.log" 2>&1
    cmake --build "$BUILD/solver$d" -j28 --target dama_solver dama_solver_par >> "$OUT/build.log" 2>&1
done
cmake -S "$SRC/verify" -B "$BUILD/verify" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
cmake --build "$BUILD/verify" -j28 --target dama_verify >> "$OUT/build.log" 2>&1
O=$BUILD/solver/dama_solver_par; X=$BUILD/solver-ind/dama_solver_par
sha256sum "$O" "$X"
free -g | head -2; df -h $SCRATCH | tail -1
echo "== runs $(date)"
python3 -IB tools/par/ind_whole.py "$OUT" "$SCRATCH" "$BUILD/verify/dama_verify" "$DAMA_EGDB_FULL"     s061_fix_28="$X:1:28:2400:whole_061.json" aw35_fix_28="$X:1:28:2400:whole_aw35.json"     s117_fix_28b="$X:1:28:900" s117_fix_14="$X:1:14:900"
