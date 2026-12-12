#!/bin/sh
# build.sh -- build the three programs of the verification kit from the source snapshot.
#
#   SRC=<unpacked source folder> BUILD=<empty build folder> sh build.sh
#
# Builds, each in its own subfolder of $BUILD:
#   $BUILD/verify/dama_verify      the project's checker (rungs 1, 4, 5)   from $SRC/verify
#   $BUILD/egdb_raw/egdb_tool      the database tool (rungs 0, 5)          from $SRC/egdb_raw
#   $BUILD/sc5/sc5                 the second checker of audit 5 (rung 2)  from $SRC/tools/audit/5/sc5.cpp
# The first two with the commands the project's final checks used (CMake, Release, compiler's default
# target); Ninja is used if it is installed, otherwise make. sc5 with the g++ command of
# docs/audit/AUDIT_5_secondo_controllo.md section 5 (without -march=native, so that the binary runs on
# any x86-64 machine). Needs: CMake >= 3.21, a C++20 compiler (g++ 13 or later), Linux.
set -eu
[ -n "${SRC:-}" ] && [ -d "$SRC/verify" ] || { echo "set SRC to the unpacked source folder (it contains verify/, egdb_raw/, docs/)" >&2; exit 2; }
[ -n "${BUILD:-}" ] || { echo "set BUILD to a build folder" >&2; exit 2; }
CXX=${CXX:-g++}
if command -v ninja > /dev/null 2>&1; then GEN=Ninja; else GEN="Unix Makefiles"; fi
run() { echo "+ $*"; "$@"; }
mkdir -p "$BUILD"

run cmake -S "$SRC/verify" -B "$BUILD/verify" -G "$GEN" -DCMAKE_BUILD_TYPE=Release
run cmake --build "$BUILD/verify" --target dama_verify
run cmake -S "$SRC/egdb_raw" -B "$BUILD/egdb_raw" -G "$GEN" -DCMAKE_BUILD_TYPE=Release
run cmake --build "$BUILD/egdb_raw" --target egdb_tool

E=$SRC/egdb_raw
mkdir -p "$BUILD/sc5"
run "$CXX" -O3 -std=c++20 -I"$E/include" -I"$E/src" -o "$BUILD/sc5/sc5" "$SRC/tools/audit/5/sc5.cpp" \
    "$E/src/index.cpp" "$E/src/idx1.cpp" "$E/src/decode.cpp" "$E/src/sha256.cpp" "$E/src/database.cpp" \
    "$E/src/generated/tunstall_tables.cpp" "$E/src/generated/crc_table.cpp" -pthread

echo
echo "== quick checks"
echo "rules digest embedded in dama_verify (must be 8bfb2ad7694d4a3da4609365c09ba0e59f81e6d33446441995b07724da88d73f):"
run "$BUILD/verify/dama_verify" impronta-regole
echo "rules digest of the file itself:"
sed 's/\r$//' "$SRC/docs/REGOLE.md" | sha256sum
run "$BUILD/verify/dama_verify" selftest
echo "perft of the initial position, depth 6 (must be 36473):"
run "$BUILD/verify/dama_verify" perft 'W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12' 6
run "$BUILD/sc5/sc5" perft 'W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12' 6
echo "SHA-256 of the executables (yours will differ from the project's unless compiler and libraries are identical):"
sha256sum "$BUILD/verify/dama_verify" "$BUILD/egdb_raw/egdb_tool" "$BUILD/sc5/sc5"
echo "BUILD: DONE"
