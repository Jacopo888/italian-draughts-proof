# docs/worklog/JOB_CONTINUATION.md, job 3 (label continua): the final code.  Job 1 again
# (build, solver suite with `continuazione` on the 2-10 database, manager suite in seven
# modes), then the mini-pilot of job 2 with chains of factor 2 (cont2).  SOL_FULLDB=1.
bash manager/bench/cluster/continua_01_test.sh
echo "== minipilota cont2 $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
CONFS=cont2 bash manager/bench/cluster/continua_02_minipilota.sh
