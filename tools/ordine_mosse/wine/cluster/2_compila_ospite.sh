#!/bin/bash
# 2_compila_ospite.sh -- from the PC (Git Bash): builds kr_ospite.exe in the container, on the LOGIN node
# (three small C files: a few seconds, no download, no run of Wine or of the engine).
#
#   tools/ordine_mosse/wine/cluster/2_compila_ospite.sh
#
# Output: /work/<user>/dama/wine/bin/{kr_ospite.exe, kr_ospite_prova.exe, prova/, impronte.txt},
# the persistent copy for later uses (manager).  The validation job rebuilds anyway
# from the copied sources, on its local disk, and records the digests: so the executable tested is
# always that of the sources of that job.
# Exit criterion: code 0 and impronte.txt with four lines.
set -euo pipefail
QUI=$(cd "$(dirname "$0")" && pwd)
# shellcheck source=comune.sh
source "$QUI/comune.sh"
tar -C "$QUI/.." -cf - kr_ospite.c compila.sh prova/kr_finto.c prova/egdb_finto.c \
    | $SSH_CLUSTER "rm -rf $W/src && mkdir -p $W/src $W/bin && tar -xf - -C $W/src"
$SSH_CLUSTER "nice -n 19 apptainer exec --contain --no-home --cleanenv --bind $W/src:/s:ro --bind $W/bin:/o $SIF bash /s/compila.sh /s /o"
