#!/usr/bin/env bash
# docs/CAMPAIGN.md 7.1: the laptop tests of the campaign driver (no database, WSL, low priority).
# Builds the checker and the worker of this copy under ~/dama-build/campagna-* if missing.
#   campagna/tests/esegui_test.sh [unittest names, e.g. Reale.test_dama_binario]
set -euo pipefail
cd "$(dirname "$0")/../.."
B="$HOME/dama-build"
export TMPDIR="$B/sol-campagna-tmp"
mkdir -p "$TMPDIR"
chmod +x campagna/tests/*_finto.py   # the fake workers are started directly; the repository stores no execute bits
if [ ! -x "$B/sol-campagna-verify/dama_verify" ]; then
  nice -n 19 cmake -S verify -B "$B/sol-campagna-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release > /dev/null
  nice -n 19 cmake --build "$B/sol-campagna-verify" --target dama_verify -j 2 > /dev/null
fi
if [ ! -x "$B/sol-campagna-solver/dama_solver" ]; then
  nice -n 19 cmake -S solver -B "$B/sol-campagna-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release \
      -DVERIFY_EXE="$B/sol-campagna-verify/dama_verify" > /dev/null
  nice -n 19 cmake --build "$B/sol-campagna-solver" --target dama_solver -j 2 > /dev/null
fi
export DAMA_SOLVER="$B/sol-campagna-solver/dama_solver" DAMA_VERIFY="$B/sol-campagna-verify/dama_verify"
export DAMA_CAMPAGNA_TMP="$B/sol-campagna-test"
unset DAMA_EGDB_DIR DAMA_EGDB_FULL
nice -n 19 python3 -W ignore -I -B campagna/tests/test_campagna.py "$@"
if [ $# -eq 0 ]; then
  nice -n 19 python3 -W ignore -I -B campagna/tests/test_review.py -v
  nice -n 19 python3 -W ignore -I -B campagna/tests/test_ripiego.py -v
  nice -n 19 python3 -W ignore -I -B campagna/tests/test_parallelo.py -v
  nice -n 19 python3 -W ignore -I -B campagna/tests/test_soglie.py -v
  nice -n 19 python3 -W ignore -I -B campagna/tests/test_nero.py -v
fi
