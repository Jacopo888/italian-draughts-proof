#!/bin/bash
# kr_prefisso.sh -- inside the container: creates the model Wine prefix (64 bit, without display).
#
#   kr_prefisso.sh <folder>        e.g. kr_prefisso.sh /kr/lavoro/modello
#
# Once per job, on the local disk of the node.  wineboot --init without X: with an empty DISPLAY
# Wine does not load the graphics driver; Mono and Gecko are excluded by WINEDLLOVERRIDES (otherwise
# it would ask to download them).  Exit criterion: code 0, dosdevices/z: -> / present.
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
    # fallback to try if Wine looked for a display anyway
    "$WINE" reg add 'HKCU\Software\Wine\Drivers' /v Graphics /d null /f
    "$SERVER" -w
fi
ls -l "$P/dosdevices/"
[ "$(readlink "$P/dosdevices/z:")" = / ] || { echo "kr_prefisso: z: -> / missing" >&2; exit 3; }
echo "model prefix ready: $(du -sh "$P" | cut -f1), $(find "$P" -type f | wc -l) files"
