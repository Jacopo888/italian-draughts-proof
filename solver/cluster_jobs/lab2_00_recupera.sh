# docs/worklog/LAB_2_LEARNED_ESTIMATES.md: bring back the results of an earlier job of this label
# whose wrapper did not wait for it (the files stay in $OUT/../<id> on the cluster). 1 core.
set -uo pipefail
ID=36730
D="$(dirname "$OUT")/$ID"
ls -la "$D" | head -30
[ -f "$D/FINITO" ] && echo "lavoro $ID finito" || echo "lavoro $ID NON finito"
mkdir -p "$OUT/recuperato_$ID"
cp -r "$D"/. "$OUT/recuperato_$ID"/
du -sh "$OUT"
