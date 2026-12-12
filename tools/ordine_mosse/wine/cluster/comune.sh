# comune.sh -- definizioni comuni agli script di Kingsrow sotto Wine (docs/KINGSROW_SUL_CLUSTER.md).
# Si include con `source`; sul nodo di calcolo servono SRC e SCRATCH (li definisce sol_job.sh).

W=/work/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/wine                 # tutto cio' che e' persistente, fuori da git
SIF=$W/kingsrow_wine.sif                    # l'immagine (1_costruisci_immagine.sh)
KR_APP=$W/kr/app                            # egdb64.dll + engines/ (copia_sul_cluster.sh), sola lettura
INGRESSI=$W/ingressi                        # lotto_pc.jsonl, convenzioni_pc.json, libro_campione.tsv
SSH_CLUSTER="ssh -o BatchMode=yes -o ConnectTimeout=20 ${DAMA_CLUSTER_HOST:?ssh host of the cluster, see PUBLIC_SNAPSHOT.md}"

IMPRONTA_KR=91fbbd16ce36c2997493318b3ee9872bd564930d3fd6c2586d1bb82442e05de3
IMPRONTA_EGDB=eb3dadda930cd4215f8c658c1683bbecd38391953aacfd2ff2c39f40b7d772f3

# Sul nodo: cartelle del lavoro (disco locale, cancellato da sol_job.sh a fine lavoro)
if [ -n "${SCRATCH:-}" ]; then
    LAVORO=$SCRATCH/wine                    # montata in /kr/lavoro: prefisso modello e prefissi dei motori
    BIN=$LAVORO/bin                         # ospite compilato in questo lavoro, montato in /kr/bin
    WSRC=$SRC/tools/ordine_mosse/wine       # script e sorgenti, montati in /kr/script
fi
KR_DB=${KR_DB:-${DAMA_EGDB_FULL:-}}         # database 2-10 originale, montato in /kr/db (Z:\kr\db)
KR_RETE=${KR_RETE:-none}                    # none: contenitore senza rete; host: ripiego se 'none' fallisce
KR_PID=${KR_PID:-1}                         # 1: spazio dei processi proprio (tutto muore con il contenitore)

# Gli argomenti di `apptainer exec` comuni a tutti i lanci, nell'array APPT.
apptainer_base() {
    APPT=(apptainer exec --contain --no-home --cleanenv --pwd /)
    [ "$KR_PID" = 1 ] && APPT+=(--pid)
    [ "$KR_RETE" = none ] && APPT+=(--net --network none)
    [ -n "${KR_PREFISSO:-}" ] && APPT+=(--env "KR_PREFISSO=$KR_PREFISSO")
    APPT+=(--bind "$KR_APP:/kr/app:ro" --bind "$KR_DB:/kr/db:ro" --bind "$BIN:/kr/bin:ro"
           --bind "$WSRC:/kr/script:ro" --bind "$LAVORO/lavoro:/kr/lavoro" "$SIF")
}

# Un array bash come lista JSON (per --comando della guida e --lancio della verifica).
come_json() {
    python3 -I -c 'import json, sys; print(json.dumps(sys.argv[1:]))' "$@"
}

# Controllo delle impronte dei file del motore in KR_APP (0 se giuste).
controlla_motore() {
    local a b
    a=$(sha256sum "$KR_APP/engines/kr_italian64.dll" 2>/dev/null | cut -c1-64)
    b=$(sha256sum "$KR_APP/egdb64.dll" 2>/dev/null | cut -c1-64)
    echo "kr_italian64.dll $a"
    echo "egdb64.dll       $b"
    [ "$a" = "$IMPRONTA_KR" ] && [ "$b" = "$IMPRONTA_EGDB" ]
}
