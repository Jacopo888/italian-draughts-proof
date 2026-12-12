#!/bin/bash
# Audit 3 follow-up: runs job_exh.sh as consecutive cluster jobs (one at a time) until exh reports
# "items left 0". Run from the worktree root in Git Bash, in the background:  tools/audit/3/driver_exh.sh <first job id>
# Waits with one short ssh call every two minutes; submits the next job only when the previous one has
# finished and fewer than 4 jobs of the account are queued. Prints one line per job; exits when done or on error.
set -u
SSH="ssh -o BatchMode=yes -o ConnectTimeout=20 ${DAMA_CLUSTER_HOST:?ssh host of the cluster, see PUBLIC_SNAPSHOT.md}"
J=$1
R=/work/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/sol/audit3
while :; do
  until $SSH "test -f $R/out/$J/FINITO && echo Y" 2>/dev/null | grep -q Y; do sleep 120; done
  LAST=$($SSH "tail -1 $R/out/$J/exh_*.log; grep -c ^MISMATCH $R/results/exh_items.txt; grep -c ^item $R/results/exh_items.txt" 2>/dev/null | grep -v -E "^(Authorized|For updates)" | tr '\n' ' ')
  echo "job $J finished: $LAST"
  case "$LAST" in
    *"items left 0,"*) echo "ALL DONE"; exit 0 ;;
    *"items left"*) ;;
    *) echo "job $J ended without the exh summary line: stopping"; exit 1 ;;
  esac
  until [ "$($SSH "bash -lc 'qstat -u ${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md} 2>/dev/null'" 2>/dev/null | grep -c ' [RQ] ')" -lt 4 ]; do sleep 120; done
  J=
  for try in 1 2 3 4 5 6 7 8 9 10; do
    OUTP=$(SOL_FULLDB=1 SOL_HOST=cpu05 scripts/cluster/sol_lungo.sh audit3 28 120 150 tools/audit/3/job_exh.sh egdb_raw tools 2>&1)
    J=$(echo "$OUTP" | sed -n 's/^inviato lavoro \([0-9]*\)\..*/\1/p')
    [ -n "$J" ] && break
    sleep 120  # e.g. the previous sol-audit3 still listed by qstat, or the VPN reset the connection
  done
  [ -n "$J" ] || { echo "submission failed: $OUTP"; exit 1; }
  echo "submitted $J"
done
