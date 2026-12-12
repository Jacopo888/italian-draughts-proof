set -euo pipefail
export HOME="$BUILD/home"
mkdir -p "$BUILD/db-src"
cp -a "$SRC"/{solver,core,egdb_raw,egdb,docs} "$BUILD/db-src/"
cmake -S "$BUILD/db-src/solver" -B "$BUILD/db" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$BUILD/verify/dama_verify"
cmake --build "$BUILD/db" -j "$NCPUS"
"$BUILD/db/dama_solver" selftest
python3 -I -B solver/tests/test_contatori_benchmark.py --solver "$BUILD/db/dama_solver" --verify "$BUILD/verify/dama_verify" --root "$SRC" > "$OUT/contatori.txt" 2>&1
python3 -I -B solver/tests/test_lettori.py --solver "$BUILD/db/dama_solver" --verify "$BUILD/verify/dama_verify" --root "$SRC" > "$OUT/lettori.txt" 2>&1
python3 -I -B solver/tests/benchmark_ab.py --base "$BUILD/index/dama_solver" --nuovo "$BUILD/db/dama_solver" --ripetizioni 5 --tsv "$OUT/ab.tsv"
for variant in scalar incremental; do
  if [ "$variant" = scalar ]; then opt='--batch-db no'; else opt='--stati-incrementali si'; fi
  printf '#!/bin/sh\ncmd=$1; shift\nexec "%s/db/dama_solver" "$cmd" %s "$@"\n' "$BUILD" "$opt" > "$BUILD/$variant"
  chmod +x "$BUILD/$variant"
done
python3 -I -B solver/tests/benchmark_ab.py --base "$BUILD/scalar" --nuovo "$BUILD/db/dama_solver" --ripetizioni 3 --tsv "$OUT/batch.tsv"
python3 -I -B solver/tests/benchmark_varianti.py --variante "default=$BUILD/db/dama_solver" --variante "incremental=$BUILD/incremental" --lista solver/tests/benchmark_posizioni.txt --verify "$BUILD/verify/dama_verify" --ripetizioni 3 --json "$OUT/algorithm.json" > "$OUT/algorithm.txt"
python3 -I -B solver/tests/test_grafi.py --solver "$BUILD/incremental" --verify "$BUILD/verify/dama_verify" --root "$SRC" --insieme obbligatori > "$OUT/incremental_grafi.txt" 2>&1
