# Recreate an uninstrumented baseline if the binaries of 36815 are absent.
# Frozen cc3af7d0a78f36997673d903d6bb750b0745ceba, source archive only.
# cpu04, 4 CPU, 5 min, 8 GiB. Does not replace an existing measured binary.
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$SCRATCH/base" "$BUILD/bin"
tar -xf solver/cluster_jobs/costo_base.tar -C "$SCRATCH/base"
cmake -S "$SCRATCH/base/solver" -B "$SCRATCH/b" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/build.log" 2>&1
cmake --build "$SCRATCH/b" --target dama_solver >> "$OUT/build.log" 2>&1
if grep -n 'warning:' "$OUT/build.log"; then exit 1; fi
if [ ! -x "$BUILD/bin/costo-base-rel" ]; then cp "$SCRATCH/b/dama_solver" "$BUILD/bin/costo-base-rel"; fi
sha256sum "$BUILD/bin/costo-base-rel" "$SCRATCH/b/dama_solver" > "$OUT/binari.sha256"
echo 'COSTO BASE COMPLETATA'
