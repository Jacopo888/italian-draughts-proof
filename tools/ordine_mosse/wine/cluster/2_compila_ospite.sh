#!/bin/bash
# 2_compila_ospite.sh -- dal PC (Git Bash): compila kr_ospite.exe nel contenitore, sul nodo di LOGIN
# (tre file C piccoli: pochi secondi, nessun download, nessuna esecuzione di Wine o del motore).
#
#   tools/ordine_mosse/wine/cluster/2_compila_ospite.sh
#
# Uscita: /work/<user>/dama/wine/bin/{kr_ospite.exe, kr_ospite_prova.exe, prova/, impronte.txt},
# la copia persistente per gli usi successivi (gestore).  Il lavoro di validazione ricompila comunque
# dai sorgenti copiati, nel suo disco locale, e registra le impronte: cosi' l'eseguibile provato e'
# sempre quello dei sorgenti di quel lavoro.
# Criterio di uscita: codice 0 e impronte.txt con quattro righe.
set -euo pipefail
QUI=$(cd "$(dirname "$0")" && pwd)
# shellcheck source=comune.sh
source "$QUI/comune.sh"
tar -C "$QUI/.." -cf - kr_ospite.c compila.sh prova/kr_finto.c prova/egdb_finto.c \
    | $SSH_CLUSTER "rm -rf $W/src && mkdir -p $W/src $W/bin && tar -xf - -C $W/src"
$SSH_CLUSTER "nice -n 19 apptainer exec --contain --no-home --cleanenv --bind $W/src:/s:ro --bind $W/bin:/o $SIF bash /s/compila.sh /s /o"
