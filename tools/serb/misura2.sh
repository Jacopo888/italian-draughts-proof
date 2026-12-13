#!/bin/bash
# docs/worklog/VERIFICATION_AND_STARTUP.md, second cluster job: the table written in at the start as 2 MiB pages
# (tt.cpp, parallel build) against the same binary with DAMA_SOLVER_TT_POPOLA=0, interleaved.
set -euo pipefail
: "${DAMA_EGDB_FULL:?full 2-10 DB required}"
[[ $NCPUS == 28 ]]
P=/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/sol/serb_dati
PRIV=$SRC/tools/par/_privati
REPS=${SERB_REPS:-3}
cmake -S "$SRC/solver" -B "$BUILD/solver" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
cmake --build "$BUILD/solver" -j28 --target dama_solver_par dama_solver >> "$OUT/build.log" 2>&1
cmake -S "$SRC/tools/serb" -B "$BUILD/serb" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
cmake --build "$BUILD/serb" -j28 --target dama_verify serb_spezza >> "$OUT/build.log" 2>&1
S=$BUILD/solver/dama_solver_par; V=$BUILD/serb/verify/dama_verify
sha256sum "$S" "$BUILD/solver/dama_solver" "$V"
M="python3 -IB tools/serb/misura.py"
D=$DAMA_EGDB_FULL
echo "== pieces with a deeper glue $(date)"
for t in SAB_21_22_061 AW_23_24_35; do
    c=$P/$t/certificato.bin
    [[ -s $c ]] || continue
    for n in 14 28; do $M pezzi "$OUT" "$V" "$BUILD/serb/serb_spezza" "$D" "$c" $n "$SCRATCH/pezzi" 3 seeds=1024; done
done
I=(--indice-db "$P/egdb_indice.img")
echo "== start/end, 2 M expansions, 48 GiB table $(date)"
for r in 1 2; do
    $M avvio "$OUT" "$S" "$D" "$PRIV/whole_061.json" "$SCRATCH/avvio" 28 1 popola "${I[@]}"
    DAMA_SOLVER_TT_POPOLA=0 $M avvio "$OUT" "$S" "$D" "$PRIV/whole_061.json" "$SCRATCH/avvio" 28 1 senza "${I[@]}"
done
echo "== SAB_21_22_117 whole, interleaved $(date)"
for r in $(seq 1 "$REPS"); do
    $M produci "$OUT" "$S" "$D" "$PRIV/whole.json" "$SCRATCH/w" 28 -- "${I[@]}"
    DAMA_SOLVER_TT_POPOLA=0 $M produci "$OUT" "$S" "$D" "$PRIV/whole.json" "$SCRATCH/w" 28 -- "${I[@]}"
done
if [[ ${SERB_061:-1} == 1 ]]; then
    echo "== SAB_21_22_061 whole, interleaved $(date)"
    for r in $(seq 1 "${SERB_REPS_061:-2}"); do
        $M produci "$OUT" "$S" "$D" "$PRIV/whole_061.json" "$SCRATCH/w" 28 -- "${I[@]}"
        DAMA_SOLVER_TT_POPOLA=0 $M produci "$OUT" "$S" "$D" "$PRIV/whole_061.json" "$SCRATCH/w" 28 -- "${I[@]}"
    done
fi
