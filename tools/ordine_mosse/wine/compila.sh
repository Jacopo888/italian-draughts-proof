#!/bin/bash
# compila.sh -- dentro il contenitore: compila l'ospite e le DLL finte per la sua verifica.
#
#   compila.sh <cartella sorgenti wine/> <cartella di uscita>
#
# Uscita:
#   kr_ospite.exe                       l'ospite vero (impronte del motore vero compilate dentro)
#   kr_ospite_prova.exe                 lo stesso sorgente con le impronte delle DLL finte
#   prova/app/egdb64.dll, prova/app/engines/kr_italian64.dll     DLL finte (wine/prova/*.c)
#   impronte.txt                        SHA-256 di tutto cio' che e' stato prodotto
# Criterio di uscita: codice 0 e i quattro file presenti.
set -eu
[ $# -eq 2 ] || { sed -n 2,4p "$0" >&2; exit 2; }
S=$1
O=$2
CC=$(command -v x86_64-w64-mingw32-gcc || command -v x86_64-w64-mingw32-gcc-win32)
mkdir -p "$O/prova/app/engines"
echo "compilatore: $("$CC" --version | head -1)"
OPZ="-O2 -Wall -Wextra -Werror -mconsole -static"
# shellcheck disable=SC2086
"$CC" $OPZ -o "$O/kr_ospite.exe" "$S/kr_ospite.c"
"$CC" -shared -O2 -o "$O/prova/app/egdb64.dll" "$S/prova/egdb_finto.c"
"$CC" -shared -O2 -o "$O/prova/app/engines/kr_italian64.dll" "$S/prova/kr_finto.c" "$O/prova/app/egdb64.dll"
HK=$(sha256sum "$O/prova/app/engines/kr_italian64.dll" | cut -c1-64)
HE=$(sha256sum "$O/prova/app/egdb64.dll" | cut -c1-64)
# shellcheck disable=SC2086
"$CC" $OPZ "-DKR_ATTESO_KR=\"$HK\"" "-DKR_ATTESO_EGDB=\"$HE\"" -o "$O/kr_ospite_prova.exe" "$S/kr_ospite.c"
(cd "$O" && sha256sum kr_ospite.exe kr_ospite_prova.exe prova/app/egdb64.dll prova/app/engines/kr_italian64.dll) \
    | tee "$O/impronte.txt"
