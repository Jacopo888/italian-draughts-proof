#!/bin/bash
# Local compilation only (WSL, under nice -n 19); no database. docs/worklog/MANAGER_STALL.md.
set -euo pipefail
cd "$(dirname "$0")/../../.."
mkdir -p "$HOME/dama-build/blocco-tmp"
export TMPDIR="$HOME/dama-build/blocco-tmp"
for p in solver:dama_solver verify:dama_verify egdb_raw:egdb_tool; do
    d=${p%%:*}; t=${p##*:}; b="$HOME/dama-build/blocco-$d"
    cmake -S "$d" -B "$b" -G Ninja -DCMAKE_BUILD_TYPE=Release > "$b.cmake.log" 2>&1 || { cat "$b.cmake.log"; exit 1; }
    cmake --build "$b" --target "$t" -j 3 > "$b.build.log" 2>&1 || { tail -30 "$b.build.log"; exit 1; }
done
echo COMPILATO
