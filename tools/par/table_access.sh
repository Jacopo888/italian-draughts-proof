#!/bin/bash
# One socket, production Release build. The same-path reference build is for the legacy hash only.
set -euo pipefail
: "${DAMA_EGDB_FULL:?full database required}"
[[ $NCPUS == 28 ]]
ref="$SRC/tools/par/_privati/access-reference.tar"
stage="$BUILD/access-src"
mkdir -p "$SCRATCH/reference" "$stage/solver"
tar -xf "$ref" -C "$SCRATCH/reference"
cp -R "$SCRATCH/reference/solver/." "$stage/solver/"
for project in core docs egdb egdb_raw; do ln -sfnT "$SRC/$project" "$stage/$project"; done
b="$BUILD/access-build"
cmake -S "$stage/solver" -B "$b" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
cmake --build "$b" -j14 --target dama_solver >> "$OUT/build.log" 2>&1
sha256sum "$b/dama_solver" > "$OUT/legacy.sha256"
cp -R "$SRC/solver/." "$stage/solver/"
cmake --build "$b" -j14 --target dama_solver dama_solver_par >> "$OUT/build.log" 2>&1
sha256sum -c "$OUT/legacy.sha256"
cmake -S "$SRC/verify" -B "$BUILD/verify" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
cmake --build "$BUILD/verify" -j14 --target dama_verify >> "$OUT/build.log" 2>&1
python3 -IB tools/par/table_access.py "$b/dama_solver_par" "$BUILD/verify/dama_verify"
