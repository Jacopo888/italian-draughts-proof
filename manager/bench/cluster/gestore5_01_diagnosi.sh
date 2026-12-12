#!/bin/bash
# Part 1: two previously masked single-chain scenarios. No timings.
set -euo pipefail
export HOME="$SCRATCH/home" CMAKE_BUILD_PARALLEL_LEVEL="$NCPUS"
mkdir -p "$HOME" "$BUILD/bin"
for p in solver:dama_solver verify:dama_verify egdb_raw:egdb_tool; do
    d=${p%%:*}; t=${p##*:}
    cmake -S "$SRC/$d" -B "$SCRATCH/b-$d" -G Ninja -DCMAKE_BUILD_TYPE=Release >> "$OUT/build.log" 2>&1
    cmake --build "$SCRATCH/b-$d" --target "$t" >> "$OUT/build.log" 2>&1
    cp "$SCRATCH/b-$d/$t" "$BUILD/bin/$t"
done
export DAMA_SOLVER="$BUILD/bin/dama_solver" DAMA_VERIFY="$BUILD/bin/dama_verify"
export DAMA_EGDB_TOOL="$BUILD/bin/egdb_tool" DAMA_GESTORE_TMP="$SCRATCH/tests"
python3 -B - <<'PY'
import gzip, os, sys
sys.path.insert(0, 'manager/tests')
import test_continuazione as tc
from comune import crea
from gestore.principale import carica_stato
for seed, cap in [(7, 1), (31, 2)]:
    base = os.path.join(os.environ['SCRATCH'], 's%d' % seed)
    os.makedirs(base)
    _, _, opts = tc.grafo(base, seed, 60)
    opts[opts.index('--budget-max') + 1] = str(cap)
    opts += ['--politica', 'pn', '--continuazione', 'si', '--finestra', '4', '--resoconto', 'leggero',
             '--dividi', 'utile', '--catena', '0', '--catena-unica', 'si', '--opzioni-lavoratore',
             '--tabella-crescente 4 --voci-tabella 16 --mib-tabella 1']
    for n in [1, 3]:
        state = os.path.join(base, 'p%d' % n)
        trace = state + '.traccia'
        crea(state, *opts)
        rc, err = tc.esegui(state, '--esecutore', 'servizio', '--sessioni', '20', '--processi', str(n), '--traccia', trace)
        st, _ = carica_stato(state)
        print(seed, cap, n, 'rc', rc, err[-500:])
        print('catene', [(i[:16], st.lavori[i].prec[:16], st.lavori[i].budget) for i in st.ordine_lavori if st.lavori[i].prec])
        for line in open(trace):
            if any('\t' + e + '\t' in line for e in ['continua', 'sessione_inutile', 'abbandono', 'sospeso', 'decisione', 'consumo']):
                print(line.rstrip())
        with gzip.open(os.path.join(os.environ['OUT'], 's%d_p%d.tsv.gz' % (seed, n)), 'wt') as f:
            f.write(open(trace).read())
PY
echo 'DIAGNOSI COMPLETATA'
