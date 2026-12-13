#!/bin/bash
# docs/worklog/MANAGER_STALL.md: count-only run (label gestore6b, any node, possibly shared):
# AB_21_22_10 and SAW_23_24_017 with SL (--consumo stima --linea dividi), 200 minutes each.
# Question: do they close at all, with which decided jobs and logical expansions? Wall times
# here are not timings (node load not controlled).
source manager/bench/cluster/gestore6_comune.sh
export DAMA_GESTORE_CONTABILITA=1
attendi_carico() { :; }   # count-only: no wait on the node's load
for t in AB_21_22_10 SAW_23_24_017; do
    corsa "$t" SL200 200 "--consumo stima --linea dividi"
done
echo CONTI_FINITI
