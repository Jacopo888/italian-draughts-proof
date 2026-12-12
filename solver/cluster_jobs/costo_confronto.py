"""ABBA on separate physical cores, exact file fingerprints, full/light reports."""
import concurrent.futures as cf
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys
import time

src, out, scratch = map(Path, (os.environ['SRC'], os.environ['OUT'], os.environ['SCRATCH']))
sys.path.insert(0, str(src/'solver/tests'))
from worker_files import snapshot
base = ['--lab-mobilita', 'entrambi', '--lab-valutazione', 'quiete', '--lab-val-a', '32', '--lab-val-b', '4',
        '--epsilon', '1/4', '--mib-archivio', '512', '--mib-tabella', '256', '--tabella-crescente', '500000']
jobs = [l.split() for l in (src / 'solver/lab2/validazione.txt').read_text().splitlines()
        if re.match(r'^V(14|16|18|20|22)_[01][WB] ', l)]
# Actual ladder roots as well as the validation roots used for the original cost bank.
jobs += [l.split() for l in (src / 'solver/tests/scala_posizioni.txt').read_text().splitlines()
         if re.match(r'^P(14|16|18|20|22)_0[WB] ', l)]
if os.environ.get('COSTO_SUBSET'):
    wanted=set(os.environ['COSTO_SUBSET'].split(',')); jobs=[j for j in jobs if j[0] in wanted]
if os.environ.get('COSTO_CERTFIGLI'): base+=['--certificati-figli']
cpus, seen = [], set()
for c in sorted(os.sched_getaffinity(0)):
    topo = Path('/sys/devices/system/cpu/cpu%d/topology' % c)
    pair = ((topo/'physical_package_id').read_text(), (topo/'core_id').read_text())
    if pair not in seen: seen.add(pair); cpus.append(c)
cpus = cpus[:int(os.environ['NCPUS'])]
print('physical CPUs', cpus, 'roots', len(jobs), flush=True)

def one(fields, guide, report, exe, version, rep, cpu):
    name, fen, goal = fields[:3]
    tag = '%s_%s_%s_%s_%s' % (name, guide, report, version, rep)
    work = scratch/tag
    cmd = ['taskset', '-c', str(cpu), exe, 'risolvi', '--fen', fen, '--obiettivo', goal, '--modo', 'indizi',
           '--db', 'kingsrow2', os.environ['DAMA_EGDB_FULL'], '--max-espansioni', '2000000',
           '--resoconto', report, '--uscita', str(work)] + base
    if guide == 'p32': cmd += ['--lab-pezzi', '3/2', '--lab-pezzi-dn', '3/2']
    else: cmd += ['--lab2-modello', str(src/'solver/lab2/modello.txt'), '--lab2-tau', '3/8']
    t = time.monotonic()
    env = dict(os.environ)
    if version == 'diag': env['DAMA_SOLVER_PROFILO_FOGLIE'] = '1'
    with (out/(tag+'.stdout')).open('w') as so, (out/(tag+'.stderr')).open('w') as se:
        rc = subprocess.run(cmd, stdout=so, stderr=se, timeout=400, env=env).returncode
    assert rc in (0,4), (tag,rc)
    stats = dict(l.split(maxsplit=1) for l in (work/'statistiche.txt').read_text().splitlines() if len(l.split())>=2)
    sig = snapshot(str(work))  # same normalization as the frozen raccomandate test
    row = dict(tag=tag, job=name, guide=guide, report=report, version=version, rep=rep, rc=rc,
               wall=time.monotonic()-t, stats=stats, signature=sig)
    shutil.rmtree(work)
    return row

tasks = [(f,g,r) for f in jobs for g in ('p32','model') for r in ('completo','leggero')]
def worker(cpu, todo):
    rows = []
    for f,g,r in todo:
        block = []
        for rep, version in enumerate(('a','b','b','a')):
            block.append(one(f,g,r,sys.argv[1 if version=='a' else 2],version,rep,cpu))
        (out/('blocco_'+f[0]+'_'+g+'_'+r+'.json')).write_text(json.dumps(block,indent=1))
        if not all(x['signature']==block[0]['signature'] for x in block):
            (out/('differenza_'+f[0]+'_'+g+'_'+r+'.json')).write_text(json.dumps(block,indent=1))
            raise AssertionError(('DIFFERENZA',f[0],g,r))
        rows += block
        print(f[0],g,r,'identici',flush=True)
    return rows
rows = []
with cf.ThreadPoolExecutor(max_workers=len(cpus)) as pool:
    for batch in pool.map(lambda t: worker(*t), [(c,tasks[i::len(cpus)]) for i,c in enumerate(cpus)]): rows += batch
(out/'confronto.json').write_text(json.dumps(rows,indent=1))
for g in ('p32','model'):
    for report in ('completo','leggero'):
        pairs = {}
        for row in rows:
            if row['guide']==g and row['report']==report: pairs.setdefault(row['job'],[]).append(row)
        for key in ('tempo_ricerca','tempo_chiusure','tempo_estrazione','tempo_totale'):
            ratios=[]; aa=[]; bb=[]
            for block in pairs.values():
                av=statistics.mean(int(x['stats'][key]) for x in block if x['version']=='a')
                bv=statistics.mean(int(x['stats'][key]) for x in block if x['version']=='b')
                if av>=10000: ratios.append(bv/av); aa.append(av); bb.append(bv)
            if ratios: print('ABBA',g,report,key,'n',len(ratios),'ratio med/min/max',statistics.median(ratios),min(ratios),max(ratios),'sum_us',sum(aa),sum(bb),flush=True)
# Full section attribution, no timing inference from the diagnostic overhead.
def prof_worker(cpu, todo):
    return [one(f,g,r,sys.argv[3],'prof',0,cpu) for f,g,r in todo]
pr=[]
with cf.ThreadPoolExecutor(max_workers=len(cpus)) as pool:
    for batch in pool.map(lambda t:prof_worker(*t),[(c,tasks[i::len(cpus)]) for i,c in enumerate(cpus)]): pr+=batch
(out/'profilo.json').write_text(json.dumps(pr,indent=1))
def diag_worker(cpu, todo):
    return [one(f,g,r,sys.argv[3],'diag',0,cpu) for f,g,r in todo]
dt = [t for t in tasks if t[0][0] in ('V16_0W','V18_1W','P18_0W','P22_0W') and t[2]=='completo']
dr = []
with cf.ThreadPoolExecutor(max_workers=len(cpus)) as pool:
    for batch in pool.map(lambda t:diag_worker(*t),[(c,dt[i::len(cpus)]) for i,c in enumerate(cpus)]): dr += batch
(out/'diagnosi.json').write_text(json.dumps(dr,indent=1))
print('CONFRONTO IDENTICO',len(rows),'profili',len(pr),flush=True)
