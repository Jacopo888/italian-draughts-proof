#!/bin/bash
# Final correctness net, including the latest copy rejection, then private L20 accounting.
set -euo pipefail
bash manager/bench/cluster/gestore5_04_rete.sh
grep -q '^SPRECO VERDE$' "$OUT/job.log"
export GESTORE5_BERSAGLI=L20_4_B
bash manager/bench/cluster/gestore5_08_metro_completa.sh
