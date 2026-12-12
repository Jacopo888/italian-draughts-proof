#!/bin/bash
# Local compilation only; run under nice -n 19 in WSL. No database.
set -euo pipefail
cd ${DAMA_LOCAL_HOME:?folder holding the local worktrees, see PUBLIC_SNAPSHOT.md}/dama-sol-gestore2
mkdir -p "$HOME/dama-build/sol-gestore2-tmp"
export TMPDIR="$HOME/dama-build/sol-gestore2-tmp"
for p in solver:dama_solver verify:dama_verify egdb_raw:egdb_tool; do
    d=${p%%:*}; t=${p##*:}; b="$HOME/dama-build/sol-gestore2-$d"
    cmake -S "$d" -B "$b" -G Ninja -DCMAKE_BUILD_TYPE=Release
    cmake --build "$b" --target "$t" -j 2
done
