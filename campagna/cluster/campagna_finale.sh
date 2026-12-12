# docs/CAMPAGNA.md 5 and 6: the final check (NOT RUN).  ONE job on the archive node (the node whose
# persistent scratch holds every shard's pool: those produced elsewhere copied there first, see
# docs/CAMPAGNA.md 8), sol_lungo.sh, label campagna-fine, 28 cores (1 used), up to 1800 minutes.
#   1. the main state (ledger + skeleton, small: _libro_carico/campagna/<goal>) is copied to the
#      persistent scratch the first time;
#   2. every shard state on this node is merged into it with `unisci --pozzo` (hard links: no space);
#   3. `componi`: the skeleton certificate, the folder with ONLY its closure, the unmodified checker.
set -uo pipefail
FULL=${DAMA_EGDB_FULL:?manca DAMA_EGDB_FULL}
KD=${CAMPAGNA_DIR:?manca CAMPAGNA_DIR (docs/CAMPAGNA.md 8)}
OB=${OBIETTIVO:-W}
X="$BUILD/bin"; V="$X/campagna-verify"
[ -x "$V" ] || { echo "manca $V: prima un lavoro campagna_fase.sh con la stessa etichetta"; exit 2; }
H=$(hostname -s)
M="$KD/$H/principale_$OB"
[ -f "$M/CONFIG.json" ] || { mkdir -p "$KD/$H" && cp -r "_libro_carico/campagna/$OB" "$M.tmp" && mv "$M.tmp" "$M"; }
C=(python3 -I -B campagna/campagna.py)
for f in "$KD/$H"/frammento_*; do
  [ -f "$f/registro.log" ] || continue
  "${C[@]}" unisci "$M" "$f/registro.log" --pozzo "$f/certificati"
done
"${C[@]}" stato "$M" | tee "$OUT/stato_prima.txt"
/usr/bin/time -v "${C[@]}" componi "$M" --verificatore "$V" --db "$FULL" --esporta "$M.finale" \
  > "$OUT/componi.txt" 2> "$OUT/componi.tempo"
echo "componi codice $?"; cat "$OUT/componi.txt"; grep -E "Maximum resident|Elapsed" "$OUT/componi.tempo"
cp "$M/registro.log" "$M/verifica_finale.log" "$OUT/" 2>/dev/null
du -sh "$M.finale"
echo FINITO
