#!/usr/bin/env python3
"""A synthetic "book" for the fallback tests (docs/CAMPAGNA.md 4): the same DP as
scheletro_libro.py (cost of an X node = min over its candidate moves, of an opponent node = sum
over all its successors, of an exit = its model cost, INF if forbidden, 0 if already proved), over
a small hand-made candidate file instead of Kingsrow's book.

    ricostruttore_finto.py <candidati> --vietate F --dimostrate F --uscita S
    ricostruttore_finto.py <candidati> --mosse NODE --uscita F         the candidate moves of NODE, in order
    ricostruttore_finto.py <candidati> --scelte F --forzate F [--vietate F] [--dimostrate F] --uscita S
        threshold fallback (docs/CAMPAGNA.md 16): forced moves first, then the remembered choices,
        the DP only at X nodes never seen

Candidate file:
    CANDIDATI 1
    istanza astratta|dama
    obiettivo W
    radice r
    x <node> <move> <move> ...     X to move: candidate moves, in preference order (ties)
    y <node> <succ> ...            opponent: all successors
    u <node> <cost>                exit with its expected cost
    fine
"""

import argparse
import os
import sys

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(QUI, ".."))
from libcampagna import scheletro as SK  # noqa: E402

INF = float("inf")


def leggi(p):
    d = dict(x={}, y={}, u={})
    for r in open(p):
        t = r.split("#", 1)[0].split()
        if not t or t[0] in ("CANDIDATI", "fine"):
            continue
        if t[0] in ("istanza", "obiettivo", "radice"):
            d[t[0]] = t[1]
        elif t[0] == "x":
            d["x"][t[1]] = t[2:]
        elif t[0] == "y":
            d["y"][t[1]] = t[2:]
        elif t[0] == "u":
            d["u"][t[1]] = float(t[2])
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("candidati")
    ap.add_argument("--vietate")
    ap.add_argument("--dimostrate")
    ap.add_argument("--uscita", required=True)
    ap.add_argument("--mosse")
    ap.add_argument("--scelte")
    ap.add_argument("--forzate")
    a = ap.parse_args()
    d = leggi(a.candidati)
    if a.mosse:
        open(a.uscita, "w").write("".join(m + "\n" for m in d["x"][a.mosse]))
        return 0
    coppie = lambda p: dict(r.split()[:2] for r in open(p) if r.strip()) if p else {}
    scelte, forzate = coppie(a.scelte), coppie(a.forzate)
    lf = lambda p: {r.split()[0] for r in open(p) if r.strip()} if p and os.path.exists(p) else set()
    viet, dim = lf(a.vietate), lf(a.dimostrate)
    memo, sul = {}, set()

    def costo(n):
        if n in memo:
            return memo[n]
        if n in sul:
            return 0.0                       # a repetition costs nothing (as scheletri.py)
        sul.add(n)
        if n in d["x"]:
            v = min(costo(c) for c in d["x"][n])
        elif n in d["y"]:
            v = sum(costo(c) for c in d["y"][n])
        elif n in d["u"]:
            v = INF if n in viet else (0.0 if n in dim else d["u"][n])
        else:
            raise SystemExit("nodo sconosciuto %s" % n)
        sul.discard(n)
        memo[n] = v
        return v
    if costo(d["radice"]) == INF and not (a.scelte or a.forzate):
        print("nessuno scheletro evita le uscite vietate", file=sys.stderr)
        return 1
    sk = SK.Scheletro(d.get("istanza", "astratta"), d["obiettivo"], d["radice"], "finto")
    vis, coda = {d["radice"]}, [d["radice"]]
    while coda:
        n = coda.pop()
        if n in d["x"]:
            if n in forzate:
                c = forzate[n]
            elif n in scelte and scelte[n] in d["x"][n]:
                c = scelte[n]
            else:
                c = min(d["x"][n], key=lambda c: (costo(c), d["x"][n].index(c)))
            sk.x[n] = c
            nx = [c]
        elif n in d["y"]:
            sk.y[n] = list(d["y"][n])
            nx = d["y"][n]
        else:
            sk.uscite[n] = dict(tipo="A", pezzi=None)
            nx = []
        for c in nx:
            if c not in vis:
                vis.add(c)
                coda.append(c)
    SK.scrivi(a.uscita, sk)
    print("scheletro finto: x %d y %d uscite %d costo %.3g" % (len(sk.x), len(sk.y), len(sk.uscite), costo(d["radice"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
