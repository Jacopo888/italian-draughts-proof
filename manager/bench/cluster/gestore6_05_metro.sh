#!/bin/bash
# docs/worklog/MANAGER_STALL.md, the yardstick on the closing pilot targets and the full front:
#   B   recommended configuration (F off)          SL  B + --consumo stima --linea dividi
# the four closing pilot targets, B then SL, 110 minutes each; then P20_0W and P22_3B,
# 13 minutes, B SL SL B (useful expansions per hour as in docs/worklog/WASTED_WORK.md).
# Accounting on. GESTORE6_METRO selects the long targets.
source manager/bench/cluster/gestore6_comune.sh
export DAMA_GESTORE_CONTABILITA=1
SL="--consumo stima --linea dividi"
for t in ${GESTORE6_METRO:-AW_21_22_00 AW_21_22_35 SAW_17_18_032 AW_19_20_28}; do
    corsa "$t" B 110
    corsa "$t" SL 110 "$SL"
done
for t in P20_0W P22_3B; do
    corsa "$t" B1 13
    corsa "$t" SL1 13 "$SL"
    corsa "$t" SL2 13 "$SL"
    corsa "$t" B2 13
done
python3 -I -B manager/bench/riassunto_spreco.py "$OUT" > "$OUT/riassunto_spreco.txt" 2>&1 || true
echo METRO_FINITO
