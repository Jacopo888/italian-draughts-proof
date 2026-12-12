#!/bin/bash
# Invoke in WSL under nice -n 19, from the worktree root.
set -euo pipefail
build_root=~/dama-build
python3 -IB tools/par/test_replay.py
cmake -S verify -B "$build_root/par-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build "$build_root/par-verify" -j2 --target dama_verify
for mode in solver tsan; do
    opts=()
    run=()
    if [[ $mode == tsan ]]; then
        opts+=("-DCMAKE_CXX_FLAGS_RELEASE=-g1 -O1 -fsanitize=thread -fno-omit-frame-pointer -fno-pie"
               "-DCMAKE_EXE_LINKER_FLAGS=-no-pie")
        run=(setarch "$(uname -m)" -R)
        export TSAN_OPTIONS=halt_on_error=1:exitcode=66
    fi
    dest="$build_root/par-$mode"
    cmake -S solver -B "$dest" -G Ninja -DCMAKE_BUILD_TYPE=Release "${opts[@]}"
    "${run[@]}" cmake --build "$dest" -j2 --target dama_solver_par
    "${run[@]}" python3 -IB solver/tests/parallel_fixtures.py "$dest/dama_solver_par" "$build_root/par-verify/dama_verify"
done
