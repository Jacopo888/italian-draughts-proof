#!/usr/bin/env bash
# docs/CAMPAGNA.md 28: ONE bounded measurement job (not the campaign): the merged worker at the 15-minute size
# (table 24 GiB, archive 16 GiB) on two lanes together, then the 30-minute size (table 48 GiB, archive 28 GiB)
# next to a 15-minute one; exits of the White campaign that did not close in 15 minutes.
#   SOL_FULLDB=1 SOL_HOST=cpu05 scripts/cluster/sol_lungo.sh misurab 28 90 200 campagna/cluster/misura_soglie_b.sh solver core egdb egdb_raw verify ref corpus scripts docs tools campagna
FASI=("W:W11,19,21,23,25,26,27,29,30,31,32:B1,2,3,4,5,8,9,12,13,16,20|24576|16384|900;W:W17,24,25,28,29,30,31,32:B1,2,3,4,6,7,9,14|24576|16384|900"
      "W:W11,19,21,23,25,26,27,29,30,31,32:B1,2,3,4,5,8,9,12,13,16,20|49152|28672|1800;W:W15,19,23,25,28,29,30,31,32:B1,2,3,4,5,6,8,13,16|24576|16384|900")
source "$SRC/campagna/cluster/misura_soglie_comune.sh"
