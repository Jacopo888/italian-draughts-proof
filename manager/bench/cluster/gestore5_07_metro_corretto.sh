#!/bin/bash
# Fail on P14 first if the corrected cancellation still prevents closure.
export GESTORE5_BERSAGLI="P14_0W P18_4W P16_0W P16_1B P18_0W"
source manager/bench/cluster/gestore5_03_scarti.sh
