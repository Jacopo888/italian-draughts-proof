#!/usr/bin/env python3
"""docs/SCHELETRI_DEL_LIBRO.md: the proof skeleton of each goal under different rules for X's
choice among its book children, and its estimated cost.  Untrusted analysis tool (Python 3,
standard library + numpy); the book never enters a proof.

    scheletri.py prepara --grafo _libro/grafo.tsv --cache _libro/grafo_compatto.npz
        compact arrays of the book graph (libro.py grafo format)
    scheletri.py successori --cache C --succ _libro/fuori.tsv [--pavimento -30]
        the out-of-book replies (ref/ generator) of every opponent node reachable when X may
        play any book child not worse than the floor (or the best one); incremental file
    scheletri.py confronta --cache C --succ S --risultati J1.json J2.json --popolazione U.tsv
               [--gilbert papers/gil_ital_book.txt] [--uscita R.json] [--elenco E.tsv]
        every rule x margin x floor x goal: exits, piece bands, kinds, forced capture, score
        loss, depth, book positions, estimated cost; the cost-optimal skeletons for several
        hard-exit charges

Definitions (score = Kingsrow's, positive good for Black; "seen from X" = score with X's sign).
Skeleton of X: from the start, at X's nodes ONE book child (the rule), at the opponent's nodes
ALL legal replies; exits A = opponent reply outside the book (the position after it), B = X to
move without a book child.  Exits are counted as distinct positions.
Book derived data never go into git: write them under _libro/ or _libro_carico/.
"""

import argparse
import hashlib
import json
import math
import os
import random
import sys
import time
from collections import Counter, defaultdict, deque

import numpy as np

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, QUI)
import libro as L  # noqa: E402

INF = float("inf")
HS_DP = (1e10, 3e10, 1e11, 3e11, 1e12)
FASCE = ("<=16", "17-18", "19-20", "21-22", "23-24")
STRATI = ("db", "11-14", "15-16", "17-18", "19-20", "21-22", "23-24")


def fascia(n):
    if n <= 16:
        return "<=16"
    m = n + (n % 2)
    return "%d-%d" % (m - 1, m)


# ---------------------------------------------------------------- the compact graph

def prepara(grafo, uscita):
    val, pz, ply, ns, bianco, ip, ch, fen = [], [], [], [], [], [0], [], []
    with open(grafo) as f:
        for riga in f:
            if riga.startswith("#"):
                intest = riga.strip()
                continue
            t = riga.split()
            fen.append(t[1])
            val.append(int(t[2]))
            pz.append(int(t[5]))
            ply.append(int(t[6]))
            ns.append(int(t[7]))
            bianco.append(t[1][0] == "W")
            if t[8] != "-":
                ch.extend(int(x) for x in t[8].split(","))
            ip.append(len(ch))
    tmp = uscita + ".tmp.npz"
    np.savez(tmp, val=np.array(val, np.int32), pz=np.array(pz, np.int8), ply=np.array(ply, np.int32),
             ns=np.array(ns, np.int16), bianco=np.array(bianco, bool), ip=np.array(ip, np.int64),
             ch=np.array(ch, np.int32), fen=np.array(fen, dtype="S72"), intest=np.array(intest))
    os.replace(tmp, uscita)
    print("posizioni %d archi %d" % (len(fen), len(ch)))


class Grafo:
    def __init__(self, cache):
        z = np.load(cache)
        self.val = z["val"].tolist()
        self.pz = z["pz"].tolist()
        self.ply = z["ply"].tolist()
        self.ns = z["ns"].tolist()
        self.bianco = z["bianco"].tolist()
        self._ip = z["ip"]
        self._ch = z["ch"]
        self._fen = z["fen"]
        self.intest = str(z["intest"])
        self.n = len(self.val)
        self._figli = {}
        r = [i for i in range(self.n) if self.ply[i] == 0]
        assert len(r) == 1 and self.fen(r[0]) == L.INIZIO
        self.radice = r[0]

    @classmethod
    def da_righe(cls, righe):
        """Tiny graph for the tests: rows (fen, val, ply, n_succ, [children])."""
        g = cls.__new__(cls)
        g.val = [r[1] for r in righe]
        g.pz = [L.pezzi_fen(r[0]) for r in righe]
        g.ply = [r[2] for r in righe]
        g.ns = [r[3] for r in righe]
        g.bianco = [r[0][0] == "W" for r in righe]
        g._figli = {i: list(r[4]) for i, r in enumerate(righe)}
        g._fenl = [r[0] for r in righe]
        g.intest = "test"
        g.n = len(righe)
        g.radice = 0
        return g

    def figli(self, u):
        f = self._figli.get(u)
        if f is None:
            f = self._ch[self._ip[u]:self._ip[u + 1]].tolist()
            self._figli[u] = f
        return f

    def fen(self, u):
        if hasattr(self, "_fenl"):
            return self._fenl[u]
        return self._fen[u].decode()

    def lato(self, u):
        return "W" if self.bianco[u] else "B"


# ---------------------------------------------------------------- capture test (fast)

def _salti():
    sys.path.insert(0, os.path.join(QUI, "..", "..", "ref"))
    from coords import ALL_DIRECTIONS, rc_to_square, square_to_rc, step
    t = {}
    for n in range(1, 33):
        rc = square_to_rc(n)
        for d in ALL_DIRECTIONS:
            a = step(rc, d)
            b = step(a, d) if a else None
            if b:
                t.setdefault(n, []).append((d[0], rc_to_square(a), rc_to_square(b)))
    return t


SALTI = _salti()


def deve_prendere(fen):
    """True if the side to move has a capture (hence must capture).  Italian rule: a man
    never captures a king.  Checked against ref/ in test_scheletri.py."""
    lato, wl, bl = fen.split(":")
    pez = {}
    for lista, col in ((wl[1:], "W"), (bl[1:], "B")):
        for s in filter(None, lista.split(",")):
            if s[0] == "K":
                pez[int(s[1:])] = (col, True)
            else:
                pez[int(s)] = (col, False)
    avanti = -1 if lato == "W" else 1
    for sq, (col, re_) in pez.items():
        if col != lato:
            continue
        for dr, sopra, arrivo in SALTI.get(sq, ()):
            if not re_ and dr != avanti:
                continue
            o = pez.get(sopra)
            if o is None or o[0] == lato or arrivo in pez:
                continue
            if o[1] and not re_:
                continue
            return True
    return False


# ---------------------------------------------------------------- out-of-book replies

def impronta(fen):
    """64-bit identity of a position (distinct exits are counted by it)."""
    return int.from_bytes(hashlib.blake2b(fen.encode(), digest_size=8).digest(), "little") >> 1


def esterni(g, u):
    """Out-of-book successors of book position u (ref/ generator), as sorted FENs."""
    _, succ, _ = L.tratti_ref(g.fen(u))
    nel = {g.fen(c) for c in g.figli(u)}
    est = sorted(s for s in succ if s not in nel)
    if len(est) != g.ns[u] - len(g.figli(u)) or len(succ) != g.ns[u]:
        raise SystemExit("successori incoerenti con il grafo in %s" % g.fen(u))
    return est


class Fuori:
    """Out-of-book replies of every book position: per node a list of (identity, pieces,
    the side to move after the reply must capture).  Built by `successori` into a text file
    (idx TAB h,p,c h,p,c ... ; incremental) and then a .npz; or computed on demand (tests)."""

    def __init__(self, g, percorso=None):
        self.g, self.d = g, {}
        self.ip = None
        if percorso and os.path.exists(percorso):
            z = np.load(percorso)
            self.ip, self.h, self.p, self.c = z["ip"], z["h"], z["p"], z["c"]

    def __call__(self, u):
        g = self.g
        if g.ns[u] == len(g.figli(u)):
            return []
        r = self.d.get(u)
        if r is None:
            if self.ip is not None:
                a, b = int(self.ip[u]), int(self.ip[u + 1])
                if b - a != g.ns[u] - len(g.figli(u)):
                    raise SystemExit("file dei successori incompleto in %d" % u)
                r = list(zip(self.h[a:b].tolist(), self.p[a:b].tolist(), self.c[a:b].tolist()))
            else:
                r = [(impronta(s), L.pezzi_fen(s), deve_prendere(s)) for s in esterni(g, u)]
            if len(self.d) < 2000000:
                self.d[u] = r
        return r


def cmd_successori(a):
    """All book positions with out-of-book successors: their identities, pieces, capture flag.
    Incremental: the text file is appended every 5000 positions and resumed from its end."""
    g = Grafo(a.cache)
    fatti = set()
    if os.path.exists(a.testo):
        with open(a.testo) as f:
            for riga in f:
                if riga.endswith("\n"):
                    fatti.add(int(riga.split("\t", 1)[0]))
    da_fare = [u for u in range(g.n) if g.ns[u] > len(g.figli(u)) and u not in fatti]
    print("posizioni con risposte fuori dal libro: fatte %d, da fare %d" % (len(fatti), len(da_fare)), flush=True)
    t0 = time.time()
    buf = []
    with open(a.testo, "a") as f:
        for k, u in enumerate(da_fare):
            buf.append("%d\t%s\n" % (u, " ".join("%x,%d,%d" % (impronta(s), L.pezzi_fen(s), deve_prendere(s))
                                                  for s in esterni(g, u))))
            if len(buf) >= 5000:
                f.writelines(buf)
                f.flush()
                buf = []
                print("  %d / %d, %.0f s" % (k + 1, len(da_fare), time.time() - t0), flush=True)
        f.writelines(buf)
    # the compact form
    per = {}
    with open(a.testo) as f:
        for riga in f:
            i, _, resto = riga.rstrip("\n").partition("\t")
            per[int(i)] = resto
    ip = np.zeros(g.n + 1, np.int64)
    hs, ps, cs = [], [], []
    for u in range(g.n):
        r = per.get(u)
        if r:
            for t in r.split(" "):
                h, p, c = t.split(",")
                hs.append(int(h, 16))
                ps.append(int(p))
                cs.append(c == "1")
        ip[u + 1] = len(hs)
    tmp = a.succ + ".tmp.npz"
    np.savez(tmp, ip=ip, h=np.array(hs, np.uint64), p=np.array(ps, np.int8), c=np.array(cs, bool))
    os.replace(tmp, a.succ)
    print("risposte fuori dal libro %d in %d posizioni" % (len(hs), len(per)))
    return 0


def segno(x):
    return 1 if x == "B" else -1


def raggiungibili(g, x, pavimento):
    """Book positions reachable when X may play any book child seen >= floor, or its best."""
    s = segno(x)
    vis = {g.radice}
    coda = deque([g.radice])
    while coda:
        u = coda.popleft()
        f = g.figli(u)
        if g.lato(u) == x and f:
            best = max(f, key=lambda c: (s * g.val[c], -c))
            f = [c for c in f if s * g.val[c] >= pavimento or c == best]
        for c in f:
            if c not in vis:
                vis.add(c)
                coda.append(c)
    return vis


# ---------------------------------------------------------------- choice rules

class Caratteri:
    """Per-position features used by the rules (lazy, cached)."""

    def __init__(self, g):
        self.g = g
        self._presa = {}
        self._dist = None
        self._forz = {}
        self._mm = {}

    def presa(self, u):
        """Side to move at book position u must capture."""
        r = self._presa.get(u)
        if r is None:
            g = self.g
            f = g.figli(u)
            r = any(g.pz[c] < g.pz[u] for c in f) if f and g.ns[u] == len(f) else None
            if r is None:
                r = deve_prendere(g.fen(u))
            self._presa[u] = r
        return r

    def distanza(self, u, soglia=18):
        """Shortest book distance (any line, both sides along book moves) to <= soglia pieces."""
        if self._dist is None:
            g = self.g
            if hasattr(g, "_ip"):
                src = np.repeat(np.arange(g.n, dtype=np.int64), np.diff(g._ip))
                dst = g._ch.astype(np.int64)
            else:
                e = [(v, c) for v in range(g.n) for c in g.figli(v)]
                src = np.array([v for v, _ in e], np.int64)
                dst = np.array([c for _, c in e], np.int64)
            d = np.full(g.n, -1, np.int32)
            fronte = np.array(g.pz) <= soglia
            d[fronte] = 0
            k = 0
            while fronte.any():
                k += 1
                p = np.unique(src[fronte[dst]])
                p = p[d[p] < 0]
                d[p] = k
                fronte = np.zeros(g.n, bool)
                fronte[p] = True
            self._dist = d.tolist()
        r = self._dist[u]
        return 999 if r < 0 else r

    def forzata(self, u, massimo=12):
        """Pieces after the forced sequence from u: follow while the side to move has a single
        legal move and its result is in the book (at most `massimo` plies)."""
        r = self._forz.get(u)
        if r is None:
            g = self.g
            v, k = u, 0
            while k < massimo and g.ns[v] == 1 and len(g.figli(v)) == 1:
                v = g.figli(v)[0]
                k += 1
            r = g.pz[v]
            self._forz[u] = r
        return r

    def minimax(self, x, pavimento, soglia=18):
        """Plies X can force, inside the book, to reach <= soglia pieces: 0 if there; at X's nodes
        1 + min over book children seen >= floor (or the best); at the opponent's nodes 1 + max over
        its book children (out-of-book replies ignored: they are exits); leaves 999."""
        k = (x, pavimento, soglia)
        if k in self._mm:
            return self._mm[k]
        g = self.g
        s = segno(x)
        d = {}
        pila = [(g.radice, 0)]
        sul = {g.radice}
        while pila:
            u, i = pila[-1]
            if g.pz[u] <= soglia:
                d[u] = 0
                sul.discard(u)
                pila.pop()
                continue
            f = g.figli(u)
            if g.lato(u) == x and f:
                best = max(f, key=lambda c: (s * g.val[c], -c))
                f = [c for c in f if s * g.val[c] >= pavimento or c == best]
            if i < len(f):
                pila[-1] = (u, i + 1)
                c = f[i]
                if c not in d and c not in sul:
                    sul.add(c)
                    pila.append((c, 0))
                continue
            vals = [d.get(c, 999) for c in f]       # a child still on the stack = a cycle: 999
            if not f:
                v = 999
            elif g.lato(u) == x:
                v = 1 + min(vals)
            else:
                v = 1 + max(vals)
            d[u] = min(v, 999)
            sul.discard(u)
            pila.pop()
        self._mm[k] = d
        return d


def ammessi(g, u, f, x, margine, pavimento):
    """Book children allowed at X's node u: seen >= max(floor, best - margin); if none, the best."""
    s = segno(x)
    best = max(f, key=lambda c: (s * g.val[c], -c))
    lim = s * g.val[best] - margine
    am = [c for c in f if s * g.val[c] >= lim and s * g.val[c] >= pavimento]
    return (am or [best]), best


def regola(nome, g, car, x, margine=0, pavimento=-INF, extra=None):
    """Choice function u, children -> child.  Ties always go to the better score, then the
    lower index (the baseline's tie-break)."""
    s = segno(x)

    def punteggio(c):
        return (-s * g.val[c], c)

    if nome == "base":
        return lambda u, f: max(f, key=lambda c: (s * g.val[c], -c))
    if nome == "presa_x":            # X captures now: fewest pieces after X's move
        chiave = lambda u, c: (g.pz[c],)
    elif nome == "forza":            # the opponent must capture after X's move
        chiave = lambda u, c: (0 if car.presa(c) else 1,)
    elif nome == "presa_o_forza":    # X captures now or the opponent must capture; then fewest pieces
        chiave = lambda u, c: (0 if (g.pz[c] < g.pz[u] or car.presa(c)) else 1, g.pz[c])
    elif nome == "forzata":          # fewest pieces after the forced sequence (single legal moves)
        chiave = lambda u, c: (car.forzata(c),)
    elif nome == "dist18":           # shortest book distance to <= 18 pieces (any line)
        chiave = lambda u, c: (car.distanza(c),)
    elif nome == "minimax18":        # plies X can force inside the book to <= 18 pieces
        mm = car.minimax(x, pavimento)
        chiave = lambda u, c: (mm.get(c, 999),)
    elif nome == "costo":            # cost-optimal: extra = (DP {node: costs}, index of the charge)
        cu, k = extra
        chiave = lambda u, c: (cu[c][k] if c in cu else INF,)
    else:
        raise ValueError(nome)

    def scegli(u, f):
        am, _ = ammessi(g, u, f, x, margine, pavimento)
        return min(am, key=lambda c: chiave(u, c) + punteggio(c))
    return scegli


def con_gilbert(g, x, scegli_sotto, diff, pavimento, fuori):
    """Gilbert's difficulty for X's choices in the first three plies (as `libro.py aperture`),
    the rule `scegli_sotto` below.  diff: FEN of a 3-ply position -> difficulty."""
    s = segno(x)
    D = lambda f: diff.get(f, L.NON_BALLOTTAGGIO)

    def ok(f, u):
        am, _ = ammessi(g, u, f, x, INF, pavimento)
        return am

    def scegli(u, f):
        if g.ply[u] == 2:                       # X = W, third move: least difficult 3-ply position
            return min(ok(f, u), key=lambda c: (D(g.fen(c)), -s * g.val[c], c))
        if g.ply[u] == 1:                       # X = B, reply: least (max, sum) over White's 3rd moves
            def k(c):
                terzi = [D(g.fen(t)) for t in g.figli(c)] + [L.NON_BALLOTTAGGIO] * len(fuori(c))
                return (max(terzi), sum(terzi), -s * g.val[c], c)
            return min(ok(f, u), key=k)
        if g.ply[u] == 0:                       # X = W, first move: least sum over Black replies
            def k(m1):
                tot = 0
                for b in g.figli(m1):
                    terzi = g.figli(b)
                    tot += min(D(g.fen(t)) for t in terzi) if terzi else L.NON_BALLOTTAGGIO
                tot += L.NON_BALLOTTAGGIO * len(fuori(m1))
                return (tot, -s * g.val[m1], m1)
            return min(ok(f, u), key=k)
        return scegli_sotto(u, f)
    return scegli


def difficolta_gilbert(percorso):
    diff = {}
    for d, m, _ in L.leggi_gilbert(percorso):
        diff[L.gioca(L.INIZIO, m)] = d
    return diff


# ---------------------------------------------------------------- the skeleton

def costruisci(g, x, scegli):
    """Same visit as libro.scheletro, with the choice function `scegli`.  Returns
    (visit order, X nodes without a book child, opponent nodes, {X node: chosen child})."""
    r = g.radice
    vis, ordine = {r}, [r]
    coda = deque([r])
    senza, avv, scelte = [], [], {}
    while coda:
        u = coda.popleft()
        f = g.figli(u)
        if g.lato(u) == x:
            if not f:
                senza.append(u)
                continue
            c = scegli(u, f)
            scelte[u] = c
            prossimi = [c]
        else:
            avv.append(u)
            prossimi = f
        for c in prossimi:
            if c not in vis:
                vis.add(c)
                ordine.append(c)
                coda.append(c)
    return ordine, senza, avv, scelte


def uscite_di(g, x, sch, fuori):
    """Distinct exits {fen: dict(tipo, pezzi, presa_x, ply)} and the number of A arcs."""
    _, senza, avv, _ = sch
    us, archi = {}, 0
    for u in avv:
        for h, p, c in fuori(u):
            archi += 1
            if h not in us:
                us[h] = dict(tipo="A", pezzi=p, ply=g.ply[u] + 1, presa_x=bool(c), padre=u)
    for u in senza:
        f = g.fen(u)
        us[impronta(f)] = dict(tipo="B", pezzi=g.pz[u], ply=g.ply[u], presa_x=deve_prendere(f), padre=u)
    return us, archi


# ---------------------------------------------------------------- the cost model

class Modello:
    """Per-exit cost by cell (goal, stratum, kind[, forced capture]) from the single jobs of
    USCITE_DAL_LIBRO 3 and the manager runs of 5.  An exit costs: the resolved part S/n (mean of
    the expansions of the resolved, unresolved counted 0), plus with probability p = unresolved/n
    the failed single job (1e8) and then: with q = 8/11 the manager closes it at 6.3e8, otherwise a
    hard exit at the charge H (parameter)."""

    Q, Q_LO, Q_HI = 8 / 11, 0.43, 0.90
    M_GEST = 6.3e8
    BUDGET = 1e8

    def __init__(self, risultati, popolazione, dividi_presa=True, min_cella=15):
        pop = {}
        for riga in open(popolazione):
            if riga.startswith("#") or riga.startswith("goal\t"):
                continue
            d = dict(zip(L.COLONNE_USCITE, riga.rstrip("\n").split("\t")))
            pop[(d["goal"], d["fen"], d["tipo"])] = d
        righe = {}
        for p in risultati:
            for r in json.load(open(p))["rows"]:
                righe[r["job"]] = r
        self.camp = defaultdict(list)    # (goal, stratum, kind) -> [(cost or None, presa_x)]
        for r in righe.values():
            t = r["job"][0]
            if t == "G":                # USCITE 8.2: GA = the 40 old ones rerun at 4096 MiB, GN = 160 new; all kind A
                t = "A"
            if t not in "AB":
                continue
            d = pop[(r["goal"], r["fen"], t)]
            ok = r["esito"] in ("NON_PERDE", "PERDE", "PERDE_INDIZIO") and "error" not in r
            if r["esito"] == "NON_PERDE" and not (r.get("verify") or {}).get("ok"):
                ok = False
            esp = int((r["stats"] or {}).get("espansioni", 0))
            self.camp[(r["goal"], L.strato(int(d["pezzi"])), t)].append((esp if ok else None, int(d["presa_x"])))
        self.dividi = dividi_presa
        self.min_cella = min_cella

    # optional refinements (docs/SCHELETRI_DEL_LIBRO.md 9): `nuove` = cells measured on the exits of
    # another skeleton, used for exits NOT in `base_h[goal]` (the current skeleton's exits);
    # `pessimista` = upper 95% bounds per cell (bootstrap of the mean, Wilson of the fraction);
    # `vietate` = exits whose cost is infinite (a PERDE_INDIZIO: the skeleton must avoid them)
    nuove = None
    MIN_NUOVE = 10          # a measured cell of new exits is used only with at least this many
    base_h = None
    pessimista = False
    vietate = frozenset()

    def scegli_cella(self, x, st, t, presa=None, h=None):
        """(key, samples) of the cell that prices one exit."""
        fonte, camp = "base", self.camp
        if self.nuove is not None and h is not None and h not in self.base_h[x]:
            if len(self.nuove.get((x, st, t), ())) >= self.MIN_NUOVE:
                fonte, camp = "nuove", self.nuove
        v = camp.get((x, st, t))
        if not v:                       # a cell never measured: the other goal's same cell
            v = camp.get(("B" if x == "W" else "W", st, t), [])
        pr = None
        if presa is not None and self.dividi:
            w = [z for z in v if z[1] == int(presa)]
            if len(w) >= self.min_cella and len(v) - len(w) >= self.min_cella:
                v, pr = w, int(presa)
        return (fonte, st, t, pr), [z[0] for z in v]

    def campione(self, x, st, t, presa=None, h=None):
        return self.scegli_cella(x, st, t, presa, h)[1]

    def cella(self, x, st, t, presa=None, h=None):
        """(mean resolved expansions per exit, fraction over 1e8) for one exit of the cell
        (upper bounds if pessimista)."""
        if st == "db":
            return 0.0, 0.0
        k, v = self.scegli_cella(x, st, t, presa, h)
        if not v:
            raise SystemExit("cella senza misure: %s %s %s" % (x, st, t))
        memo = self.__dict__.setdefault("_memo", {})
        r = memo.get((x,) + k)
        if r is None:
            c = [z or 0 for z in v]
            m, p = sum(c) / len(c), sum(z is None for z in v) / len(v)
            if self.pessimista:
                rng = random.Random(7)
                m = sorted(sum(rng.choice(c) for _ in c) / len(c) for _ in range(1000))[974]
                p = wilson(sum(z is None for z in v), len(v))[1]
            r = memo[(x,) + k] = (m, p)
        return r

    def costo_uscita(self, x, pezzi, t, presa, H, h=None):
        if h is not None and h in self.vietate:
            return INF
        m, p = self.cella(x, L.strato(pezzi), t, int(presa), h)
        return m + p * (self.BUDGET + self.Q * self.M_GEST + (1 - self.Q) * H)

    def totale(self, x, uscite, Hs=(1e10, 1e11, 1e12), seme=7):
        """Totals over a set of distinct exits, with intervals as in USCITE_DAL_LIBRO 4 (sum of
        the per-cell extremes: bootstrap of the mean for the resolved part, Wilson for the
        fraction over 1e8, the manager's 43-90% for the hard ones).  Always the point model
        (never the pessimistic one): the intervals carry the uncertainty."""
        celle, campioni = Counter(), {}
        for h, d in uscite.items():
            st = L.strato(d["pezzi"])
            if st == "db":
                continue
            k, v = self.scegli_cella(x, st, d["tipo"], int(d["presa_x"]), h)
            celle[k] += 1
            campioni[k] = v
        ris, over = [0.0] * 3, [0.0] * 3
        for k, N in celle.items():
            v = campioni[k]
            c = [z or 0 for z in v]
            m = sum(c) / len(c)
            rng = random.Random(seme)
            bs = sorted(sum(rng.choice(c) for _ in c) / len(c) for _ in range(1000))
            k = sum(z is None for z in v)
            lo, hi = wilson(k, len(v))
            for i, z in enumerate((m, bs[25], bs[974])):
                ris[i] += N * z
            for i, z in enumerate((k / len(v), lo, hi)):
                over[i] += N * z
        dure = (over[0] * (1 - self.Q), over[1] * (1 - self.Q_HI), over[2] * (1 - self.Q_LO))
        tot = {}
        for H in Hs:
            tot[H] = ris[0] + over[0] * (self.BUDGET + self.Q * self.M_GEST) + dure[0] * H
        return dict(risolta=ris, oltre=over, dure=list(dure), totale=tot)


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, c - h), min(1.0, c + h)


def costo_ottimo(g, x, fuori, mod, Hs, pavimento, margine=INF, chiuso=False):
    """DP over the book graph: cost(X node) = min over allowed children, cost(X node without a
    book child) = kind-B exit, cost(opponent node) = sum over book replies of cost(child) + sum
    over out-of-book replies of the kind-A exit cost.  The DP sums over the tree unfolding (a
    transposition is charged once per parent); a child still on the visit stack (a repetition)
    costs 0.  One DP per hard-exit charge H in Hs, computed together (componentwise).
    With chiuso=True the floor is closed: an X node whose book children are all below the floor,
    or a book leaf of X scored below it, costs infinity (the skeleton must avoid it) instead of
    falling back to the best child.
    Returns {node: (cost at Hs[0], cost at Hs[1], ...)}."""
    s = segno(x)
    cu = {}
    costoA = {}
    zero = (0.0,) * len(Hs)
    infinito = (INF,) * len(Hs)

    def cA(e):
        if e[0] in mod.vietate:
            return infinito
        k = (e[1], e[2], mod.nuove is not None and e[0] not in mod.base_h[x])
        r = costoA.get(k)
        if r is None:
            r = tuple(mod.costo_uscita(x, e[1], "A", e[2], H, h=e[0]) for H in Hs)
            costoA[k] = r
        return r
    pila = [(g.radice, 0)]
    sul = {g.radice}
    while pila:
        u, i = pila[-1]
        f = g.figli(u)
        sbarrato = False
        if g.lato(u) == x and f:
            f = ammessi(g, u, f, x, margine, pavimento)[0]
            sbarrato = chiuso and s * g.val[f[0]] < pavimento
        elif g.lato(u) == x:
            sbarrato = chiuso and s * g.val[u] < pavimento
        if sbarrato:
            cu[u] = infinito
            sul.discard(u)
            pila.pop()
            continue
        if i < len(f):
            pila[-1] = (u, i + 1)
            c = f[i]
            if c not in cu and c not in sul:
                sul.add(c)
                pila.append((c, 0))
            continue
        if g.lato(u) == x:
            if not f:
                fu_ = g.fen(u)
                pr = deve_prendere(fu_)
                hb = impronta(fu_)
                v = tuple(mod.costo_uscita(x, g.pz[u], "B", pr, H, h=hb) for H in Hs)
            else:
                v = tuple(map(min, zip(*[cu.get(c, zero) for c in f])))
        else:
            v = tuple(map(sum, zip(zero, *[cu.get(c, zero) for c in f], *[cA(e) for e in fuori(u)])))
        cu[u] = v
        sul.discard(u)
        pila.pop()
    return cu


# ---------------------------------------------------------------- report

def descrivi(g, x, sch, fuori, mod, Hs):
    ordine, senza, avv, scelte = sch
    us, archi = uscite_di(g, x, sch, fuori)
    s = segno(x)
    perdite, scelto_min, sotto = [], INF, Counter()
    for u, c in scelte.items():
        best = max(s * g.val[d] for d in g.figli(u))
        v = s * g.val[c]
        perdite.append(best - v)
        scelto_min = min(scelto_min, v)
        for F in (-3, -10, -30):
            if v < F:
                sotto[F] += 1
    perdite.sort()
    nA = sum(1 for d in us.values() if d["tipo"] == "A")
    fasce = Counter(fascia(d["pezzi"]) for d in us.values())
    tipo_fascia = Counter((d["tipo"], fascia(d["pezzi"])) for d in us.values())
    plies = sorted(d["ply"] for d in us.values())
    q = lambda xs, p: xs[min(len(xs) - 1, int(p * len(xs)))] if xs else 0
    out = dict(
        uscite=len(us), A=nA, B=len(us) - nA, archi_A=archi,
        fasce={k: fasce.get(k, 0) for k in FASCE},
        fasce_A={k: tipo_fascia.get(("A", k), 0) for k in FASCE},
        fasce_B={k: tipo_fascia.get(("B", k), 0) for k in FASCE},
        sopra20=fasce.get("21-22", 0) + fasce.get("23-24", 0),
        presa_x=sum(d["presa_x"] for d in us.values()) / max(1, len(us)),
        nodi_x=len(scelte), perdita_pos=sum(1 for p in perdite if p > 0),
        perdita_med=q([p for p in perdite if p > 0], 0.5), perdita_p90=q(perdite, 0.9),
        perdita_max=perdite[-1] if perdite else 0, scelto_min=scelto_min,
        sotto={F: sotto.get(F, 0) for F in (-3, -10, -30)},
        ply_med=q(plies, 0.5), ply_q1=q(plies, 0.25), ply_q3=q(plies, 0.75), ply_max=plies[-1] if plies else 0,
        posizioni_libro=len(ordine),
    )
    out["costo"] = mod.totale(x, us, Hs) if mod else None
    return out, us


def cmd_confronta(a):
    g = Grafo(a.cache)
    fu = Fuori(g, a.succ)
    car = Caratteri(g)
    mod = Modello(a.risultati, a.popolazione)
    Hs = HS_DP
    diff = difficolta_gilbert(a.gilbert) if a.gilbert else None
    res = []
    base_us = {}
    t0 = time.time()

    def fai(x, nome, D, F, scegli, etichetta=None, salva_elenco=False):
        sch = costruisci(g, x, scegli)
        d, us = descrivi(g, x, sch, fu, mod, Hs)
        d.update(goal=x, regola=etichetta or nome, margine=D, pavimento=F)
        if nome == "base" and etichetta is None:
            base_us[x] = us
        b = base_us.get(x, {})
        d["comuni_base"] = sum(1 for h in us if h in b)
        nuove = {h: v for h, v in us.items() if h not in b}
        d["nuove_fasce"] = dict(Counter(fascia(v["pezzi"]) for v in nuove.values()))
        s_ = segno(x)
        vp = sorted(s_ * g.val[v["padre"]] for v in us.values() if v["tipo"] == "A")
        d["val_padre_A"] = [vp[int(q * (len(vp) - 1))] for q in (0.1, 0.5, 0.9)] if vp else None
        res.append(d)
        c = d["costo"]
        print("%s %-22s D=%-5s F=%-5s uscite %6d (A %6d B %5d) >20 %5d  oltre1e8 %6.0f dure %5.0f  tot@1e11 %.2e  perdita>0 %d max %s  [%.0fs]" % (
            x, d["regola"], D, F, d["uscite"], d["A"], d["B"], d["sopra20"], c["oltre"][0], c["dure"][0],
            c["totale"][1e11], d["perdita_pos"], d["perdita_max"], time.time() - t0), flush=True)
        if salva_elenco and a.elenco:
            scrivi_elenco(g, x, etichetta or nome, sch, us, a.elenco)
        return sch, us

    if a.elenco and os.path.exists(a.elenco):
        os.remove(a.elenco)
    for x in a.obiettivi:
        sch, us = fai(x, "base", "-", "-", regola("base", g, car, x), salva_elenco=True)
        if a.verifica_base:
            verifica_base(g, x, us, a.popolazione)
        for F in a.pavimenti:
            for nome in a.regole:
                for D in a.margini:
                    fai(x, nome, D, F, regola(nome, g, car, x, D, F))
            # cost-optimal skeletons, one per hard-exit charge
            cu = costo_ottimo(g, x, fu, mod, HS_DP, F)
            print("  DP %s F=%s: %d nodi, %.0f s" % (x, F, len(cu), time.time() - t0), flush=True)
            for k, H in enumerate(HS_DP):
                fai(x, "costo", "pav", F, regola("costo", g, car, x, INF, F, extra=(cu, k)),
                    etichetta="costo_H%.0e" % H, salva_elenco=(H == 1e11 and F == a.pavimenti[0]))
                res[-1]["dp_radice"] = cu[g.radice][k]
                res[-1]["H_scelta"] = H
                if diff and H in (1e10, 1e11, 1e12):
                    fai(x, "costo", "pav", F, con_gilbert(g, x, regola("costo", g, car, x, INF, F, extra=(cu, k)), diff, F, fu),
                        etichetta="gilbert+costo_H%.0e" % H)
            del cu
            if diff:
                for nome in ("base", "presa_o_forza", "minimax18"):
                    fai(x, nome, 40 if nome != "base" else "-", F,
                        con_gilbert(g, x, regola(nome, g, car, x, 40, F), diff, F, fu), etichetta="gilbert+" + nome)

    if a.uscita:
        with open(a.uscita, "w") as f:
            json.dump(res, f, default=lambda o: str(o), indent=0)
    return 0


def scrivi_elenco(g, x, nome, sch, us, percorso):
    """The exits of one skeleton with their FENs (ref/ again, only for this skeleton):
    rule goal kind fen pieces ply forced-capture."""
    scritti = set()
    with open(percorso, "a") as f:
        for u in sch[2]:
            if g.ns[u] == len(g.figli(u)):
                continue
            for s in esterni(g, u):
                h = impronta(s)
                if h in us and h not in scritti:
                    scritti.add(h)
                    e = us[h]
                    f.write("%s\t%s\tA\t%s\t%d\t%d\t%d\n" % (nome, x, s, e["pezzi"], e["ply"], e["presa_x"]))
        for u in sch[1]:
            e = us[impronta(g.fen(u))]
            f.write("%s\t%s\tB\t%s\t%d\t%d\t%d\n" % (nome, x, g.fen(u), e["pezzi"], e["ply"], e["presa_x"]))


def verifica_base(g, x, us, popolazione):
    ref = {}
    for riga in open(popolazione):
        if riga.startswith("#") or riga.startswith("goal\t"):
            continue
        t = riga.rstrip("\n").split("\t")
        if t[0] == x and t[1] in "AB":
            ref[impronta(t[2])] = (t[1], int(t[3]), int(t[10]))
    mie = {h: (d["tipo"], d["pezzi"], int(d["presa_x"])) for h, d in us.items()}
    print("verifica base %s: mie %d, pubblicate %d, uguali %s" % (x, len(mie), len(ref), mie == ref), flush=True)
    if mie != ref:
        raise SystemExit("lo scheletro di base non riproduce uscite.tsv")


def cicli(g, x, sch):
    """Back edges (repetitions) inside the skeleton subgraph."""
    _, _, _, scelte = sch
    succ = lambda u: [scelte[u]] if u in scelte else ([] if g.lato(u) == x else g.figli(u))
    stato, n = {}, 0
    pila = [(g.radice, 0)]
    stato[g.radice] = 1
    while pila:
        u, i = pila[-1]
        f = succ(u)
        if i < len(f):
            pila[-1] = (u, i + 1)
            c = f[i]
            if stato.get(c) == 1:
                n += 1
            elif c not in stato:
                stato[c] = 1
                pila.append((c, 0))
            continue
        stato[u] = 2
        pila.pop()
    return n


def natura(g, x, sch, us):
    """Cheap features of the exits (FENs again through ref/): share with unequal men, with kings."""
    dispari = dame = n = 0
    for u in sch[2]:
        if g.ns[u] == len(g.figli(u)):
            continue
        for s in esterni(g, u):
            mu, md = L.materiale(s, x)
            n += 1
            dispari += mu != 0
            dame += "K" in s
    return dict(A=n, materiale_diverso=dispari / max(1, n), con_dame=dame / max(1, n))


def cmd_dettagli(a):
    """The rules worth a closer look: base, minimax18 (D 40), cost-optimal open and closed floor;
    reliability (X positions below the floor anywhere in the skeleton), repetitions, nature of
    the exits, cost without the forced-capture split, the exit lists for a confirming sample."""
    g = Grafo(a.cache)
    fu = Fuori(g, a.succ)
    car = Caratteri(g)
    mod = Modello(a.risultati, a.popolazione)
    mod0 = Modello(a.risultati, a.popolazione, dividi_presa=False)
    res, base_us = [], {}
    t0 = time.time()
    if a.elenco and os.path.exists(a.elenco):
        os.remove(a.elenco)

    def fai(x, etichetta, F, scegli, elenco=False):
        sch = costruisci(g, x, scegli)
        d, us = descrivi(g, x, sch, fu, mod, HS_DP)
        d.update(goal=x, regola=etichetta, pavimento=F)
        if etichetta == "base":
            base_us[x] = us
        d["comuni_base"] = sum(1 for h in us if h in base_us[x])
        d["costo_senza_presa"] = mod0.totale(x, us, HS_DP)
        d["cicli"] = cicli(g, x, sch)
        d["natura"] = natura(g, x, sch, us)
        s_ = segno(x)
        bests = [max(s_ * g.val[c] for c in g.figli(u)) for u in sch[3]] + [s_ * g.val[u] for u in sch[1]]
        d["x_sotto"] = {F_: sum(1 for b in bests if b < F_) for F_ in (-3, -10, -30)}
        d["x_peggiore"] = min(bests)
        res.append(d)
        c = d["costo"]
        print("%s %-18s F=%-4s uscite %6d >20 %5d oltre %5.0f dure %4.0f | X sotto -3/-10/-30 %s peggiore %s | cicli %d | %s [%.0fs]" % (
            x, etichetta, F, d["uscite"], d["sopra20"], c["oltre"][0], c["dure"][0],
            "/".join(str(d["x_sotto"][k]) for k in (-3, -10, -30)), d["x_peggiore"], d["cicli"],
            " ".join("%s %.3f" % kv for kv in d["natura"].items() if kv[0] != "A"), time.time() - t0), flush=True)
        if elenco and a.elenco:
            scrivi_elenco(g, x, "%s_F%s" % (etichetta, F), sch, us, a.elenco)
        return d

    for x in a.obiettivi:
        fai(x, "base", "-", regola("base", g, car, x), elenco=True)
        for F in a.pavimenti:
            fai(x, "minimax18_D40", F, regola("minimax18", g, car, x, 40, F), elenco=(F == -3))
            cc = costo_ottimo(g, x, fu, mod, HS_DP, F, chiuso=True)
            print("  DP chiuso %s F=%s: radice %s, %.0f s" % (x, F, cc[g.radice], time.time() - t0), flush=True)
            for k, H in enumerate(HS_DP):
                if cc[g.radice][k] == INF:
                    print("  %s F=%s H=%.0e: nessuno scheletro rispetta il pavimento chiuso" % (x, F, H))
                    continue
                d = fai(x, "chiuso_H%.0e" % H, F, regola("costo", g, car, x, INF, F, extra=(cc, k)),
                        elenco=(H == 1e11))
                d["dp_radice"] = cc[g.radice][k]
            del cc
    with open(a.uscita, "w") as f:
        json.dump(res, f, default=lambda o: str(o), indent=0)
    return 0


PIANO_CONFERMA = {   # (goal, stratum, kind) -> positions (None = all); only exits not in the baseline
    ("W", "15-16", "A"): 50, ("W", "17-18", "A"): 100, ("W", "19-20", "A"): None, ("W", "21-22", "A"): None,
    ("W", "23-24", "A"): None, ("W", "17-18", "B"): None, ("W", "19-20", "B"): None, ("W", "21-22", "B"): None,
    ("B", "15-16", "A"): 100, ("B", "17-18", "A"): 100, ("B", "19-20", "A"): 200, ("B", "21-22", "A"): None,
    ("B", "23-24", "A"): None, ("B", "17-18", "B"): None, ("B", "19-20", "B"): None, ("B", "21-22", "B"): None,
}


def cmd_campione(a):
    """The confirming sample of docs/SCHELETRI_DEL_LIBRO.md 6: exits of skeleton `--regola` that
    are not exits of the baseline, by goal x stratum x kind (PIANO_CONFERMA), in the list format of
    banco.py with the settings of USCITE_DAL_LIBRO 8.2 (1e8 expansions, table 4096 MiB)."""
    rng = random.Random(a.seme)
    base, pop = defaultdict(set), defaultdict(list)
    for riga in open(a.elenco):
        n, x, t, f, p, ply, pr = riga.rstrip("\n").split("\t")
        if n == "base_F-":
            base[x].add(f)
        elif n == a.regola:
            pop[(x, L.strato(int(p)), t)].append(f)
    out, tab = [], []
    for k in sorted(PIANO_CONFERMA):
        x, st, t = k
        cand = sorted(f for f in pop.get(k, []) if f not in base[x])
        m = PIANO_CONFERMA[k]
        scelte = cand if m is None or m >= len(cand) else rng.sample(cand, m)
        tab.append("%s\t%s\t%s\t%d\t%d" % (x, st, t, len(cand), len(scelte)))
        for i, f in enumerate(scelte):
            out.append("S%s%s_%s_%03d %s %s indizi completo - %d tabella=%d secondi=%d gruppo=S%s%s_%s" % (
                t, x, st.replace("-", "_"), i, f, x, a.budget, a.tabella, a.secondi, t, x, st))
    with open(a.uscita, "w") as f:
        f.write("\n".join(out) + "\n")
    print("lavori %d\n%s" % (len(out), "\n".join(tab)))
    return 0


def leggi_conferma(percorsi):
    """Rows of the confirming sample: list of dict(job, goal, tipo, strato, fen, h, presa, esito,
    risolto, esp, cpu)."""
    righe = {}
    for p in percorsi:
        for r in json.load(open(p))["rows"]:
            righe[r["job"]] = r
    out = []
    for r in righe.values():
        ok = r["esito"] in ("NON_PERDE", "PERDE", "PERDE_INDIZIO") and "error" not in r
        if r["esito"] == "NON_PERDE" and not (r.get("verify") or {}).get("ok"):
            ok = False
        out.append(dict(job=r["job"], goal=r["goal"], tipo=r["job"][1], strato=L.strato(L.pezzi_fen(r["fen"])),
                        pezzi=L.pezzi_fen(r["fen"]), fen=r["fen"], h=impronta(r["fen"]),
                        presa=int(deve_prendere(r["fen"])), esito=r["esito"], risolto=ok,
                        valido=r["esito"] == "NON_PERDE" and bool((r.get("verify") or {}).get("ok")),
                        errore="error" in r, esp=int((r.get("stats") or {}).get("espansioni", 0)),
                        cpu=r.get("cpu", 0)))
    return out


def q_(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * (len(xs) - 1) + 0.5))] if xs else None


def cmd_conferma(a):
    """docs/SCHELETRI_DEL_LIBRO.md 9: the confirming sample, the decision rule, the optimisation
    redone with (a) the sample's rates for the new exits and (b) upper bounds per cell."""
    rs = leggi_conferma(a.conferma)
    mod = Modello(a.risultati, a.popolazione)
    mod4 = Modello(a.grande, a.popolazione) if a.grande else None
    out = []
    pr = lambda *s: (print(*s), out.append(" ".join(str(z) for z in s)))
    e = lambda v: "-" if v is None else ("%.1e" % v if v >= 1e4 else "%d" % v)
    bad = [r for r in rs if r["errore"] or (r["esito"] == "NON_PERDE" and not r["valido"])]
    perde = [r for r in rs if r["esito"] == "PERDE_INDIZIO"]
    pr("lavori %d; errori o certificati non VALIDO %d; NON_PERDE VALIDO %d; PERDE_INDIZIO %d; non risolti %d" % (
        len(rs), len(bad), sum(r["valido"] for r in rs), len(perde), sum(not r["risolto"] for r in rs)))
    pr("\n| X | pezzi | tipo | n | risolti a 10⁸ (IC 95%) | esp. dei risolti q1 / med / q3 | media per uscita (risolti; non risolti = 0) | "
       "X prende: risolti | X non prende: risolti | base 1 024 MiB: risolti (n) | base 4 096 MiB: risolti (n) |")
    pr("|---|---|---|---:|---|---|---|---|---|---|---|")
    g_ = defaultdict(list)
    for r in rs:
        g_[(r["goal"], r["strato"], r["tipo"])].append(r)
    nuove = defaultdict(list)
    for k in sorted(g_, key=lambda k: (k[0] == "B", k[2], k[1])):
        v = g_[k]
        x, st, t = k
        nuove[k] = [(r["esp"] if r["risolto"] else None, r["presa"]) for r in v]
        k_ = sum(r["risolto"] for r in v)
        lo, hi = wilson(k_, len(v))
        ris = [r["esp"] for r in v if r["risolto"]]
        cel = []
        for p_ in (1, 0):
            w = [r for r in v if r["presa"] == p_]
            cel.append("%d/%d" % (sum(r["risolto"] for r in w), len(w)) if w else "-")
        def bas(m):
            if m is None:
                return "non ancora misurato"
            b = m.camp.get(k, [])
            if not b:
                return "-"
            kb = sum(z is not None for z, _ in b)
            return "%d%% (%d)" % (round(100 * kb / len(b)), len(b))
        pr("| %s | %s | %s | %d | %d%% (%d–%d%%) | %s / %s / %s | %s | %s | %s | %s | %s |" % (
            x, st, t, len(v), round(100 * k_ / len(v)), round(100 * lo), round(100 * hi),
            e(q_(ris, .25)), e(q_(ris, .5)), e(q_(ris, .75)), e(sum(ris) / len(v)), cel[0], cel[1], bas(mod), bas(mod4)))
    pr("\nPERDE_INDIZIO:")
    for r in perde:
        pr("- %s %s obiettivo %s, %d pezzi, %d espansioni" % (r["job"], r["fen"], r["goal"], r["pezzi"], r["esp"]))
    if not perde:
        pr("- nessuno")
    pr("\nNon risolti a 10⁸ (candidati per il gestore):")
    for r in sorted(rs, key=lambda r: (r["goal"], -r["pezzi"], r["job"])):
        if not r["risolto"] and r["esito"] != "PERDE_INDIZIO":
            pr("- %s %s %s %d pezzi %s" % (r["job"], r["goal"], r["tipo"], r["pezzi"], r["fen"]))
    if a.solo_tabelle:
        open(a.uscita_md, "w", encoding="utf-8").write("\n".join(out) + "\n")
        return 0

    # ---- the optimisation redone
    g = Grafo(a.cache)
    fu = Fuori(g, a.succ)
    car = Caratteri(g)
    vietate = frozenset(r["h"] for r in perde)
    misurate = {r["h"]: r for r in rs}
    base_h = {}
    for x in a.obiettivi:
        base_h[x] = set(uscite_di(g, x, costruisci(g, x, regola("base", g, car, x)), fu)[0])

    def modello(nuove_, pessimista, solo_1024=False):
        m = Modello(a.risultati, a.popolazione)
        if mod4 is not None and not solo_1024:
            m.camp.update(mod4.camp)        # like-for-like caps: 4096 MiB cells where measured
        if nuove_:
            m.nuove, m.base_h = dict(nuove), base_h
        m.pessimista = pessimista
        m.vietate = vietate
        return m
    varianti = [("originale", False, False, True)] if mod4 is not None else [("originale", False, False, False)]
    varianti += [("a_tassi_nuovi", True, False, False),
                ("b_pessimista", False, True, False), ("ab_entrambi", True, True, False)]
    valuta = modello(True, False)          # best current knowledge, point estimates
    k11 = HS_DP.index(1e11)
    res = []
    for x in a.obiettivi:
        scelti = {}
        # the current skeleton, priced like for like (4096 MiB cells where measured) and at 1024 MiB
        sch0 = costruisci(g, x, regola("base", g, car, x))
        us0 = uscite_di(g, x, sch0, fu)[0]
        m1024 = modello(False, False, True)
        r0 = dict(goal=x, variante="base_corrente", uscite=len(us0), costo=valuta.totale(x, us0, HS_DP),
                  costo_1024=m1024.totale(x, us0, HS_DP))
        res.append(r0)
        print("%s base corrente: oltre 10^8 %.0f (%.0f–%.0f), dure %.0f (%.0f–%.0f) [a 1024 MiB: oltre %.0f, dure %.0f]" % (
            x, *r0["costo"]["oltre"], *r0["costo"]["dure"], r0["costo_1024"]["oltre"][0], r0["costo_1024"]["dure"][0]), flush=True)
        for nome, nu, pe, s1 in varianti:
            t0 = time.time()
            m = modello(nu, pe, s1)
            cu = costo_ottimo(g, x, fu, m, HS_DP, a.pavimento, chiuso=True)
            sch = costruisci(g, x, regola("costo", g, car, x, INF, a.pavimento, extra=(cu, k11)))
            d, us = descrivi(g, x, sch, fu, valuta, HS_DP)
            d["costo_originale"] = mod.totale(x, us, HS_DP)
            scelti[nome] = set(us)
            d.update(goal=x, variante=nome, dp_radice=cu[g.radice][k11],
                     comuni_originale=len(scelti[nome] & scelti.get("originale", scelti[nome])),
                     vietate_dentro=sum(1 for h in us if h in vietate))
            mis = [misurate[h] for h in us if h in misurate]
            d["misurate"] = len(mis)
            d["misurate_non_risolte"] = sorted((r["pezzi"], r["job"], r["tipo"], r["fen"]) for r in mis if not r["risolto"])
            # final list: exits measured (resolved / not) and expected over 1e8 among the others
            altre = {h: v for h, v in us.items() if h not in misurate}
            d["costo_altre"] = valuta.totale(x, altre, HS_DP)
            d["sensibilita_H"] = []
            for k, H in enumerate(HS_DP):
                sch_k = costruisci(g, x, regola("costo", g, car, x, INF, a.pavimento, extra=(cu, k)))
                d["sensibilita_H"].append(len(set(uscite_di(g, x, sch_k, fu)[0]) ^ scelti[nome]))
            res.append(d)
            c = d["costo"]
            print("%s %-14s uscite %5d >20 %4d oltre %.0f (%.0f–%.0f) dure %.0f | originale: oltre %.0f | comuni con l'originale %d | "
                  "misurate %d (non risolte %d) | vietate %d | diff. fra H %s [%.0fs]" % (
                      x, nome, d["uscite"], d["sopra20"], c["oltre"][0], c["oltre"][1], c["oltre"][2], c["dure"][0],
                      d["costo_originale"]["oltre"][0], d["comuni_originale"], d["misurate"],
                      len(d["misurate_non_risolte"]), d["vietate_dentro"], d["sensibilita_H"], time.time() - t0), flush=True)
            if a.elenco:
                scrivi_elenco(g, x, "conferma_%s" % nome, sch, us, a.elenco)
            del cu
    with open(a.uscita, "w") as f:
        json.dump(res, f, default=lambda o: str(o), indent=0)
    open(a.uscita_md, "w", encoding="utf-8").write("\n".join(out) + "\n")
    return 0


def cmd_tabelle(a):
    """Markdown tables from the JSON of `confronta` (filters: goal, floors, margins)."""
    res = json.load(open(a.risultati))
    marg = None if a.margini is None else set(a.margini.split(","))
    e = lambda v: "%.1e" % float(v)
    for x in a.obiettivi:
        print("\n### %s\n" % x)
        print("| regola | D | F | uscite | A / B | ≤16 | 17-18 | 19-20 | 21-22 | 23-24 | >20 | X prende | "
              "nodi di X con perdita (su) | perdita med / max | peggior scelta | ply q1/med/q3 | pos. libro | "
              "parte risolta (IC) | oltre 10⁸ (IC) | dure (IC) | totale a 10¹¹ |")
        print("|---|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---|---|---:|---|---:|---|---|---|---:|")
        for d in res:
            if d["goal"] != x:
                continue
            if a.pavimenti and str(d["pavimento"]) not in a.pavimenti.split(",") and d["regola"] != "base":
                continue
            Dm = "pav" if str(d["margine"]) in ("inf", "Infinity") else str(d["margine"])
            if marg is not None and Dm not in marg and d["regola"] != "base" and "costo" not in d["regola"] and "gilbert" not in d["regola"]:
                continue
            c = d["costo"]
            f = d["fasce"]
            tot = c["totale"].get("100000000000.0", c["totale"].get("1e+11"))
            print("| %s | %s | %s | %d | %d / %d | %d | %d | %d | %d | %d | **%d** | %.0f%% | %d (%d) | %s / %s | %s | %d/%d/%d | %d | %s (%s–%s) | **%.0f** (%.0f–%.0f) | %.0f (%.0f–%.0f) | %s |" % (
                d["regola"], Dm, d["pavimento"], d["uscite"], d["A"], d["B"], f["<=16"], f["17-18"], f["19-20"],
                f["21-22"], f["23-24"], d["sopra20"], 100 * d["presa_x"], d["perdita_pos"], d["nodi_x"],
                d["perdita_med"], d["perdita_max"], d["scelto_min"], d["ply_q1"], d["ply_med"], d["ply_q3"],
                d["posizioni_libro"], e(c["risolta"][0]), e(c["risolta"][1]), e(c["risolta"][2]),
                c["oltre"][0], c["oltre"][1], c["oltre"][2], c["dure"][0], c["dure"][1], c["dure"][2], e(tot)))
    return 0


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    c = s.add_parser("prepara")
    c.add_argument("--grafo", required=True)
    c.add_argument("--cache", required=True)
    c = s.add_parser("successori")
    c.add_argument("--cache", required=True)
    c.add_argument("--testo", required=True, help="incremental text file")
    c.add_argument("--succ", required=True, help="the compact .npz written at the end")
    c = s.add_parser("confronta")
    c.add_argument("--cache", required=True)
    c.add_argument("--succ", required=True)
    c.add_argument("--risultati", nargs="+", required=True)
    c.add_argument("--popolazione", required=True)
    c.add_argument("--gilbert")
    c.add_argument("--uscita")
    c.add_argument("--elenco")
    c.add_argument("--obiettivi", default="WB")
    c.add_argument("--pavimenti", type=lambda t: [int(v) for v in t.split(",")], default=[-3, -10, -30])
    c.add_argument("--margini", type=lambda t: [INF if v == "pav" else int(v) for v in t.split(",")],
                   default=[0, 10, 20, 40, 80, INF])
    c.add_argument("--regole", type=lambda t: t.split(","),
                   default=["presa_x", "forza", "presa_o_forza", "forzata", "dist18", "minimax18"])
    c.add_argument("--verifica-base", action="store_true")
    c = s.add_parser("dettagli")
    c.add_argument("--cache", required=True)
    c.add_argument("--succ", required=True)
    c.add_argument("--risultati", nargs="+", required=True)
    c.add_argument("--popolazione", required=True)
    c.add_argument("--uscita", required=True)
    c.add_argument("--elenco")
    c.add_argument("--obiettivi", default="WB")
    c.add_argument("--pavimenti", type=lambda t: [int(v) for v in t.split(",")], default=[-3, -10, -30])
    c = s.add_parser("campione")
    c.add_argument("--elenco", required=True)
    c.add_argument("--regola", default="chiuso_H1e+11_F-3")
    c.add_argument("--seme", type=int, required=True)
    c.add_argument("--uscita", required=True)
    c.add_argument("--budget", type=int, default=100000000)
    c.add_argument("--tabella", type=int, default=4096)
    c.add_argument("--secondi", type=int, default=1800)
    c = s.add_parser("conferma")
    c.add_argument("--conferma", nargs="+", required=True, help="json of the confirming sample")
    c.add_argument("--risultati", nargs="+", required=True, help="json of the baseline single jobs (1024 MiB)")
    c.add_argument("--grande", nargs="*", default=[], help="json of USCITE 8.2 (4096 MiB), if any")
    c.add_argument("--popolazione", required=True)
    c.add_argument("--cache")
    c.add_argument("--succ")
    c.add_argument("--pavimento", type=int, default=-3)
    c.add_argument("--obiettivi", default="WB")
    c.add_argument("--elenco")
    c.add_argument("--uscita", default="_libro/conferma.json")
    c.add_argument("--uscita-md", default="_libro/conferma.md")
    c.add_argument("--solo-tabelle", action="store_true")
    c = s.add_parser("tabelle")
    c.add_argument("--risultati", required=True)
    c.add_argument("--obiettivi", default="WB")
    c.add_argument("--pavimenti")
    c.add_argument("--margini", help="e.g. 0,40,pav")
    a = p.parse_args(argv)
    if a.cmd == "prepara":
        return prepara(a.grafo, a.cache)
    return {"successori": cmd_successori, "confronta": cmd_confronta, "dettagli": cmd_dettagli,
            "campione": cmd_campione, "conferma": cmd_conferma, "tabelle": cmd_tabelle}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
