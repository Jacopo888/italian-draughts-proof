"""Diagnosis of a stalled run from its log and trace (docs/worklog/MANAGER_STALL.md).

    python3 -I -B blocco_diagnosi.py DIR [DIR ...]

DIR is a target folder written by minipilota.py (registro.log.gz, traccia.tsv.gz, CONFIG).
Read only.  For each run it prints:
  - decided jobs, jobs with a result, consumed jobs (c), the time of the last decision and of
    the last consumption;
  - the head of the fixed sequence (the job c+1 the logical machine waits for): node, budget,
    attempt, table, predecessor, whether it is beyond budget_max, and the history of its node;
  - the jobs decided after the head that already have their result;
  - where the head's node sits in the upper graph (path from the root, OR/AND) and where the
    jobs after the head branch off that path (alternatives of X or siblings that must hold);
  - busy slots (decided jobs and run-ahead) per 5 minutes, from the lancio/fine events;
  - when present: the `motivo_oltre` lines of the head's node, the last `nessun_passo` line
    and the `radice` lines every 10 minutes.
"""

import collections
import gzip
import os
import sys


def leggi(d):
    lav, es, par, succ, root = [], {}, collections.defaultdict(list), collections.defaultdict(list), None
    for r in gzip.open(os.path.join(d, "registro.log.gz"), "rt"):
        t = r.split()
        if len(t) < 4:
            continue
        if t[2] == "LAVORO":
            lav.append(t[3:])
        elif t[2] == "ESITO":
            es[t[3]] = t[4]
        elif t[2] == "NODO":
            n, g = t[3], t[4]
            if g == "-":
                root = n
            else:
                if n not in succ[g]:
                    succ[g].append(n)
                if g not in par[n]:
                    par[n].append(g)
    tr = []
    for line in gzip.open(os.path.join(d, "traccia.tsv.gz"), "rt"):
        t = line.rstrip("\n").split("\t")
        if len(t) >= 2 and t[1] not in ("fase", "durevole", "registro", "rilevanza"):
            tr.append((float(t[0]), t[1], t[2:]))
    cfg = {}
    for r in open(os.path.join(d, "CONFIG")):
        k, _, v = r.rstrip("\n").partition(" ")
        cfg[k] = v
    return lav, es, par, succ, root, tr, cfg


def analizza(d):
    lav, es, par, succ, root, tr, cfg = leggi(d)
    x, bmax = cfg["obiettivo"], int(cfg.get("budget_max", "0"))
    cons = [e for e in tr if e[1] == "consumo"]
    dec = [e for e in tr if e[1] == "decisione"]
    c = int(cons[-1][2][1]) if cons else 0
    consumati = {e[2][0] for e in cons}
    print("== %s" % d)
    print("decisi %d, con esito %d, consumati %d; ultima decisione %.0f s, ultimo consumo %.0f s, fine traccia %.0f s"
          % (len(lav), len(es), c, dec[-1][0] if dec else 0, cons[-1][0] if cons else 0, tr[-1][0] if tr else 0))
    attesa = [l for l in lav if l[0][:16] not in consumati]
    testa = None
    for l in lav:
        if l[0][:16] not in consumati:
            testa = l
            break
    if testa is None:
        print("nessun lavoro in attesa")
        return
    pronti = [l for l in attesa if l[0] in es]
    print("non consumati %d, di cui con esito %d; finestra %s" % (len(attesa), len(pronti), cfg.get("finestra")))
    b = int(testa[3])
    print("testa (primo non consumato nell'ordine delle decisioni) #%d %s nodo %s budget %d tentativo %s tabella %s "
          "prec %s esito %s; %s budget_max (x%.0f)" % (lav.index(testa) + 1, testa[0][:16], testa[1], b, testa[4],
                                                      testa[6] if len(testa) > 6 else "-",
                                                      (testa[7][:16] if len(testa) > 7 else "-"), es.get(testa[0], "nessuno"),
                                                      "oltre" if b > bmax else "entro", b / max(1, bmax)))
    for l in lav:
        if l[1] == testa[1]:
            print("   #%d %s budget %s t %s tabella %s prec %s esito %s" % (
                lav.index(l) + 1, l[0][:16], l[3], l[4], l[6] if len(l) > 6 else "-",
                (l[7][:16] if len(l) > 7 else "-"), es.get(l[0], "-")))
    for e in tr:
        if e[1] in ("lancio", "fine") and e[2][0] == testa[0][:16]:
            print("   %s %.0f s %s" % (e[1], e[0], " ".join(e[2][1:7])))
    cam = [testa[1]]
    while cam[-1] != root and par.get(cam[-1]):
        cam.append(par[cam[-1]][0])
    cam = cam[::-1]
    print("cammino dalla radice (%d mosse):" % (len(cam) - 1))
    for n in cam:
        print("   %s %s, figli in G %d" % ("OR " if n.startswith(x + ":") else "AND", n, len(succ.get(n, []))))

    def cammino(n):
        p = [n]
        while p[-1] != root and par.get(p[-1]):
            p.append(par[p[-1]][0])
        return p[::-1]
    dirama = collections.Counter()
    for l in attesa[1:]:
        q = cammino(l[1])
        k = 0
        while k < len(q) and k < len(cam) and q[k] == cam[k]:
            k += 1
        dirama[(k, "X muove (alternative)" if cam[k - 1].startswith(x + ":") else "avversario (tutte servono)")] += 1
    for (k, tipo), v in sorted(dirama.items()):
        print("   %d lavori dopo la testa si staccano dal cammino al nodo %d (%s)" % (v, k - 1, tipo))
    attivi, occ = {}, collections.Counter()
    fine_t = tr[-1][0] if tr else 0
    for t, e, f in tr:
        if e == "lancio":
            attivi[f[0]] = t
        elif e in ("fine", "anticipo_annullato") and f[0] in attivi:
            t0 = attivi.pop(f[0])
            for m in range(int(t0 // 300), int(t // 300) + 1):
                occ[m] += max(0.0, min(t, (m + 1) * 300) - max(t0, m * 300))
    for f, t0 in attivi.items():
        for m in range(int(t0 // 300), int(fine_t // 300) + 1):
            occ[m] += max(0.0, min(fine_t, (m + 1) * 300) - max(t0, m * 300))
    print("slot occupati in media, per 5 minuti: " + " ".join("%d:%.1f" % (m * 5, occ[m] / 300.0)
                                                              for m in range(int(fine_t // 300) + 1)))
    for t, e, f in tr:
        if e == "motivo_oltre" and f[0] == testa[1]:
            print("motivo_oltre %.0f s: budget %s converge %s figli aperti %s stati %s aperti %s radice %s"
                  % (t, f[1], f[2], f[3], f[4], f[5], f[6]))
    np_ = [(t, f) for t, e, f in tr if e == "nessun_passo"]
    if np_:
        t, f = np_[-1]
        print("ultimo nessun_passo %.0f s: c %s n %s finestra_piena %s testa %s budget %s ha_esito %s risultati_in_attesa %s "
              "foglie rilevanti: %s" % (t, f[0], f[1], f[2], f[3], f[5], f[7], f[8], f[9]))
    rad = [(t, f) for t, e, f in tr if e == "radice"]
    ultimo = -1e9
    for t, f in rad:
        if t - ultimo >= 600 or (t, f) == rad[-1]:
            print("radice %.0f s: pn %s dn %s aperti %s rilevanti %s dimostrati %s confutati %s divisi %s c %s n %s"
                  % ((t,) + tuple(f[:9])))
            ultimo = t


if __name__ == "__main__":
    for d in sys.argv[1:]:
        analizza(d)
