#!/bin/bash
# copia_sul_cluster.sh -- dal PC (Git Bash, radice della copia di lavoro): copia sul cluster i file
# del motore e gli ingressi della validazione.  Nulla di questo va in git.  NON lancia nulla.
#
#   tools/ordine_mosse/wine/cluster/copia_sul_cluster.sh [<cartella dei registri Kingsrow del PC>]
#
#   predefinita: ~/dama-ordine/_libro_carico/ordine_mosse/kingsrow (lotto.jsonl, convenzioni.json)
#   GRAFO=<grafo.tsv>  libro decodificato (predefinito ~/dama-libro/_libro/grafo.tsv): se c'e', se ne
#                      estrae il campione di 100 posizioni del controllo 4 (non si copia il file intero)
#
# Che cosa copia, in /work/<user>/dama/wine (cartelle con permessi 700, solo l'utente):
#   kr/app/egdb64.dll, kr/app/engines/  (46 MB: DLL, pesi, libro di apertura, guida)  -> sola lettura
#   ingressi/lotto_pc.jsonl (1,5 MB), ingressi/convenzioni_pc.json, ingressi/libro_campione.tsv
# Criterio di uscita: le due impronte lette SUL CLUSTER sono quelle attese.
set -euo pipefail
QUI=$(cd "$(dirname "$0")" && pwd)
# shellcheck source=comune.sh
source "$QUI/comune.sh"
APP_PC="$HOME/risoluzione dama italiana/third_party/kingsrow_italian/estratto/app"
REG=${1:-"$HOME/dama-ordine/_libro_carico/ordine_mosse/kingsrow"}
GRAFO=${GRAFO:-"$HOME/dama-libro/_libro/grafo.tsv"}

[ -f "$APP_PC/egdb64.dll" ] && [ -f "$APP_PC/engines/kr_italian64.dll" ] || { echo "manca il motore in $APP_PC" >&2; exit 2; }
[ -f "$REG/lotto.jsonl" ] && [ -f "$REG/convenzioni.json" ] || { echo "mancano lotto.jsonl/convenzioni.json in $REG" >&2; exit 2; }
a=$(sha256sum "$APP_PC/engines/kr_italian64.dll" | cut -c1-64)
b=$(sha256sum "$APP_PC/egdb64.dll" | cut -c1-64)
[ "$a" = "$IMPRONTA_KR" ] && [ "$b" = "$IMPRONTA_EGDB" ] || { echo "impronte diverse sul PC: $a $b" >&2; exit 2; }

$SSH_CLUSTER "mkdir -p $W/kr/app $W/ingressi && chmod 700 $W $W/kr $W/ingressi && { [ ! -d $W/kr/app/engines ] || chmod -R u+w $W/kr/app; }"
tar -C "$APP_PC" -cf - egdb64.dll engines | $SSH_CLUSTER "tar -xf - -C $W/kr/app && chmod -R a-w $W/kr/app"
REMOTO=$($SSH_CLUSTER "cd $W/kr/app && sha256sum engines/kr_italian64.dll egdb64.dll && du -sh ." )
echo "$REMOTO"
echo "$REMOTO" | grep -q "^$IMPRONTA_KR  engines/kr_italian64.dll" && echo "$REMOTO" | grep -q "^$IMPRONTA_EGDB  egdb64.dll" \
    || { echo "ERRORE: impronte diverse sul cluster" >&2; exit 3; }

$SSH_CLUSTER "cat > $W/ingressi/lotto_pc.jsonl" < "$REG/lotto.jsonl"
$SSH_CLUSTER "cat > $W/ingressi/convenzioni_pc.json" < "$REG/convenzioni.json"
if [ -f "$GRAFO" ]; then
    # le sole righe delle posizioni del campione del controllo 4 (stesse regole di `valida`)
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
    echo "manca $GRAFO: il controllo 4 (libro) non si fara' sul cluster"
fi
$SSH_CLUSTER "ls -la $W/ingressi; wc -l $W/ingressi/*"
echo "copia completata"
