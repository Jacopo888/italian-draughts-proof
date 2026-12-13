#!/bin/bash
# copia_sul_cluster.sh -- from the PC (Git Bash, root of the working copy): copies to the cluster the files
# of the engine and the inputs of the validation.  None of this goes into git.  It launches NOTHING.
#
#   tools/ordine_mosse/wine/cluster/copia_sul_cluster.sh [<folder of the Kingsrow ledgers on the PC>]
#
#   default: ~/dama-ordine/_libro_carico/ordine_mosse/kingsrow (lotto.jsonl, convenzioni.json)
#   GRAFO=<grafo.tsv>  decoded book (default ~/dama-libro/_libro/grafo.tsv): if present, the
#                      sample of 100 positions of check 4 is extracted from it (the whole file is not copied)
#
# What it copies, to /work/<user>/dama/wine (folders with permissions 700, the user only):
#   kr/app/egdb64.dll, kr/app/engines/  (46 MB: DLL, weights, opening book, help)  -> read only
#   ingressi/lotto_pc.jsonl (1.5 MB), ingressi/convenzioni_pc.json, ingressi/libro_campione.tsv
# Exit criterion: the two digests read ON THE CLUSTER are the expected ones.
set -euo pipefail
QUI=$(cd "$(dirname "$0")" && pwd)
# shellcheck source=comune.sh
source "$QUI/comune.sh"
APP_PC="$HOME/risoluzione dama italiana/third_party/kingsrow_italian/estratto/app"
REG=${1:-"$HOME/dama-ordine/_libro_carico/ordine_mosse/kingsrow"}
GRAFO=${GRAFO:-"$HOME/dama-libro/_libro/grafo.tsv"}

[ -f "$APP_PC/egdb64.dll" ] && [ -f "$APP_PC/engines/kr_italian64.dll" ] || { echo "engine missing in $APP_PC" >&2; exit 2; }
[ -f "$REG/lotto.jsonl" ] && [ -f "$REG/convenzioni.json" ] || { echo "lotto.jsonl/convenzioni.json missing in $REG" >&2; exit 2; }
a=$(sha256sum "$APP_PC/engines/kr_italian64.dll" | cut -c1-64)
b=$(sha256sum "$APP_PC/egdb64.dll" | cut -c1-64)
[ "$a" = "$IMPRONTA_KR" ] && [ "$b" = "$IMPRONTA_EGDB" ] || { echo "different digests on the PC: $a $b" >&2; exit 2; }

$SSH_CLUSTER "mkdir -p $W/kr/app $W/ingressi && chmod 700 $W $W/kr $W/ingressi && { [ ! -d $W/kr/app/engines ] || chmod -R u+w $W/kr/app; }"
tar -C "$APP_PC" -cf - egdb64.dll engines | $SSH_CLUSTER "tar -xf - -C $W/kr/app && chmod -R a-w $W/kr/app"
REMOTO=$($SSH_CLUSTER "cd $W/kr/app && sha256sum engines/kr_italian64.dll egdb64.dll && du -sh ." )
echo "$REMOTO"
echo "$REMOTO" | grep -q "^$IMPRONTA_KR  engines/kr_italian64.dll" && echo "$REMOTO" | grep -q "^$IMPRONTA_EGDB  egdb64.dll" \
    || { echo "ERROR: different digests on the cluster" >&2; exit 3; }

$SSH_CLUSTER "cat > $W/ingressi/lotto_pc.jsonl" < "$REG/lotto.jsonl"
$SSH_CLUSTER "cat > $W/ingressi/convenzioni_pc.json" < "$REG/convenzioni.json"
if [ -f "$GRAFO" ]; then
    # only the lines of the positions of the sample of check 4 (same rules as `valida`)
    python -I -B - "$GRAFO" "$QUI/../.." <<'EOF' | $SSH_CLUSTER "cat > $W/ingressi/libro_campione.tsv"
import sys
sys.path.insert(0, sys.argv[2])
import kingsrow_lettura as L
scelte = {f for f, _ in L.campione_libro(sys.argv[1], 100)}
with open(sys.argv[1]) as f:
    for riga in f:
        t = riga.split()
        if not riga.startswith("#") and len(t) >= 7 and t[1] in scelte:
            sys.stdout.write(riga)
EOF
else
    echo "$GRAFO missing: check 4 (book) will not be done on the cluster"
fi
$SSH_CLUSTER "ls -la $W/ingressi; wc -l $W/ingressi/*"
echo "copy completed"
