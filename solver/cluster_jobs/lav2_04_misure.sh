#!/bin/bash
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
FULL=${DAMA_EGDB_FULL:?}
V="$BUILD/bin/lav2-verify"
cmake -S solver -B "$SCRATCH/after" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > "$OUT/build.log" 2>&1
cmake --build "$SCRATCH/after" --target dama_solver solver_tt_replay >> "$OUT/build.log" 2>&1
S="$SCRATCH/after/dama_solver"
cp "$S" "$BUILD/bin/lav2-after"
"$S" selftest egdb_raw/tests/data/vectors.tsv | tee "$OUT/selftest.log"
python3 -I -B solver/tests/test_raccomandate.py --solver "$S" --verify "$V" --root "$SRC" > "$OUT/raccomandate.log" 2>&1
echo 'mib,operations,huge,report_per_mille,parent_cpu,wall,parent_faults,fork_s,reporter_cpu,reporter_faults,correct' > "$OUT/replay.csv"
for r in 1 2 3; do
  for huge in 0 1; do
    for report in -1 0 1; do
      for mib in 32 96 368; do
        "$SCRATCH/after/solver_tt_replay" "$mib" 2000000 "$huge" "$report" >> "$OUT/replay.csv"
      done
    done
  done
done
python3 -I -B solver/tests/banco_sessioni.py --solver "prima=$BUILD/bin/lav2-pre-speed" --solver "dopo=$S" \
  --db "$FULL" --root "$SRC" --tmp "$SCRATCH/banco" --out "$OUT/sessioni.json" --processi "$NCPUS" --ripetizioni 3 \
  > "$OUT/banco.log" 2>&1
cat "$OUT/banco.log"
cmake -S solver -B "$SCRATCH/profile" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSOLVER_PROFILE=ON > "$OUT/build_profile.log" 2>&1
cmake --build "$SCRATCH/profile" --target dama_solver >> "$OUT/build_profile.log" 2>&1
while read -r id fen goal rest; do
  case "$id" in A00W|A02B|M00W|M02B|V04W|V16B)
    for spec in prima dopo; do
    exe="$BUILD/bin/lav2-profile-prima"
    [ "$spec" = dopo ] && exe="$SCRATCH/profile/dama_solver"
    "$exe" risolvi --db kingsrow2 "$FULL" --fen "$fen" --obiettivo "$goal" \
      --max-espansioni 1000000 --espansioni-tabella 4000000 --mib-tabella-max 4096 --mib-archivio 2048 \
      --lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 \
      --uscita "$SCRATCH/p_$id" > "$OUT/${spec}_$id.out" 2> "$OUT/${spec}_$id.log" || [ "$?" = 4 ]
    done
  esac
done < solver/tests/lab1_insieme.txt
# The two binaries run the same pilot settings, one after the other, in ABBA
# order on the small set, then AB on the difficult 15-minute target.
MP=(python3 -I -B manager/bench/minipilota.py --verify "$V" --egdb-tool "$BUILD/bin/lav2-egdb_tool" --db "$FULL"
    --processi "$NCPUS" --mib-tabella 0 --opzioni-lavoratore "--mib-tabella-max 4096" --tmp "$SCRATCH/mp"
    --compatta --budget-max-fattore 32)
C="--politica pn --finestra 168 --continuazione si --catena 4"
G="--esecutore servizio --istantanea 20000 --memoria-gb 80 --sessioni 400"
for spec in prima1 dopo1 dopo2 prima2; do
  case "$spec" in prima*) exe="$BUILD/bin/lav2-pre-speed";; *) exe="$S";; esac
  echo "mini $spec carico $(cut -d' ' -f1-3 /proc/loadavg)"
  "${MP[@]}" --solver "$exe" --lista manager/bench/minipilota_pilota.txt --crea-opzioni "$C" --esegui-opzioni "$G" \
    --etichetta "$spec" --uscita "$OUT/base_$spec" > "$OUT/base_$spec.log" 2>&1
done
for spec in prima dopo; do
  case "$spec" in prima) exe="$BUILD/bin/lav2-pre-speed";; *) exe="$S";; esac
  "${MP[@]}" --solver "$exe" --lista manager/bench/minipilota_pilota_grandi.txt --solo l1,l3,x1,x2 \
    --crea-opzioni "$C" --esegui-opzioni "$G" --etichetta "$spec" --uscita "$OUT/grandi_$spec" > "$OUT/grandi_$spec.log" 2>&1
  "${MP[@]}" --solver "$exe" --lista manager/bench/minipilota_pilota_l2.txt --solo l2 \
    --crea-opzioni "$C" --esegui-opzioni "$G" --etichetta "$spec" --uscita "$OUT/l2_$spec" > "$OUT/l2_$spec.log" 2>&1
done
CONFRONTO_CONTINUAZIONE=1 python3 -I -B manager/bench/confronto.py "$OUT"/base_* "$OUT"/grandi_* "$OUT"/l2_* > "$OUT/confronto.md"
sha256sum "$S" "$BUILD/bin/lav2-pre-speed" > "$OUT/binari.sha256"
grep -nE 'warning:|error:' "$OUT"/build*.log || true
