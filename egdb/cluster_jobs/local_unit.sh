#!/bin/bash
set -euo pipefail
root=${DAMA_LOCAL_HOME:?folder holding the local worktrees, see PUBLIC_SNAPSHOT.md}/dama-sol-egdb
build="$HOME/dama-build/sol-egdb"
nice -n 19 cmake -S "$root/egdb" -B "$build" -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_FLAGS=
nice -n 19 cmake --build "$build" -j1 --target egdb_unit_tests egdb_unit_tests_native egdb_raw_synthetic_writer
nice -n 19 ctest --test-dir "$build" -j1 -R '^unit' --output-on-failure
