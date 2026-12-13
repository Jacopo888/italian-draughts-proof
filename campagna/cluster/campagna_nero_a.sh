#!/usr/bin/env bash
# docs/CAMPAIGN.md 35: the guide of the Black campaign for shard a (node A).  Everything else as campagna_nero.sh.
#   SOL_FULLDB=1 SOL_HOST=<node A> scripts/cluster/sol_lungo.sh campagnab-a 28 1800 200 campagna/cluster/campagna_nero_a.sh \
#       solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
export PARTE=a
source "$SRC/campagna/cluster/campagna_nero.sh"
