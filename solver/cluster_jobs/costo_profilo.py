"""Small fixed ladder; raw logs and statistics survive, large outputs do not."""
import concurrent.futures as cf
import json
import os
from pathlib import Path
import resource
import shutil
import subprocess
import sys
import time

src, out, scratch = map(Path, (os.environ['SRC'], os.environ['OUT'], os.environ['SCRATCH']))
base = ['--lab-mobilita', 'entrambi', '--lab-valutazione', 'quiete', '--lab-val-a', '32', '--lab-val-b', '4',
        '--epsilon', '1/4', '--mib-archivio', '512', '--mib-tabella', '256', '--tabella-crescente', '500000']
jobs = [l.split() for l in (src / 'solver/lab2/validazione.txt').read_text().splitlines()
        if l.startswith(tuple('V%d_%d' % (p, i) for p in (14, 16, 18, 20, 22) for i in (0, 1)))]

def one(task):
    fields, guide, kind, rep = task
    name, fen, goal = fields[:3]
    tag = '%s_%s_%s_%s' % (name, guide, kind, rep)
    work = scratch / tag
    args = [sys.argv[1 if kind == 'rel' else 2], 'risolvi', '--fen', fen, '--obiettivo', goal, '--modo', 'indizi',
            '--db', 'kingsrow2', os.environ['DAMA_EGDB_FULL'], '--max-espansioni', '1000000',
            '--uscita', str(work)] + base
    if guide == 'p32': args += ['--lab-pezzi', '3/2', '--lab-pezzi-dn', '3/2']
    else: args += ['--lab2-modello', str(src / 'solver/lab2/modello.txt'), '--lab2-tau', '3/8']
    start = time.monotonic()
    with (out / (tag + '.stdout')).open('w') as so, (out / (tag + '.stderr')).open('w') as se:
        rc = subprocess.run(args, stdout=so, stderr=se, timeout=300).returncode
    stats = {}
    if (work / 'statistiche.txt').exists():
        shutil.copyfile(work / 'statistiche.txt', out / (tag + '.stats'))
        stats = dict(l.split(maxsplit=1) for l in (work / 'statistiche.txt').read_text().splitlines() if len(l.split()) >= 2)
    row = dict(tag=tag, rc=rc, wall=time.monotonic()-start, stats=stats)
    shutil.rmtree(work, ignore_errors=True)
    print(tag, rc, stats.get('espansioni'), stats.get('tempo_ricerca'), flush=True)
    return row

rows = []
# Alternating release runs, then profile once. No simultaneous variants of a root.
for rep, kind in ((0, 'rel'), (1, 'rel'), (0, 'prof')):
    tasks = [(f, g, kind, rep) for f in jobs for g in (('p32', 'model') if rep == 0 else ('model', 'p32'))]
    with cf.ThreadPoolExecutor(max_workers=int(os.environ['NCPUS'])) as pool:
        rows.extend(pool.map(one, tasks))
    (out / 'profilo.json').write_text(json.dumps(rows, indent=1))
assert all(r['rc'] in (0, 4) for r in rows), 'solver fallito'
