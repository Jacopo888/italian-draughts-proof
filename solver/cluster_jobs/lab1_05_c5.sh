# Laboratory 1, job 5 (label lab1): which component of the recommended options
# makes grafi_obbligatori case C5 (a graph on which df-pn with the spec's INIZ
# and TCA off cycles until the stall guard) end without a stall. Runs
# tests/test_grafi.py --insieme obbligatori through wrappers that add options,
# as the CMake option runs do. Binary: Release build of the current sources.
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"; mkdir -p "$HOME"
V="$BUILD/bin/dama_verify"
b="$SCRATCH/b"
cmake -S solver -B "$b" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$V" > /dev/null
cmake --build "$b" --target dama_solver > "$OUT/build.log" 2>&1
S="$b/dama_solver"
run() {  # name options...
  local n=$1; shift
  local w="$SCRATCH/w_$n.sh"
  printf '#!/bin/sh\nc=$1\nshift\ncase "$c" in\n  risolvi|lotto) exec "%s" "$c" %s "$@" ;;\n  *) exec "%s" "$c" "$@" ;;\nesac\n' "$S" "$*" "$S" > "$w"
  chmod +x "$w"
  set +e
  python3 -I -B solver/tests/test_grafi.py --solver "$w" --verify "$V" --root "$SRC" --insieme obbligatori > "$OUT/grafi_$n.log" 2>&1
  echo "$n rc=$?: $(grep -E 'C5 tca|ERRORE' "$OUT/grafi_$n.log" | tr '\n' ' ')"
  set -e
}
run base
run mobilita --iniz mobilita
run labmob --lab-mobilita entrambi
run eps --epsilon 1/4
run quiete --lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4
run raccomandata --lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4
run mob_eps --iniz mobilita --epsilon 1/4
