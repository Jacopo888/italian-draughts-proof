#!/bin/bash
# First experiment selected by accounting: stop irrelevant, unplanned run-ahead.
# B F F B per target. No cap, reservation or one-step rule is changed.
set -euo pipefail
start_load=$(awk -F'carico del nodo: ' 'NR==1 {split($2,a," "); print a[1]}' "$OUT/job.log")
[ -n "$start_load" ] || start_load=$(cut -d' ' -f1 /proc/loadavg)
if [ "${GESTORE5_CONDIVISO:-0}" != 1 ] && awk -v task_load="$start_load" -v cores="$NCPUS" 'BEGIN {exit !(task_load > cores)}'; then
    echo "CARICO_SUPERIORE_NCPUS: $start_load > $NCPUS; nessuna misura avviata"
    exit 0
fi
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
sha256sum manager/gestore/*.py solver/src/main.cpp solver/src/libro_guida.cpp solver/src/output.cpp > "$OUT/sorgenti.sha256"
sha256sum manager/bench/{analizza.py,lavoro_sprecato.py,riassunto_spreco.py} >> "$OUT/sorgenti.sha256"
for p in solver:dama_solver verify:dama_verify egdb_raw:egdb_tool; do
    d=${p%%:*}; t=${p##*:}
    cmake -S "$SRC/$d" -B "$SCRATCH/b-$d" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
    cmake --build "$SCRATCH/b-$d" --target "$t" >> "$OUT/build.log" 2>&1
    cp "$SCRATCH/b-$d/$t" "$BUILD/bin/$t"
done
export DAMA_SOLVER="$BUILD/bin/dama_solver" DAMA_VERIFY="$BUILD/bin/dama_verify" DAMA_EGDB_TOOL="$BUILD/bin/egdb_tool"
export DAMA_GESTORE_TMP="$SCRATCH/tests"
python3 -I -B manager/tests/test_spreco_review.py > "$OUT/pos_review.log" 2>&1
python3 -I -B manager/tests/test_spreco_contabilita.py > "$OUT/pos_contabilita.log" 2>&1
export DAMA_GESTORE_CONTABILITA=1
export GESTORE5_BERSAGLI="${GESTORE5_BERSAGLI:-P14_0W P18_4W}"
awk -v minutes="${GESTORE5_MINUTI:-12}" 'NF && $1 !~ /^#/ {$8=minutes; print}' \
    "${GESTORE5_LISTA:-manager/bench/minipilota_scala.txt}" > "$SCRATCH/bersagli.txt"
timing_load_limit=$((NCPUS > 1 ? NCPUS - 1 : NCPUS))
for target in $GESTORE5_BERSAGLI; do
    for tag in B1 F1 F2 B2; do
        # A previous run can leave the one-minute load above the allocation.
        # Do not use such a start as a timing sample.
        for pause in $(seq 1 18); do
            load=$(cut -d' ' -f1 /proc/loadavg)
            [ "${GESTORE5_CONDIVISO:-0}" = 1 ] && break
            if awk -v task_load="$load" -v cores="$timing_load_limit" 'BEGIN {exit !(task_load <= cores)}'; then break; fi
            echo "ATTESA_CARICO $target $tag $load"
            sleep 10
        done
        [ "${GESTORE5_CONDIVISO:-0}" = 1 ] || awk -v task_load="$(cut -d' ' -f1 /proc/loadavg)" -v cores="$timing_load_limit" 'BEGIN {exit !(task_load <= cores)}' || {
            echo "CARICO_ALTO_PERSISTENTE: confronto interrotto prima della misura"; exit 1;
        }
        extra=""
        [[ $tag == F* ]] && extra="--ferma-anticipi si"
        echo "== $target $tag $(date +%T) carico $(cut -d' ' -f1-3 /proc/loadavg)"
        python3 -I -B manager/bench/minipilota.py --lista "$SCRATCH/bersagli.txt" --solo "$target" \
            --solver "$DAMA_SOLVER" --verify "$DAMA_VERIFY" --egdb-tool "$DAMA_EGDB_TOOL" --db "$DAMA_EGDB_FULL" \
            --processi 28 --mib-tabella 0 --tmp "$SCRATCH/mp" --uscita "$OUT/$target-$tag" --budget-max-fattore 256 \
            --etichetta "$tag" \
            --opzioni-lavoratore "--mib-tabella-max 4096 --tabella-crescente 500000 --lab-pezzi 3/2 --lab-pezzi-dn 3/2" \
            --crea-opzioni "--politica pn --finestra 168 --continuazione si --catena 0 --resoconto leggero --perdite indizio --dividi utile $extra" \
            --esegui-opzioni "--esecutore servizio --istantanea 20000 --memoria-gb 160 --sessioni 400 --anticipa si --gestione-sessioni costo"
        python3 - "$OUT/$target-B1/$target" "$OUT/$target-$tag/$target" <<'PY'
import gzip,json,os,sys
ref,cur=sys.argv[1:]
with open(cur+'/riassunto.json') as f: r=json.load(f)
with open(cur+'/spreco.json') as f: a=json.load(f)
assert a['contabilita_completa'],a['non_misurati']
with gzip.open(ref+'/decisioni.txt.gz','rt') as f: b=f.read().splitlines()
with gzip.open(cur+'/decisioni.txt.gz','rt') as f: c=f.read().splitlines()
assert b[:min(len(b),len(c))] == c[:min(len(b),len(c))], 'changed fixed prefix'
with open(ref+'/riassunto.json') as f: rr=json.load(f)
if r['verifica_isolata'] is not None:
    assert r['verifica_isolata']['verdetto'] == 'VALIDO'
    if rr['verifica_isolata'] is not None:
        assert b == c, 'different complete decision lists'
        assert r['meta']['rapporto']['certificato'] == rr['meta']['rapporto']['certificato']
else:
    assert os.environ.get('GESTORE5_APERTI') == '1', 'closing target did not close'
PY
    done
done
python3 - <<'PY'
import glob,gzip,json,os
for target in os.environ['GESTORE5_BERSAGLI'].split():
    reference=None
    certificate=None
    closed_reference=None
    for tag in ['B1','F1','F2','B2']:
        path=os.path.join(os.environ['OUT'],target+'-'+tag,target)
        d=json.load(open(path+'/riassunto.json'))
        s=json.load(open(path+'/spreco.json'))
        with gzip.open(path+'/decisioni.txt.gz','rt') as f: decisions=f.read()
        decisions=decisions.splitlines()
        if reference is None: reference=decisions
        common=min(len(reference),len(decisions))
        assert decisions[:common] == reference[:common], (target,tag,'changed fixed sequence')
        assert s['contabilita_completa'], s['non_misurati']
        if d['verifica_isolata'] is not None:
            assert d['verifica_isolata']['verdetto'] == 'VALIDO'
            current=d['meta']['rapporto']['certificato']
            if certificate is None: certificate=current
            assert current == certificate, (target,tag,'changed root certificate')
            if closed_reference is None: closed_reference=decisions
            assert decisions == closed_reference, (target,tag,'closed runs decided different lists')
        elif os.environ.get('GESTORE5_APERTI','0') != '1':
            raise AssertionError((target,tag,'closing target did not close'))
        print(target,tag,'wall',d['meta']['wall'],'exp',s['espansioni_fisiche'],s['categorie'])
print('CONFRONTO VERDE')
PY
