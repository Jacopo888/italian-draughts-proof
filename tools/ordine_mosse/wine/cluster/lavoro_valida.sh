# lavoro_valida.sh -- body of the PBS job for the VALIDATION of Kingsrow under Wine.
# Not launched on its own: scripts/cluster/sol_job.sh pastes it into a job, on a node with the 2-10 DB:
#
#   SOL_FULLDB=1 scripts/cluster/sol_job.sh krwine 28 120 96 tools/ordine_mosse/wine/cluster/lavoro_valida.sh tools ref
#
# Before: copia_sul_cluster.sh, 1_costruisci_immagine.sh (the image), all approved by the user.
# Optional variables: KR_CAMPIONE (100), KR_PARALLELI (4, for confronta), KR_LIVELLI (1,7,14,21,28),
# KR_RETE (none|host), KR_PID (1|0), KR_PREFISSO (copia|collegamenti), KR_PASSI (e.g. "0 1 2 3": only
# those steps).  They stop at the first step that does not pass; the results come back to _cluster/krwine/<id>/.
#
# Steps and exit criteria:
#   0 ambiente     node with the 2-10 DB (192 files), right engine digests, CPU instructions recorded
#   1 compila      kr_ospite.exe and the test variant built here (digests recorded)
#   2 prefisso     model Wine prefix created without a display (code 0, z: -> /)
#   3 ospite       fake DLLs under Wine: "VERIFICA OSPITE: PASSA" (channel, exceptions, digests, exit)
#   4 sonda        get gametype = 22, set dbpath accepted, no new file in the engine folder
#   5 valida       VERDETTO 0, 1-2, 3 PASSA (4 if the book sample is there), mapping and sign = PC
#   6 confronta 8  same positions as on the PC, max_dbpieces 8: proposed thresholds (sign, rank, move)
#   7 confronta 10 the same with max_dbpieces 10: the differences concentrate below 10 pieces
#   8 velocita     kN/s with 1..28 engines (max_dbpieces 8; then 1 and 14 with 10), memory sampled
#   9 pulizia      no process of the host, of Wine or of the container left alive
(
set -u
source "$SRC/tools/ordine_mosse/wine/cluster/comune.sh"
CAMPIONE=${KR_CAMPIONE:-100}
PARALLELI=${KR_PARALLELI:-4}
LIVELLI=${KR_LIVELLI:-1,7,14,21,28}
PASSI=${KR_PASSI:-"0 1 2 3 4 5 6 7 8 9"}
LIVELLI=$(echo "$LIVELLI" | tr ',' '\n' | awk -v n="$NCPUS" '$1 <= n' | paste -sd,)
K=$OUT/kingsrow
mkdir -p "$K" "$LAVORO/lavoro" "$BIN" "$SCRATCH/cwd"
fai() { [[ " $PASSI " == *" $1 "* ]]; }
stop() { echo "STOP at step $1: $2"; exit 1; }
passo() { echo; echo "== passo $1: $2  ($(date +%T))"; }

apptainer_base
LANCIO=("${APPT[@]}" /kr/script/kr_avvia.sh /kr/lavoro/modello /kr/lavoro/prefissi)
CMD=$(come_json "${LANCIO[@]}" /kr/bin/kr_ospite.exe 'Z:\kr\app')
G=(python3 -I -B "$SRC/tools/ordine_mosse/kingsrow_guida.py" --eseguo-kingsrow)
COMUNE=(--motore ospite --comando "$CMD" --app "$KR_APP" --db 'Z:\kr\db' --cartella "$K" --cwd "$SCRATCH/cwd"
        --convenzioni "$K/convenzioni.json")
echo "host command: $CMD"

if fai 0; then
    passo 0 ambiente
    lscpu | grep -E '^(Model name|CPU\(s\)|Thread|Core|Socket|NUMA node\(s\))'
    echo "instructions: $(grep -o -w -E 'sse4_2|popcnt|avx|avx2|bmi1|bmi2|lzcnt|avx512f' /proc/cpuinfo | sort -u | tr '\n' ' ')"
    echo "CPUs granted to the job: $(python3 -c 'import os; print(sorted(os.sched_getaffinity(0)))')"
    free -g | head -2
    apptainer --version
    python3 --version
    [ -f "$SIF" ] || stop 0 "manca l'immagine $SIF"
    sha256sum "$SIF"
    [ -n "$KR_DB" ] && [ -d "$KR_DB" ] || stop 0 "nodo senza database 2-10 (serve SOL_FULLDB=1)"
    echo "database: $KR_DB, $(ls "$KR_DB" | wc -l) voci, $(du -sh "$KR_DB" | cut -f1)"
    ls "$KR_DB" | head -5
    controlla_motore || stop 0 "impronte del motore diverse in $KR_APP"
    ls -la "$KR_APP" "$KR_APP/engines"
    ls -la "$INGRESSI" || true
fi

if fai 1; then
    passo 1 "compilazione dell'ospite"
    apptainer exec --contain --no-home --cleanenv --bind "$WSRC:/s:ro" --bind "$BIN:/o" "$SIF" bash /s/compila.sh /s /o \
        || stop 1 "compilazione fallita"
    cp "$BIN/impronte.txt" "$K/impronte_ospite.txt"
fi

if fai 2; then
    passo 2 "prefisso Wine modello"
    "${APPT[@]}" bash /kr/script/kr_prefisso.sh /kr/lavoro/modello || stop 2 "wineboot senza display fallito"
    du -sh "$LAVORO/lavoro/modello"
fi

if fai 3; then
    passo 3 "ospite con DLL finte sotto Wine"
    KR_SILENZIO=1 python3 -I -B "$WSRC/prova/verifica_ospite.py" --lancio "$(come_json "${LANCIO[@]}")" \
        --exe-prova /kr/bin/kr_ospite_prova.exe --exe-vero /kr/bin/kr_ospite.exe --app-finta 'Z:\kr\bin\prova\app' \
        | tee "$K/verifica_ospite.txt"
    grep -q "VERIFICA OSPITE: PASSA" "$K/verifica_ospite.txt" || stop 3 "l'ospite non passa la verifica con le DLL finte"
    T0=$(date +%s%N)
    printf 'PING\nESCI\n' | "${LANCIO[@]}" /kr/bin/kr_ospite_prova.exe 'Z:\kr\bin\prova\app' >/dev/null
    echo "start and stop of a host (container + prefix + Wine): $(( ($(date +%s%N) - T0) / 1000000 )) ms"
fi

# (memory sampling loop for the steps with the real engine)
( while sleep 15; do
      echo "$(date +%s) usata_MB=$(free -m | awk '/Mem:/ {print $3}') $(ps -u "$USER" -o rss=,comm= \
          | awk '/kr_ospite|wine|preloader/ {n++; s+=$1} END {printf "processi_wine=%d rss_MB=%.0f", n, s/1024}')"
  done ) > "$K/memoria.txt" 2>&1 &
CAMPIONATORE=$!
trap 'kill $CAMPIONATORE 2>/dev/null' EXIT

if fai 4; then
    passo 4 "sonda (motore vero, DB 2-10 con max_dbpieces 8)"
    "${G[@]}" sonda "${COMUNE[@]}" --max-pezzi 8 | tee "$K/sonda.txt"
    grep -q "ARRESTO" "$K/sonda.txt" && stop 4 "arresto durante la sonda"
    grep -E "^get gametype +-> 1 22" "$K/sonda.txt" >/dev/null || stop 4 "get gametype non risponde 22"
    grep -E "^set dbpath .* -> 1 " "$K/sonda.txt" >/dev/null || stop 4 "set dbpath non accettato"
    grep "file nuovi in $KR_APP" "$K/sonda.txt"
fi

if fai 5; then
    passo 5 "valida (motore vero, max_dbpieces 8)"
    LIBRO=("--grafo" "$INGRESSI/libro_campione.tsv")
    [ -f "$INGRESSI/libro_campione.tsv" ] || LIBRO=("--grafo" "$INGRESSI/manca")
    "${G[@]}" valida "${COMUNE[@]}" --max-pezzi 8 "${LIBRO[@]}" | tee "$K/valida.txt"
    for v in "VERDETTO 0 tipo di gioco: .* PASSA" "VERDETTO 1-2 mappatura: PASSA" "VERDETTO 3 segno: PASSA"; do
        grep -E "$v" "$K/valida.txt" >/dev/null || stop 5 "manca: $v"
    done
    python3 -I - "$K/convenzioni.json" "$INGRESSI/convenzioni_pc.json" <<'EOF' || stop 5 "convenzioni diverse dal PC"
import json, sys
c, p = (json.load(open(x)) for x in sys.argv[1:3])
print("cluster: mappatura %s segno %s | PC: mappatura %s segno %s" % (c["mappatura"], c["segno"], p["mappatura"], p["segno"]))
sys.exit(0 if (c["mappatura"], c["segno"]) == (p["mappatura"], p["segno"]) else 1)
EOF
fi

if fai 6; then
    passo 6 "confronto con il PC, max_dbpieces 8"
    "${G[@]}" confronta "${COMUNE[@]}" --max-pezzi 8 --etichetta db8 --riferimento "$INGRESSI/lotto_pc.jsonl" \
        --campione "$CAMPIONE" --paralleli "$PARALLELI" | tee "$K/confronta_db8.txt"
    grep -q "VERDETTO confronto confronto_db8: PASSA" "$K/confronta_db8.txt" \
        || echo "WARNING: db8 comparison below the proposed thresholds (going on: the user decides)"
fi

if fai 7; then
    passo 7 "confronto con il PC, max_dbpieces 10"
    "${G[@]}" confronta "${COMUNE[@]}" --max-pezzi 10 --etichetta db10 --riferimento "$INGRESSI/lotto_pc.jsonl" \
        --campione "$CAMPIONE" --paralleli "$PARALLELI" | tee "$K/confronta_db10.txt"
fi

if fai 8; then
    passo 8 "velocita (livelli $LIVELLI)"
    "${G[@]}" velocita "${COMUNE[@]}" --max-pezzi 8 --etichetta db8 --riferimento "$INGRESSI/lotto_pc.jsonl" \
        --livelli "$LIVELLI" --per-motore 4 | tee "$K/velocita_db8.txt"
    "${G[@]}" velocita "${COMUNE[@]}" --max-pezzi 10 --etichetta db10 --riferimento "$INGRESSI/lotto_pc.jsonl" \
        --livelli "1,$((NCPUS / 2))" --per-motore 4 | tee "$K/velocita_db10.txt"
fi

if fai 9; then
    passo 9 "pulizia"
    sleep 5
    RIMASTI=$(pgrep -u "$USER" -a -f 'kr_ospite|wineserver|kr_avvia|wine64-preloader' || true)
    if [ -n "$RIMASTI" ]; then echo "$RIMASTI"; stop 9 "processes left after the end of the guide"; fi
    echo "no process left"
fi
echo "VALIDATION: all the requested steps done"
)
echo "outcome of the validation: $?"
