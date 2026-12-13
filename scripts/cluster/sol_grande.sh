#!/bin/bash
# sol_grande.sh -- like sol_lungo.sh but with memory up to 440 GB (the nodes have 503 GB; the cpu queue sets no
# cap on memory). Only for the measurements of the parallel job that do not fit in 200 GB: such a job takes
# almost all the memory of a node, so only one at a time in the whole project and only on an empty node.
# Variant of sol_job.sh for LONG jobs approved by the person in charge (pilot run): up to 1800 minutes,
# submits and does NOT wait. The results are fetched, even while the job runs, with scripts/cluster/sol_ritira.sh.
# All the other rules of sol_job.sh still hold (cpu queue only, at most 28 cores and 200 GB, one job per label).
#
# Usage (from Git Bash, from the root of the working copy):
#   scripts/cluster/sol_job.sh <label> <ncpus> <minutes> <mem_gb> <job_script.sh> <folder> [<folder> ...]
#
#   <label>         short name, only lower-case letters, digits and '-'  (e.g. egdb)
#   <ncpus>         1..28
#   <minutes>       1..120  (maximum time of the job)
#   <mem_gb>        1..200
#   <script>        local bash file with the commands to run on the node
#   <folder>...     folders of the working copy to copy to the cluster (e.g. core egdb egdb_raw)
#
# What it does:
#   1. copies the given folders to /work/<user>/dama/sol/<label>/src (replacing them);
#   2. submits ONE job to the `cpu` queue with the declared resources, named sol-<label>;
#   3. waits for it to finish and brings the results back to _cluster/<label>/<id>/.
#
# Defined inside the job script:
#   SRC  folder of the copied sources           OUT  folder of the results (brought back to this machine)
#   BUILD build folder (persistent from one job to the next)
#   DAMA_EGDB_DIR 2-8 piece database (read only)      NCPUS number of cores requested
#   SCRATCH  folder on the node's local disk (a lot of space, deleted at the end of the job): put HERE the
#            temporary or large derived files; TMPDIR points to $SCRATCH/tmp. /work has a 50 GB quota shared
#            with the whole project: if it fills up, everybody's jobs fail when writing.
#   DAMA_EGDB_FULL complete 2-10 piece database (read only), defined only on the nodes that have a copy
#
# Optional environment variables for the caller:
#   SOL_FULLDB=1    chooses a node that has a copy of the complete database (the freest of them);
#   SOL_HOST=cpuNN  forces a given node.
# On a node busy with other jobs the timings are less reliable: the load is written in job.log.
#
# Limits enforced here (do not work around them): `cpu` queue only; at most 28 cores, 120 minutes, 200 GB;
# at most one sol-<label> job at a time; writes only under /work/<user>/dama/sol/<label>.
# Does not touch any other job in the queue.
set -euo pipefail

[ $# -ge 6 ] || { sed -n 2,24p "$0"; exit 2; }
TAG=$1; NCPUS=$2; MIN=$3; MEM=$4; JOB=$5; shift 5
[[ $TAG =~ ^[a-z0-9-]{1,20}$ ]] || { echo "invalid label" >&2; exit 2; }
[[ $NCPUS =~ ^[0-9]+$ && $NCPUS -ge 1 && $NCPUS -le 28 ]] || { echo "ncpus outside 1..28" >&2; exit 2; }
[[ $MIN =~ ^[0-9]+$ && $MIN -ge 1 && $MIN -le 1800 ]] || { echo "minutes outside 1..1800" >&2; exit 2; }
[[ $MEM =~ ^[0-9]+$ && $MEM -ge 1 && $MEM -le 440 ]] || { echo "mem_gb outside 1..440" >&2; exit 2; }
[ -f "$JOB" ] || { echo "job script not found: $JOB" >&2; exit 2; }
if ! tr -d '\r' < "$JOB" | cmp -s - "$JOB"; then echo "the job script has Windows line endings (CRLF): convert it to LF, otherwise qsub rejects it" >&2; exit 2; fi
for d in "$@"; do
  [[ $d =~ ^[a-z0-9_]{1,30}$ ]] || { echo "folder name not allowed (only folders of the root, e.g. core): $d" >&2; exit 2; }
  [ -d "$d" ] || { echo "folder not found: $d" >&2; exit 2; }
done

SSH="ssh -o BatchMode=yes -o ConnectTimeout=20 ${DAMA_CLUSTER_HOST:?ssh host of the cluster, see PUBLIC_SNAPSHOT.md}"
R=/work/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/sol/$TAG

if $SSH "bash -lc 'qstat -u \$USER 2>/dev/null'" 2>/dev/null | grep -q " sol-$TAG "; then
  echo "there is already a sol-$TAG job queued or running: wait for it to finish" >&2; exit 3
fi

# 1. copy of the sources
USO=$($SSH "bash -lc 'quota -s 2>/dev/null'" 2>/dev/null | awk '$1 == "/dev/sdc" {print $2 " used of " $3 " (limit " $4 ")"}')
echo "space in /work: ${USO:-not read}"
$SSH "mkdir -p $R/src $R/build $R/out $R/tmp && cd $R/src && rm -rf $(printf '%q ' "$@")" 2>/dev/null || { echo "ERROR: cannot prepare $R on the cluster (connection, or no space left in /work)" >&2; exit 6; }
tar --exclude='__pycache__' --exclude='*.pyc' --exclude='_cluster' -cf - "$@" | $SSH "tar -xf - -C $R/src" 2>/dev/null || { echo "ERROR: copy of the sources to the cluster failed (connection, or no space left in /work)" >&2; exit 6; }

# 2. PBS job. A cpu node without other jobs is chosen, because on a shared node
#    (sibling threads and memory used by others) the timings can be off by a factor of 3.
if [[ ${SOL_FULLDB:-} == 1 && -z ${SOL_HOST:-} ]]; then
  # nodes with the complete copy, sorted by number of free cores (decreasing)
  CON_DB=$($SSH 'for n in cpu01 cpu02 cpu03 cpu04 cpu05; do [ -f /scratch_$n/'"${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}"'/dama/db_2_10/.completo ] && echo $n; done; true' 2>/dev/null | tr '
' ' ')
  SOL_HOST=$($SSH "bash -lc 'pbsnodes -aSj 2>/dev/null'" 2>/dev/null | awk -v ok=" $CON_DB" '$1 ~ /^cpu[0-9]+$/ && index(ok, " " $1 " ") { split($7, c, "/"); print c[1], $1 }' | sort -rn | awk 'NR==1 {print $2}')
  echo "nodes with the complete database: $CON_DB-> chosen ${SOL_HOST:-none}"
  [ -n "$SOL_HOST" ] || { echo "no node with the complete database" >&2; exit 4; }
fi
if [[ ${SOL_HOST:-} =~ ^cpu0[1-5]$ ]]; then
  HOST=$SOL_HOST; echo "requested node: $HOST"
  $SSH "bash -lc 'pbsnodes -aSj 2>/dev/null'" 2>/dev/null | awk -v h=$HOST '$1 == h {print "  jobs already on the node: " $3}'
else
HOST=$($SSH "bash -lc 'pbsnodes -aSj 2>/dev/null'" 2>/dev/null | awk '$1 ~ /^cpu[0-9]+$/ && $2 == "free" && $3 == 0 {print $1; exit}')
fi
if [ -n "$HOST" ]; then SEL=":host=$HOST"; echo "free node chosen: $HOST"
else SEL=""; echo "WARNING: no free cpu node, the job will share a node: the timings are less reliable (see the load written in job.log)"; fi
HH=$(printf '%02d:%02d:00' $((MIN / 60)) $((MIN % 60)))
{
  cat <<EOF
#!/bin/bash
#PBS -N sol-$TAG
#PBS -q cpu
#PBS -l select=1:ncpus=$NCPUS:mem=${MEM}gb$SEL
#PBS -l walltime=$HH
#PBS -j oe
#PBS -o $R/pbs.out
export SRC=$R/src BUILD=$R/build NCPUS=$NCPUS
export DAMA_CLUSTER_USER=${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}
export SCRATCH=/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/sol/$TAG/\${PBS_JOBID%%.*}
mkdir -p \$SCRATCH/tmp && export TMPDIR=\$SCRATCH/tmp
export DAMA_EGDB_DIR=/work/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/db_2_8/app
[ -f /scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/db_2_10/.completo ] && export DAMA_EGDB_FULL=/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/db_2_10
J=\${PBS_JOBID%%.*}
export OUT=$R/out/\$J
mkdir -p \$OUT
cd \$SRC
exec > \$OUT/job.log 2>&1
echo "node \$(hostname)  start \$(date)  g++ \$(g++ -dumpfullversion)  node load: \$(cut -d' ' -f1-3 /proc/loadavg)"
# ---- commands of the agent ----
EOF
  cat "$JOB"
  cat <<'EOF'

# ---- end of the commands of the agent ----
echo "end $(date)"
rm -rf "$SCRATCH"
touch $OUT/FINITO
EOF
} | $SSH "cat > $R/job.pbs"
ID=$($SSH "bash -lc 'cd $R && rm -f pbs.out && qsub job.pbs'" 2>/dev/null)
J=${ID%%.*}
[[ $J =~ ^[0-9]+$ ]] || { echo "submission failed: $ID" >&2; exit 4; }
echo "submitted job $ID (sol-$TAG, $NCPUS cores, $MIN min, $MEM GB)"

echo "long job submitted: fetch the results (partial ones too) with scripts/cluster/sol_ritira.sh $TAG $J"
