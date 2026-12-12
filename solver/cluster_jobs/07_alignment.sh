set -euo pipefail
export HOME="$BUILD/home"
tar -cf "$OUT/solver-source.tar" solver
mkdir -p "$BUILD/alignment-src"
cp -a "$SRC"/{solver,core,egdb_raw,egdb,docs,ref,corpus} "$BUILD/alignment-src/"
for kind in unaligned aligned; do
  if [ "$kind" = aligned ]; then alignment=ON; else alignment=OFF; fi
  cmake -S "$BUILD/alignment-src/solver" -B "$BUILD/$kind" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSOLVER_MAP_ALLINEATA=$alignment -DSOLVER_TT_COMPATTA=OFF -DVERIFY_EXE="$BUILD/verify/dama_verify"
  cmake --build "$BUILD/$kind" -j "$NCPUS"
  "$BUILD/$kind/dama_solver" selftest
  python3 -I -B solver/tests/test_contatori_benchmark.py --solver "$BUILD/$kind/dama_solver" --verify "$BUILD/verify/dama_verify" --root "$SRC" > "$OUT/contatori_$kind.txt" 2>&1
done
python3 -I -B solver/tests/benchmark_ab.py --base "$BUILD/unaligned/dama_solver" --nuovo "$BUILD/aligned/dama_solver" --ripetizioni 5 --tsv "$OUT/ab.tsv"
python3 -I -B solver/tests/benchmark_ab.py --base "$BUILD/unaligned/dama_solver" --nuovo "$BUILD/aligned/dama_solver" --lista solver/tests/benchmark_campagna.txt --ripetizioni 3 --tsv "$OUT/campaign.tsv"
