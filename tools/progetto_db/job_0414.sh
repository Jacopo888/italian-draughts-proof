# Probe 4: the dense prototype on the 9-piece slice 0414 (one black man: men configurations, a promotion
# into 0405, one colour stored) with its closure. Probe 2 ran out of time inside it.
#   SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_lungo.sh progetto-db 28 60 190 tools/progetto_db/job_0414.sh verify egdb_raw docs tools
. "$SRC/tools/progetto_db/comune.sh"
mkdir -p "$OUT/p9"
timeout 3360 "$T" risolvi --db "$DAMA_EGDB_FULL" --uscita "$OUT/p9" --bersagli 0414 --thread "$NCPUS" --db-pezzi 9 --campione 400 2>&1 | awk -F'\t' '$2 >= 8 || NF < 5' | cut -c1-400
echo "uscita ${PIPESTATUS[0]}"
confronta "$OUT/p9"; totali "$OUT/p9/denso.tsv"
(cd "$OUT" && find p9 -type f | sort | xargs sha256sum) > "$OUT/digest.txt"
sha256sum "$OUT/digest.txt"
