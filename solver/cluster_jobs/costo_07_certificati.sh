# Trusted checks on the solved timing cases, and syntax check of the scratch reproducer.
# cpu04, 4 CPU, 8 min, 16 GiB; no performance measurements.
set -euo pipefail
trap 'rm -rf "$SCRATCH"' EXIT
export HOME="$SCRATCH/home"
mkdir -p "$HOME" "$SCRATCH/base"
tar -xf solver/cluster_jobs/costo_base.tar -C "$SCRATCH/base"
for variant in base copertura; do
  args=(); [ "$variant" = base ] || args=(copertura)
  python3 -I -B solver/cluster_jobs/costo_prepara.py "$SRC" "$SCRATCH/base" "${args[@]}"
  g++ -std=c++20 -Wall -Wextra -DSOLVER_PROFILE=1 -fsyntax-only \
    -I "$SCRATCH/base/core/include" -I "$SCRATCH/base/egdb/include" -I "$SCRATCH/base/egdb_raw/include" \
    "$SCRATCH/base/solver/src/instance_dama.cpp" > "$OUT/sintassi_$variant.log" 2>&1
  test ! -s "$OUT/sintassi_$variant.log"
done
python3 -I -B - "$BUILD/bin/rete-solver" "$BUILD/bin/rete-verify" <<'PY'
import ast, concurrent.futures, os, pathlib, subprocess, sys
src=pathlib.Path(os.environ['SRC']); tmp=pathlib.Path(os.environ['SCRATCH'])
for p in (src/'solver/cluster_jobs').glob('costo_*.py'): ast.parse(p.read_text())
jobs=[l.split() for f in ('solver/lab2/validazione.txt','solver/tests/scala_posizioni.txt')
      for l in (src/f).read_text().splitlines() if l.startswith(('V14_0B ','P14_0B '))]
def run(t):
    j,g=t; d=tmp/(j[0]+g); s,v=sys.argv[1:3]
    a=[s,'risolvi','--fen',j[1],'--obiettivo',j[2],'--modo','indizi','--db','kingsrow2',os.environ['DAMA_EGDB_FULL'],
       '--max-espansioni','2000000','--mib-tabella','256','--tabella-crescente','500000','--mib-archivio','512',
       '--lab-mobilita','entrambi','--lab-valutazione','quiete','--lab-val-a','32','--lab-val-b','4','--epsilon','1/4',
       '--certificati-figli','--uscita',str(d)]
    a+=['--lab-pezzi','3/2','--lab-pezzi-dn','3/2'] if g=='p32' else ['--lab2-modello',str(src/'solver/lab2/modello.txt'),'--lab2-tau','3/8']
    r=subprocess.run(a,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=300)
    assert r.returncode==0,(j[0],g,r.stdout,r.stderr)
    n=0
    for c in d.rglob('*.txt'):
        text=c.read_text()
        if not text.startswith('CERTIFICATO '): continue
        fields=dict(l.split(' ',1) for l in text.splitlines() if ' ' in l)
        cmd=[v,'cert','--richiesta',fields['tipo'],fields['obiettivo'],fields['radice'],str(c),
             '--db','kingsrow2',os.environ['DAMA_EGDB_FULL']]
        r=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=300)
        assert r.returncode==0 and r.stdout.startswith('VALIDO'),(str(c),r.stdout,r.stderr)
        n+=1
    return j[0],g,n
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    results=list(pool.map(run,[(j,g) for j in jobs for g in ('p32','model')]))
for r in results: print('CERTIFICATE_SPEC VALIDI',*r)
print('TOTALE CERTIFICATE_SPEC VALIDI',sum(r[2] for r in results))
PY
echo 'COSTO CERTIFICATE_SPEC COMPLETATI'
