#!/bin/bash
# docs/worklog/MANAGER_STALL.md, part 1: one instrumented reproduction of the stall on AB_21_22_10
# (recommended configuration, F off), 75 minutes: the stall starts at about minute 49.
# The trace carries `radice`, `nessun_passo`, `diag_foglia` and `motivo_oltre`; the accounting
# hook is on (measurement only); `stato` every 3 minutes; figli.txt of every job at the end.
source manager/bench/cluster/gestore6_comune.sh
export DAMA_GESTORE_DIAGNOSI=1 DAMA_GESTORE_CONTABILITA=1
corsa AB_21_22_10 D0 75
python3 -I -B manager/bench/blocco_diagnosi.py "$OUT"/*-D0/*/ > "$OUT/diagnosi.txt" 2>&1 || true
echo DIAGNOSI_FINITA
