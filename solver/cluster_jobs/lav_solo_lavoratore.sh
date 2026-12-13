#!/bin/sh
# lav_solo_lavoratore.sh <tree>: in <tree> (HEAD c2236c1 from lavoratore_base.tar with the
# working copy's solver/ copied over it) keep only the changes of docs/worklog/WORKER_PER_JOB_COST.md:
# the database-opening work of another agent (--indice-db, docs/worklog/DATABASE_OPENING.md) is in
# the same working copy and needs its egdb/ changes, so its lines are taken out here.
set -e
T=$1
H=$(mktemp -d)
tar -xf "$T/solver/cluster_jobs/lavoratore_base.tar" -C "$H" solver/src/instance.hpp solver/src/instance_dama.cpp 2>/dev/null ||
  tar -xf "$(dirname "$0")/lavoratore_base.tar" -C "$H" solver/src/instance.hpp solver/src/instance_dama.cpp
cp "$H/solver/src/instance.hpp" "$H/solver/src/instance_dama.cpp" "$T/solver/src/"
rm -rf "$H"
sed -i '/a.has("--indice-db")/d; s/, "--indice-db"}/}/; s/ \[--indice-db f\]//' "$T/solver/src/main.cpp"
if grep -n "indice-db\|index_image" "$T/solver/src"/*.cpp "$T/solver/src"/*.hpp; then
  echo "lav_solo_lavoratore: restano modifiche dell'apertura del database" >&2
  exit 1
fi
