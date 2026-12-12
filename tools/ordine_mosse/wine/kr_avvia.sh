#!/bin/bash
# kr_avvia.sh -- dentro il contenitore: avvia UN ospite kr_ospite.exe sotto Wine con un prefisso suo.
#
#   kr_avvia.sh <prefisso modello> <cartella dei prefissi> <kr_ospite.exe> <cartella app Windows>
#   es.  kr_avvia.sh /kr/lavoro/modello /kr/lavoro/prefissi /kr/bin/kr_ospite.exe 'Z:\kr\app'
#
# Il canale (stdin/stdout) passa intatto all'ospite: questo script non legge e non scrive nulla
# su stdout.  Messaggi solo su stderr.
#
# Un prefisso per motore: copia del prefisso modello, gia' inizializzato una volta per lavoro da
# kr_prefisso.sh.  Cosi' ogni motore ha il suo wineserver (e il suo /tmp con --contain) e la morte
# di un motore non tocca gli altri.  KR_PREFISSO=collegamenti usa collegamenti fisici (cp -al) al
# posto della copia: piu' veloce e senza spazio, ma da provare (Wine riscrive i registri con un
# file nuovo + rename, quindi il modello non dovrebbe cambiare).
set -u
[ $# -eq 4 ] || { sed -n 2,5p "$0" >&2; exit 90; }
MODELLO=$1
RADICE=$2
EXE=$3
APPW=$4
[ -d "$MODELLO/dosdevices" ] || { echo "kr_avvia: prefisso modello assente: $MODELLO" >&2; exit 91; }
mkdir -p "$RADICE" || exit 92
P=$(mktemp -d "$RADICE/p.XXXXXX") || exit 92
if [ "${KR_PREFISSO:-copia}" = collegamenti ]; then
    cp -al "$MODELLO/." "$P/" || exit 93
else
    cp -a "$MODELLO/." "$P/" || exit 93
fi
export WINEPREFIX=$P
WINE=$(command -v wine64 || command -v wine || echo /usr/lib/wine/wine64)
SERVER=$(command -v wineserver || echo /usr/lib/wine/wineserver64)
cd / || exit 94
"$WINE" "$EXE" "$APPW"
CODICE=$?
"$SERVER" -k >/dev/null 2>&1
rm -rf "$P"
exit $CODICE
