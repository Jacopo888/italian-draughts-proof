#!/bin/bash
# Same-job yardstick at the full frontier: 13 minutes, B F F B, 28 cores / 190 GB.
if [ "$(hostname -s)" = cpu05 ]; then export GESTORE5_CONDIVISO=1; fi
export GESTORE5_BERSAGLI="P20_0W P22_3B"
export GESTORE5_MINUTI=13 GESTORE5_APERTI=1
export GESTORE5_LISTA=manager/bench/minipilota_scala_lunga.txt
source manager/bench/cluster/gestore5_03_scarti.sh
