"""Cross-build equality, including every training-dump byte; standard provenance normalization."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

src, out, scratch = map(Path, (os.environ['SRC'],os.environ['OUT'],os.environ['SCRATCH']))
sys.path.insert(0,str(src/'solver/tests'))
from worker_files import snapshot
a,b = sys.argv[1:3]
fens = subprocess.check_output([b,'campiona-gioco','4','30','100','14201','10','14','4','1'],text=True)
count = total = 0
for i,line in enumerate(fens.splitlines()):
    fen = line.split()[0]
    for goal in ('W','B'):
        sigs=[]
        for exe,tag in ((a,'a'),(b,'b')):
            work=scratch/('dump_%d%s%s'%(i,goal,tag))
            dump=work.with_suffix('.dump')
            cmd=[exe,'risolvi','--fen',fen,'--obiettivo',goal,'--max-espansioni','300000','--mib-tabella','64',
                 '--tabella-crescente','500000','--uscita',str(work),'--db','kingsrow2',os.environ['DAMA_EGDB_FULL'],
                 '--lab-mobilita','entrambi','--lab-valutazione','quiete','--lab-val-a','32','--lab-val-b','4',
                 '--epsilon','1/4','--lab2-modello',str(src/'solver/lab2/modello.txt'),'--lab2-tau','3/8',
                 '--lab2-dump',str(dump),'--lab2-dump-gruppi','100']
            r=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=300)
            assert r.returncode in (0,4),r.stderr[-500:]
            blob=dump.read_bytes()
            sigs.append((snapshot(str(work)),blob))
            total+=len(blob)
            shutil.rmtree(work); dump.unlink()
        assert sigs[0]==sigs[1],('dump diverso',fen,goal)
        count+=1
print('DUMP IDENTICI',count,'lavori, byte confrontati',total//2)
