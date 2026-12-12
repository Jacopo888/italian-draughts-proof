#!/usr/bin/env bash
# docs/CAMPAGNA.md 28: ONE bounded measurement job (not the campaign): the merged worker at the 60-minute size
# (13 cores, table 48 GiB, archive 56 GiB) on two exits of the White campaign stopped by the time cap at 15 minutes,
# one after the other.
#   SOL_FULLDB=1 SOL_HOST=cpu02 scripts/cluster/sol_lungo.sh misurac 28 150 200 campagna/cluster/misura_soglie_c.sh solver core egdb egdb_raw verify ref corpus scripts docs tools campagna
FASI=("W:W15,21,23,25,26,28,29,30,31,32:B1,2,4,5,6,7,8,9,10,16|49152|57344|3600"
      "W:W18,21,24,25,26,27,28,29,30,31,32:B1,2,3,4,6,7,8,9,11,12,19|49152|57344|3600")
source "$SRC/campagna/cluster/misura_soglie_comune.sh"
