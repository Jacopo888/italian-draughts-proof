#!/bin/bash
# Remaining closing targets, B F F B. P14 and P18_4 already measured by the pilot.
export GESTORE5_BERSAGLI="P16_0W P16_1B P18_0W"
export GESTORE5_MINUTI=12
export GESTORE5_LISTA=manager/bench/minipilota_scala.txt
source manager/bench/cluster/gestore5_03_scarti.sh
