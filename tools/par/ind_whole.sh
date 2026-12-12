#!/bin/bash
# Investigation: SAB_21_22_117 as ONE parallel job (whole.json, 32 GiB TT), declared search caps.
set -euo pipefail
: "${DAMA_EGDB_FULL:?full 2-10 DB required}"
[[ $NCPUS == 28 && -s $SRC/tools/par/_privati/whole.json ]]
for d in "" -ind; do
    extra=(); [[ $d == -ind ]] && extra=(-DCMAKE_CXX_FLAGS=-DIND_EXP)
    cmake -S "$SRC/solver" -B "$BUILD/solver$d" -G Ninja -DCMAKE_BUILD_TYPE=Release "${extra[@]}" >> "$OUT/build.log" 2>&1
    cmake --build "$BUILD/solver$d" -j28 --target dama_solver dama_solver_par >> "$OUT/build.log" 2>&1
done
cmake -S "$SRC/verify" -B "$BUILD/verify" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
cmake --build "$BUILD/verify" -j28 --target dama_verify >> "$OUT/build.log" 2>&1
O=$BUILD/solver/dama_solver_par; X=$BUILD/solver-ind/dama_solver_par
sha256sum "$O" "$X"
free -g | head -2
echo "== hardware control $(date)"
python3 -IB tools/par/ind_ablation.py control "$BUILD/solver/dama_solver" "$DAMA_EGDB_FULL" "$OUT" "$SCRATCH" || true
echo "== runs $(date)"
python3 -IB tools/par/ind_whole.py "$OUT" "$SCRATCH" "$BUILD/verify/dama_verify" "$DAMA_EGDB_FULL" \
    w_orig_28="$O:0:28:900" w_orig_14="$O:0:14:900" w_orig_7="$O:0:7:900" w_fix_28="$X:3:28:1800"
