# comune.sh -- definitions shared by the scripts of Kingsrow under Wine (docs/worklog/KINGSROW_ON_THE_CLUSTER.md).
# Included with `source`; on the compute node SRC and SCRATCH are needed (sol_job.sh defines them).

W=/work/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/wine                 # everything persistent, outside git
SIF=$W/kingsrow_wine.sif                    # the image (1_costruisci_immagine.sh)
KR_APP=$W/kr/app                            # egdb64.dll + engines/ (copia_sul_cluster.sh), read only
INGRESSI=$W/ingressi                        # lotto_pc.jsonl, convenzioni_pc.json, libro_campione.tsv
SSH_CLUSTER="ssh -o BatchMode=yes -o ConnectTimeout=20 ${DAMA_CLUSTER_HOST:?ssh host of the cluster, see PUBLIC_SNAPSHOT.md}"

IMPRONTA_KR=91fbbd16ce36c2997493318b3ee9872bd564930d3fd6c2586d1bb82442e05de3
IMPRONTA_EGDB=eb3dadda930cd4215f8c658c1683bbecd38391953aacfd2ff2c39f40b7d772f3

# On the node: folders of the job (local disk, deleted by sol_job.sh at the end of the job)
if [ -n "${SCRATCH:-}" ]; then
    LAVORO=$SCRATCH/wine                    # mounted on /kr/lavoro: model prefix and prefixes of the engines
    BIN=$LAVORO/bin                         # host built in this job, mounted on /kr/bin
    WSRC=$SRC/tools/ordine_mosse/wine       # scripts and sources, mounted on /kr/script
fi
KR_DB=${KR_DB:-${DAMA_EGDB_FULL:-}}         # original 2-10 database, mounted on /kr/db (Z:\kr\db)
KR_RETE=${KR_RETE:-none}                    # none: container without network; host: fallback if 'none' fails
KR_PID=${KR_PID:-1}                         # 1: its own process space (everything dies with the container)

# The arguments of `apptainer exec` shared by all the launches, in the array APPT.
apptainer_base() {
    APPT=(apptainer exec --contain --no-home --cleanenv --pwd /)
    [ "$KR_PID" = 1 ] && APPT+=(--pid)
    [ "$KR_RETE" = none ] && APPT+=(--net --network none)
    [ -n "${KR_PREFISSO:-}" ] && APPT+=(--env "KR_PREFISSO=$KR_PREFISSO")
    APPT+=(--bind "$KR_APP:/kr/app:ro" --bind "$KR_DB:/kr/db:ro" --bind "$BIN:/kr/bin:ro"
           --bind "$WSRC:/kr/script:ro" --bind "$LAVORO/lavoro:/kr/lavoro" "$SIF")
}

# A bash array as a JSON list (for --comando of the guide and --lancio of the check).
come_json() {
    python3 -I -c 'import json, sys; print(json.dumps(sys.argv[1:]))' "$@"
}

# Check of the digests of the engine files in KR_APP (0 if right).
controlla_motore() {
    local a b
    a=$(sha256sum "$KR_APP/engines/kr_italian64.dll" 2>/dev/null | cut -c1-64)
    b=$(sha256sum "$KR_APP/egdb64.dll" 2>/dev/null | cut -c1-64)
    echo "kr_italian64.dll $a"
    echo "egdb64.dll       $b"
    [ "$a" = "$IMPRONTA_KR" ] && [ "$b" = "$IMPRONTA_EGDB" ]
}
