#!/usr/bin/env bash
# docs/CAMPAIGN.md 19: three fallback rules (S-libro, S-assaggio, V) on the same nodes. ONE bounded
# measurement job, NOT the campaign. Material: _libro_carico/regole (cases) and _libro_carico/libro
# (book copy for the reconstructor, numpy is on the nodes), both git-ignored.
# SOL_FULLDB=1 SOL_HOST=<empty node> scripts/cluster/sol_lungo.sh regole 28 1800 190 campagna/cluster/regole_misura.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME"
: "${DAMA_EGDB_FULL:?serve il database completo}"
T0=$(date +%s)
MINUTI_LAVORO=${MINUTI_LAVORO:-1800}
C="$SRC/_libro_carico/regole/casi.json"
L="$SRC/_libro_carico/libro"
[ -f "$C" ] && [ -f "$L/grafo_compatto.npz" ] || { echo "mancano i casi o il libro"; exit 2; }
python3 -c "import numpy" || { echo "numpy assente sul nodo"; exit 2; }
K="$SCRATCH/regole"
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
sha256sum "$BUILD/bin/"* "$C" "$SRC"/_libro_carico/regole/*/inizio.txt "$L"/* > "$OUT/binari_ingressi.sha256"
# Declared before the run (docs/CAMPAIGN.md 19.2): threshold 30 min, per rule and case 50 000
# core-seconds and 60 wall minutes, shared base up to 45 minutes.
python3 -I -B "$SRC/campagna/cluster/regole_misura.py" --casi "$C" --lavoro "$K" --out "$OUT" \
  --bin "$BUILD/bin" --db "$DAMA_EGDB_FULL" --libro "$L" --soglia 30 --budget 50000 --minuti 60 \
  --minuti-base 45 --fine $((T0 + (MINUTI_LAVORO - 10) * 60))
