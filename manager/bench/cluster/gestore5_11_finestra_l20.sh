#!/bin/bash
# Existing CONFIG parameter only: 168 versus 28 on the supplied closing L20.
# A S S A; both use F. Stop S after a missing closure. No change to run-ahead.
set -euo pipefail
[ "$NCPUS" = 28 ] || exit 2
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS" DAMA_GESTORE_CONTABILITA=1
mkdir -p "$HOME" "$BUILD/bin"
sha256sum manager/gestore/*.py solver/src/{main.cpp,output.cpp,libro_guida.cpp,job.hpp} > "$OUT/sorgenti.sha256"
sha256sum manager/bench/{analizza.py,lavoro_sprecato.py,riassunto_spreco.py} >> "$OUT/sorgenti.sha256"
for p in solver:dama_solver verify:dama_verify egdb_raw:egdb_tool; do
    d=${p%%:*}; t=${p##*:}
    cmake -S "$SRC/$d" -B "$SCRATCH/b-$d" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
    cmake --build "$SCRATCH/b-$d" --target "$t" >> "$OUT/build.log" 2>&1
    cp "$SCRATCH/b-$d/$t" "$BUILD/bin/$t"
done
run_one() {
    local tag=$1 window=$2 sessions=$3 minutes=$4 anticipation=si
    [ "$sessions" = 0 ] && anticipation=no
    for pause in $(seq 1 18); do
        if awk -v task_load="$(cut -d' ' -f1 /proc/loadavg)" 'BEGIN {exit !(task_load <= 27)}'; then break; fi
        echo "ATTESA_CARICO L20_4_B $tag $(cut -d' ' -f1 /proc/loadavg)"
        sleep 10
    done
    awk -v task_load="$(cut -d' ' -f1 /proc/loadavg)" 'BEGIN {exit !(task_load <= 27)}' || return 1
    awk -v minutes="$minutes" 'NF && $1 !~ /^#/ {$8=minutes; print}' manager/bench/_privati/l20.txt > "$SCRATCH/bersaglio.txt"
    echo "== L20_4_B $tag $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg) finestra $window sessioni $sessions"
    python3 -I -B manager/bench/minipilota.py --lista "$SCRATCH/bersaglio.txt" --solo L20_4_B \
        --solver "$BUILD/bin/dama_solver" --verify "$BUILD/bin/dama_verify" --egdb-tool "$BUILD/bin/egdb_tool" --db "$DAMA_EGDB_FULL" \
        --processi 28 --mib-tabella 0 --tmp "$SCRATCH/mp" --uscita "$OUT/L20_4_B-$tag" --budget-max-fattore 256 --etichetta "$tag" \
        --opzioni-lavoratore "--mib-tabella-max 4096 --tabella-crescente 500000 --lab-pezzi 3/2 --lab-pezzi-dn 3/2" \
        --crea-opzioni "--politica pn --finestra $window --continuazione si --catena 0 --resoconto leggero --perdite indizio --dividi utile --ferma-anticipi si" \
        --esegui-opzioni "--esecutore servizio --istantanea 20000 --memoria-gb 160 --sessioni $sessions --anticipa $anticipation --gestione-sessioni costo" || return 1
    python3 - "$OUT" "$tag" <<'PY'
import gzip,json,pathlib,sys
root,tag=pathlib.Path(sys.argv[1]),sys.argv[2]
p=root/('L20_4_B-'+tag)/'L20_4_B'
r=json.load(open(p/'riassunto.json')); a=json.load(open(p/'spreco.json'))
assert a['contabilita_completa'],a['non_misurati']
ref=root/('L20_4_B-'+('S1' if tag[0] in 'SZ' else 'A1'))/'L20_4_B'
if (ref/'riassunto.json').exists():
 rr=json.load(open(ref/'riassunto.json'))
 b=gzip.open(ref/'decisioni.txt.gz','rt').read().splitlines()
 c=gzip.open(p/'decisioni.txt.gz','rt').read().splitlines()
 assert b[:min(len(b),len(c))]==c[:min(len(b),len(c))], 'changed fixed prefix within one CONFIG'
 if r['verifica_isolata'] is not None and rr['verifica_isolata'] is not None:
  assert b==c, 'changed complete sequence within one CONFIG'
  assert r['meta']['rapporto']['certificato']==rr['meta']['rapporto']['certificato'], 'changed certificate within one CONFIG'
if r['verifica_isolata'] is None:
 if tag[0] in 'AZ': raise AssertionError('reference or from-scratch run did not close')
 print('FINESTRA_NEGATIVA',tag,'missing closure',r['meta']['wall'])
 sys.exit(4)
assert r['verifica_isolata']['verdetto']=='VALIDO'
print(tag,'wall',r['meta']['wall'],'exp',a['espansioni_fisiche'],a['categorie'])
PY
}
run_one A1 168 400 4
if run_one S1 28 400 4; then
    if run_one S2 28 400 4; then :; else [ "$?" = 4 ] || exit 1; fi
else
    [ "$?" = 4 ] || exit 1
fi
run_one A2 168 400 4
if python3 - "$OUT" <<'PY'
import json,pathlib,statistics,sys
p=pathlib.Path(sys.argv[1]); rows={}
for tag in ['A1','S1','S2','A2']:
 f=p/('L20_4_B-'+tag)/'L20_4_B'
 if not (f/'riassunto.json').exists(): sys.exit(1)
 r=json.load(open(f/'riassunto.json')); a=json.load(open(f/'spreco.json'))
 if r['verifica_isolata'] is None: sys.exit(1)
 rows[tag]=(r['meta']['wall'],a['espansioni_fisiche'])
bw,be=[statistics.median(rows[t][i] for t in ['A1','A2']) for i in [0,1]]
sw,se=[statistics.median(rows[t][i] for t in ['S1','S2']) for i in [0,1]]
print('FINESTRA_MEDIANE','wall',bw,sw,'esp',be,se,'delta',100*(sw/bw-1),100*(se/be-1))
sys.exit(0 if sw<=bw*.95 and se<=be*.9 else 1)
PY
then
    run_one Z0 28 0 6   # identical CONFIG, from scratch; mandatory for a promising result
fi
echo 'METRO_FINESTRA_COMPLETATO'
