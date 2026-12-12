# Lavoro sul cluster per docs/CONFRONTO_SORGENTI_GILBERT.md (punti 4d, 5, 6).
# Lancio, dalla radice della copia di lavoro (Git Bash):
#   SOL_FULLDB=1 SOL_HOST=cpu05 scripts/cluster/sol_job.sh gilbert 4 30 16 tools/confronto_gilbert/job_gilbert.sh core egdb egdb_raw verify ref scripts docs tools
set -u
[ -n "${DAMA_EGDB_FULL:-}" ] || { echo "DAMA_EGDB_FULL non definita: serve il nodo con il database 2-10"; exit 1; }
B=$BUILD/gilbert-confronto
cmake -S "$SRC/tools/confronto_gilbert" -B "$B" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/cmake.txt" 2>&1
cmake --build "$B" -j "$NCPUS" >> "$OUT/cmake.txt" 2>&1 || { tail -30 "$OUT/cmake.txt"; exit 1; }
T=$B/confronto_gilbert
D=$SRC/tools/confronto_gilbert

echo "== indici (casi a mano)"
"$T" indici | tee "$OUT/indici.txt"

echo "== vettori di egdb_example.c sul database 2-10 ($DAMA_EGDB_FULL)"
"$T" vettori "$D/_dati/vettori_gilbert.tsv" "$DAMA_EGDB_FULL" > "$OUT/vettori.txt"; echo "uscita $?"
grep -v $'\t' "$OUT/vettori.txt"
grep -c "UGUALE$" "$OUT/vettori.txt"
grep "DIVERSO$" "$OUT/vettori.txt" | head -20

echo "== .idx1 letti con la grammatica di Gilbert"
python3 -I "$D/analizza_idx1.py" "$DAMA_EGDB_FULL" "$OUT/colori_idx1.txt" | tee "$OUT/idx1.txt"

echo "== colori memorizzati: egdb_raw (coverage) contro le righe BASE"
"$T" colori "$DAMA_EGDB_FULL" > "$OUT/colori_egdb_raw.txt"
sort "$OUT/colori_egdb_raw.txt" > "$SCRATCH/a.txt"; sort "$OUT/colori_idx1.txt" > "$SCRATCH/b.txt"
echo "righe: egdb_raw $(wc -l < "$SCRATCH/a.txt"), idx1 $(wc -l < "$SCRATCH/b.txt")"
if diff "$SCRATCH/a.txt" "$SCRATCH/b.txt" > "$OUT/colori_diff.txt"; then echo "colori: identici"; else echo "colori: DIVERSI"; head -20 "$OUT/colori_diff.txt"; fi
