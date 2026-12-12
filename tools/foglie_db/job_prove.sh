# Build and tests of tools/foglie_db only (fake tables; real 2-8 database on /work), on cpu03.
#   SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_lungo.sh foglie-w 4 120 16 tools/foglie_db/job_prove.sh verify egdb_raw docs tools
B=$BUILD/foglie
cmake -S "$SRC/tools/foglie_db" -B "$B" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/cmake.txt" 2>&1
cmake --build "$B" --target foglie_db dama_verify -j "$NCPUS" >> "$OUT/cmake.txt" 2>&1 || { tail -30 "$OUT/cmake.txt"; exit 1; }
grep -i -e warning -e error "$OUT/cmake.txt" | head
echo "foglie_db $(sha256sum "$B/foglie_db" | cut -c1-64)"
timeout 6000 bash "$SRC/tools/foglie_db/prove/prove.sh" "$B" "$DAMA_EGDB_DIR" 2>&1 | tee "$OUT/prove.txt" | tail -60
