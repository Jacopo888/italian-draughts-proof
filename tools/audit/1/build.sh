#!/bin/bash
# Builds auditor 1's tools. Usage: build.sh <repo root> <build dir> [extra flags, e.g. -march=native]
# Produces: indip (perft / succ CLI), diff_pext (core with PEXT if the target has BMI2), diff_nopext (core without PEXT).
set -euo pipefail
SRC=${1:?repo root}
B=${2:?build dir}
shift 2
EXTRA="$*"
mkdir -p "$B"
A="$SRC/tools/audit/1"
gcc -O2 -Wall $EXTRA -o "$B/indip" "$A/indip.c"
gcc -O2 -Wall $EXTRA -DINDIP_NO_MAIN -c -o "$B/indip_lib.o" "$A/indip.c"
VSRC="$SRC/verify/src/board.cpp $SRC/verify/src/fen.cpp $SRC/verify/src/movegen.cpp"
CSRC="$SRC/core/src/movegen.cpp $SRC/core/src/fen.cpp $SRC/core/src/solver.cpp"
for v in pext nopext; do
  D=""
  [ $v = nopext ] && D="-DDAMA_NO_PEXT=1"
  g++ -std=c++20 -O2 $EXTRA $D -DDAMA_ORDER_PDEP=1 -I"$SRC/core/include" -I"$SRC/verify/include" \
      -o "$B/diff_$v" "$A/diff.cpp" $VSRC $CSRC "$B/indip_lib.o"
done
echo built in "$B"
