#!/bin/sh
# Builds dama_solver in one of the configurations of docs/worklog/SOLVER_OPTIMISATION.md:
#
#   build_ottimizzato.sh <build-dir> <portabile|nativo> [lto] [pgo]
#
#   portabile  -O3 for the generic x86-64 target (runs on any x86-64 machine)
#   nativo     -O3 -march=native (only for the CPU it is built on: build it on a
#              cluster node of the same model as the ones that will run it)
#   cascadelake -O3 -march=cascadelake (the cluster's Xeon Gold 6238R; the same
#              binary wherever it is built: the certificates name the executable
#              by its hash, so a fixed target is better than `native`)
#   lto        link-time optimisation (-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON)
#   pgo        profile-guided: instrumented build, training run on
#              tests/benchmark_addestramento.txt (NOT the reference benchmark),
#              then the final build with -fprofile-use. The kingsrow2 lines of
#              the training run need DAMA_EGDB_DIR (without it only the lines
#              without database train the profile).
#
# Only the compiler flags change: the program, its results and its certificates
# are the same in every configuration (tests/test_contatori_benchmark.py).
# Needs cmake, ninja, g++ >= 13, python3 (training run).
set -e
if [ $# -lt 2 ]; then
  echo "uso: $0 <build-dir> <portabile|nativo|cascadelake> [lto] [pgo]" >&2
  exit 2
fi
BUILD=$1
ARCH=$2
shift 2
LTO=OFF
PGO=0
for a in "$@"; do
  case "$a" in
    lto) LTO=ON ;;
    pgo) PGO=1 ;;
    *) echo "opzione sconosciuta: $a" >&2; exit 2 ;;
  esac
done
HERE=$(cd "$(dirname "$0")" && pwd)
SRC=$(dirname "$HERE")
case "$ARCH" in
  portabile) AFLAGS="" ;;
  nativo) AFLAGS="-march=native" ;;
  cascadelake) AFLAGS="-march=cascadelake" ;;
  *) echo "architettura: portabile | nativo | cascadelake" >&2; exit 2 ;;
esac
VERIFY_EXE=${VERIFY_EXE:-$HOME/dama-build/verify/dama_verify}

configure() {
  cmake -S "$SRC" -B "$BUILD" -G Ninja -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_INTERPROCEDURAL_OPTIMIZATION=$LTO \
        -DCMAKE_CXX_FLAGS="$AFLAGS $1" -DCMAKE_EXE_LINKER_FLAGS="$2" \
        -DVERIFY_EXE="$VERIFY_EXE" >/dev/null
}

if [ "$PGO" = 1 ]; then
  # 1. instrumented build (profiles go next to the object files of $BUILD)
  find "$BUILD" -name '*.gcda' -delete 2>/dev/null || true
  configure "-fprofile-generate -fprofile-update=single" "-fprofile-generate"
  cmake --build "$BUILD"
  # 2. training run
  python3 -I -B "$SRC/tests/benchmark_ab.py" --base "$BUILD/dama_solver" --ripetizioni 1 \
          --lista "$SRC/tests/benchmark_addestramento.txt" >/dev/null
  # 3. final build with the profiles
  configure "-fprofile-use -fprofile-correction -Wno-missing-profile" ""
  cmake --build "$BUILD"
else
  configure "" ""
  cmake --build "$BUILD"
fi
echo "costruito: $BUILD/dama_solver ($ARCH, lto $LTO, pgo $PGO)"
