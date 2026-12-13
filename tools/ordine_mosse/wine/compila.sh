#!/bin/bash
# compila.sh -- inside the container: builds the host and the fake DLLs for its check.
#
#   compila.sh <source folder wine/> <output folder>
#
# Output:
#   kr_ospite.exe                       the real host (digests of the real engine compiled in)
#   kr_ospite_prova.exe                 the same source with the digests of the fake DLLs
#   prova/app/egdb64.dll, prova/app/engines/kr_italian64.dll     fake DLLs (wine/prova/*.c)
#   impronte.txt                        SHA-256 of everything produced
# Exit criterion: code 0 and the four files present.
set -eu
[ $# -eq 2 ] || { sed -n 2,4p "$0" >&2; exit 2; }
S=$1
O=$2
CC=$(command -v x86_64-w64-mingw32-gcc || command -v x86_64-w64-mingw32-gcc-win32)
mkdir -p "$O/prova/app/engines"
echo "compiler: $("$CC" --version | head -1)"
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
