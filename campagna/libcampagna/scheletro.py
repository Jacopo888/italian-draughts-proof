"""The skeleton of one goal (docs/CAMPAIGN.md 2): the upper part of the proof.

Text format (one file, LF, comments from '#'):

    SCHELETRO 1
    istanza dama|astratta
    obiettivo W|B
    radice <node>
    origine <free text>                 (optional, one line)
    x <node> <chosen successor>         X to move: the ONE move of the skeleton
    y <node> <succ> <succ> ...          opponent to move: ALL its legal successors
    u <node> <A|B|-> <pieces|->         exit: a position proved by its own certificate
    fine

A node is a canonical FEN (istanza dama) or an id of an abstract graph (istanza astratta).
Nodes and exits are disjoint; every successor named by an x or y line is a node or an exit.
The skeleton is untrusted: the checker regenerates every successor of every `tutte` record.
"""

import hashlib
from collections import deque

from . import durevole


class Scheletro:
    def __init__(self, istanza="dama", obiettivo="W", radice=None, origine=""):
        self.istanza, self.obiettivo, self.radice, self.origine = istanza, obiettivo, radice, origine
        self.x = {}        # X node -> chosen successor
        self.y = {}        # opponent node -> list of all successors
        self.uscite = {}   # exit -> dict(tipo, pezzi)

    def nodi(self):
        return set(self.x) | set(self.y)

    def successori(self, n):
        if n in self.x:
            return [self.x[n]]
        return self.y.get(n, [])


def testo(sk):
    r = ["SCHELETRO 1", "istanza %s" % sk.istanza, "obiettivo %s" % sk.obiettivo, "radice %s" % sk.radice]
    if sk.origine:
        r.append("origine %s" % " ".join(sk.origine.split()))
    for n in sorted(sk.x):
        r.append("x %s %s" % (n, sk.x[n]))
    for n in sorted(sk.y):
        r.append(" ".join(["y", n] + list(sk.y[n])))
    for n in sorted(sk.uscite):
        d = sk.uscite[n]
        r.append("u %s %s %s" % (n, d.get("tipo") or "-", "-" if d.get("pezzi") is None else d["pezzi"]))
    r.append("fine")
    return "\n".join(r) + "\n"


def impronta(sk):
    return hashlib.sha256(testo(sk).encode()).hexdigest()


def scrivi(percorso, sk):
    durevole.scrivi(percorso, testo(sk).encode())


def leggi(percorso):
    sk = Scheletro()
    fine = False
    with open(percorso) as f:
        for k, riga in enumerate(f, 1):
            riga = riga.split("#", 1)[0].strip()
            if not riga:
                continue
            if fine:
                raise ValueError("%s:%d: testo dopo 'fine'" % (percorso, k))
            t = riga.split()
            if k == 1 or (t[0] == "SCHELETRO"):
                if t != ["SCHELETRO", "1"]:
                    raise ValueError("%s: non e' uno scheletro versione 1" % percorso)
                continue
            if t[0] == "istanza" and len(t) == 2 and t[1] in ("dama", "astratta"):
                sk.istanza = t[1]
            elif t[0] == "obiettivo" and len(t) == 2 and t[1] in ("W", "B"):
                sk.obiettivo = t[1]
            elif t[0] == "radice" and len(t) == 2:
                sk.radice = t[1]
            elif t[0] == "origine":
                sk.origine = riga[len("origine"):].strip()
            elif t[0] == "x" and len(t) == 3:
                if t[1] in sk.x or t[1] in sk.y:
                    raise ValueError("%s:%d: nodo ripetuto %s" % (percorso, k, t[1]))
                sk.x[t[1]] = t[2]
            elif t[0] == "y" and len(t) >= 2:
                if t[1] in sk.x or t[1] in sk.y:
                    raise ValueError("%s:%d: nodo ripetuto %s" % (percorso, k, t[1]))
                if len(set(t[2:])) != len(t) - 2:
                    raise ValueError("%s:%d: successore ripetuto" % (percorso, k))
                sk.y[t[1]] = t[2:]
            elif t[0] == "u" and len(t) == 4:
                if t[1] in sk.uscite:
                    raise ValueError("%s:%d: uscita ripetuta %s" % (percorso, k, t[1]))
                sk.uscite[t[1]] = dict(tipo=None if t[2] == "-" else t[2], pezzi=None if t[3] == "-" else int(t[3]))
            elif t == ["fine"]:
                fine = True
            else:
                raise ValueError("%s:%d: riga non riconosciuta: %s" % (percorso, k, riga[:80]))
    if not fine:
        raise ValueError("%s: manca 'fine' (file troncato?)" % percorso)
    if sk.radice is None:
        raise ValueError("%s: manca la radice" % percorso)
    return sk


def raggiungibili(sk, da=None):
    """Nodes and exits reachable from `da` (default the root) along the skeleton's moves."""
    da = sk.radice if da is None else da
    vis = {da}
    coda = deque([da])
    while coda:
        n = coda.popleft()
        for s in sk.successori(n):
            if s not in vis:
                vis.add(s)
                coda.append(s)
    return vis


def controlla(sk):
    """Structural problems (an untrusted pre-check; the checker decides)."""
    p = []
    nodi = sk.nodi()
    if set(sk.x) & set(sk.y):
        p.append("nodi sia di X sia dell'avversario")
    comuni = nodi & set(sk.uscite)
    if comuni:
        p.append("%d uscite sono anche nodi, es. %s" % (len(comuni), sorted(comuni)[0]))
    if sk.radice not in nodi and sk.radice not in sk.uscite:
        p.append("radice assente")
    for n in nodi:
        for s in sk.successori(n):
            if s not in nodi and s not in sk.uscite:
                p.append("successore scoperto %s di %s" % (s, n))
                break
    if sk.istanza == "dama":
        for n in sk.x:
            if n.split(":")[0] != sk.obiettivo:
                p.append("nodo di X con il tratto sbagliato: %s" % n)
                break
        for n in sk.y:
            if n.split(":")[0] == sk.obiettivo:
                p.append("nodo dell'avversario con il tratto di X: %s" % n)
                break
    fuori = (nodi | set(sk.uscite)) - raggiungibili(sk)
    if fuori:
        p.append("%d nodi o uscite non raggiungibili dalla radice" % len(fuori))
    return p


def sotto(sk, nodo, origine=None):
    """The sub-skeleton rooted at an internal node (what is reachable from it)."""
    if nodo not in sk.nodi():
        raise ValueError("%s non e' un nodo interno dello scheletro" % nodo)
    r = raggiungibili(sk, nodo)
    s = Scheletro(sk.istanza, sk.obiettivo, nodo, origine or ("sotto %s di %s" % (nodo, impronta(sk)[:12])))
    s.x = {n: c for n, c in sk.x.items() if n in r}
    s.y = {n: list(c) for n, c in sk.y.items() if n in r}
    s.uscite = {n: dict(d) for n, d in sk.uscite.items() if n in r}
    return s


def taglia_nodi_uscita(sk):
    """Exits that are also internal nodes (a transposition into the skeleton) are not exits."""
    for n in list(sk.uscite):
        if n in sk.x or n in sk.y:
            del sk.uscite[n]
    return sk


def conta_sottoalberi(sk):
    """For every internal node: the number of exits reachable from it (for choosing test
    sub-skeletons).  Exact sets, so only for skeletons of moderate size."""
    memo = {}
    ordine = []
    vis = set()
    pila = [(sk.radice, 0)]
    vis.add(sk.radice)
    while pila:                      # post-order
        n, i = pila[-1]
        f = sk.successori(n)
        if i < len(f):
            pila[-1] = (n, i + 1)
            if f[i] not in vis:
                vis.add(f[i])
                pila.append((f[i], 0))
            continue
        pila.pop()
        ordine.append(n)
    for n in ordine:
        if n in sk.uscite:
            memo[n] = frozenset([n])
        elif n in sk.x or n in sk.y:
            u = set()
            for s in sk.successori(n):
                u |= memo.get(s, frozenset())   # a back edge (cycle) adds nothing new
            memo[n] = frozenset(u)
    return {n: v for n, v in memo.items() if n not in sk.uscite}
