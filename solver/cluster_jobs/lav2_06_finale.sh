#!/bin/bash
set -euo pipefail
mkdir -p "$OUT/misure" "$OUT/rete"
(export OUT="$OUT/misure"; bash solver/cluster_jobs/lav2_04_misure.sh)
(export OUT="$OUT/rete"; bash solver/cluster_jobs/lav2_05_rete.sh)
