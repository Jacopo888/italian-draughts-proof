#!/usr/bin/env bash
# docs/CAMPAIGN.md 36: phase A (stage 1 only, big-memory job) of the Black campaign for shard b.
#   SOL_FULLDB=1 SOL_HOST=<node b> scripts/cluster/sol_grande.sh fase1b-b 28 1800 440 campagna/cluster/fase1_nero_b.sh solver core egdb egdb_raw verify ref manager scripts tools docs campagna _libro_carico
export PARTE=b
source "$SRC/campagna/cluster/fase1_nero.sh"
