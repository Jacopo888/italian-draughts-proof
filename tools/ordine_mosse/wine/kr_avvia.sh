#!/bin/bash
# kr_avvia.sh -- inside the container: starts ONE host kr_ospite.exe under Wine with its own prefix.
#
#   kr_avvia.sh <model prefix> <folder of the prefixes> <kr_ospite.exe> <Windows app folder>
#   e.g. kr_avvia.sh /kr/lavoro/modello /kr/lavoro/prefissi /kr/bin/kr_ospite.exe 'Z:\kr\app'
#
# The channel (stdin/stdout) goes untouched to the host: this script neither reads nor writes anything
# on stdout.  Messages only on stderr.
#
# One prefix per engine: a copy of the model prefix, already initialised once per job by
# kr_prefisso.sh.  So every engine has its own wineserver (and its own /tmp with --contain) and the death
# of one engine does not touch the others.  KR_PREFISSO=collegamenti uses hard links (cp -al) in
# place of the copy: faster and without space, but to be tested (Wine rewrites the registries with a
# new file + rename, so the model should not change).
set -u
[ $# -eq 4 ] || { sed -n 2,5p "$0" >&2; exit 90; }
MODELLO=$1
RADICE=$2
EXE=$3
APPW=$4
[ -d "$MODELLO/dosdevices" ] || { echo "kr_avvia: model prefix missing: $MODELLO" >&2; exit 91; }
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
