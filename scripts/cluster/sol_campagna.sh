#!/bin/bash
# Variante di sol_job.sh per le PROVE degli strumenti della campagna (docs/CAMPAGNA.md): uguale in tutto,
# piu' una cartella sul disco locale del nodo che NON viene cancellata a fine lavoro:
#   ARCHIVIO=/scratch_local/<user>/dama/campagna/<etichetta>   (certificati e stato fra un lavoro e l'altro)
# Rifiuta gli script con ritorni a capo di Windows (qsub li rifiuterebbe senza messaggio).
# Non avvia la campagna: stessi limiti di sol_job.sh (28 core, 120 minuti, 200 GB, un lavoro per etichetta).
#
# Uso (da Git Bash, dalla radice della copia di lavoro):
#   scripts/cluster/sol_job.sh <etichetta> <ncpus> <minuti> <mem_gb> <script_del_lavoro.sh> <cartella> [<cartella> ...]
#
#   <etichetta>     nome breve, solo lettere minuscole, cifre e '-'  (es. egdb)
#   <ncpus>         1..28
#   <minuti>        1..120  (tempo massimo del lavoro)
#   <mem_gb>        1..200
#   <script>        file bash locale con i comandi da eseguire sul nodo
#   <cartella>...   cartelle della copia di lavoro da copiare sul cluster (es. core egdb egdb_raw)
#
# Che cosa fa:
#   1. copia le cartelle indicate in /work/<user>/dama/sol/<etichetta>/src (sostituendole);
#   2. invia UN lavoro alla coda `cpu` con le risorse dichiarate, nome sol-<etichetta>;
#   3. aspetta che finisca e riporta in locale i risultati in _cluster/<etichetta>/<id>/.
#
# Dentro lo script del lavoro sono definite:
#   SRC  cartella dei sorgenti copiati          OUT  cartella dei risultati (viene riportata in locale)
#   BUILD cartella di compilazione (persistente tra un lavoro e l'altro)
#   DAMA_EGDB_DIR database 2-8 pezzi (sola lettura)      NCPUS numero di core richiesti
#   SCRATCH  cartella sul disco locale del nodo (molto spazio, cancellata a fine lavoro): metti QUI i file
#            temporanei o derivati grandi; TMPDIR punta a $SCRATCH/tmp. /work ha una quota di 50 GB condivisa
#            con tutto il progetto: se si riempie, i lavori di tutti falliscono in scrittura.
#   DAMA_EGDB_FULL database completo 2-10 pezzi (sola lettura), definita solo sui nodi che ne hanno una copia
#
# Variabili d'ambiente facoltative per chi lancia:
#   SOL_FULLDB=1    sceglie un nodo che ha una copia del database completo (il piu' libero fra quelli);
#   SOL_HOST=cpuNN  forza un nodo preciso.
# Su un nodo occupato da altri lavori i tempi sono meno affidabili: il carico e' scritto in job.log.
#
# Limiti imposti qui (non aggirarli): solo coda `cpu`; al più 28 core, 120 minuti, 200 GB;
# al più un lavoro sol-<etichetta> alla volta; scrive solo sotto /work/<user>/dama/sol/<etichetta>.
# Non tocca nessun altro lavoro in coda.
set -euo pipefail

[ $# -ge 6 ] || { sed -n 2,24p "$0"; exit 2; }
TAG=$1; NCPUS=$2; MIN=$3; MEM=$4; JOB=$5; shift 5
[[ $TAG =~ ^[a-z0-9-]{1,20}$ ]] || { echo "etichetta non valida" >&2; exit 2; }
[[ $NCPUS =~ ^[0-9]+$ && $NCPUS -ge 1 && $NCPUS -le 28 ]] || { echo "ncpus fuori da 1..28" >&2; exit 2; }
[[ $MIN =~ ^[0-9]+$ && $MIN -ge 1 && $MIN -le 120 ]] || { echo "minuti fuori da 1..120" >&2; exit 2; }
[[ $MEM =~ ^[0-9]+$ && $MEM -ge 1 && $MEM -le 200 ]] || { echo "mem_gb fuori da 1..200" >&2; exit 2; }
[ -f "$JOB" ] || { echo "script del lavoro non trovato: $JOB" >&2; exit 2; }
if ! tr -d '\r' < "$JOB" | cmp -s - "$JOB"; then echo "lo script del lavoro ha ritorni a capo di Windows (CRLF): convertilo in LF, altrimenti qsub lo rifiuta" >&2; exit 2; fi
for d in "$@"; do
  [[ $d =~ ^[a-z0-9_]{1,30}$ ]] || { echo "nome di cartella non ammesso (solo cartelle della radice, es. core): $d" >&2; exit 2; }
  [ -d "$d" ] || { echo "cartella non trovata: $d" >&2; exit 2; }
done

SSH="ssh -o BatchMode=yes -o ConnectTimeout=20 ${DAMA_CLUSTER_HOST:?ssh host of the cluster, see PUBLIC_SNAPSHOT.md}"
R=/work/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/sol/$TAG

if $SSH "bash -lc 'qstat -u \$USER 2>/dev/null'" 2>/dev/null | grep -q " sol-$TAG "; then
  echo "c'e' gia' un lavoro sol-$TAG in coda o in esecuzione: aspetta che finisca" >&2; exit 3
fi

# 1. copia dei sorgenti
USO=$($SSH "bash -lc 'quota -s 2>/dev/null'" 2>/dev/null | awk '$1 == "/dev/sdc" {print $2 " usati su " $3 " (limite " $4 ")"}')
echo "spazio in /work: ${USO:-non letto}"
$SSH "mkdir -p $R/src $R/build $R/out $R/tmp && cd $R/src && rm -rf $(printf '%q ' "$@")" 2>/dev/null || { echo "ERRORE: non riesco a preparare $R sul cluster (collegamento o spazio in /work esaurito)" >&2; exit 6; }
tar --exclude='__pycache__' --exclude='*.pyc' --exclude='_cluster' -cf - "$@" | $SSH "tar -xf - -C $R/src" 2>/dev/null || { echo "ERRORE: copia dei sorgenti sul cluster fallita (collegamento o spazio in /work esaurito)" >&2; exit 6; }

# 2. lavoro PBS. Si sceglie un nodo cpu senza altri lavori, perche' sul nodo condiviso
#    (thread gemelli e memoria occupati da altri) i tempi vengono falsati anche di 3 volte.
if [[ ${SOL_FULLDB:-} == 1 && -z ${SOL_HOST:-} ]]; then
  # nodi con la copia completa, ordinati per numero di core liberi (decrescente)
  CON_DB=$($SSH 'for n in cpu01 cpu02 cpu03 cpu04 cpu05; do [ -f /scratch_$n/'"${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}"'/dama/db_2_10/.completo ] && echo $n; done; true' 2>/dev/null | tr '
' ' ')
  SOL_HOST=$($SSH "bash -lc 'pbsnodes -aSj 2>/dev/null'" 2>/dev/null | awk -v ok=" $CON_DB" '$1 ~ /^cpu[0-9]+$/ && index(ok, " " $1 " ") { split($7, c, "/"); print c[1], $1 }' | sort -rn | awk 'NR==1 {print $2}')
  echo "nodi con il database completo: $CON_DB-> scelto ${SOL_HOST:-nessuno}"
  [ -n "$SOL_HOST" ] || { echo "nessun nodo con il database completo" >&2; exit 4; }
fi
if [[ ${SOL_HOST:-} =~ ^cpu0[1-5]$ ]]; then
  HOST=$SOL_HOST; echo "nodo richiesto: $HOST"
  $SSH "bash -lc 'pbsnodes -aSj 2>/dev/null'" 2>/dev/null | awk -v h=$HOST '$1 == h {print "  lavori gia presenti sul nodo: " $3}'
else
HOST=$($SSH "bash -lc 'pbsnodes -aSj 2>/dev/null'" 2>/dev/null | awk '$1 ~ /^cpu[0-9]+$/ && $2 == "free" && $3 == 0 {print $1; exit}')
fi
if [ -n "$HOST" ]; then SEL=":host=$HOST"; echo "nodo libero scelto: $HOST"
else SEL=""; echo "ATTENZIONE: nessun nodo cpu libero, il lavoro condividera' un nodo: i tempi sono meno affidabili (guarda il carico scritto in job.log)"; fi
HH=$(printf '%02d:%02d:00' $((MIN / 60)) $((MIN % 60)))
{
  cat <<EOF
#!/bin/bash
#PBS -N sol-$TAG
#PBS -q cpu
#PBS -l select=1:ncpus=$NCPUS:mem=${MEM}gb$SEL
#PBS -l walltime=$HH
#PBS -j oe
#PBS -o $R/pbs.out
export SRC=$R/src BUILD=$R/build NCPUS=$NCPUS
export DAMA_CLUSTER_USER=${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}
export SCRATCH=/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/sol/$TAG/\${PBS_JOBID%%.*}
mkdir -p \$SCRATCH/tmp && export TMPDIR=\$SCRATCH/tmp
export ARCHIVIO=/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/$TAG
mkdir -p \$ARCHIVIO
export DAMA_EGDB_DIR=/work/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/db_2_8/app
[ -f /scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/db_2_10/.completo ] && export DAMA_EGDB_FULL=/scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/db_2_10
J=\${PBS_JOBID%%.*}
export OUT=$R/out/\$J
mkdir -p \$OUT
cd \$SRC
exec > \$OUT/job.log 2>&1
echo "nodo \$(hostname)  inizio \$(date)  g++ \$(g++ -dumpfullversion)  carico del nodo: \$(cut -d' ' -f1-3 /proc/loadavg)"
# ---- comandi dell'agente ----
EOF
  cat "$JOB"
  cat <<'EOF'

# ---- fine comandi dell'agente ----
echo "fine $(date)"
rm -rf "$SCRATCH"
touch $OUT/FINITO
EOF
} | $SSH "cat > $R/job.pbs"
ID=$($SSH "bash -lc 'cd $R && rm -f pbs.out && qsub job.pbs'" 2>/dev/null)
J=${ID%%.*}
[[ $J =~ ^[0-9]+$ ]] || { echo "invio fallito: $ID" >&2; exit 4; }
echo "inviato lavoro $ID (sol-$TAG, $NCPUS core, $MIN min, $MEM GB)"

# 3. attesa e ritiro dei risultati
LIM=$((MIN * 60 + 4 * 3600))   # il lavoro puo' restare in coda se i posti sono occupati
T=0
while ! $SSH "test -f $R/pbs.out" 2>/dev/null; do
  sleep 30; T=$((T + 30))
  [ $T -lt $LIM ] || { echo "attesa troppo lunga: il lavoro $ID e' ancora in coda o in esecuzione" >&2; exit 5; }
done
mkdir -p "_cluster/$TAG/$J"
$SSH "cd $R/out/$J && tar -cf - ." 2>/dev/null | tar -xf - -C "_cluster/$TAG/$J"
echo "risultati in _cluster/$TAG/$J/"
if [ -f "_cluster/$TAG/$J/FINITO" ]; then echo "lavoro completato"; else echo "ATTENZIONE: il lavoro non e' arrivato in fondo (tempo scaduto o errore)"; fi
tail -n 40 "_cluster/$TAG/$J/job.log"
