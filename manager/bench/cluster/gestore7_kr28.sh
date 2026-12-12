#!/bin/bash
# Kingsrow on the hard exits, logical width 28 (CONFIG P = 28, finestra 168, 28 workers).
# Variants: B (today's manager, SL), A (--alternative-x priorita), O (priorita + --oracolo-x, penalty
# 1x-2x), K (--alternative-x kingsrow + --oracolo-x, scores first in bands of half a man).
# B and A of SAB_21_22_117 and AW_23_24_35, and B of AB_21_22_10, are the runs of job 37073 (same
# decisions: the manager is unchanged with these options off); they are not repeated.
# Also: the "7 physical" check (CONFIG P = 28, 7 workers) on SAB_21_22_117 B.
# Cap per run: L minutes at 28 workers (= 28 L core-minutes allotted); 4 L at 7 workers.
source manager/bench/cluster/gestore7_kr_comune.sh

# positions of the X nodes split by the earlier runs: 37073 B, A, X of SAB_21_22_117 and AW_23_24_35
# (private list) and B of AB_21_22_10
ab=()
[ -s "$PRIMA/AB_21_22_10-B/AB_21_22_10/riassunto.json" ] && ab=("$PRIMA/AB_21_22_10-B/AB_21_22_10")
[ ${#ab[@]} -gt 0 ] && posizioni_di "${ab[@]}" > "$SCRATCH/posAB.txt" || : > "$SCRATCH/posAB.txt"
punteggi manager/bench/_privati/gestore7_kr_posizioni.txt "$SCRATCH/posAB.txt"

# the 7-physical check runs on 7 cores beside the first runs (counts only; memory split 30 + 130 GB)
corsa SAB_21_22_117 B7f 140 28 "" "--processi 7 --memoria-gb 30" > "$OUT/corsa.SAB_21_22_117-B7f.log" 2>&1 &
FISICI=$!

corsa SAB_21_22_117 O 35 28 "--alternative-x priorita --oracolo-x $ORACOLO" "--memoria-gb 130"
corsa SAB_21_22_117 K 35 28 "--alternative-x kingsrow --oracolo-x $ORACOLO" "--memoria-gb 130"
tabella7
corsa AW_23_24_35 O 125 28 "--alternative-x priorita --oracolo-x $ORACOLO" "--memoria-gb 130"
corsa AW_23_24_35 K 125 28 "--alternative-x kingsrow --oracolo-x $ORACOLO" "--memoria-gb 130"
tabella7
wait "$FISICI" || echo "controllo dei 7 fisici fallito"
if [ ${#ab[@]} -gt 0 ]; then
    corsa AB_21_22_10 O 140 28 "--alternative-x priorita --oracolo-x $ORACOLO" ""
    corsa AB_21_22_10 K 140 28 "--alternative-x kingsrow --oracolo-x $ORACOLO" ""
    tabella7
else
    echo "AB_21_22_10 saltato: manca B di 37073 in $PRIMA"
fi

# SAB_21_22_061: B and A here, then its positions, then O and K
corsa SAB_21_22_061 B 100 28 "" ""
corsa SAB_21_22_061 A 100 28 "--alternative-x priorita" ""
posizioni_di "$OUT/SAB_21_22_061-B/SAB_21_22_061" "$OUT/SAB_21_22_061-A/SAB_21_22_061" > "$SCRATCH/pos061.txt"
punteggi "$SCRATCH/pos061.txt"
corsa SAB_21_22_061 O 100 28 "--alternative-x priorita --oracolo-x $ORACOLO" ""
corsa SAB_21_22_061 K 100 28 "--alternative-x kingsrow --oracolo-x $ORACOLO" ""
tabella7
ps -u "$USER" -o pid=,comm= | grep -E 'kr_ospite|wine' || echo "nessun processo del motore rimasto"
