#!/bin/bash
# PBS body for scripts/cluster/sol_job.sh, from docs/worklog/TABLE_LOCK.md.
set -euo pipefail
: "${DAMA_EGDB_FULL:?full 2-10 DB required}"
T=$SRC/tools/tt_lock
for phase in build fixtures timings; do
    printf '== %s\n' "$phase"
    case "$phase" in
    build)
        # Use the same paths for both Release builds, as in the gara legacy check.
        mkdir -p "$SCRATCH/src"
        for d in core egdb egdb_raw docs tools; do ln -s "$SRC/$d" "$SCRATCH/src/$d"; done
        tar -xzf "$T/base-solver.tar.gz" -C "$SCRATCH/src"
        B=$SCRATCH/release
        {
            cmake -S "$SCRATCH/src/solver" -B "$B" -G Ninja -DCMAKE_BUILD_TYPE=Release
            cmake --build "$B" -j"$NCPUS" --target dama_solver dama_solver_par
            cp "$B/dama_solver_par" "$SCRATCH/base_par"
            sha256sum < "$B/dama_solver" > "$OUT/legacy_base.sha256"
            mv "$SCRATCH/src/solver" "$SCRATCH/base_sources"
            cp -R "$SRC/solver" "$SCRATCH/src/solver"
            find "$SCRATCH/src/solver" -type f -exec touch {} +
            cmake --build "$B" -j"$NCPUS" --target dama_solver dama_solver_par
            sha256sum < "$B/dama_solver" > "$OUT/legacy_candidate.sha256"
            cmake -S "$SRC/verify" -B "$BUILD/verify" -G Ninja -DCMAKE_BUILD_TYPE=Release
            cmake --build "$BUILD/verify" -j"$NCPUS" --target dama_verify
            cmake -S "$SRC/solver" -B "$BUILD/tsan" -G Ninja -DCMAKE_BUILD_TYPE=Release \
                '-DCMAKE_CXX_FLAGS_RELEASE=-g1 -O1 -fsanitize=thread -fno-omit-frame-pointer -fno-pie' \
                '-DCMAKE_EXE_LINKER_FLAGS=-no-pie'
            setarch "$(uname -m)" -R cmake --build "$BUILD/tsan" --clean-first -j"$NCPUS" --target dama_solver_par
            cmake -S "$SRC/solver" -B "$BUILD/profile" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSOLVER_PAR_PROFILE=ON
            cmake --build "$BUILD/profile" --clean-first -j"$NCPUS" --target dama_solver_par
        } > "$OUT/build.log" 2>&1
        if ! cmp -s "$OUT/legacy_base.sha256" "$OUT/legacy_candidate.sha256"; then
            echo 'LEGACY DIFFERS'; exit 1
        fi
        echo "LEGACY IDENTICAL $(cat "$OUT/legacy_base.sha256")"
        sha256sum "$SRC"/solver/src/{parallel.cpp,parallel.hpp,tt.hpp,par_profile.hpp} > "$OUT/solver-sources.sha256"
        sha256sum "$SCRATCH/base_par" "$B/dama_solver_par" "$BUILD/tsan/dama_solver_par" \
            "$BUILD/profile/dama_solver_par" > "$OUT/binaries.sha256"
        V=$BUILD/verify/dama_verify
        ;;
    fixtures)
        for mode in Release TSan; do
            if [[ $mode == Release ]]; then
                P=$B/dama_solver_par
                prefix=()
            else
                P=$BUILD/tsan/dama_solver_par
                prefix=(env TSAN_OPTIONS=halt_on_error=1:exitcode=66 setarch "$(uname -m)" -R)
            fi
            for gate in 0 1; do
                for fixture in solver/tests/parallel_fixtures.py tools/gara/test_gara.py; do
                    name=$(basename "$fixture" .py)
                    env DAMA_TT_BUCKET_GATE=$gate "${prefix[@]}" python3 -IB "$fixture" "$P" "$V" \
                        > "$OUT/$mode.$gate.$name.log" 2>&1
                    echo "$mode gate=$gate $name OK"
                done
            done
        done
        python3 -IB tools/par/test_replay.py > "$OUT/replay.log" 2>&1
        echo 'REPLAY OK'
        ;;
    timings)
        mode=()
        if [[ ${SOLTT_MEMORY:-0} == 1 ]]; then mode=(--memory); fi
        if [[ ${SOLTT_MEMORY:-0} == profile ]]; then mode=(--memory-profile); fi
        python3 -IB "$T/measure.py" "$SCRATCH/base_par" "$B/dama_solver_par" \
            "$BUILD/profile/dama_solver_par" "$V" "$DAMA_EGDB_FULL" "$OUT" "$SCRATCH/runs" "${mode[@]}"
        ;;
    esac
done
