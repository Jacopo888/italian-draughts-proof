#!/bin/bash
set -euo pipefail
export HOME="$SCRATCH/home"
mkdir -p "$HOME" "$BUILD/bin"
# For reproduction after the review, archive the original commit first (see
# REVISIONE_LAVORATORE.md). In job 36657 the working tree itself was original.
H="$SRC"
if [ -f solver/cluster_jobs/lav2_base.tar ]; then
  H="$SCRATCH/original"
  mkdir -p "$H"
  tar -xf solver/cluster_jobs/lav2_base.tar -C "$H"
fi
cmake -S "$H/verify" -B "$SCRATCH/verify" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/build_verify.log" 2>&1
cmake --build "$SCRATCH/verify" --target dama_verify -j "$NCPUS" >> "$OUT/build_verify.log" 2>&1
cp "$SCRATCH/verify/dama_verify" "$BUILD/bin/lav2-verify"
cmake -S "$H/solver" -B "$SCRATCH/solver" -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DVERIFY_EXE="$BUILD/bin/lav2-verify" > "$OUT/build_base.log" 2>&1
cmake --build "$SCRATCH/solver" -j "$NCPUS" >> "$OUT/build_base.log" 2>&1
cp "$SCRATCH/solver/dama_solver" "$BUILD/bin/lav2-base"
tar -cf "$BUILD/lav2-base-solver.tar" -C "$H" solver
sha256sum "$BUILD/bin/lav2-base" "$BUILD/bin/lav2-verify" > "$OUT/base.sha256"
"$BUILD/bin/lav2-base" selftest "$H/egdb_raw/tests/data/vectors.tsv" | tail -1
export DAMA_CONTINUA_SOLO_BORDI=1 DAMA_SOLVER_PROCESSI=1
python3 -I -B solver/tests/test_continuazione.py --solver "$BUILD/bin/lav2-base" \
  --verify "$BUILD/bin/lav2-verify" --root "$SRC" > "$OUT/bordi_base.log" 2>&1 || true
cat "$OUT/bordi_base.log"
