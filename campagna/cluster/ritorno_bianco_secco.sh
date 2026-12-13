#!/usr/bin/env bash
# docs/CAMPAIGN.md 28: DRY RUN of the return to gen 1 of the White campaign, on a copy of the small files on the
# job's scratch; the live state is only read.  Guide and helper stopped.
#   SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_job.sh ritorno 2 15 8 campagna/cluster/ritorno_bianco_secco.sh campagna
APPLICA=0
source "$SRC/campagna/cluster/ritorno_bianco_comune.sh"
