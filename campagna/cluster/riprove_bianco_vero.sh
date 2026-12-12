#!/usr/bin/env bash
# docs/CAMPAGNA.md 30: up to 6 more INDEPENDENT attempts of 15 minutes or 8 G expansions, each from zero, 26 cores on a
# socket, table 96 GiB, for the exits open beyond 60 minutes (authorized by the user; no move change).
# APPLICA=1 (LIVE state, only after the dry run and the user's yes).  Guide and helper stopped.
#   SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_job.sh configura 2 15 8 campagna/cluster/riprove_bianco_vero.sh campagna
APPLICA=1
IMPOSTA=(--imposta soglie=15,30,60,15 --imposta ripetizioni=1,1,1,6
         --imposta core2p=13,26,26,26 --imposta tabella2p=49152,49152,49152,98304
         --imposta archivio2p=20480,77824,77824,32768 --imposta secondi2p=900,1800,3600,900
         --imposta picco2p_gb=105,190,190,175 --imposta espansioni2p=0,0,0,8000000000 --imposta memoria2p_gb=195)
source "$SRC/campagna/cluster/configura_bianco_comune.sh"
