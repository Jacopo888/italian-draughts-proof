#!/bin/bash
# Fetches into _cluster/<label>/<id>/ the results (partial ones too) of a job submitted with
# sol_lungo.sh or sol_job.sh. Read only on the cluster: does not touch the job.
# Usage (Git Bash, from the root of the working copy):  scripts/cluster/sol_ritira.sh <label> <id>
set -euo pipefail
[ $# -eq 2 ] || { sed -n 2,4p "$0"; exit 2; }
TAG=$1; J=$2
[[ $TAG =~ ^[a-z0-9-]{1,20}$ ]] || { echo "invalid label" >&2; exit 2; }
[[ $J =~ ^[0-9]+$ ]] || { echo "invalid id" >&2; exit 2; }
SSH="ssh -o BatchMode=yes -o ConnectTimeout=20 ${DAMA_CLUSTER_HOST:?ssh host of the cluster, see PUBLIC_SNAPSHOT.md}"
R=/work/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/sol/$TAG
$SSH "test -d $R/out/$J" 2>/dev/null || { echo "ERROR: results folder not reachable (connection lost or wrong id)" >&2; exit 6; }
mkdir -p "_cluster/$TAG/$J"
$SSH "cd $R/out/$J && tar -cf - . 2>/dev/null; true" 2>/dev/null | tar -xf - -C "_cluster/$TAG/$J" || { echo "ERROR: copy interrupted, try again" >&2; exit 6; }
STATO=$($SSH "bash -lc 'qstat $J 2>/dev/null | tail -1'" 2>/dev/null | awk '{print $5}')
if [ -f "_cluster/$TAG/$J/FINITO" ]; then echo "job $J completed"
elif [ -n "$STATO" ]; then echo "job $J queued or running (state $STATO)"
else echo "WARNING: job $J is no longer queued and did not reach the end (time expired or error)"; fi
echo "results in _cluster/$TAG/$J/"
