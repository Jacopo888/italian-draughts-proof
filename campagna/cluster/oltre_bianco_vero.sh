#!/usr/bin/env bash
# docs/CAMPAIGN.md 29: one more threshold (90 minutes, 26-core size) for the exits open beyond 60 minutes, authorized by
# the user; no move change.  APPLICA=1 (LIVE state, only after the dry run).  Guide and helper stopped.
#   SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_job.sh configura 2 15 8 campagna/cluster/oltre_bianco_vero.sh campagna
APPLICA=1
IMPOSTA=(--imposta soglie=15,30,60,90)
source "$SRC/campagna/cluster/configura_bianco_comune.sh"
