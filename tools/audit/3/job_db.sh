# Audit 3 cluster job (scripts/cluster/sol_lungo.sh ... tools/audit/3/job_db.sh egdb_raw tools).
# On the node's own copy of the full database ($DAMA_EGDB_FULL):
#  (1) egdb_tool verifica: CRC-32 of every file against the DLL table + full decode;
#  (2) SHA-256 of every file (to compare the copies of different nodes);
#  (3) diff_fast: FastReader (reader of the scan's fast engine) against Database::lookup (reader of the checker),
#      random positions of every 2-8 slice, flat and checkpoint paths, with the current egdb_raw and with the
#      egdb_raw of commit 0cc0683 (sources of the scan executable a59287d4); per-slice digests compared across builds;
#  (4) retro: independent retrograde of all positions with <= 4 pieces against Database::lookup.
set -u
H=$(hostname -s)
S=${A3_SAMPLES:-3000000}
echo "db: ${DAMA_EGDB_FULL:-none}"; [ -n "${DAMA_EGDB_FULL:-}" ] || exit 1
ls -la --time-style=full-iso "$DAMA_EGDB_FULL" | head -4
mkdir -p $SCRATCH/old && tar -xzf tools/audit/3/egdb_raw_0cc0683.tar.gz -C $SCRATCH/old
cmake -S egdb_raw -B $BUILD/egdb -DCMAKE_BUILD_TYPE=Release >/dev/null && make -C $BUILD/egdb -j $NCPUS egdb_tool >/dev/null; echo "egdb_tool rc=$?"
cmake -S tools/audit/3 -B $BUILD/a3 -DCMAKE_BUILD_TYPE=Release -DA3_OLD_EGDB=$SCRATCH/old/old_0cc0683/egdb_raw >/dev/null && make -C $BUILD/a3 -j $NCPUS diff_fast diff_fast_old retro >/dev/null; echo "a3 build rc=$?"
sha256sum $BUILD/egdb/egdb_tool $BUILD/a3/diff_fast $BUILD/a3/diff_fast_old $BUILD/a3/retro
date; /usr/bin/time -v $BUILD/egdb/egdb_tool verifica "$DAMA_EGDB_FULL" > $OUT/verifica_$H.txt 2> $OUT/verifica_$H.err; echo "verifica rc=$?"; tail -4 $OUT/verifica_$H.txt
date; (cd "$DAMA_EGDB_FULL" && ls db* | xargs -P 16 -n 4 sha256sum | sort -k2) > $OUT/sha256_$H.txt; echo "sha256 files $(wc -l < $OUT/sha256_$H.txt)"
date; $BUILD/a3/retro "$DAMA_EGDB_FULL" 4 > $OUT/retro4_$H.txt 2>&1; echo "retro rc=$?"; tail -4 $OUT/retro4_$H.txt
date; $BUILD/a3/diff_fast "$DAMA_EGDB_FULL" $S $NCPUS > $OUT/diff_fast_$H.txt 2>&1; echo "diff_fast rc=$?"; tail -1 $OUT/diff_fast_$H.txt
date; $BUILD/a3/diff_fast_old "$DAMA_EGDB_FULL" $S $NCPUS > $OUT/diff_fast_old_$H.txt 2>&1; echo "diff_fast_old rc=$?"; tail -1 $OUT/diff_fast_old_$H.txt
# old FastReader digest per slice/path must equal the current lookup digest (same samples: fixed seeds, same threads)
paste <(grep ^slice $OUT/diff_fast_$H.txt | awk '{print $1,$2,$5,$7,$9,$(NF-2)}') <(grep ^slice $OUT/diff_fast_old_$H.txt | awk '{print $(NF)}') | awk '$6!=$7{d++} END{print "old fast vs current lookup: lines " NR ", digest differences " d+0}'
date
