# Round 3, job 1 (label solver3): freeze the baseline (git HEAD, archived locally
# into solver/cluster_jobs/base_head.tar), build checker, baseline and candidate
# binaries; mechanical proof of Task 1; single-process A/B; exploration runs
# for the realistic set. Builds live in $SCRATCH; only binaries go to $BUILD/bin.
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
echo "== macchina"
nproc; taskset -pc $$; lscpu | grep -E "Model name|Socket|Core|Thread|NUMA node|L3" || true
cat /sys/kernel/mm/transparent_hugepage/enabled /sys/kernel/mm/transparent_hugepage/defrag || true
free -g; df -h "$SCRATCH" | tail -1; which taskset

# ---- 1. frozen baseline sources (never overwritten)
if [ ! -f "$BUILD/base_head.tar" ]; then cp solver/cluster_jobs/base_head.tar "$BUILD/base_head.tar"; fi
sha256sum "$BUILD/base_head.tar" | tee "$OUT/base_head.sha256"
B="$SCRATCH/base-src"; mkdir -p "$B"; tar -xf "$BUILD/base_head.tar" -C "$B"
C="$SCRATCH/cand-src"; mkdir -p "$C"; cp -r solver core egdb egdb_raw "$C/"; mkdir -p "$C/docs"; cp docs/REGOLE.md "$C/docs/"
cmp "$B/docs/REGOLE.md" "$C/docs/REGOLE.md"
tar --exclude=base_head.tar -cf "$OUT/solver-candidate.tar" solver

# ---- 2. checker from the frozen sources
cmake -S "$B/verify" -B "$SCRATCH/b-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/verify_cmake.log"
cmake --build "$SCRATCH/b-verify" --target dama_verify > "$OUT/verify_build.log" 2>&1
cp "$SCRATCH/b-verify/dama_verify" "$BUILD/bin/dama_verify"
V="$BUILD/bin/dama_verify"

# ---- 3. builds: name root arch [cmake -D options]
build() {
  local name=$1 root=$2 arch=$3; shift 3
  local b="$SCRATCH/b-$name"
  cmake -S "$root/solver" -B "$b" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" "$@" > /dev/null
  if [ "$arch" = portabile ]; then VERIFY_EXE="$V" sh "$root/solver/tools/build_ottimizzato.sh" "$b" portabile
  else VERIFY_EXE="$V" sh "$root/solver/tools/build_ottimizzato.sh" "$b" cascadelake lto pgo; fi > "$OUT/build_$name.log" 2>&1
  cp "$b/dama_solver" "$BUILD/bin/$name"
  echo "costruito $name: $(sha256sum "$BUILD/bin/$name" | cut -c1-16)"
}
build base-port "$B" portabile
build base-opt "$B" cascadelake
build cand-port "$C" portabile
build cand-opt "$C" cascadelake
build zob-port "$C" portabile -DSOLVER_HASH_INCREMENTALE=ON || echo "FALLITO zob-port"
build zob-opt "$C" cascadelake -DSOLVER_HASH_INCREMENTALE=ON || echo "FALLITO zob-opt"
build righe-opt "$C" cascadelake -DSOLVER_TT_RIGHE=ON || echo "FALLITO righe-opt"
build compatta-opt "$C" cascadelake -DSOLVER_TT_COMPATTA=ON || echo "FALLITO compatta-opt"
build controllo-opt "$C" cascadelake -DSOLVER_TT_CONTROL=ON || echo "FALLITO controllo-opt"

# ---- 4. mechanical proof of Task 1 (and the generator check)
for n in cand-port cand-opt zob-port; do
  "$BUILD/bin/$n" selftest egdb_raw/tests/data/vectors.tsv | tail -1 | sed "s/^/$n /"
  "$BUILD/bin/$n" confronta-figli 10000000 20261113 | sed "s/^/$n /"
done
set +e
for n in cand-port cand-opt; do
  python3 -I -B solver/tests/test_contatori_benchmark.py --solver "$BUILD/bin/$n" --verify "$V" --root "$SRC" > "$OUT/contatori_$n.txt" 2>&1
  echo "contatori_benchmark $n rc=$?"; tail -4 "$OUT/contatori_$n.txt"
done
set -e

# ---- 5. single-process A/B, pure speed (counters must be identical)
cd "$SCRATCH"
set +e
python3 -I -B "$SRC/solver/tests/benchmark_ab.py" --base "$BUILD/bin/base-opt" --nuovo "$BUILD/bin/cand-opt" --ripetizioni 5 --tsv "$OUT/ab_small_opt.tsv" > "$OUT/ab_small_opt.txt" 2>&1; echo "ab small opt rc=$?"
python3 -I -B "$SRC/solver/tests/benchmark_ab.py" --base "$BUILD/bin/base-opt" --nuovo "$BUILD/bin/cand-opt" --lista "$SRC/solver/tests/benchmark_campagna.txt" --ripetizioni 3 --tsv "$OUT/ab_campaign_opt.tsv" > "$OUT/ab_campaign_opt.txt" 2>&1; echo "ab campaign opt rc=$?"
python3 -I -B "$SRC/solver/tests/benchmark_ab.py" --base "$BUILD/bin/base-port" --nuovo "$BUILD/bin/cand-port" --ripetizioni 3 --tsv "$OUT/ab_small_port.tsv" > "$OUT/ab_small_port.txt" 2>&1; echo "ab small port rc=$?"
set -e
tail -n 2 "$OUT"/ab_*.txt
cd "$SRC"

# ---- 6. exploration for the realistic set (28 pinned processes; not a measurement)
set +e
python3 -I -B solver/tests/benchmark_realistico_3.py --lista solver/cluster_jobs/r3_esplorazione.txt --verify "$V" \
  --variante "cand=$BUILD/bin/cand-opt" --paralleli "$NCPUS" --ripetizioni 1 --json "$OUT/esplorazione.json" --tmp "$SCRATCH" > "$OUT/esplorazione.log" 2>&1
echo "esplorazione rc=$?"
set -e
python3 -I -B solver/tests/benchmark_realistico_3.py --riassunto "$OUT/esplorazione.json" > "$OUT/esplorazione.tsv" || true
cat "$OUT/esplorazione.tsv" | cut -f1-6,13-16 | head -120
ls -la "$BUILD/bin"; du -sh "$BUILD"
