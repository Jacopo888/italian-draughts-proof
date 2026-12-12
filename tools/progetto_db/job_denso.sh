# Probe 1: the dense prototype on every slice with 2-6 pieces, on the closure of the 7-piece slice 1312
# and on the kings-only slices up to 0404, against the stored scan reports and the scan's own solver.
#   SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_lungo.sh progetto-db 28 60 190 tools/progetto_db/job_denso.sh verify egdb_raw docs tools
. "$SRC/tools/progetto_db/comune.sh"
echo "== 2-4 pezzi"
mkdir -p "$OUT/p4" "$OUT/p8"
"$T" risolvi --db "$DAMA_EGDB_FULL" --uscita "$OUT/p4" --tutte 4 --thread "$NCPUS" --db-pezzi 8 --campione 2000 2>&1 | tail -3
confronta "$OUT/p4"; totali "$OUT/p4/denso.tsv"
echo "== 2-6 pezzi, 1312 (7), 0404 (8)"
timeout 3000 "$T" risolvi --db "$DAMA_EGDB_FULL" --uscita "$OUT/p8" --tutte 6 --bersagli "${DENSO_BERSAGLI:-1312,0404}" \
  --thread "$NCPUS" --db-pezzi 8 --campione 3000 --scrivi 1122,1312,0412,0404,0303 --lavoro "$SCRATCH" 2>&1
echo "uscita $?"
confronta "$OUT/p8"; totali "$OUT/p8/denso.tsv"
echo "== compressione delle tabelle (2 bit per collocazione e tratto)"
for f in "$SCRATCH"/E_*.bin; do
  [ -f "$f" ] || continue
  echo "$(basename "$f") byte $(stat -c %s "$f") zstd-1 $(zstd -1 -T8 -c "$f" | wc -c) zstd-9 $(zstd -9 -T8 -c "$f" | wc -c) gzip-1 $(gzip -1 -c "$f" | wc -c)"
done
(cd "$OUT" && find p4 p8 -type f | sort | xargs sha256sum) > "$OUT/digest.txt"
sha256sum "$OUT/digest.txt"
