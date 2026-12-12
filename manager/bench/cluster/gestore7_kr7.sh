#!/bin/bash
# Kingsrow on the hard exits, logical width 7 (CONFIG P = 7, finestra 42, 7 workers; four runs share
# the 28 cores, --memoria-gb 38 each). Same variants as gestore7_kr28.sh: B, A, O, K.
# Cap per run: 4 L minutes at 7 workers = the 28 L core-minutes of the width-28 runs.
# AW_23_24_35 and AB_21_22_10 are left out at this width (cap of 8-9 hours per run).
source manager/bench/cluster/gestore7_kr_comune.sh
ES7="--memoria-gb 38"

# phase 1: B and A of both targets, together
insieme "SAB_21_22_117;B;140;7;$LARGO7;$ES7" "SAB_21_22_117;A;140;7;$LARGO7 --alternative-x priorita;$ES7" \
        "SAB_21_22_061;B;400;7;$LARGO7;$ES7" "SAB_21_22_061;A;400;7;$LARGO7 --alternative-x priorita;$ES7"

# positions of this width (plus those of width 28 in the private list: a cumulative cache)
d=()
for c in SAB_21_22_117-B SAB_21_22_117-A SAB_21_22_061-B SAB_21_22_061-A; do
    [ -s "$OUT/$c/${c%-*}/riassunto.json" ] && d+=("$OUT/$c/${c%-*}")
done
posizioni_di "${d[@]}" > "$SCRATCH/pos7.txt"
punteggi manager/bench/_privati/gestore7_kr_posizioni.txt "$SCRATCH/pos7.txt"

# phase 2: O and K of both targets, together
insieme "SAB_21_22_117;O;140;7;$LARGO7 --alternative-x priorita --oracolo-x $ORACOLO;$ES7" \
        "SAB_21_22_117;K;140;7;$LARGO7 --alternative-x kingsrow --oracolo-x $ORACOLO;$ES7" \
        "SAB_21_22_061;O;400;7;$LARGO7 --alternative-x priorita --oracolo-x $ORACOLO;$ES7" \
        "SAB_21_22_061;K;400;7;$LARGO7 --alternative-x kingsrow --oracolo-x $ORACOLO;$ES7"
ps -u "$USER" -o pid=,comm= | grep -E 'kr_ospite|wine' || echo "nessun processo del motore rimasto"
