#!/usr/bin/env bash
# docs/CAMPAIGN.md 35: the guide of the Black campaign for shard b (node B).  Everything else as campagna_nero.sh.
#   SOL_FULLDB=1 SOL_HOST=<node B> scripts/cluster/sol_lungo.sh campagnab-b 28 1800 200 campagna/cluster/campagna_nero_b.sh \
#       solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
export PARTE=b
source "$SRC/campagna/cluster/campagna_nero.sh"
