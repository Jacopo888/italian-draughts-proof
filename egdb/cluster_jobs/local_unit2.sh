#!/bin/bash
set -euo pipefail
root=${DAMA_LOCAL_HOME:?folder holding the local worktrees, see PUBLIC_SNAPSHOT.md}/dama-sol-egdb2
build="$HOME/dama-build/sol-egdb2-unit"
cmake -S "$root/egdb" -B "$build" -DCMAKE_BUILD_TYPE=Release
cmake --build "$build" -j1 --target egdb_unit_tests egdb_unit_tests_native egdb_raw_synthetic_writer egdb_bench_native egdb_db_tests_native egdb_index_native egdb_campaign
ctest --test-dir "$build" -j1 -R '^unit' --output-on-failure
