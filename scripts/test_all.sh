#!/usr/bin/env bash
# Builds and tests everything (run inside WSL, from any directory):
#   1. configure + build core and verify in ~/dama-build/<module> (Release, Ninja)
#   2. CTest suites of core and verify
#   3. python3 ref/dama_ref.py selftest
#   4. scripts/confronta.py (differential test of the three generators)
#   5. certificate corpus (CERTIFICATE_SPEC.md 8) on the Python checker (the C++
#      checker runs it in its CTest suite, cert_corpus)
#   6. scripts/confronta_cert.py (differential test of the two certificate
#      checkers: corpus, extra cases, random graphs, real positions, binary)
# Exits non-zero as soon as a step fails.
#
# The large certificate campaign is a separate invocation, see
# scripts/COMPARISON_RESULTS_CERT.md, e.g.
#   python3 scripts/confronta_cert.py --seme campagna-1 --grafi 600 --dama 80 --jobs 8
#
# Environment variables (optional):
#   CONFRONTA_N     positions per generator, all three implementations (default 2000)
#   CONFRONTA_N_CV  positions per generator, core vs verify only (default 20000)
#   CONFRONTA_SEED  seed (default: 1)
#   CONFRONTA_CERT_GRAFI  random abstract graphs for confronta_cert.py (default 40)
#   CONFRONTA_CERT_DAMA   units of real positions for confronta_cert.py (default 4)
#   JOBS            parallel workers for confronta.py and the build (default: nproc)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BUILD="${HOME}/dama-build"
JOBS="${JOBS:-$(nproc)}"
N="${CONFRONTA_N:-2000}"
N_CV="${CONFRONTA_N_CV:-20000}"
SEED="${CONFRONTA_SEED:-1}"
CERT_GRAFI="${CONFRONTA_CERT_GRAFI:-40}"
CERT_DAMA="${CONFRONTA_CERT_DAMA:-4}"

step() { printf '\n=== %s ===\n' "$*"; }

for m in core verify; do
    step "build $m"
    cmake -S "$ROOT/$m" -B "$BUILD/$m" -G Ninja -DCMAKE_BUILD_TYPE=Release >/dev/null
    cmake --build "$BUILD/$m" -j "$JOBS"
    step "ctest $m"
    ctest --test-dir "$BUILD/$m" --output-on-failure
done

step "ref selftest"
python3 "$ROOT/ref/dama_ref.py" selftest

step "confronta.py: core, verify, ref ($N positions per generator)"
python3 "$ROOT/scripts/confronta.py" --seed "$SEED" --n "$N" --impls core,verify,ref --jobs "$JOBS"

step "confronta.py: core vs verify ($N_CV positions per generator)"
python3 "$ROOT/scripts/confronta.py" --seed "$SEED-cv" --n "$N_CV" --impls core,verify --jobs "$JOBS" --no-conformity

step "certificate corpus on the Python checker (ref)"
python3 "$ROOT/ref/dama_ref.py" corpus | tail -n 1

step "confronta_cert.py: verify vs ref ($CERT_GRAFI graphs, $CERT_DAMA dama units)"
python3 "$ROOT/scripts/confronta_cert.py" --seme "$SEED" --grafi "$CERT_GRAFI" --dama "$CERT_DAMA" --jobs "$JOBS"

step "ALL TESTS PASSED"
