#!/bin/sh
# Builds the solver in ~/dama-build/solver and runs every test of RISOLUTORE 10
# through CTest (at most 4 parallel jobs; the tests themselves use at most 4
# processes). Tests that need the real database are SKIPPED (visibly) when
# DAMA_EGDB_DIR is not set, e.g.
#   DAMA_EGDB_DIR="<repo>/third_party/kingsrow_italian/db_2_8/dati/app" solver/tests/run_all.sh
# DAMA_SOLVER_SCALA (default 1) scales the sizes of the generated sets.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
SRC=$(dirname "$HERE")
ROOT=$(dirname "$SRC")
BUILD="${DAMA_SOLVER_BUILD:-$HOME/dama-build/solver}"
VERIFY_BUILD="${DAMA_VERIFY_BUILD:-$HOME/dama-build/verify}"

if [ ! -x "$VERIFY_BUILD/dama_verify" ]; then
  cmake -S "$ROOT/verify" -B "$VERIFY_BUILD" -G Ninja -DCMAKE_BUILD_TYPE=Release
  cmake --build "$VERIFY_BUILD" -j4
fi
cmake -S "$SRC" -B "$BUILD" -G Ninja -DCMAKE_BUILD_TYPE=Release -DVERIFY_EXE="$VERIFY_BUILD/dama_verify"
cmake --build "$BUILD" -j4
if [ -z "$DAMA_EGDB_DIR" ]; then
  echo "NOTA: DAMA_EGDB_DIR non impostata: classifica_database (8.5.1/2/4) e ablazione_A saranno SALTATI"
fi
cd "$BUILD"
ctest --output-on-failure -j2 "$@"
rm -rf "$BUILD/test_tmp"
