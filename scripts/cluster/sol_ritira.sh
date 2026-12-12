#!/bin/bash
# Ritira in _cluster/<etichetta>/<id>/ i risultati (anche parziali) di un lavoro inviato con
# sol_lungo.sh o sol_job.sh. Sola lettura sul cluster: non tocca il lavoro.
# Uso (Git Bash, dalla radice della copia di lavoro):  scripts/cluster/sol_ritira.sh <etichetta> <id>
set -euo pipefail
[ $# -eq 2 ] || { sed -n 2,4p "$0"; exit 2; }
TAG=$1; J=$2
[[ $TAG =~ ^[a-z0-9-]{1,20}$ ]] || { echo "etichetta non valida" >&2; exit 2; }
[[ $J =~ ^[0-9]+$ ]] || { echo "id non valido" >&2; exit 2; }
SSH="ssh -o BatchMode=yes -o ConnectTimeout=20 ${DAMA_CLUSTER_HOST:?ssh host of the cluster, see PUBLIC_SNAPSHOT.md}"
R=/work/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/sol/$TAG
$SSH "test -d $R/out/$J" 2>/dev/null || { echo "ERRORE: cartella dei risultati non raggiungibile (collegamento caduto o id sbagliato)" >&2; exit 6; }
mkdir -p "_cluster/$TAG/$J"
$SSH "cd $R/out/$J && tar -cf - . 2>/dev/null; true" 2>/dev/null | tar -xf - -C "_cluster/$TAG/$J" || { echo "ERRORE: copia interrotta, riprova" >&2; exit 6; }
STATO=$($SSH "bash -lc 'qstat $J 2>/dev/null | tail -1'" 2>/dev/null | awk '{print $5}')
if [ -f "_cluster/$TAG/$J/FINITO" ]; then echo "lavoro $J completato"
elif [ -n "$STATO" ]; then echo "lavoro $J in coda o in esecuzione (stato $STATO)"
else echo "ATTENZIONE: lavoro $J non e' piu' in coda e non e' arrivato in fondo (tempo scaduto o errore)"; fi
echo "risultati in _cluster/$TAG/$J/"
