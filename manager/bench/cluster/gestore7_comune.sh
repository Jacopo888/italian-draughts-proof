#!/bin/bash
# Shared by the gestore7 count and wall-time jobs.
source manager/bench/cluster/gestore6_comune.sh
test "$NCPUS" -eq 28
export DAMA_GESTORE_CONTABILITA=1
SL="--consumo stima --linea dividi"

corsa7() {
    local t=$1 tag=$2 minuti=$3 opzioni=$4
    local tmp="$SCRATCH/mp-$t-$tag" out="$OUT/$t-$tag"
    attendi_carico
    mkdir -p "$out"
    awk -v m="$minuti" -v t="$t" '$1 == t {$8=m; print; exit}' "$LISTA6" > "$tmp.lista"
    test -s "$tmp.lista"
    echo "== $t $tag $(date +%T) carico $(cat /proc/loadavg) opzioni [$opzioni]"
    python3 -I -B manager/bench/minipilota.py --lista "$tmp.lista" \
        --solver "$DAMA_SOLVER" --verify "$DAMA_VERIFY" --egdb-tool "$DAMA_EGDB_TOOL" --db "$DAMA_EGDB_FULL" \
        --processi "$NCPUS" --mib-tabella 0 --tmp "$tmp" --uscita "$out" --budget-max-fattore 256 \
        --etichetta "$tag" --tieni --ferma-radice-min 25 --opzioni-lavoratore "$LAVORATORE_RACC" \
        --crea-opzioni "$CREA_RACC $SL $opzioni" --esegui-opzioni "$ESEGUI_RACC"
    python3 - "$out/$t/riassunto.json" <<'PY'
import json
import sys

with open(sys.argv[1]) as f:
    r = json.load(f)
v = (r["verifica_isolata"] or {}).get("verdetto")
if r["meta"]["rapporto"].get("esito") in ("NON_PERDE", "PERDE") and v != "VALIDO":
    raise SystemExit(f"certificato non valido: {v}")
PY
    rm -rf -- "$tmp"
}

tabella7() {
    python3 -I -B manager/bench/blocco_tabella.py "$OUT" > "$OUT/tabella.txt"
}
