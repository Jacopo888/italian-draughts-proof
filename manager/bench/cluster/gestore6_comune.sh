#!/bin/bash
# Shared part of the gestore6 jobs (docs/worklog/MANAGER_STALL.md). Sourced by gestore6_NN_*.sh.
# Recommended configuration of docs/worklog/SINGLE_CHAIN.md section 5 (F off), 28 workers,
# --memoria-gb 160 in a 190 GB job.  Binaries are built once per source hash in $BUILD/bin6.
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME"
echo "inizio $(date +%T) nodo $(hostname -s) carico $(cut -d' ' -f1-3 /proc/loadavg)"
h=$(find solver verify egdb_raw core egdb -type f \( -name '*.cpp' -o -name '*.c' -o -name '*.h' -o -name '*.hpp' \
        -o -name 'CMakeLists.txt' -o -name '*.cmake' \) 2>/dev/null | LC_ALL=C sort | xargs cat | sha256sum | cut -c1-16)
B6="$BUILD/bin6/$h"
if [ ! -x "$B6/dama_solver" ] || [ ! -x "$B6/dama_verify" ] || [ ! -x "$B6/egdb_tool" ]; then
    mkdir -p "$B6"
    for p in solver:dama_solver verify:dama_verify egdb_raw:egdb_tool; do
        d=${p%%:*}; t=${p##*:}
        cmake -S "$SRC/$d" -B "$SCRATCH/b-$d" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
        cmake --build "$SCRATCH/b-$d" --target "$t" >> "$OUT/build.log" 2>&1
        cp "$SCRATCH/b-$d/$t" "$B6/$t"
    done
fi
echo "binari $B6"
sha256sum manager/gestore/*.py "$B6"/* > "$OUT/sorgenti.sha256"
export DAMA_SOLVER="$B6/dama_solver" DAMA_VERIFY="$B6/dama_verify" DAMA_EGDB_TOOL="$B6/egdb_tool"
export DAMA_GESTORE_TMP="$SCRATCH/tests"
LISTA6="$SCRATCH/lista6.txt"
cat manager/bench/_privati/blocco.txt manager/bench/_privati/l20.txt manager/bench/minipilota_scala.txt > "$LISTA6"
CREA_RACC="--politica pn --finestra 168 --continuazione si --catena 0 --resoconto leggero --perdite indizio --dividi utile"
ESEGUI_RACC="--esecutore servizio --istantanea 20000 --memoria-gb 160 --sessioni 400 --anticipa si --gestione-sessioni costo"
LAVORATORE_RACC="--mib-tabella-max 4096 --tabella-crescente 500000 --lab-pezzi 3/2 --lab-pezzi-dn 3/2"

attendi_carico() {
    local limite=$((NCPUS > 1 ? NCPUS - 1 : NCPUS)) load
    for pause in $(seq 1 30); do
        load=$(cut -d' ' -f1 /proc/loadavg)
        if awk -v l="$load" -v c="$limite" 'BEGIN {exit !(l <= c)}'; then return 0; fi
        echo "ATTESA_CARICO $load"
        sleep 10
    done
    echo "CARICO_ALTO_PERSISTENTE $(cut -d' ' -f1-3 /proc/loadavg)"
}

campiona_stato() {   # state folder, output file: `dama_gestore stato` every 3 minutes (read only)
    local t0=$SECONDS
    while sleep 180; do
        [ -f "$1/CONFIG" ] || continue
        { echo "== $((SECONDS - t0)) s carico $(cut -d' ' -f1-3 /proc/loadavg)"
          timeout 120 python3 -I -B manager/dama_gestore.py stato "$1" 2>&1 | head -20; } >> "$2" || true
    done
}

# corsa <target> <tag> <minutes> [extra crea options] [extra esegui options]
# GESTORE6_GESTORE=<dama_gestore.py> runs another manager (the frozen one of gestore6_base.tar).
corsa() {
    local target=$1 tag=$2 minuti=$3 crea_extra=${4:-} esegui_extra=${5:-}
    local tmp="$SCRATCH/mp-$tag" out="$OUT/$target-$tag"
    attendi_carico
    awk -v m="$minuti" -v t="$target" 'NF && $1 !~ /^#/ && $1 == t {$8=m; print}' "$LISTA6" > "$SCRATCH/bersaglio.txt"
    [ -s "$SCRATCH/bersaglio.txt" ] || { echo "bersaglio sconosciuto $target"; return 1; }
    mkdir -p "$out"
    echo "== $target $tag $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg) crea+[$crea_extra] esegui+[$esegui_extra]"
    campiona_stato "$tmp/$target" "$out/stato.log" &
    local sidecar=$!
    python3 -I -B manager/bench/minipilota.py --lista "$SCRATCH/bersaglio.txt" --solo "$target" \
        --solver "$DAMA_SOLVER" --verify "$DAMA_VERIFY" --egdb-tool "$DAMA_EGDB_TOOL" --db "$DAMA_EGDB_FULL" \
        --processi 28 --mib-tabella 0 --tmp "$tmp" --uscita "$out" --budget-max-fattore 256 --etichetta "$tag" --tieni \
        ${GESTORE6_GESTORE:+--gestore "$GESTORE6_GESTORE"} \
        --opzioni-lavoratore "$LAVORATORE_RACC" \
        --crea-opzioni "$CREA_RACC $crea_extra" \
        --esegui-opzioni "$ESEGUI_RACC $esegui_extra" || echo "minipilota $target $tag: codice $?"
    kill "$sidecar" 2>/dev/null || true
    wait "$sidecar" 2>/dev/null || true
    python3 -I -B manager/bench/blocco_figli.py "$tmp/$target" "$out/$target/figli.txt.gz" || true
    rm -rf "$tmp"
    echo "== fine $target $tag $(date +%T)"
}

# confronta <target> <tag A> <tag B>: the same decided jobs and the same root certificate,
# with the verdict of the check in a folder holding only the closure.
confronta() {
    python3 - "$OUT/$1-$2/$1" "$OUT/$1-$3/$1" <<'PY'
import gzip, json, sys
a, b = sys.argv[1:]
ra, rb = (json.load(open(x + '/riassunto.json')) for x in (a, b))
da, db = (gzip.open(x + '/decisioni.txt.gz', 'rt').read().split() for x in (a, b))
ca, cb = (r['meta']['rapporto'].get('certificato') for r in (ra, rb))
va, vb = ((r.get('verifica_isolata') or {}).get('verdetto') for r in (ra, rb))
ok = da == db and ca == cb and va == vb
print('CONFRONTO', a.split('/')[-2], b.split('/')[-2], 'lavori', len(da), len(db), 'stessi' if da == db else 'DIVERSI',
      'certificato', 'stesso' if ca == cb else 'DIVERSO', va, vb, 'VERDE' if ok else 'ROSSO')
PY
}
