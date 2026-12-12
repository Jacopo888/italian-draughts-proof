#!/bin/bash
# kr_prefisso.sh -- dentro il contenitore: crea il prefisso Wine modello (64 bit, senza display).
#
#   kr_prefisso.sh <cartella>        es.  kr_prefisso.sh /kr/lavoro/modello
#
# Una volta per lavoro, sul disco locale del nodo.  wineboot --init senza X: con DISPLAY vuoto
# Wine non carica il driver grafico; Mono e Gecko sono esclusi da WINEDLLOVERRIDES (altrimenti
# chiederebbero di scaricarli).  Criterio di uscita: codice 0, dosdevices/z: -> / presente.
set -eu
[ $# -eq 1 ] || { sed -n 2,4p "$0" >&2; exit 2; }
P=$1
rm -rf "$P"
mkdir -p "$P"
export WINEPREFIX=$P WINEARCH=win64 DISPLAY= WINEDEBUG=-all
export WINEDLLOVERRIDES="mscoree,mshtml=;winemenubuilder.exe=d"
WINE=$(command -v wine64 || command -v wine || echo /usr/lib/wine/wine64)
SERVER=$(command -v wineserver || echo /usr/lib/wine/wineserver64)
echo "wine: $("$WINE" --version)  ($WINE)"
T0=$(date +%s)
"$WINE" wineboot --init
"$SERVER" -w
echo "wineboot: $(( $(date +%s) - T0 )) s"
if [ "${KR_GRAFICA_NULLA:-0}" = 1 ]; then
    # ripiego da provare se Wine cercasse comunque un display
    "$WINE" reg add 'HKCU\Software\Wine\Drivers' /v Graphics /d null /f
    "$SERVER" -w
fi
ls -l "$P/dosdevices/"
[ "$(readlink "$P/dosdevices/z:")" = / ] || { echo "kr_prefisso: manca z: -> /" >&2; exit 3; }
echo "prefisso modello pronto: $(du -sh "$P" | cut -f1), $(find "$P" -type f | wc -l) file"
