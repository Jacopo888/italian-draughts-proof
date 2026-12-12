#!/bin/bash
# One run per variant to decide whether early splitting earns a wall-time trial.
# Times from this job are observational only. The optional oracle pass uses the frozen input.
source manager/bench/cluster/gestore7_comune.sh
for t in L20_4_B P14_0W P16_0W P16_1B P18_4W P18_0W SAB_21_22_117 AW_23_24_35 AB_21_22_10 SAW_23_24_017; do
    case "$t" in
        SAB_*) minuti=35 ;;
        AW_*|AB_*|SAW_*) minuti=125 ;;
        *) minuti=12 ;;
    esac
    corsa7 "$t" B "$minuti" ""
    corsa7 "$t" A "$minuti" "--alternative-x priorita"
    corsa7 "$t" X "$minuti" "--alternative-x fronte"
    if [ -s manager/bench/_privati/gestore7_oracolo.txt ] && [ "$t" = L20_4_B ]; then
        corsa7 "$t" O "$minuti" "--alternative-x fronte --oracolo-x manager/bench/_privati/gestore7_oracolo.txt"
    fi
    tabella7
done
