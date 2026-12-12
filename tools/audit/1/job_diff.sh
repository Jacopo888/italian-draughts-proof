#!/bin/bash
# Cluster job of auditor 1 (run through scripts/cluster/sol_lungo.sh audit1 28 110 8 tools/audit/1/job_diff.sh tools core verify)
# Builds the differential harness and runs it on NCPUS-2 processes, plus the independent perft to depth 13.
set -u
B=$SCRATCH/b
bash "$SRC/tools/audit/1/build.sh" "$SRC" "$B" -march=native > "$OUT/build.log" 2>&1 || { echo build failed; cat "$OUT/build.log"; exit 1; }
grep -o -m1 bmi2 /proc/cpuinfo
START="W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12"
( timeout 100m "$B/indip" perft "$START" 13 > "$OUT/perft13.txt" 2>&1 ) &
N=$((NCPUS - 2))
MODES=(all all all all rand dense kings exotic walk caps caps kings)
for i in $(seq 1 $N); do
  v=pext; [ $((i % 2)) -eq 0 ] && v=nopext
  m=${MODES[$(( (i - 1) % ${#MODES[@]} ))]}
  ( timeout 100m "$B/diff_$v" $((1000 + i)) 4000000 $m > "$OUT/diff_${i}_${v}_${m}.txt" 2>&1; echo "exit $?" >> "$OUT/diff_${i}_${v}_${m}.txt" ) &
done
wait
cat "$OUT"/diff_*.txt | grep -E "SUMMARY|RULE-LEVELS|DISAGREE|exit" | sort | uniq -c | sort -rn | head -80
cat "$OUT/perft13.txt"
