#!/usr/bin/env bash
# docs/CAMPAIGN.md 29: long sizes on a whole socket (26 cores), CONFIG change of the White campaign; APPLICA=0
# (dry run on a copy).  Guide and helper stopped.
#   SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_job.sh configura 2 15 8 campagna/cluster/socket_bianco_secco.sh campagna
APPLICA=0
IMPOSTA=(--imposta core2p=13,26,26 --imposta tabella2p=49152,49152,49152 --imposta archivio2p=20480,77824,77824
         --imposta picco2p_gb=105,190,190 --imposta memoria2p_gb=195)
source "$SRC/campagna/cluster/configura_bianco_comune.sh"
