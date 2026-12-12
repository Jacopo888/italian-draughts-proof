# Chain profile, job 3 (label catena): mini-pilot after the fixes (fork server,
# checks in the pool, children only for nodes of G) on the large targets
# (minipilota_grandi.txt), on the granularity set (minipilota_granularita.txt) and,
# with a 256 MiB table instead of 4 GiB, on m1 and m3 of the base set.
# Binaries of job 2 in $BUILD/bin. Run with SOL_FULLDB=1.
set -euo pipefail
export HOME="$SCRATCH/home"; mkdir -p "$HOME"
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL: lanciare con SOL_FULLDB=1}
X="$BUILD/bin"; S="$X/catena-solver-sv"; V="$X/catena-verify"; E="$X/catena-egdb_tool"
sha256sum "$S" "$V" "$E" | tee "$OUT/binari.sha256"
MP=(python3 -I -B manager/bench/minipilota.py --solver "$S" --verify "$V" --egdb-tool "$E" --db "$FULL"
    --processi "$NCPUS" --mib-tabella 4096 --tmp "$SCRATCH/mp" --esegui-opzioni "--esecutore servizio" --etichetta dopo)
for l in grandi granularita; do
  echo "== minipilota $l $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
  "${MP[@]}" --lista manager/bench/minipilota_$l.txt --uscita "$OUT/mp_$l" > "$OUT/mp_$l.log" 2>&1 || echo "minipilota $l rc=$?"
  tail -12 "$OUT/mp_$l.log"
done
echo "== minipilota base m1,m3 con tabella da 256 MiB $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
"${MP[@]}" --lista manager/bench/minipilota.txt --solo m1,m3 --mib-tabella 256 --etichetta dopo_t256   --uscita "$OUT/mp_t256" > "$OUT/mp_t256.log" 2>&1 || echo "minipilota t256 rc=$?"
tail -4 "$OUT/mp_t256.log"
echo "== minipilota base m1,m2 con --anticipa si $(date) carico $(cut -d' ' -f1-3 /proc/loadavg)"
"${MP[@]}" --lista manager/bench/minipilota.txt --solo m1,m2 --esegui-opzioni "--esecutore servizio --anticipa si" --etichetta dopo_anticipa --uscita "$OUT/mp_anticipa" > "$OUT/mp_anticipa.log" 2>&1 || echo "minipilota anticipa rc=$?"
tail -4 "$OUT/mp_anticipa.log"
echo "carico: $(cut -d' ' -f1-3 /proc/loadavg)"
pgrep -fa "dama_solver|dama_verify" || echo "nessun processo rimasto"
du -sh "$OUT"
