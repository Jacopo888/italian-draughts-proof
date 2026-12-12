#!/usr/bin/env bash
# docs/CAMPAGNA.md 28: ONE bounded measurement job (not the campaign): the merged worker at the 60-minute size
# (13 cores, table 48 GiB, archive 56 GiB) on an exit of the White campaign stopped by archivio_pieno at 667 s.
#   SOL_FULLDB=1 SOL_HOST=cpu02 scripts/cluster/sol_lungo.sh misuraa 28 90 200 campagna/cluster/misura_soglie_a.sh solver core egdb egdb_raw verify ref corpus scripts docs tools campagna
FASI=("W:W18,19,22,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,10,11,13,15|49152|57344|3600")
source "$SRC/campagna/cluster/misura_soglie_comune.sh"
