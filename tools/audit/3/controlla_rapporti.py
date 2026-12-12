# Audit 3: independent check of the 304 slice reports of the 2-8 scan (read from a tar on stdin).
# ssh <cluster> 'cd /work/<user>/dama/scan/campagna/db10 && tar cf - fetta_*.txt' | python controlla_rapporti.py
import sys, tarfile, hashlib, io, re
sys.path.insert(0, __file__.rsplit('/',1)[0] if '/' in __file__ else '.')
from math import comb, factorial as f
def slices(n):
    for w in range(1,6):
        b=n-w
        if not 1<=b<=5: continue
        for wk in range(w+1):
            for bk in range(b+1):
                yield (w-wk,wk,b-bk,bk)
def valid(wm,wk,bm,bk):
    t=0
    for i in range(min(4,wm)+1):
        for j in range(min(4,bm)+1):
            if wm-i<=24 and bm-j<=24-(wm-i):
                t+=comb(4,i)*comb(4,j)*comb(24,wm-i)*comb(24-(wm-i),bm-j)
    m=wm+bm
    return t*comb(32-m,wk)*comb(32-m-wk,bk)
def placements(wm,wk,bm,bk):
    n=wm+wk+bm+bk
    return comb(32,n)*f(n)//(f(wm)*f(wk)*f(bm)*f(bk))
want={}
for n in range(2,9):
    for m in slices(n): want["fetta_%d_%d%d%d%d.txt"%((n,)+m)]=(n,m)
tf=tarfile.open(fileobj=io.BytesIO(sys.stdin.buffer.read()))
seen=set(); prob=[]; ids={}
tot={}
for mem in tf.getmembers():
    name=mem.name.split('/')[-1]
    data=tf.extractfile(mem).read()
    if name not in want: prob.append("unexpected "+name); continue
    seen.add(name); n,m=want[name]
    i=data.rfind(b"impronta ")
    if hashlib.sha256(data[:i]).hexdigest()!=data[i+9:].strip().decode(): prob.append("hash "+name)
    F={}
    for line in data.decode().splitlines():
        k,_,v=line.partition(' ')
        if k in F: prob.append("dup key %s %s"%(k,name))
        F[k]=v
    def two(k):
        a=F[k].split(); assert a[0]=='W' and a[2]=='B'; return int(a[1]),int(a[3])
    def vals(k):
        a=F[k].split(); return int(a[1]),int(a[3]),int(a[5])
    for k in ("strumento","eseguibile","regole","database","database_ridotto"): ids.setdefault(k,set()).add(F[k])
    if F["fetta"]!="%d%d%d%d pezzi %d"%(m+(n,)): prob.append("fetta "+name)
    if F["stato"]!="COMPLETA" or F["conteggio"]!="OK" or F["errori_indice"]!="0": prob.append("state "+name)
    if "origine" in F: prob.append("derived "+name)
    v=valid(*m)
    pw,pb=two("posizioni"); aw,ab=two("attese")
    if (pw,pb)!=(v,v) or (aw,ab)!=(v,v): prob.append("count %s %s %s %d"%(name,F["posizioni"],F["attese"],v))
    if int(F["collocazioni"])!=placements(*m): prob.append("placements "+name)
    if int(F["collocazioni"])-int(F["collocazioni_non_valide"])!=v: prob.append("invalid placements "+name)
    # partition of positions
    for s,idx in (("W",0),("B",1)):
        tot_s=two("senza_mosse")[idx]+two("foglie")[idx]+sum(two("escluse_"+r)[idx] for r in ("presa_al_tratto","presa_avversaria","senza_pezzi","non_coperta","sconosciuto","altro"))
        if tot_s!=v: prob.append("partition %s %s"%(name,s))
    VW=vals("valori_W"); VB=vals("valori_B")
    fw,fb=two("foglie")
    if sum(VW)!=fw or sum(VB)!=fb: prob.append("values sum "+name)
    lw,lb=two("etichette_non_perde")
    if lw!=VW[0]+VW[1]+VB[1]+VB[2] or lb!=VB[0]+VB[1]+VW[1]+VW[2]: prob.append("labels "+name)
    if two("violazioni")!=(0,0) or F["discordanze_normativa"]!="0": prob.append("viol "+name)
    for r in ("senza_pezzi","non_coperta","sconosciuto","altro"):
        if two("escluse_"+r)!=(0,0): prob.append("excl %s %s"%(r,name))
    if not F["espansioni_normativa"].endswith("non_coperti 0"): prob.append("noncov "+name)
    if any(k in F for k in ("violazione","discordanza","r4_diversa")): prob.append("sample lines "+name)
    t=tot.setdefault(n,[0,0,0,0,0]); t[0]+=1; t[1]+=pw+pb; t[2]+=fw+fb; t[3]+=lw; t[4]+=lb
miss=set(want)-seen
print("reports",len(seen),"missing",sorted(miss))
for k,v in ids.items(): print(k,v)
for n in sorted(tot): print(n,tot[n])
print("problems",len(prob)); print("\n".join(prob[:50]))
