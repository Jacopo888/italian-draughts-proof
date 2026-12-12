# Audit 2 cluster job (run through scripts/cluster/sol_lungo.sh, sources: verify egdb_raw docs).
# 1. Rebuild dama_verify from the audited sources exactly as componi_nero.sh does and compare its SHA-256
#    with the digest printed by the two final checks (289fd71a...).
# 2. egdb_tool verifica (CRC + full decode) on THIS node's copy of the 2-10 database, which the final
#    check of this node read (the manifest 98caf23f... binds names, sizes and expected CRCs, not bytes).
# 3. Content hashes of the two principals (read-only).
set -u
cmake -S "$SRC/verify" -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/build.log" 2>&1
cmake --build "$SCRATCH/b-verify" --target dama_verify >> "$OUT/build.log" 2>&1 || { echo "build failed"; exit 3; }
sha256sum "$SCRATCH/b-verify/dama_verify" | tee "$OUT/verificatore.sha256"
"$SCRATCH/b-verify/dama_verify" impronta-regole
cmake -S "$SRC/egdb_raw" -B "$SCRATCH/b-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
cmake --build "$SCRATCH/b-egdb" --target egdb_tool >> "$OUT/build.log" 2>&1 || { echo "egdb build failed"; exit 3; }
echo "database: ${DAMA_EGDB_FULL:-none}"
ls -la "$DAMA_EGDB_FULL" | head -3
/usr/bin/time -v "$SCRATCH/b-egdb/egdb_tool" verifica "$DAMA_EGDB_FULL" > "$OUT/verifica_db.txt" 2> "$OUT/verifica_db.time"
echo "egdb_tool verifica exit $?"
grep -v " OK$" "$OUT/verifica_db.txt" | head -40
for P in /scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagna2/finale/ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139.txt \
         /scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagnaB/finale/b5f14a941acc266ece2fdcd582c773cce293e630c2b33e43ade2e5f4056e0234.txt; do
  [ -f "$P" ] && "$SCRATCH/b-verify/dama_verify" impronta "$P"
done
