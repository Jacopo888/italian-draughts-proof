#!/bin/bash
# Shared part of the Kingsrow measures on the hard exits (docs/worklog/ALTERNATIVES_OF_X.md, "Kingsrow on
# the hard exits"). Sourced by gestore7_kr28.sh and gestore7_kr7.sh. Counts only: no repeats.
source manager/bench/cluster/gestore7_comune.sh
cat manager/bench/_privati/gestore7_duri.txt >> "$LISTA6"
PRIMA=/work/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/sol/gestore7b/out/37073          # earlier references, read only
LARGO7="--processi 7 --finestra 42"                          # logical width 7 (168 = 6 x 28 -> 42 = 6 x 7)

# ---- Kingsrow under Wine: host, prefix, conventions (steps 1, 2, 5 of lavoro_valida.sh)
source "$SRC/tools/ordine_mosse/wine/cluster/comune.sh"
K=$OUT/kingsrow
mkdir -p "$K" "$LAVORO/lavoro" "$BIN" "$SCRATCH/cwd"
touch "$K/posizioni.txt"
# Kingsrow cache of earlier jobs (37099: 426 positions). Same settings, same log name: the engine
# is asked only for positions it has not scored yet. Private, outside git.
if [ -d manager/bench/_privati/gestore7_kr_cache ]; then
    cp manager/bench/_privati/gestore7_kr_cache/posizioni-*.jsonl "$K/" 2>/dev/null || true
    cat manager/bench/_privati/gestore7_kr_cache/posizioni.txt >> "$K/posizioni.txt" 2>/dev/null || true
fi
controlla_motore
apptainer exec --contain --no-home --cleanenv --bind "$WSRC:/s:ro" --bind "$BIN:/o" "$SIF" bash /s/compila.sh /s /o
apptainer_base
"${APPT[@]}" bash /kr/script/kr_prefisso.sh /kr/lavoro/modello
LANCIO=("${APPT[@]}" /kr/script/kr_avvia.sh /kr/lavoro/modello /kr/lavoro/prefissi)
CMD=$(come_json "${LANCIO[@]}" /kr/bin/kr_ospite.exe 'Z:\kr\app')
G=(python3 -I -B "$SRC/tools/ordine_mosse/kingsrow_guida.py" --eseguo-kingsrow)
COMUNE=(--motore ospite --comando "$CMD" --app "$KR_APP" --db 'Z:\kr\db' --cartella "$K" --cwd "$SCRATCH/cwd"
        --convenzioni "$K/convenzioni.json" --max-pezzi 8)
"${G[@]}" valida "${COMUNE[@]}" | tee "$K/valida.txt"

# punteggi FILE...: add the positions (oracolo_x.py posizioni output) and score the new ones at 1 s.
# ORACOLO is then the frozen score file of all positions seen so far (the engine log is the cache).
punteggi() {
    cat "$@" "$K/posizioni.txt" | sort -u > "$K/posizioni.nuove" && mv "$K/posizioni.nuove" "$K/posizioni.txt"
    "${G[@]}" posizioni "${COMUNE[@]}" --paralleli "$NCPUS" --posizioni "$K/posizioni.txt" \
        --uscita "$K/oracolo.txt" | tee -a "$K/posizioni.log"
    ORACOLO="$K/oracolo.$(wc -l < "$K/posizioni.txt").txt"
    cp "$K/oracolo.txt" "$ORACOLO"
}
posizioni_di() {   # run folders -> stdout
    python3 -I -B tools/ordine_mosse/oracolo_x.py posizioni "$@"
}

# corsa TARGET TAG MINUTES WORKERS "crea extra" "esegui extra"
corsa() {
    local t=$1 tag=$2 minuti=$3 np=$4 crea=$5 es=$6
    local tmp="$SCRATCH/mp-$t-$tag" out="$OUT/$t-$tag" stallo=30
    # 37096: at 7 workers a run can go 30 minutes without a new radice line and still close (SAB_21_22_061
    # B closed in 158 minutes, A and O were stopped at 67-72): below 28 workers only the cap stops a run
    [ "$np" -lt 28 ] && stallo=0
    mkdir -p "$out"
    awk -v m="$minuti" -v t="$t" '$1 == t {$8=m; print; exit}' "$LISTA6" > "$tmp.lista"
    test -s "$tmp.lista"
    echo "== $t $tag $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg) P $np crea [$crea] esegui [$es]"
    python3 -I -B manager/bench/minipilota.py --lista "$tmp.lista" \
        --solver "$DAMA_SOLVER" --verify "$DAMA_VERIFY" --egdb-tool "$DAMA_EGDB_TOOL" --db "$DAMA_EGDB_FULL" \
        --processi "$np" --mib-tabella 0 --tmp "$tmp" --uscita "$out" --budget-max-fattore 256 \
        --etichetta "$tag" --tieni --ferma-radice-min "$stallo" --opzioni-lavoratore "$LAVORATORE_RACC" \
        --crea-opzioni "$CREA_RACC $SL $crea" --esegui-opzioni "$ESEGUI_RACC $es"
    python3 - "$out/$t/riassunto.json" <<'PY'
import json
import sys

with open(sys.argv[1]) as f:
    r = json.load(f)
v = (r["verifica_isolata"] or {}).get("verdetto")
if r["meta"]["rapporto"].get("esito") in ("NON_PERDE", "PERDE") and v != "VALIDO":
    raise SystemExit(f"certificato non valido: {v}")
PY
    rm -rf -- "$tmp" "$tmp.lista"
}
# several runs at once (7 workers each): corsa arguments separated by ";" in one string each
insieme() {
    local pids=() a
    for a in "$@"; do
        IFS=';' read -r t tag m np cr es <<< "$a"
        corsa "$t" "$tag" "$m" "$np" "$cr" "$es" > "$OUT/corsa.$t-$tag.log" 2>&1 &
        pids+=($!)
    done
    for a in "${pids[@]}"; do wait "$a" || echo "una corsa e' fallita (vedere corsa.*.log)"; done
    cat "$OUT"/corsa.*.log > "$OUT/corse.log"
    tabella7
}
