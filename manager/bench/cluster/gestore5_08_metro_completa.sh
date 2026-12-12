#!/bin/bash
# Complete the closing ladder and account for the supplied private L20 position.
# cpu05 is shared during this pass: count work, exclude loaded timings.
if [ "$(hostname -s)" = cpu05 ]; then export GESTORE5_CONDIVISO=1; fi
export GESTORE5_BERSAGLI="${GESTORE5_BERSAGLI:-L20_4_B P14_0W P18_4W P16_0W P16_1B P18_0W}"
cat manager/bench/minipilota_scala.txt manager/bench/_privati/l20.txt > "$SCRATCH/lista-completa.txt"
export GESTORE5_LISTA="$SCRATCH/lista-completa.txt"
source manager/bench/cluster/gestore5_03_scarti.sh
