# Audit 3 follow-up job (scripts/cluster/sol_lungo.sh audit3 28 120 150 tools/audit/3/job_exh.sh egdb_raw tools):
# exhaustive comparison of the scan's reader (egdb_raw 0cc0683) and the checker's (current egdb_raw) on every
# stored value of every 2-8-piece slice (exh.cpp). Restartable: the item lines accumulate in $RES/exh_items.txt
# (outside the job's OUT), each run does the items not yet done; run again until "items left 0".
set -u
H=$(hostname -s)
RES=/work/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/sol/audit3/results
mkdir -p $RES
echo "db: ${DAMA_EGDB_FULL:-none}"; [ -n "${DAMA_EGDB_FULL:-}" ] || exit 1
mkdir -p $SCRATCH/old && tar -xzf tools/audit/3/egdb_raw_0cc0683.tar.gz -C $SCRATCH/old
cmake -S tools/audit/3 -B $BUILD/a3x -DCMAKE_BUILD_TYPE=Release -DA3_OLD_EGDB=$SCRATCH/old/old_0cc0683/egdb_raw >/dev/null && make -C $BUILD/a3x -j $NCPUS exh >/dev/null; echo "build rc=$?"
sha256sum $BUILD/a3x/exh tools/audit/3/exh.cpp tools/audit/3/old_wrap.cpp
date; $BUILD/a3x/exh "$DAMA_EGDB_FULL" $NCPUS $RES/exh_items.txt ${A3_BUDGET:-4200} > $OUT/exh_$H.log 2>&1; echo "exh rc=$? (10 = items left)"
tail -2 $OUT/exh_$H.log
echo "items done $(grep -c ^item $RES/exh_items.txt), mismatch lines $(grep -c ^MISMATCH $RES/exh_items.txt)"
cp $RES/exh_items.txt $OUT/
date
