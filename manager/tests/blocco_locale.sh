#!/usr/bin/env bash
# Local, database-free checks of docs/worklog/MANAGER_STALL.md (WSL, nice -n 19):
#   blocco_locale.sh <onde|leggero|anticipo|spreco> <test> [...]
# Same modes as quick_review.sh, with the build folders ~/dama-build/blocco-*.
set -euo pipefail
cd "$(dirname "$0")/../.."
B="$HOME/dama-build/blocco-tests"
mkdir -p "$B/tmp"
export TMPDIR="$B/tmp"
export DAMA_SOLVER="$HOME/dama-build/blocco-solver/dama_solver"
export DAMA_VERIFY="$HOME/dama-build/blocco-verify/dama_verify"
export DAMA_EGDB_TOOL="$HOME/dama-build/blocco-egdb_raw/egdb_tool"
export DAMA_GESTORE_TMP="$B" DAMA_GESTORE_SCALA=${DAMA_GESTORE_SCALA:-0.1} DAMA_GESTORE_UCCIDI_N=5 DAMA_GESTORE_M6_N=2
unset DAMA_EGDB_DIR DAMA_EGDB_FULL
mode=${1:-onde}
shift || true
export DAMA_GESTORE_CREA= DAMA_GESTORE_ESEGUI=
if [ "$mode" = leggero ] || [ "$mode" = anticipo ] || [ "$mode" = spreco ]; then
    export DAMA_GESTORE_CREA="--politica pn --finestra 4 --continuazione si --resoconto leggero"
    export DAMA_GESTORE_ESEGUI="--esecutore servizio --sessioni 20"
fi
if [ "$mode" = anticipo ] || [ "$mode" = spreco ]; then
    DAMA_GESTORE_ESEGUI="$DAMA_GESTORE_ESEGUI --anticipa si --gestione-sessioni costo"
fi
if [ "$mode" = spreco ]; then
    DAMA_GESTORE_CREA="$DAMA_GESTORE_CREA --ferma-anticipi si"
fi
for t in "$@"; do
    nice -n 19 python3 -I -B "manager/tests/test_$t.py" > "$B/${t}_${mode}.log" 2>&1 || true
    tail -n 2 "$B/${t}_${mode}.log"
done
