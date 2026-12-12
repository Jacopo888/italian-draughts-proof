# Tests of tools/foglie_db, then the walks of job 37713 that hit the cap, again with the same caps, to see what
# they are made of (9 / 10 pieces, kings, nodes by BFS depth, frontier when stopped). On cpu03:
#   SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_lungo.sh foglie-w 28 240 190 tools/foglie_db/job_censurate.sh verify egdb_raw docs tools
B=$BUILD/foglie
cmake -S "$SRC/tools/foglie_db" -B "$B" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/cmake.txt" 2>&1
cmake --build "$B" --target foglie_db dama_verify -j "$NCPUS" >> "$OUT/cmake.txt" 2>&1 || { tail -30 "$OUT/cmake.txt"; exit 1; }
grep -i -e 'warning' -e 'error' "$OUT/cmake.txt" | head
echo "foglie_db $(sha256sum "$B/foglie_db" | cut -c1-64)"
echo "== prove"
timeout 5400 bash "$SRC/tools/foglie_db/prove/prove.sh" "$B" "$DAMA_EGDB_DIR" > "$OUT/prove.txt" 2>&1
echo "uscita $?"
grep -v '^ok ' "$OUT/prove.txt"
grep -c '^ok ' "$OUT/prove.txt"

echo "== cammini censurati di 37713 (al piu' 56 per strato), stessi limiti"
S=/work/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/sol/foglie-w/out/37713/sostegno/sostegno.tsv
for n in 9 10; do
  awk -F'\t' -v n=$n 'NR > 1 && $2 == n && $6 ~ /^censurato/ {print $1}' "$S" | head -56
done > "$SCRATCH/censurate.txt"
wc -l < "$SCRATCH/censurate.txt"
/usr/bin/time -v -o "$OUT/censurate.time" "$B/foglie_db" sostegno --db kingsrow2 "$DAMA_EGDB_FULL" --obiettivo W \
  --posizioni "$SCRATCH/censurate.txt" --uscita "$OUT/censurate" --lavoro "$SCRATCH/sost" --soglia 8 --thread "$NCPUS" \
  --max-nodi 1000000 --secondi 900 2> "$OUT/censurate.log"
echo "uscita $?"
grep -v '^eseguibile' "$OUT/censurate/sostegno.txt"
grep -e 'Elapsed' -e 'Maximum resident' "$OUT/censurate.time"
(cd "$OUT" && find censurate -type f | sort | xargs sha256sum; sha256sum prove.txt) > "$OUT/digest.txt"
sha256sum "$OUT/digest.txt"
