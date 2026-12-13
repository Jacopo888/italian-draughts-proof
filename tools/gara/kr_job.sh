# kr_job.sh -- docs/worklog/X_MOVE_RACE.md: Kingsrow (unmodified engine, host under Wine) on the root moves of X of the step-1 exits
# tools/gara/kr_posizioni.txt at 1 s and 10 s.  Body of a PBS job pasted by scripts/cluster/sol_job.sh on a
# node with the 2-10 database (not cpu05):
#   SOL_FULLDB=1 SOL_HOST=cpu02 scripts/cluster/sol_job.sh garakr 8 30 32 tools/gara/kr_job.sh tools ref
# Same steps as manager/bench/cluster/gestore7_kr_comune.sh: compile the host, Wine prefix, `valida`, then the
# scores (kr_valuta.py).  Reads nothing of the campaign; writes only under OUT and SCRATCH.
set -u
source "$SRC/tools/ordine_mosse/wine/cluster/comune.sh"
K=$OUT/kingsrow
mkdir -p "$K" "$LAVORO/lavoro" "$BIN" "$SCRATCH/cwd"
controlla_motore || { echo "impronte del motore sbagliate"; exit 1; }
apptainer exec --contain --no-home --cleanenv --bind "$WSRC:/s:ro" --bind "$BIN:/o" "$SIF" bash /s/compila.sh /s /o \
    > "$K/compila.txt" 2>&1 || { echo "compilazione dell'ospite fallita"; exit 1; }
apptainer_base
"${APPT[@]}" bash /kr/script/kr_prefisso.sh /kr/lavoro/modello > "$K/prefisso.txt" 2>&1 || { echo "prefisso fallito"; exit 1; }
LANCIO=("${APPT[@]}" /kr/script/kr_avvia.sh /kr/lavoro/modello /kr/lavoro/prefissi)
CMD=$(come_json "${LANCIO[@]}" /kr/bin/kr_ospite.exe 'Z:\kr\app')
COMUNE=(--comando "$CMD" --app "$KR_APP" --db 'Z:\kr\db' --cartella "$K" --cwd "$SCRATCH/cwd"
        --convenzioni "$K/convenzioni.json" --max-pezzi 8)
echo "valida $(date +%T)"
python3 -I -B "$SRC/tools/ordine_mosse/kingsrow_guida.py" --eseguo-kingsrow valida --motore ospite "${COMUNE[@]}" \
    > "$K/valida.txt" 2>&1
tail -5 "$K/valida.txt"
echo "punteggi $(date +%T)"
python3 -I -B "$SRC/tools/gara/kr_valuta.py" --eseguo-kingsrow --posizioni "${KR_POSIZIONI:-$SRC/tools/gara/kr_posizioni.txt}" \
    --tempi "${KR_TEMPI:-1,10}" --paralleli "$NCPUS" "${COMUNE[@]}" > "${KR_USCITA:-$OUT/kr_punteggi.tsv}" 2> "$K/kr_valuta.err"
echo "codice $? $(date +%T)"
cat "${KR_USCITA:-$OUT/kr_punteggi.tsv}"
sleep 2
ps -u "$(id -u)" -o pid,cmd | grep -E 'kr_ospite|wineserver|kr_avvia' | grep -v grep && echo "PROCESSI RIMASTI" || echo "nessun processo rimasto"
