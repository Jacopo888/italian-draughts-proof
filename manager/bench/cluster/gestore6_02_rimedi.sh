#!/bin/bash
# docs/worklog/MANAGER_STALL.md, part 2: the three stalled targets with the two remedies together
# (crea --consumo stima --linea dividi), recommended configuration otherwise (F off), 100 minutes
# each as in the pilot; L20_4_B first as a quick check of a closing target. Accounting on.
source manager/bench/cluster/gestore6_comune.sh
export DAMA_GESTORE_CONTABILITA=1
RIMEDIO="--consumo stima --linea dividi"
corsa L20_4_B SL 10 "$RIMEDIO"
for t in AB_21_22_10 AW_23_24_35 SAW_23_24_017; do
    corsa "$t" SL 100 "$RIMEDIO"
done
python3 -I -B manager/bench/blocco_diagnosi.py "$OUT"/*-SL/*/ > "$OUT/diagnosi.txt" 2>&1 || true
echo RIMEDI_FINITI
