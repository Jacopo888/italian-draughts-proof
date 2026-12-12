# lavoro_valida.sh -- corpo del lavoro PBS di VALIDAZIONE di Kingsrow sotto Wine.
# Non si lancia da solo: lo incolla scripts/cluster/sol_job.sh in un lavoro, su un nodo con il DB 2-10:
#
#   SOL_FULLDB=1 scripts/cluster/sol_job.sh krwine 28 120 96 tools/ordine_mosse/wine/cluster/lavoro_valida.sh tools ref
#
# Prima: copia_sul_cluster.sh, 1_costruisci_immagine.sh (l'immagine), tutto approvato dall'utente.
# Variabili facoltative: KR_CAMPIONE (100), KR_PARALLELI (4, per confronta), KR_LIVELLI (1,7,14,21,28),
# KR_RETE (none|host), KR_PID (1|0), KR_PREFISSO (copia|collegamenti), KR_PASSI (es. "0 1 2 3": solo
# quei passi).  Si fermano al primo passo che non passa; i risultati tornano in _cluster/krwine/<id>/.
#
# Passi e criteri di uscita:
#   0 ambiente     nodo con DB 2-10 (192 file), impronte del motore giuste, istruzioni della CPU registrate
#   1 compila      kr_ospite.exe e la variante di prova compilati qui (impronte registrate)
#   2 prefisso     prefisso Wine modello creato senza display (codice 0, z: -> /)
#   3 ospite       DLL finte sotto Wine: "VERIFICA OSPITE: PASSA" (canale, eccezioni, impronte, uscita)
#   4 sonda        get gametype = 22, set dbpath accettato, nessun file nuovo nella cartella del motore
#   5 valida       VERDETTO 0, 1-2, 3 PASSA (4 se c'e' il campione del libro), mappatura e segno = PC
#   6 confronta 8  stesse posizioni del PC, max_dbpieces 8: soglie proposte (segno, rango, mossa)
#   7 confronta 10 le stesse con max_dbpieces 10: le differenze si concentrano sotto i 10 pezzi
#   8 velocita     kN/s con 1..28 motori (max_dbpieces 8; poi 1 e 14 con 10), memoria campionata
#   9 pulizia      nessun processo dell'ospite, di Wine o del contenitore rimasto in vita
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
stop() { echo "STOP al passo $1: $2"; exit 1; }
passo() { echo; echo "== passo $1: $2  ($(date +%T))"; }

apptainer_base
LANCIO=("${APPT[@]}" /kr/script/kr_avvia.sh /kr/lavoro/modello /kr/lavoro/prefissi)
CMD=$(come_json "${LANCIO[@]}" /kr/bin/kr_ospite.exe 'Z:\kr\app')
G=(python3 -I -B "$SRC/tools/ordine_mosse/kingsrow_guida.py" --eseguo-kingsrow)
COMUNE=(--motore ospite --comando "$CMD" --app "$KR_APP" --db 'Z:\kr\db' --cartella "$K" --cwd "$SCRATCH/cwd"
        --convenzioni "$K/convenzioni.json")
echo "comando dell'ospite: $CMD"

if fai 0; then
    passo 0 ambiente
    lscpu | grep -E '^(Model name|CPU\(s\)|Thread|Core|Socket|NUMA node\(s\))'
    echo "istruzioni: $(grep -o -w -E 'sse4_2|popcnt|avx|avx2|bmi1|bmi2|lzcnt|avx512f' /proc/cpuinfo | sort -u | tr '\n' ' ')"
    echo "CPU concesse al lavoro: $(python3 -c 'import os; print(sorted(os.sched_getaffinity(0)))')"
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
    echo "avvio e chiusura di un ospite (contenitore + prefisso + Wine): $(( ($(date +%s%N) - T0) / 1000000 )) ms"
fi

# (ciclo di campionamento della memoria per i passi con il motore vero)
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
        || echo "ATTENZIONE: confronto db8 sotto le soglie proposte (si prosegue: decide l'utente)"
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
    if [ -n "$RIMASTI" ]; then echo "$RIMASTI"; stop 9 "processi rimasti dopo la fine della guida"; fi
    echo "nessun processo rimasto"
fi
echo "VALIDAZIONE: tutti i passi richiesti eseguiti"
)
echo "esito della validazione: $?"
