#!/usr/bin/env bash
# Tests of the minimal manager (RISOLUTORE 11.5). WSL / Linux only.
#
#   manager/tests/run_all.sh [test ...]      (default: all)
#
# Executables (built from a git snapshot when missing, so that sources being
# edited by others do not change under the tests):
#   DAMA_SOLVER    (default ~/dama-build/manager-solver/dama_solver)
#   DAMA_VERIFY    (default ~/dama-build/manager-verify/dama_verify)
#   DAMA_EGDB_TOOL (default ~/dama-build/manager-egdb/egdb_tool)
#   DAMA_COMMIT    commit of the snapshot (default HEAD)
# DAMA_EGDB_DIR enables the tests with the Kingsrow database.
set -u
QUI="$(cd "$(dirname "$0")" && pwd)"
P="$(cd "$QUI/../.." && pwd)"
B="$HOME/dama-build"
export DAMA_SOLVER="${DAMA_SOLVER:-$B/manager-solver/dama_solver}"
export DAMA_VERIFY="${DAMA_VERIFY:-$B/manager-verify/dama_verify}"
export DAMA_EGDB_TOOL="${DAMA_EGDB_TOOL:-$B/manager-egdb/egdb_tool}"

if [ ! -x "$DAMA_SOLVER" ] || [ ! -x "$DAMA_VERIFY" ] || [ ! -x "$DAMA_EGDB_TOOL" ]; then
    S="$B/manager-src"
    rm -rf "$S" && mkdir -p "$S"
    (cd "$P" && git archive "${DAMA_COMMIT:-HEAD}" solver core egdb_raw verify docs/REGOLE.md) | tar -x -C "$S" || exit 1
    cmake -S "$S/solver" -B "$B/manager-solver" -G Ninja -DCMAKE_BUILD_TYPE=Release >/dev/null && \
        cmake --build "$B/manager-solver" -j2 --target dama_solver || exit 1
    cmake -S "$S/verify" -B "$B/manager-verify" -G Ninja -DCMAKE_BUILD_TYPE=Release >/dev/null && \
        cmake --build "$B/manager-verify" -j2 --target dama_verify || exit 1
    cmake -S "$S/egdb_raw" -B "$B/manager-egdb" -G Ninja -DCMAKE_BUILD_TYPE=Release >/dev/null && \
        cmake --build "$B/manager-egdb" -j2 --target egdb_tool || exit 1
fi

TESTS=("$@")
[ ${#TESTS[@]} -eq 0 ] && TESTS=(grafi reali iniezioni invarianti interruzioni continuo continuazione punta revisione protocollo_gestore catena_unica spreco_review spreco_contabilita blocco alternative_x tetto)
mkdir -p "$B/manager-logs"
fallimenti=0
for t in "${TESTS[@]}"; do
    echo "== $t"
    inizio=$(date +%s)
    nice -n 19 python3 -I -B "$QUI/test_$t.py" 2>&1 | tee "$B/manager-logs/$t.log" | grep -v '^lavoro \|^esito ' | tail -40
    rc=${PIPESTATUS[0]}
    echo "== $t: codice $rc ($(( $(date +%s) - inizio )) s, registro in $B/manager-logs/$t.log)"
    [ "$rc" -ne 0 ] && fallimenti=$((fallimenti + 1))
done
echo "falliti: $fallimenti"
[ "$fallimenti" -eq 0 ]
