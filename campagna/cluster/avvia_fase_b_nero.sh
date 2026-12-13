#!/usr/bin/env bash
# docs/CAMPAIGN.md 36: the switch from phase A to phase B on ONE node, run from Git Bash at the root of sol/campagna:
#   campagna/cluster/avvia_fase_b_nero.sh <node> <a|b>
# Checks (from the login node) that the node's state is shard <a|b>, that phase A is complete (no FASE1_IN_CORSO, no
# ARRESTO.txt) and that no job of ours is running on that node; then submits the guide and the helper (28 cores, 200 GB
# each) with sol_lungo.sh.  The stage-1 certificates were verified during phase A; any closed exit still without a verdict
# is checked again by the guide at its start (riprendi), so nothing is lost in the switch.
set -euo pipefail
N=${1:?nodo, es. cpu04}; P=${2:?parte a|b}
case "$P" in a|b) ;; *) echo "parte a|b"; exit 2;; esac
[[ $N =~ ^cpu0[1-5]$ ]] || { echo "nodo cpu01..cpu05"; exit 2; }
SSH="ssh -o BatchMode=yes -o ConnectTimeout=20 ${DAMA_CLUSTER_HOST:?ssh host of the cluster, see PUBLIC_SNAPSHOT.md}"
S=/scratch_$N/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagnaB/B
$SSH "test -f $S/parte.txt && grep -q '^parte $P ' $S/parte.txt" || { echo "su $N non c'e' la parte $P"; exit 2; }
$SSH "test ! -e $S/FASE1_IN_CORSO" || { echo "fase A non conclusa su $N (FASE1_IN_CORSO)"; exit 2; }
$SSH "test ! -e $S/ARRESTO.txt" || { echo "ARRESTO.txt presente su $N: guardarlo prima"; exit 2; }
if $SSH "bash -lc 'qstat -f 2>/dev/null'" | awk -v n="$N" '/Job_Owner = '"${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}"'/ {m=1} /exec_host/ && m && index($0, n) {f=1} /^$/ {m=0} END {exit !f}'; then
  echo "c'e' ancora un nostro lavoro su $N: aspettare che finisca"; exit 2
fi
$SSH "grep quadro $S/riassunto.txt" || true
SOL_FULLDB=1 SOL_HOST=$N scripts/cluster/sol_lungo.sh campagnab-$P 28 1800 200 campagna/cluster/campagna_nero_$P.sh \
    solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
SOL_FULLDB=1 SOL_HOST=$N scripts/cluster/sol_lungo.sh aiutanteb-$P 28 1800 200 campagna/cluster/aiutante_nero.sh \
    solver core egdb egdb_raw verify ref corpus scripts docs tools campagna
