"""Offline reconstruction of one closed manager run (docs/worklog/MOVE_ORDERING.md).

Read only.  Input: a target folder written by manager/bench/minipilota.py
(registro.log.gz with the final snapshot, traccia.tsv.gz, CONFIG, optional spreco.json).
Python 3, standard library only.  Nothing here imports manager/: the ideas of
manager/gestore/superiore.py (fixed points, composition) and of the accounting of
manager/bench/lavoro_sprecato.py are re-implemented on the plain data.

What it rebuilds:
  - the upper graph G (edges in log order = successor order of the manager);
  - the logical timeline: when each node entered G, when each fact became usable (its
    producing job consumed and its node in G), and so when each node entered the
    NON_PERDE fixed point;
  - the final proof: the composition the manager wrote (first proved child in successor
    order at X-nodes), checked against the references of the composition certificate;
  - the cost of every job: physical execution segments (trace `espansioni_fisiche`,
    when the accounting was on) and logical expansions (figli.txt root line, minus the
    predecessor of the chain);
  - for each job node, where it leaves the proof (first-parent path).
"""

import collections
import gzip
import json
import os

INF = 1 << 62


def leggi_config(d):
    cfg = {}
    p = os.path.join(d, "CONFIG")
    if os.path.exists(p):
        with open(p) as f:
            for r in f:
                k, _, v = r.rstrip("\n").partition(" ")
                cfg[k] = v
    return cfg


def leggi_registro(d):
    """(last snapshot JSON or None, log lines as token lists)."""
    snap, righe, attesa = None, [], False
    with gzip.open(os.path.join(d, "registro.log.gz"), "rt") as f:
        for line in f:
            if attesa:
                attesa = False
                try:
                    s = json.loads(line)
                    if snap is None or s["stato"]["ultima_seq"] >= snap["stato"]["ultima_seq"]:
                        snap = s
                except ValueError:
                    pass
                continue
            t = line.split()
            if not t:
                continue
            if t[0] == "ISTANTANEA":
                attesa = True
                continue
            if t[0].isdigit() and len(t) >= 3:
                righe.append(t)
    return snap, righe


def leggi_traccia(d):
    tr = []
    p = os.path.join(d, "traccia.tsv.gz")
    if not os.path.exists(p):
        return tr
    utili = {"lancio", "fine", "consumo", "divisione", "espansioni_fisiche", "avvio_contabilita",
             "anticipo_definizione", "rilevanza", "chiusura", "inizio", "decisione"}
    with gzip.open(p, "rt") as f:
        for line in f:
            t = line.rstrip("\n").split("\t")
            if len(t) >= 2 and t[1] in utili:
                try:
                    tr.append((float(t[0]), t[1], t[2:]))
                except ValueError:
                    pass
    return tr


def tratto(n):
    return n[0]


def pezzi(n):
    return sum(1 for s in n[2:].replace(":", ",").split(",") if s.lstrip("WBK").isdigit())


class Corsa:
    def __init__(self, d, nome=None):
        self.dir = d
        self.nome = nome or d
        self.cfg = leggi_config(d)
        self.x = self.cfg.get("obiettivo")
        snap, self.righe = leggi_registro(d)
        if snap is None:
            raise ValueError("nessuna istantanea: %s" % d)
        st = snap["stato"]
        self.snap_seq = st["ultima_seq"]
        self.log_completo = bool(self.righe) and int(self.righe[0][0]) == 1
        self.classi = snap.get("classi", {})
        self.dati = snap.get("dati_figli", {})
        self.riferimenti = snap.get("riferimenti", {})
        self.composizioni = st.get("composizioni", {})
        self.archi = [(n, p) for n, p in st["nodi"]]
        self.ordine, self.succ, self.genitori = {}, collections.defaultdict(list), collections.defaultdict(list)
        self.radice = None
        for n, p in self.archi:
            if n not in self.ordine:
                self.ordine[n] = len(self.ordine)
            if p is None:
                self.radice = self.radice or n
                continue
            if n not in self.succ[p]:
                self.succ[p].append(n)
            if p not in self.genitori[n]:
                self.genitori[n].append(p)
        self.interni = set(self.succ)
        self.lavori, self.ordine_lavori = {}, []
        for v in st["lavori"]:
            id_, nodo, modo, budget, t = v[:5]
            self.lavori[id_] = {"id": id_, "nodo": nodo, "modo": modo, "budget": budget, "tentativo": t,
                                "tabella": v[7] if len(v) > 8 else None, "prec": v[8] if len(v) > 8 else None}
            self.ordine_lavori.append(id_)
        self.da16 = {i[:16]: i for i in self.lavori}
        self.esiti = {k: (a, b) for k, a, b, _ in st["esiti"]}
        ver = st.get("verifiche", {})
        self.fatti = [(n, t, s) for n, t, s in st["fatti"]
                      if ver.get(s, ("?",))[0] == "VALIDO" and s not in self.composizioni and s not in st.get("potati", [])]
        self.chiusa = bool(self.composizioni)
        self.tr = leggi_traccia(d)
        self.contabilita = any(e == "espansioni_fisiche" for _, e, _ in self.tr)
        p = os.path.join(d, "spreco.json")
        self.spreco = None
        if os.path.exists(p):
            with open(p) as f:
                s = json.load(f)
            self.spreco = {k: s.get(k) for k in ("categorie", "espansioni_fisiche", "contabilita_completa", "chiuso")}

    # ------------------------------------------------------------ fixed points

    def stati(self, presenti, interni, fatti_np, fatti_pe):
        """Status of every present node (superiore.Superiore.stati; no database leaves in G)."""
        st = {}
        for k in presenti:
            if k in fatti_np:
                st[k] = "FATTO_NP"
            elif k in fatti_pe:
                st[k] = "FATTO_PE"
            elif k in interni:
                st[k] = "INTERNO"
            else:
                st[k] = "APERTO"
        return st

    def punto_np(self, st):
        """Greatest fixed point NON_PERDE over the expanded nodes."""
        Z = {k for k, s in st.items() if s in ("FATTO_NP", "INTERNO")}
        figli = {k: self.succ[k] for k, s in st.items() if s == "INTERNO"}
        gen = collections.defaultdict(list)
        for k, cs in figli.items():
            for c in cs:
                gen[c].append(k)
        buoni = {k: sum(c in Z for c in cs) for k, cs in figli.items()}

        def cade(k):
            return buoni[k] == 0 if tratto(k) == self.x else buoni[k] < len(figli[k])
        tolti = {k for k in figli if cade(k)}
        coda = collections.deque(tolti)
        while coda:
            k = coda.popleft()
            Z.discard(k)
            for p in gen.get(k, ()):
                if p in tolti:
                    continue
                buoni[p] -= 1
                if cade(p):
                    tolti.add(p)
                    coda.append(p)
        return Z

    def punto_cattivi(self, st, cattivi0):
        """Least fixed point of "lost for X" from a set of bad nodes."""
        cattivi = set(cattivi0)
        figli = {k: self.succ[k] for k, s in st.items() if s == "INTERNO"}
        gen = collections.defaultdict(list)
        for k, cs in figli.items():
            for c in cs:
                gen[c].append(k)
        restano = {k: len(cs) for k, cs in figli.items()}
        coda = collections.deque(cattivi)
        while coda:
            k = coda.popleft()
            for p in gen.get(k, ()):
                if p in cattivi:
                    continue
                restano[p] -= 1
                if tratto(p) != self.x or restano[p] == 0:
                    cattivi.add(p)
                    coda.append(p)
        return cattivi

    # ------------------------------------------------------------ timeline

    def produttori(self):
        """certificate sha -> [job ids] that produced it (main or child certificate) for that node."""
        out = collections.defaultdict(list)
        for i, (e, sha) in self.esiti.items():
            if sha and e in ("NON_PERDE", "PERDE"):
                out[(sha, self.lavori[i]["nodo"])].append(i)
        for i, v in self.dati.items():
            for f in v[3]:
                if f[2] and f[1] in ("DIMOSTRATO", "CONFUTATO"):
                    out[(f[2], f[0])].append(i)
        return out

    def ricostruisci(self):
        tr = self.tr
        self.t_inizio = next((t for t, e, _ in tr if e == "inizio"), 0.0)
        self.t_chiusura = next((t for t, e, _ in reversed(tr) if e == "chiusura"), tr[-1][0] if tr else 0.0)
        consumo = {}
        self.consumati = []
        for t, e, c in tr:
            if e == "consumo" and c[0] in self.da16 and self.da16[c[0]] not in consumo:
                consumo[self.da16[c[0]]] = t
                self.consumati.append(self.da16[c[0]])
        self.t_consumo = consumo
        div = {}
        for t, e, c in tr:
            if e == "divisione":
                div.setdefault(c[0], t)
        # split and arrival times (initial wave: 0; a node split in the same step as its
        # parent, --linea dividi, has no event of its own: its arrival time)
        self.t_add, self.t_split = {self.radice: 0.0}, {}
        for n, p in self.archi:
            if p is None:
                continue
            if p not in self.t_split:
                self.t_split[p] = div.get(p, self.t_add.get(p, 0.0))
            ta = self.t_split[p]
            self.t_add[n] = min(self.t_add.get(n, ta), ta)
        prod = self.produttori()
        self.t_fatto, tutti = {}, []
        for n, tipo, sha in self.fatti:
            ts = [consumo[i] for i in prod.get((sha, n), []) if i in consumo]
            if not ts or n not in self.t_add:
                continue
            t = max(min(ts), self.t_add[n])
            tutti.append((n, tipo, sha, t))
            k = (n, tipo)
            if k not in self.t_fatto or (t, sha) < self.t_fatto[k]:
                self.t_fatto[k] = (t, sha)
        eventi = sorted({t for t in self.t_split.values()} | {t for t, _ in self.t_fatto.values()} | {0.0})
        self.t_np = {}
        fine = self.t_chiusura + 1e-9
        st = np_ = None
        for t in eventi:
            if t > fine:
                break
            presenti = {n for n, ta in self.t_add.items() if ta <= t}
            interni = {p for p, ts in self.t_split.items() if ts <= t}
            fnp = {n for (n, tp), (tf, _) in self.t_fatto.items() if tp == "NON_PERDE" and tf <= t}
            fpe = {n for (n, tp), (tf, _) in self.t_fatto.items() if tp == "PERDE" and tf <= t}
            st = self.stati(presenti, interni, fnp, fpe)
            np_ = self.punto_np(st)
            for n in np_:
                self.t_np.setdefault(n, t)
        self.st_fine, self.np_fine = st, np_
        # the composition cites, per node, the smallest hash among the usable facts (fatti_validi)
        self.fatti_logici = {}
        for n, tp, sha, tf in tutti:
            if tf <= fine and ((n, tp) not in self.fatti_logici or sha < self.fatti_logici[(n, tp)]):
                self.fatti_logici[(n, tp)] = sha
        self.componi()
        self.evidenza()
        self.costi()
        self.attribuisci()

    def componi(self):
        """superiore.Superiore.componi, NON_PERDE: strategy nodes, choices, exits."""
        st, np_ = self.st_fine, self.np_fine
        self.strategia, self.scelta, self.uscite = set(), {}, {}
        if self.radice not in np_:
            self.valida = False
            return
        coda, visti = collections.deque([self.radice]), {self.radice}
        while coda:
            k = coda.popleft()
            self.strategia.add(k)
            figli = []
            if st[k] == "FATTO_NP":
                self.uscite[k] = self.fatti_logici[(k, "NON_PERDE")]
            elif st[k] == "INTERNO" and k in np_:
                if tratto(k) == self.x:
                    w = next(c for c in self.succ[k] if c in np_)
                    self.scelta[k] = w
                    figli = [w]
                else:
                    figli = self.succ[k]
            for c in figli:
                if c not in visti:
                    visti.add(c)
                    coda.append(c)
        rif = set()
        for v in self.riferimenti.values():
            rif.update(v)
        self.valida = set(self.uscite.values()) == rif

    def evidenza(self):
        """End-of-run evidence on every node: proved / refuted / hint of loss.  Uses every
        verified fact of the log (consumed or not) and the children certificates of every
        job's report (claims of the worker, not all verified)."""
        np_f, pe_f, indizi = set(), set(), set()
        for n, tp, _ in self.fatti:
            (np_f if tp == "NON_PERDE" else pe_f).add(n)
        for i, v in self.dati.items():
            for f in v[3]:
                if f[0] in self.ordine:
                    if f[1] == "DIMOSTRATO":
                        np_f.add(f[0])
                    elif f[1] == "CONFUTATO":
                        pe_f.add(f[0])
                    elif f[1] == "INDIZIO":
                        indizi.add(f[0])
        for i, (e, _) in self.esiti.items():
            if e == "PERDE_INDIZIO":
                indizi.add(self.lavori[i]["nodo"])
        st = self.stati(set(self.ordine), self.interni, np_f, pe_f - np_f)
        self.np_tutti = self.punto_np(st)
        self.pe_tutti = self.punto_cattivi(st, {n for n, s in st.items() if s == "FATTO_PE"})
        self.indizi_tutti = self.punto_cattivi(st, (indizi | self.pe_tutti) - self.np_tutti)

    # ------------------------------------------------------------ costs

    UNITA = ("fis", "fisn", "log")

    def costi(self):
        """self.segmenti: (nodo, inizio, fine, unita, espansioni).  Units: fis = physical execution
        segments (trace, accounting on); fisn = the same without the discarded run-ahead (a
        segment of a job never decided, or stopped as useless run-ahead); log = logical, per
        decided job with a report: its expansions minus those of its chain predecessor."""
        nodo16 = {k: v["nodo"] for k, v in ((i[:16], l) for i, l in self.lavori.items())}
        for t, e, c in self.tr:
            if e in ("avvio_contabilita", "anticipo_definizione") and c[0] not in nodo16:
                nodo16[c[0]] = c[1]
        lancio = collections.defaultdict(list)
        primo, ultimo = {}, {}
        segs = []
        for t, e, c in self.tr:
            if e == "lancio":
                lancio[c[0]].append(t)
                primo.setdefault(c[0], t)
            elif e == "fine":
                ultimo[c[0]] = t
            elif e == "espansioni_fisiche":
                s = lancio[c[0]][-1] if lancio[c[0]] else t
                n, v = nodo16.get(c[0]), int(c[1])
                segs.append((n, s, t, "fis", v))
                scartato = c[0] not in self.da16 or (len(c) > 5 and c[5] in ("anticipo_inutile", "anticipo_scartato"))
                if not scartato:
                    segs.append((n, s, t, "fisn", v))
        self.fisiche_totali = sum(s[4] for s in segs if s[3] == "fis")
        self.fisiche_senza_anticipi = sum(s[4] for s in segs if s[3] == "fisn")
        self.esp_log = {}
        for i, l in self.lavori.items():
            v = self.dati.get(i)
            if v is None:
                continue
            esp = v[2]
            p = l["prec"]
            if p and p in self.dati:
                esp = max(0, esp - self.dati[p][2])
            self.esp_log[i] = esp
            k = i[:16]
            segs.append((l["nodo"], primo.get(k, self.t_inizio), ultimo.get(k, self.t_chiusura), "log", esp))
        self.segmenti = segs
        self.logiche_totali = sum(s[4] for s in segs if s[3] == "log")

    def sonda(self, n, prof=0):
        """The manager's numbers for n after ONE job per open leaf below it: ((pn, dn), logical cost)
        or None.  A node's first job (lowest attempt) gives its numbers (NON_PERDE (0, INF),
        PERDE (INF, 0), PERDE_INDIZIO (INF, 1), IGNOTO its own root numbers); a node split before
        any job of its own aggregates its children (politica.numeri); a node without a job is a
        hint (INF, 1) when a parent's report said INDIZIO.  Uses no later attempt and no fact:
        what a probe of one first job per move would tell the manager."""
        js = [i for i in self.ordine_lavori if self.lavori[i]["nodo"] == n and self.lavori[i]["modo"] == "indizi"
              and i in self.esiti]
        if js:
            i = min(js, key=lambda k: self.lavori[k]["tentativo"])
            e = self.esiti[i][0]
            costo = self.esp_log.get(i, 0)
            if e == "NON_PERDE":
                return (0, INF), costo
            if e == "PERDE":
                return (INF, 0), costo
            if e == "PERDE_INDIZIO":
                return (INF, 1), costo
            d = self.dati.get(i)
            if d is None:
                return None
            return (max(1, min(d[0], INF - 1)), max(1, min(d[1], INF - 1))), costo
        if n in self.interni and prof < 3:
            vs = [self.sonda(c, prof + 1) for c in self.succ[n]]
            if any(v is None for v in vs):
                return None
            fs = [v[0] for v in vs]
            costo = sum(v[1] for v in vs)
            if tratto(n) == self.x:
                return (min(a for a, _ in fs), min(INF, sum(b for _, b in fs))), costo
            return (min(INF, sum(a for a, _ in fs)), min(b for _, b in fs)), costo
        for p in self.genitori.get(n, []):
            for i in self.ordine_lavori:
                if self.lavori[i]["nodo"] == p and i in self.dati:
                    for f in self.dati[i][3]:
                        if f[0] == n and f[1] == "INDIZIO":
                            return (INF, 1), 0
        return None

    def attribuisci(self):
        """node -> ("prova",) | ("alt", p, c) | ("uscita", p) | ("altro",): where the node leaves
        the proof along its first-parent path."""
        self.ramo = {}
        for n in self.ordine:
            if n in self.strategia:
                self.ramo[n] = ("prova",)
                continue
            cam = [n]
            while cam[-1] not in self.strategia and self.genitori.get(cam[-1]):
                cam.append(self.genitori[cam[-1]][0])
            p = cam[-1]
            if p not in self.strategia:
                self.ramo[n] = ("altro",)
            elif p in self.scelta:
                self.ramo[n] = ("alt", p, cam[-2])
            elif p in self.uscite:
                self.ramo[n] = ("uscita", p)
            else:
                self.ramo[n] = ("altro",)
        # nodes under an alternative that are also reachable from the chosen child (transpositions)
        self.trasposizioni = 0
        for n, r in self.ramo.items():
            if r[0] == "alt" and len(self.genitori.get(n, [])) > 1:
                self.trasposizioni += 1

    # ------------------------------------------------------------ the manager's numbers at time t

    def numeri_a(self, t, nodi):
        """(pn, dn) the manager's policy would give to each node of `nodi` at time t
        (manager/gestore/politica.numeri with continuo.stima, re-implemented): the logical
        state at t (nodes, splits, facts), the attempts consumed by t."""
        presenti = {n for n, ta in self.t_add.items() if ta <= t}
        interni = {p for p, ts in self.t_split.items() if ts <= t and p in presenti}
        fnp = {n for (n, tp), (tf, _) in self.t_fatto.items() if tp == "NON_PERDE" and tf <= t}
        fpe = {n for (n, tp), (tf, _) in self.t_fatto.items() if tp == "PERDE" and tf <= t}
        st = self.stati(presenti, interni, fnp, fpe)
        np_ = self.punto_np(st)
        pe = self.punto_cattivi(st, {n for n, s in st.items() if s == "FATTO_PE"})
        ultimo = {}
        for i, tc in self.t_consumo.items():
            if tc <= t:
                l = self.lavori[i]
                if l["modo"] != "indizi":
                    continue
                n = l["nodo"]
                if n not in ultimo or l["tentativo"] > self.lavori[ultimo[n]]["tentativo"]:
                    ultimo[n] = i

        def stretto(v):
            return max(1, min(int(v), INF - 1))

        def stima(n):
            if n in ultimo:
                e = self.esiti.get(ultimo[n], ("?",))[0]
                if e == "PERDE_INDIZIO":
                    return (INF, 1)
                d = self.dati.get(ultimo[n])
                if e == "IGNOTO" and d:
                    return (stretto(d[0]), stretto(d[1]))
                return (1, 1)
            for p in self.genitori.get(n, []):
                if p in ultimo and ultimo[p] in self.dati:
                    for f in self.dati[ultimo[p]][3]:
                        if f[0] == n:
                            if f[1] == "INDIZIO":
                                return (INF, 1)
                            if f[1] == "DIMOSTRATO":
                                return (0, INF)
                            return (stretto(f[3]), stretto(f[4]))
            return (1, 1)

        memo, cammino = {}, set()

        def val(n):
            if n in memo:
                return memo[n]
            if n in np_:
                r = (0, INF)
            elif n in pe:
                r = (INF, 0)
            elif st.get(n) != "INTERNO":
                r = stima(n)
            else:
                cammino.add(n)
                fs = [(1, INF) if c in cammino else val(c) for c in self.succ[n]]
                cammino.discard(n)
                if tratto(n) == self.x:
                    r = (min(a for a, _ in fs), min(INF, sum(b for _, b in fs)))
                else:
                    r = (min(INF, sum(a for a, _ in fs)), min(b for _, b in fs))
            memo[n] = r
            return r
        return {n: (val(n) if n in presenti else None) for n in nodi}

    def figlio_sotto(self, m, p):
        """The child of p on the first-parent path of m (m itself if it is a child of p), or None."""
        cam = [m]
        while cam[-1] != p and self.genitori.get(cam[-1]):
            cam.append(self.genitori[cam[-1]][0])
            if len(cam) > 10000:
                return None
        return cam[-2] if cam[-1] == p and len(cam) >= 2 else None

    # ------------------------------------------------------------ proof X-nodes

    def profondita(self):
        d, coda = {self.radice: 0}, collections.deque([self.radice])
        while coda:
            k = coda.popleft()
            for c in self.succ.get(k, ()):
                if c not in d:
                    d[c] = d[k] + 1
                    coda.append(c)
        return d

    def seme(self, p):
        """Per-child numbers of the last report of p (the split's seed), or None (initial wave)."""
        js = [i for i in self.ordine_lavori if self.lavori[i]["nodo"] == p and i in self.dati]
        if not js:
            return None
        i = max(js, key=lambda k: (self.lavori[k]["tentativo"], self.ordine_lavori.index(k)))
        return {f[0]: (f[1], f[3], f[4], f[5]) for f in self.dati[i][3]}

    def nodi_x(self):
        """One record per proof X-node with >= 2 moves that the manager split."""
        prof = self.profondita()
        lavorati = collections.Counter()
        for i, l in self.lavori.items():
            r = self.ramo.get(l["nodo"])
            if r and r[0] == "alt":
                lavorati[(r[1], r[2])] += 1
        out = []
        for p, w in self.scelta.items():
            figli = self.succ[p]
            if len(figli) < 2:
                continue
            seme = self.seme(p)
            ts = self.t_split.get(p, 0.0)
            num_split = self.numeri_a(ts, figli)
            tw = self.t_np.get(w, self.t_chiusura)
            # price under each child (chosen move included): every segment whose node's first-parent
            # path goes through p and that child; for the alternatives this is the attribution of
            # attribuisci().  _prima: the part before the chosen move was proved (by time overlap)
            tot = collections.Counter()
            for nodo, s, e, u, v in self.segmenti:
                if nodo is None:
                    continue
                c = self.figlio_sotto(nodo, p)
                if c is None:
                    continue
                frac = 1.0 if e <= tw else (0.0 if s >= tw else (tw - s) / max(1e-9, e - s))
                tot[(c, u)] += v
                tot[(c, u + "_prima")] += v * frac
            rec = {"corsa": self.nome, "nodo": p, "scelta": w, "k": len(figli), "profondita": prof.get(p),
                   "pezzi": pezzi(p), "t_split": ts, "t_np_scelta": self.t_np.get(w),
                   "t_np_nodo": self.t_np.get(p), "seme": seme is not None, "figli": []}
            for c in figli:
                ns = num_split.get(c)
                sd = self.sonda(c)
                rec_c_num = {"split_pn": ns[0] if ns else None, "split_dn": ns[1] if ns else None,
                             "sonda_pn": sd[0][0] if sd else None, "sonda_dn": sd[0][1] if sd else None,
                             "sonda_log": sd[1] if sd else None}
                for u in self.UNITA:
                    rec_c_num[u + "_tot"] = tot[(c, u)]
                    rec_c_num[u + "_prima"] = tot[(c, u + "_prima")]
                s = seme.get(c) if seme else None
                if c in self.np_tutti:
                    verd = "dimostrata"
                elif c in self.pe_tutti:
                    verd = "confutata"
                elif c in self.indizi_tutti:
                    verd = "indizio"
                elif lavorati[(p, c)] or c in self.interni:
                    verd = "aperta"
                else:
                    verd = "mai_lavorata"
                rec["figli"].append({
                    "nodo": c, "prova": c == w, "ordine_g": self.ordine[c],
                    "seme_stato": s[0] if s else None, "seme_pn": s[1] if s else None,
                    "seme_dn": s[2] if s else None, "seme_esp": s[3] if s else None,
                    "verdetto": verd, "t_np": self.t_np.get(c), "lavori": lavorati[(p, c)],
                    "classe": self.classi.get(c), **rec_c_num})
            out.append(rec)
        return out

    def riepilogo(self):
        per = {u: collections.Counter() for u in self.UNITA}
        for nodo, s, e, u, v in self.segmenti:
            per[u][self.ramo.get(nodo, ("altro",))[0] if nodo else "altro"] += v
        return {"corsa": self.nome, "chiusa": self.chiusa, "valida": self.valida, "log_completo": self.log_completo,
                "contabilita": self.contabilita, "nodi_g": len(self.ordine), "lavori": len(self.lavori),
                "strategia": len(self.strategia), "scelte": len(self.scelta), "uscite": len(self.uscite),
                "fisiche": self.fisiche_totali, "fisiche_senza_anticipi": self.fisiche_senza_anticipi,
                "logiche": self.logiche_totali,
                "fisiche_per_ramo": dict(per["fis"]), "fisn_per_ramo": dict(per["fisn"]),
                "logiche_per_ramo": dict(per["log"]),
                "trasposizioni_alt": self.trasposizioni, "spreco": self.spreco,
                "t_chiusura": self.t_chiusura - self.t_inizio}
