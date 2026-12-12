#!/usr/bin/env bash
# Audit 4 (catena): the independent re-check of tools/audit/4/catena.py on one final closure, read-only.
# The closures are on the nodes' local disks (not visible from other compute nodes), so one job per node:
#   SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_lungo.sh audit4 2 60 8 tools/audit/4/job_catena.sh ref   (White)
#   SOL_FULLDB=1 SOL_HOST=cpu05 scripts/cluster/sol_lungo.sh audit4 2 60 8 tools/audit/4/job_catena.sh ref   (Black)
# Only root folders can be uploaded by the wrapper, so catena.py is copied first to /work/<user>/dama/sol/audit4/:
#   ssh <cluster> 'mkdir -p /work/<user>/dama/sol/audit4' && scp tools/audit/4/catena.py <cluster>:/work/<user>/dama/sol/audit4/
set -uo pipefail
PY=/work/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/sol/audit4/catena.py
[ -f "$PY" ] || { echo "manca $PY"; exit 2; }
sha256sum "$PY" "$SRC"/ref/*.py > "$OUT/sorgenti.sha256"
case "$(hostname -s)" in
  cpu03) X=W; F=/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagna2/finale
         P=ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139 ;;
  cpu05) X=B; F=/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagnaB/finale
         P=b5f14a941acc266ece2fdcd582c773cce293e630c2b33e43ade2e5f4056e0234 ;;
  *) echo "nodo sbagliato"; exit 2 ;;
esac
echo "== $X"
/usr/bin/time -v -o "$OUT/$X.time" python3 -I -B "$PY" "$SRC/ref" "$X" "$F" "$P" 25 > "$OUT/$X.txt" 2>&1
echo "rc $?"
cut -c1-600 "$OUT/$X.txt"
grep -h -E "Elapsed|Maximum resident" "$OUT/$X.time"
