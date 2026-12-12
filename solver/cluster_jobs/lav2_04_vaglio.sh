#!/bin/bash
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME"
V="$BUILD/bin/lav2-verify"
cmake -S solver -B "$SCRATCH/build" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > "$OUT/build.log" 2>&1
cmake --build "$SCRATCH/build" --target dama_solver >> "$OUT/build.log" 2>&1
S="$SCRATCH/build/dama_solver"
"$S" selftest egdb_raw/tests/data/vectors.tsv | tee "$OUT/selftest.log"
python3 -I -B solver/tests/test_raccomandate.py --solver "$S" --verify "$V" --root "$SRC" > "$OUT/raccomandate.log" 2>&1
(cd "$SCRATCH/build" && DAMA_SOLVER_PROCESSI=4 DAMA_CONTINUA_ELENCO="$SRC/manager/bench/candidati.txt" \
  DAMA_CONTINUA_DB="$DAMA_EGDB_FULL" ctest -V -R '^continuazione$') > "$OUT/continuazione.log" 2>&1
OPT='--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 --mib-archivio 2048'
P='A00W:W,A02B:B,M00W:W,M02B:B,V01W:W,V03B:B'
PROVE=()
for r in 1 2 3; do
  PROVE+=(--prova "prima$r|1000000|--mib-tabella-max 4096 --espansioni-tabella 4000000|SOLVER=$BUILD/bin/lav2-pre-speed")
  PROVE+=(--prova "dopo$r|1000000|--mib-tabella-max 4096 --espansioni-tabella 4000000|SOLVER=$S")
  PROVE+=(--prova "no_cache$r|1000000|--mib-tabella-max 4096 --espansioni-tabella 4000000|SOLVER=$S,DAMA_SOLVER_CACHE_VALUTAZIONE=0")
done
python3 -I -B solver/tests/banco_lavoratore.py --solver "$S" --db "$DAMA_EGDB_FULL" --lista solver/tests/lab1_insieme.txt \
  --coppie "$P" --opzioni "$OPT" "${PROVE[@]}" --paralleli "$NCPUS" --tmp "$SCRATCH/bench" \
  --tsv "$OUT/vaglio.tsv" --memoria > "$OUT/vaglio.log" 2>&1
tail -16 "$OUT/vaglio.log"
cmake -S solver -B "$SCRATCH/profile" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSOLVER_PROFILE=ON > "$OUT/build_profile.log" 2>&1
cmake --build "$SCRATCH/profile" --target dama_solver >> "$OUT/build_profile.log" 2>&1
while read -r id fen goal rest; do
  case "$id" in A00W|A02B|M00W|M02B|V01W|V03B)
    for spec in prima dopo; do
      exe="$BUILD/bin/lav2-profile-prima"
      [ "$spec" = dopo ] && exe="$SCRATCH/profile/dama_solver"
      "$exe" risolvi --db kingsrow2 "$DAMA_EGDB_FULL" --fen "$fen" --obiettivo "$goal" \
        --max-espansioni 1000000 --espansioni-tabella 4000000 --mib-tabella-max 4096 --mib-archivio 2048 \
        --lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 \
        --uscita "$SCRATCH/p_$id" > "$OUT/${spec}_$id.out" 2> "$OUT/${spec}_$id.log" || [ "$?" = 4 ]
    done
  esac
done < solver/tests/lab1_insieme.txt
grep -nE 'warning:|error:' "$OUT"/build*.log || true
