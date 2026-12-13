#!/usr/bin/env python3
"""docs/CAMPAIGN.md 2: the proof skeleton of one goal, from Kingsrow's book, written in the
campaign's skeleton format (campagna/libcampagna/scheletro.py).  Untrusted (it only chooses moves:
the book never enters the proof).  Needs numpy and tools/libro/scheletri.py; runs where the book
data are (the laptop), never on the cluster.

    scheletro_libro.py --cache _libro/grafo_compatto.npz --succ _libro/fuori.npz \
        --risultati R1.json R2.json --popolazione _libro/uscite.tsv --obiettivo W \
        [--pavimento -3] [--H 1e11] [--vietate F] [--dimostrate F] --uscita S.txt

The skeleton is the cost-optimal one of docs/worklog/BOOK_SKELETONS.md 1.5 / 9 ("originale": base
model, closed floor, hard-exit charge H).  For the fallback (docs/CAMPAIGN.md 4):
  --vietate F     exits (one FEN per line) that must not be exits any more: cost infinite;
  --dimostrate F  exits already proved: cost 0 (sunk), so the new skeleton keeps them when it can;
  --difficili F.. exits whose single job failed (stage 1): priced as hard (failed job + manager);
  --locale S      the current skeleton: its X moves stay, except at the ancestors of forbidden exits
                  (recommended: without it the flat optimum can move the skeleton far from the failure).
Threshold fallback (docs/CAMPAIGN.md 16):
  --mosse NODE    write the admissible book moves of X node NODE (FEN after the move), best score for X
                  first, then the others inside the safety floor (--pavimento); no DP;
  --scelte F --forzate F   rebuild: every X node in --forzate plays its forced move, every X node in
                  --scelte (the moves of all earlier skeletons) keeps its move, the DP chooses only at
                  X nodes never seen; a forced line is written even if it holds a forbidden exit (the
                  campaign then fails that move at once).
"""

import argparse
import os
import sys

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(QUI, "..", "tools", "libro"))
sys.path.insert(0, QUI)
import scheletri as S  # noqa: E402
import libro as L  # noqa: E402
from libcampagna import scheletro as SK  # noqa: E402


DURA = 100      # added to the pieces of a known-hard exit, so the DP's per-cell cache keeps it apart


class FuoriSenza:
    """Out-of-book replies for the DP only: proved exits removed (they cost 0); exits that already
    failed a single job marked hard (pieces + DURA: scheletri.costo_ottimo caches exit costs by
    (pieces, capture), not by position)."""

    def __init__(self, fu, gratis, dure):
        self.fu, self.gratis, self.dure = fu, gratis, dure

    def __call__(self, u):
        return [(e[0], e[1] + DURA, e[2]) if e[0] in self.dure else e
                for e in self.fu(u) if e[0] not in self.gratis]


class ModelloAffondato(S.Modello):
    """docs/CAMPAIGN.md 4: the cost model with what the campaign already knows.  Proved exits cost
    0 (sunk); exits whose single job failed cost a failed single job plus the manager (closes with
    probability Q at M_GEST, else the hard charge H); forbidden ones infinity (S.Modello)."""
    gratis = frozenset()
    dure = frozenset()

    def costo_uscita(self, x, pezzi, t, presa, H, h=None):
        if h is not None and h in self.vietate:
            return S.INF
        if h is not None and h in self.gratis:
            return 0.0
        if pezzi >= DURA or (h is not None and h in self.dure):
            return self.BUDGET + self.Q * self.M_GEST + (1 - self.Q) * H
        return super().costo_uscita(x, pezzi, t, presa, H, h)


def leggi_fen(p):
    if not p:
        return []
    out = []
    for q in (p if isinstance(p, list) else [p]):
        out += [r.split()[0] for r in open(q) if r.strip() and not r.startswith("#")]
    return out


def congela(g, attuale, vietate, liberi_prima=(), solo_sotto=None):
    """Local fallback (docs/CAMPAIGN.md 4): every X node of the current skeleton keeps its move,
    except the X nodes from which a forbidden exit is reachable inside the skeleton (its ancestors):
    only there may the DP choose another book move.  Done by giving the frozen nodes a single book
    child (Grafo.figli reads its cache first).  Returns (frozen, freed)."""
    indice = {g.fen(g.radice): g.radice}
    coda = [g.radice]
    while coda:                                   # skeleton FEN -> book index, along the skeleton
        u = coda.pop()
        f = g.fen(u)
        figli = g.figli(u)
        if f in attuale.x:
            figli = [c for c in figli if g.fen(c) == attuale.x[f]]
            if len(figli) != 1:
                raise SystemExit("lo scheletro attuale non segue il libro in %s" % f)
        elif f not in attuale.y:
            continue
        for c in figli:
            if g.fen(c) not in indice:
                indice[g.fen(c)] = c
                coda.append(c)
    padri = {}
    for n in attuale.nodi():
        for s in attuale.successori(n):
            padri.setdefault(s, set()).add(n)
    # free: the ancestors of forbidden exits, and the X nodes changed by earlier fallbacks with
    # their ancestors (so that a line taken by a fallback can be revised when it turns out bad)
    su = {n for n in liberi_prima if n in attuale.x}
    coda = [v for v in vietate if v in attuale.uscite] + list(su)
    while coda:
        n = coda.pop()
        for p in padri.get(n, ()):
            if p not in su:
                su.add(p)
                coda.append(p)
    liberi = {n for n in su if n in attuale.x}
    if solo_sotto is not None:
        # docs/CAMPAIGN.md 19: a fallback measured on one node: nothing above it may change
        liberi &= SK.raggiungibili(attuale, solo_sotto)
    fermi = 0
    for f, c in attuale.x.items():
        if f in liberi:
            continue
        u = indice[f]
        g._figli[u] = [c_ for c_ in g.figli(u) if g.fen(c_) == c]
        fermi += 1
    return fermi, len(liberi)


def indici(g, fens):
    """{fen: book index} of the wanted FENs (vectorised over the whole book)."""
    fens = set(fens)
    if not fens:
        return {}
    if hasattr(g, "_fenl"):
        return {f: i for i, f in enumerate(g._fenl) if f in fens}
    import numpy as np
    voglio = np.array(sorted(f.encode() for f in fens))
    trovati = np.nonzero(np.isin(g._fen, voglio))[0]
    return {g.fen(int(i)): int(i) for i in trovati}


def mosse_ordinate(g, u, x, pavimento):
    """Admissible book children of X node u: inside the floor (or the best one), best score first."""
    f = g.figli(u)
    if not f:
        return []
    am, _ = S.ammessi(g, u, f, x, S.INF, pavimento)
    s = S.segno(x)
    return sorted(am, key=lambda c: (-s * g.val[c], c))


def congela_scelte(g, x, scelte, forzate):
    """Threshold fallback: forced moves first, then the remembered choices, as single book children."""
    tutte = dict(scelte)
    tutte.update(forzate)
    idx = indici(g, tutte)
    fermi = 0
    for f in sorted(tutte):
        u = idx.get(f)
        if u is None or g.lato(u) != x:
            if f in forzate:
                raise SystemExit("nodo forzato fuori dal libro: %s" % f)
            continue
        c = [c_ for c_ in g.figli(u) if g.fen(c_) == tutte[f]]
        if len(c) != 1:
            if f in forzate:
                raise SystemExit("mossa forzata fuori dal libro in %s" % f)
            continue
        g._figli[u] = c
        fermi += 1
    return fermi


def costruisci(g, fu, car, mod, x, pavimento, H, forzato=False):
    k = S.HS_DP.index(H)
    dp_fu = FuoriSenza(fu, mod.gratis, mod.dure) if (mod.gratis or mod.dure) else fu
    cu = S.costo_ottimo(g, x, dp_fu, mod, S.HS_DP, pavimento, chiuso=True)
    if cu[g.radice][k] == S.INF and not forzato:
        raise SystemExit("nessuno scheletro rispetta il pavimento chiuso e le uscite vietate")
    sch = S.costruisci(g, x, S.regola("costo", g, car, x, S.INF, pavimento, extra=(cu, k)))
    return sch, cu[g.radice][k]


def in_formato(g, x, sch, origine):
    """The skeleton as a campaign Scheletro (FENs; out-of-book replies through ref/)."""
    ordine, senza, avv, scelte = sch
    sk = SK.Scheletro(istanza="dama", obiettivo=x, radice=g.fen(g.radice), origine=origine)
    for u, c in scelte.items():
        sk.x[g.fen(u)] = g.fen(c)
    uscite_b = {g.fen(u) for u in senza}
    for u in avv:
        _, succ, _ = L.tratti_ref(g.fen(u))
        sk.y[g.fen(u)] = sorted(succ)
    nodi = set(sk.x) | set(sk.y)
    for f in uscite_b:
        sk.uscite[f] = dict(tipo="B", pezzi=L.pezzi_fen(f))
    for u in avv:
        for s in sk.y[g.fen(u)]:
            if s not in nodi and s not in sk.uscite:
                sk.uscite[s] = dict(tipo="A", pezzi=L.pezzi_fen(s))
    return sk


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", required=True)
    ap.add_argument("--succ", required=True)
    ap.add_argument("--risultati", nargs="+", required=True)
    ap.add_argument("--popolazione", required=True)
    ap.add_argument("--obiettivo", required=True, choices="WB")
    ap.add_argument("--pavimento", type=int, default=-3)
    ap.add_argument("--H", type=float, default=1e11)
    ap.add_argument("--vietate")
    ap.add_argument("--dimostrate")
    ap.add_argument("--difficili", nargs="*", default=[], help="exits whose single job failed (one FEN per line)")
    ap.add_argument("--locale", help="the current skeleton: only the ancestors of forbidden exits may change")
    ap.add_argument("--solo-sotto", help="with --locale: only X nodes below this node may change (measurements)")
    ap.add_argument("--liberi", help="with --locale: X nodes changed by earlier fallbacks, free too (with their ancestors)")
    ap.add_argument("--uscita", required=True)
    ap.add_argument("--mosse", help="threshold fallback: the ordered admissible moves of this X node")
    ap.add_argument("--scelte", help="threshold fallback: X node -> move of earlier skeletons")
    ap.add_argument("--forzate", help="threshold fallback: X node -> forced move")
    a = ap.parse_args(argv)
    g = S.Grafo(a.cache)
    if a.mosse:
        u = indici(g, [a.mosse]).get(a.mosse)
        if u is None or g.lato(u) != a.obiettivo:
            raise SystemExit("%s non e' un nodo di X del libro" % a.mosse)
        m = [g.fen(c) for c in mosse_ordinate(g, u, a.obiettivo, a.pavimento)]
        with open(a.uscita, "w") as f:
            f.write("".join(x + "\n" for x in m))
        print("%d mosse ammesse in %s (pavimento %d)" % (len(m), a.mosse, a.pavimento))
        return 0
    fu = S.Fuori(g, a.succ)
    car = S.Caratteri(g)
    mod = ModelloAffondato(a.risultati, a.popolazione)
    viet = leggi_fen(a.vietate)
    dim = leggi_fen(a.dimostrate)
    mod.vietate = frozenset(S.impronta(f) for f in viet)
    mod.gratis = frozenset(S.impronta(f) for f in dim) - mod.vietate
    dif = leggi_fen(a.difficili)
    mod.dure = frozenset(S.impronta(f) for f in dif) - mod.gratis - mod.vietate
    locale = ""
    forz = {}
    if a.scelte or a.forzate:
        coppie = lambda p: dict(r.split()[:2] for r in open(p) if r.strip()) if p else {}
        forz = coppie(a.forzate)
        fermi = congela_scelte(g, a.obiettivo, coppie(a.scelte), forz)
        locale = " soglia fermi %d forzati %d" % (fermi, len(forz))
        print("ripiego a soglia: %d nodi di X fermi, %d forzati" % (fermi, len(forz)))
    elif a.locale:
        fermi, liberi = congela(g, SK.leggi(a.locale), viet, leggi_fen(a.liberi) if a.liberi else (),
                               solo_sotto=a.solo_sotto)
        locale = " locale fermi %d liberi %d" % (fermi, liberi)
        print("ripiego locale: %d nodi di X fermi, %d liberi (antenati delle uscite vietate)" % (fermi, liberi))
    if forz:
        sch, costo = costruisci(g, fu, car, mod, a.obiettivo, a.pavimento, a.H, forzato=True)
    else:
        sch, costo = costruisci(g, fu, car, mod, a.obiettivo, a.pavimento, a.H)
    origine = "libro %s pavimento %d H %.0e vietate %d dimostrate %d difficili %d costo_dp %.4g%s" % (
        g.intest.split()[-1] if g.intest else "-", a.pavimento, a.H, len(viet), len(dim), len(mod.dure), costo, locale)
    sk = in_formato(g, a.obiettivo, sch, origine)
    problemi = SK.controlla(sk)
    if problemi:
        raise SystemExit("scheletro incoerente: %s" % problemi[:5])
    vietate_dentro = [f for f in viet if f in sk.uscite]
    if vietate_dentro and not forz:
        raise SystemExit("uscite vietate ancora nello scheletro: %s" % vietate_dentro[:3])
    SK.scrivi(a.uscita, sk)
    print("scheletro %s: nodi X %d, nodi avversari %d, uscite %d (A %d, B %d), costo DP %.4g, impronta %s" % (
        a.obiettivo, len(sk.x), len(sk.y), len(sk.uscite),
        sum(1 for d in sk.uscite.values() if d["tipo"] == "A"),
        sum(1 for d in sk.uscite.values() if d["tipo"] == "B"), costo, SK.impronta(sk)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
