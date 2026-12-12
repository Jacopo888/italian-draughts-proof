# Audit 3: units of the 2-8 scan recomposed independently (tar of db10/ on stdin: fetta_*, unita/*).
import sys, tarfile, io, hashlib, re
tf=tarfile.open(fileobj=io.BytesIO(sys.stdin.buffer.read()))
files={m.name.split('/')[-1]:tf.extractfile(m).read() for m in tf.getmembers() if m.isfile()}
def parse(b):
    F={}
    for l in b.decode().splitlines():
        k,_,v=l.partition(' '); F[k]=v
    return F
prob=[]; nunits=0
KEYS=["posizioni","foglie","senza_mosse","etichette_non_perde","violazioni","valori_W","valori_B","escluse_presa_al_tratto","escluse_presa_avversaria"]
for name,b in files.items():
    m=re.match(r"fetta_(\d)_(\d{4})\.txt$",name)
    if not m: continue
    n,s=m.groups(); R=parse(b)
    P=parse(files["piano_%s_%s.txt"%(n,s)]); K=int(P["unita"]); S=int(P["collocazioni"])
    if P["modo"]!="piena": prob.append("mode "+name)
    if S!=int(R["collocazioni"]): prob.append("S "+name)
    us=[parse(files["unita_%s_%s_%d.txt"%(n,s,i)]) for i in range(K)]
    extra=[f for f in files if f.startswith("unita_%s_%s_"%(n,s)) and int(f.split('_')[-1][:-4])>=K]
    if extra: prob.append("extra units "+name)
    end=0
    for i,u in enumerate(us):
        b=files["unita_%s_%s_%d.txt"%(n,s,i)]; j=b.rfind(b"impronta ")
        if hashlib.sha256(b[:j]).hexdigest()!=b[j+9:].strip().decode(): prob.append("unit hash %s %d"%(name,i))
        lo,hi=map(int,u["intervallo"].split())
        if lo!=end or lo!=S*i//K and lo!=S//K*i+S%K*i//K: prob.append("interval %s %d"%(name,i))
        end=hi
        if u["stato"]!="COMPLETA" or u["piano"]!=P["impronta"] or u["eseguibile"]!=R["eseguibile"] or u["database"]!=R["database"]: prob.append("unit id %s %d"%(name,i))
    if end!=S: prob.append("end "+name)
    for k in KEYS:
        acc=None
        for u in us:
            v=[int(x) for x in u[k].split() if x.isdigit()]
            acc=v if acc is None else [a+c for a,c in zip(acc,v)]
        if acc!=[int(x) for x in R[k].split() if x.isdigit()]: prob.append("sum %s %s"%(k,name))
    if sum(int(u["collocazioni_non_valide"]) for u in us)!=int(R["collocazioni_non_valide"]): prob.append("inv "+name)
    nunits+=K
print("units",nunits,"problems",len(prob)); print("\n".join(prob[:40]))
