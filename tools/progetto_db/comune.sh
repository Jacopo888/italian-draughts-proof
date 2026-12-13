# Common part of the probe jobs of tools/progetto_db (docs/DESIGN_DB_9_10_VERIFICATION.md 7).
# Sourced inside scripts/cluster/sol_lungo.sh, where SRC, BUILD, OUT, SCRATCH, NCPUS, DAMA_EGDB_FULL are defined.
set -u
[ -n "${DAMA_EGDB_FULL:-}" ] || { echo "DAMA_EGDB_FULL non definita: serve un nodo con il database 2-10"; exit 1; }
B=$BUILD/pd
cmake -S "$SRC/tools/progetto_db" -B "$B" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/cmake.txt" 2>&1
cmake --build "$B" --target denso -j "$NCPUS" >> "$OUT/cmake.txt" 2>&1 || { tail -40 "$OUT/cmake.txt"; exit 1; }
T=$B/denso
echo "denso $(sha256sum "$T" | cut -c1-64)"
REP=/work/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/scan/campagna/db10
CHIAVI='^(posizioni|senza_mosse|foglie|escluse_presa_al_tratto|escluse_presa_avversaria|escluse_senza_pezzi|escluse_non_coperta|escluse_sconosciuto|escluse_altro|valori_W|valori_B|etichette_non_perde|violazioni|discordanze_normativa) '
# Compares the engine-independent lines of our slice files with the stored scan reports (2-8 pieces, full database).
confronta() {
  local n=0 d=0 f r
  for f in "$1"/nostro_*.txt; do
    r=$REP/fetta_${f##*/nostro_}
    [ -f "$r" ] || continue
    n=$((n + 1))
    if ! diff <(grep -E "$CHIAVI" "$r") "$f" > /dev/null; then
      d=$((d + 1)); echo "DIVERSO $f"; diff <(grep -E "$CHIAVI" "$r") "$f" | head -6
    fi
  done
  echo "rapporti confrontati $n diversi $d"
}
# Totals of a denso.tsv: slices, positions, table inconsistencies, comparisons with the scan's solver.
totali() {
  awk -F'\t' 'NR > 1 {n++; pos += $4; v += $16 + $17; m += $18; k0 += $19; k2 += $20; eq += $21; und += $22; c += $23; cd += $24; cs += $25;
       a += $27; b += $28; d += $29}
     END {printf "fette %d posizioni %.0f violazioni %d discordanze %d k0 %d k2 %d eq %d indefiniti %d confrontate %d diverse %d saltate %d sec_A %.0f sec_B %.0f sec_D %.0f\n",
          n, pos, v, m, k0, k2, eq, und, c, cd, cs, a, b, d}' "$1"
}
