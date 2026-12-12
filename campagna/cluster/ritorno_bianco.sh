#!/usr/bin/env bash
# docs/CAMPAGNA.md 28: the return to gen 1 of the White campaign ON THE LIVE STATE (explicit CONFIG change, then
# `ritorna`).  Only after the dry run (ritorno_bianco_secco.sh) has been read.  Guide and helper stopped.
#   SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_job.sh ritorno 2 15 8 campagna/cluster/ritorno_bianco.sh campagna
APPLICA=1
source "$SRC/campagna/cluster/ritorno_bianco_comune.sh"
