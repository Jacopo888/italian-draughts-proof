#!/bin/bash
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
V="$BUILD/bin/lav2-verify"
H="$SCRATCH/base"
mkdir -p "$H/docs"
tar -xf "$BUILD/lav2-base-solver.tar" -C "$H"
cp -r core egdb egdb_raw "$H/"
cp docs/REGOLE.md "$H/docs/"
# New tests against old implementations; current headers expose the pure
# arithmetic helpers and keep the test/API declarations consistent.
cp solver/src/selftest.cpp "$H/solver/src/"
cp solver/src/search.hpp "$H/solver/src/"
cp solver/src/instance.hpp "$H/solver/src/"
cmake -S "$H/solver" -B "$SCRATCH/proof" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$OUT/build_proof.log" 2>&1
cmake --build "$SCRATCH/proof" --target dama_solver >> "$OUT/build_proof.log" 2>&1
"$SCRATCH/proof/dama_solver" selftest > "$OUT/aritmetica_prima.log" 2>&1 && { echo 'ERROR: old arithmetic unexpectedly passed'; exit 1; }
tail -1 "$OUT/aritmetica_prima.log"
DAMA_CONTINUA_SOLO_PASSI=1 python3 -I -B solver/tests/test_continuazione.py --solver "$BUILD/bin/lav2-base" \
  --verify "$V" --root "$SRC" > "$OUT/timer_prima.log" 2>&1 && { echo 'ERROR: old timers unexpectedly passed'; exit 1; }
tail -8 "$OUT/timer_prima.log"
# Reconstruct the corrected reference without the later speed change. Keep
# the original dama evaluator, and the separate mobility/evaluation calls.
cp solver/src/main.cpp solver/src/output.cpp solver/src/tt.cpp solver/src/closure.cpp solver/src/search.cpp solver/src/prof.hpp solver/src/prof.cpp "$H/solver/src/"
python3 - "$H" <<'PY'
import pathlib, sys
h = pathlib.Path(sys.argv[1]) / 'solver/src'
p = h / 'search.cpp'
s = p.read_text()
start = s.index('    const bool mobility =', s.index('Session::iniz_lab'))
end = s.index('    u64 n = 1;', start)
s = s[:start] + s[end:]
s = s.replace('if (mobility) {', 'if (L.mobilita == 1 || (L.mobilita == 2 && orn) || (L.mobilita == 3 && !orn)) {')
s = s.replace('paired ? initial.first : inst.initial_mobility(k)', 'inst.initial_mobility(k)')
s = s.replace('paired ? initial.second : inst.iniz_valore(k, cfg.goal, L.valutazione)', 'inst.iniz_valore(k, cfg.goal, L.valutazione)')
assert 'paired' not in s
p.write_text(s)
p = h / 'instance_dama.cpp'
s = p.read_text()
s = s.replace('        qnodes_ = 0;', '        PROF_SCOPE(quiete);\n        qnodes_ = 0;', 1)
s = s.replace('        const egdb::Value v = fast_->lookup(p);', '        PROF_SCOPE(database_iniz);\n        const egdb::Value v = fast_->lookup(p);', 1)
p.write_text(s)
PY
cmake -S "$H/solver" -B "$SCRATCH/current" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > "$OUT/build_current.log" 2>&1
cmake --build "$SCRATCH/current" --target dama_solver >> "$OUT/build_current.log" 2>&1
S="$SCRATCH/current/dama_solver"
cp "$S" "$BUILD/bin/lav2-pre-speed"
"$S" selftest egdb_raw/tests/data/vectors.tsv | tee "$OUT/aritmetica_dopo.log"
export DAMA_SOLVER_PROCESSI=4 DAMA_CONTINUA_ELENCO="$SRC/manager/bench/candidati.txt" DAMA_CONTINUA_DB="${DAMA_EGDB_FULL:?}"
python3 -I -B solver/tests/test_continuazione.py --solver "$S" --verify "$V" --root "$SRC" > "$OUT/continuazione.log" 2>&1
tail -40 "$OUT/continuazione.log"
# Freeze with the original binary, then compare the corrected implementation.
python3 -I -B solver/tests/test_raccomandate.py --solver "$BUILD/bin/lav2-base" --verify "$V" --root "$SRC" \
  --genera "$OUT/raccomandate_attese.json" > "$OUT/riferimento.log" 2>&1
cp "$OUT/raccomandate_attese.json" solver/tests/raccomandate_attese.json
python3 -I -B solver/tests/test_raccomandate.py --solver "$S" --verify "$V" --root "$SRC" > "$OUT/raccomandate.log" 2>&1
# Section timers only, before any speed change. No perf.
cmake -S "$H/solver" -B "$SCRATCH/profile" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSOLVER_PROFILE=ON > "$OUT/build_profile.log" 2>&1
cmake --build "$SCRATCH/profile" --target dama_solver >> "$OUT/build_profile.log" 2>&1
cp "$SCRATCH/profile/dama_solver" "$BUILD/bin/lav2-profile-prima"
while read -r id fen goal rest; do
  case "$id" in A00W|A02B|M00W|M02B|V00W|V02B)
    echo "profilo $id carico $(cut -d' ' -f1-3 /proc/loadavg)"
    "$SCRATCH/profile/dama_solver" risolvi --db kingsrow2 "$DAMA_EGDB_FULL" --fen "$fen" --obiettivo "$goal" \
      --max-espansioni 1000000 --espansioni-tabella 4000000 --mib-tabella-max 4096 --mib-archivio 2048 \
      --lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 \
      --uscita "$SCRATCH/p_$id" > "$OUT/profilo_$id.out" 2> "$OUT/profilo_$id.log" || [ "$?" = 4 ]
    cp "$SCRATCH/p_$id/statistiche.txt" "$OUT/profilo_$id.stats"
  esac
done < solver/tests/lab1_insieme.txt
sha256sum "$S" "$BUILD/bin/lav2-base" > "$OUT/binari.sha256"
grep -nE 'warning:|error:' "$OUT"/build*.log || true
