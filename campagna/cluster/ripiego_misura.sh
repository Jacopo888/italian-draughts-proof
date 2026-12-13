#!/usr/bin/env bash
# docs/CAMPAIGN.md 16.6: the small fallback measurement (ten fans of the threshold rule). ONE bounded
# measurement job, NOT the campaign. Material: _libro_carico/ripiego_misura (book-derived, git-ignored).
# SOL_FULLDB=1 SOL_HOST=cpu04 scripts/cluster/sol_lungo.sh ripiego 28 720 190 campagna/cluster/ripiego_misura.sh \
#     solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME"
: "${DAMA_EGDB_FULL:?serve il database completo}"
T0=$(date +%s)
MINUTI_LAVORO=${MINUTI_LAVORO:-720}
SOGLIA=${SOGLIA:-15}
E="$SRC/_libro_carico/ripiego_misura/elenco.json"
[ -f "$E" ] || { echo "manca $E"; exit 2; }
K="$SCRATCH/ripiego"
mkdir -p "$K" "$BUILD/bin"
trap 'rm -rf -- "$K"' EXIT
{
  cmake -S "$SRC/verify" -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release
  cmake --build "$SCRATCH/b-verify" --target dama_verify
  cmake -S "$SRC/egdb_raw" -B "$SCRATCH/b-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release
  cmake --build "$SCRATCH/b-egdb" --target egdb_tool
  cmake -S "$SRC/solver" -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$SCRATCH/b-verify/dama_verify"
  cmake --build "$SCRATCH/b-solver" --target dama_solver
} > "$OUT/build.log" 2>&1
cp "$SCRATCH/b-verify/dama_verify" "$SCRATCH/b-egdb/egdb_tool" "$SCRATCH/b-solver/dama_solver" "$BUILD/bin/"
sha256sum "$BUILD/bin/"* "$E" "$SRC"/_libro_carico/ripiego_misura/*/sotto.txt > "$OUT/binari_ingressi.sha256"
# 1. docs/CAMPAIGN.md 15.4: the composition with an exit closed by the manager, which 37070 left
#    incomplete (3 sibling exits open after 3 minutes each): target closed again, siblings up to 20 min.
# own label (ripiego): own sources, build, SCRATCH (/scratch_local/<user>/sol/ripiego/<id>) and
# archive: nothing shared with campagna2, even on the same node
export ARCHIVIO="${ARCHIVIO:-/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/ripiego}"
case "$ARCHIVIO" in /scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/ripiego) ;; *) exit 2;; esac
mkdir -p "$OUT/composizione" "$K/composizione"
python3 -I -B "$SRC/campagna/cluster/campagna2_completa.py" --lavoro "$K/composizione" --out "$OUT/composizione" \
  --archivio "$ARCHIVIO/composizione-${PBS_JOBID%%.*}" --bin "$BUILD/bin" --db "$DAMA_EGDB_FULL" \
  --solo-composizione --minuti-sorelle 20 --fine $((T0 + 150 * 60)) || echo "composizione: codice $?"
rm -rf -- "$K/composizione"
# 2. the fallback measurement with the rest of the time
python3 -I -B "$SRC/campagna/cluster/ripiego_misura.py" --elenco "$E" --lavoro "$K" --out "$OUT" \
  --bin "$BUILD/bin" --db "$DAMA_EGDB_FULL" --soglia "$SOGLIA" --processi 24 \
  --fine $((T0 + (MINUTI_LAVORO - 8) * 60))
