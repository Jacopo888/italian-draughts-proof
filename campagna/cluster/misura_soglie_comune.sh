# docs/CAMPAIGN.md 28: common body of misura_soglie_a.sh / _b.sh (sourced; FASI set by the caller).
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
: "${DAMA_EGDB_FULL:?serve il database completo}"
{
  cmake -S "$SRC/verify" -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release
  cmake --build "$SCRATCH/b-verify" --target dama_verify
  cmake -S "$SRC/solver" -B "$SCRATCH/b-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$SCRATCH/b-verify/dama_verify"
  cmake --build "$SCRATCH/b-solver" --target dama_solver_par
} > "$OUT/build.log" 2>&1
B="$SCRATCH/bin"; mkdir -p "$B"
cp "$SCRATCH/b-verify/dama_verify" "$SCRATCH/b-solver/dama_solver_par" "$B/"
sha256sum "$B"/* > "$OUT/binari.sha256"
which zstd gzip > "$OUT/compressori.txt" 2>&1 || true
ARGS=()
for f in "${FASI[@]}"; do ARGS+=(--fase "$f"); done
python3 -I -B "$SRC/campagna/cluster/misura_soglie.py" --bin "$B" --db "$DAMA_EGDB_FULL" \
  --indice-db "$SCRATCH/indice.img" --out "$OUT" --lavoro "$SCRATCH/lavoro" "${ARGS[@]}"
