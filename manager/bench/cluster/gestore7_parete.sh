#!/bin/bash
# Submit on an empty node only. B-X-X-B on a closing rung and three pilot exits.
source manager/bench/cluster/gestore7_comune.sh
for t in L20_4_B SAB_21_22_117 AW_23_24_35 AB_21_22_10; do
    case "$t" in
        L20_4_B) minuti=12 ;;
        SAB_*) minuti=35 ;;
        *) minuti=125 ;;
    esac
    corsa7 "$t" B1 "$minuti" ""
    corsa7 "$t" X1 "$minuti" "--alternative-x fronte"
    corsa7 "$t" X2 "$minuti" "--alternative-x fronte"
    corsa7 "$t" B2 "$minuti" ""
    confronta "$t" B1 B2
    confronta "$t" X1 X2
    tabella7
done
