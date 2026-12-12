set -euo pipefail
export HOME="$BUILD/home"
tar -cf "$OUT/solver-source.tar" solver
mkdir -p "$BUILD/compact-src"
cp -a "$SRC"/{solver,core,egdb_raw,egdb,docs,ref,corpus} "$BUILD/compact-src/"
for kind in record compact; do
  if [ "$kind" = compact ]; then compact=ON; else compact=OFF; fi
  cmake -S "$BUILD/compact-src/solver" -B "$BUILD/$kind" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSOLVER_TT_COMPATTA=$compact -DVERIFY_EXE="$BUILD/verify/dama_verify"
  cmake --build "$BUILD/$kind" -j "$NCPUS"
  "$BUILD/$kind/dama_solver" selftest
  python3 -I -B solver/tests/test_contatori_benchmark.py --solver "$BUILD/$kind/dama_solver" --verify "$BUILD/verify/dama_verify" --root "$SRC" > "$OUT/contatori_$kind.txt" 2>&1
done
python3 -I -B solver/tests/benchmark_ab.py --base "$BUILD/record/dama_solver" --nuovo "$BUILD/compact/dama_solver" --ripetizioni 5 --tsv "$OUT/ab.tsv"
python3 -I -B solver/tests/benchmark_ab.py --base "$BUILD/record/dama_solver" --nuovo "$BUILD/compact/dama_solver" --lista solver/tests/benchmark_campagna.txt --ripetizioni 3 --tsv "$OUT/campaign.tsv"
for kind in record compact; do
  printf '#!/bin/sh\ncmd=$1; shift\nexec "%s/%s/dama_solver" "$cmd" --batch-db no "$@"\n' "$BUILD" "$kind" > "$BUILD/$kind-scalar"
  chmod +x "$BUILD/$kind-scalar"
  python3 -I -B solver/tests/benchmark_ab.py --base "$BUILD/$kind-scalar" --nuovo "$BUILD/$kind/dama_solver" --ripetizioni 3 --tsv "$OUT/batch_$kind.tsv"
done
printf '#!/bin/sh\ncmd=$1; shift\nexec "%s/compact/dama_solver" "$cmd" --invecchiamento-tt si "$@"\n' "$BUILD" > "$BUILD/aged"
chmod +x "$BUILD/aged"
python3 -I -B solver/tests/test_grafi.py --solver "$BUILD/aged" --verify "$BUILD/verify/dama_verify" --root "$SRC" --insieme obbligatori > "$OUT/grafi_aging.txt" 2>&1
python3 -I -B solver/tests/benchmark_varianti.py --variante "default=$BUILD/compact/dama_solver" --variante "aging=$BUILD/aged" --lista solver/tests/benchmark_campagna.txt --verify "$BUILD/verify/dama_verify" --ripetizioni 3 --json "$OUT/aging.json" > "$OUT/aging.txt"
for first in 1000 10000; do
  printf '#!/bin/sh\ncmd=$1; shift\nexec "%s/compact/dama_solver" "$cmd" --chiusura-periodica %s "$@"\n' "$BUILD" "$first" > "$BUILD/periodic$first"
  chmod +x "$BUILD/periodic$first"
done
python3 -I -B solver/tests/benchmark_varianti.py --variante "default=$BUILD/compact/dama_solver" --variante "periodic1000=$BUILD/periodic1000" --variante "periodic10000=$BUILD/periodic10000" --lista solver/tests/benchmark_posizioni.txt --verify "$BUILD/verify/dama_verify" --ripetizioni 3 --json "$OUT/periodic.json" > "$OUT/periodic.txt"
python3 -I -B solver/tests/test_grafi.py --solver "$BUILD/periodic1000" --verify "$BUILD/verify/dama_verify" --root "$SRC" --insieme obbligatori > "$OUT/grafi_periodic.txt" 2>&1
objdump -d -C "$BUILD/compact/dama_solver" > "$OUT/compact.asm"
