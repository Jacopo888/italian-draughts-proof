#!/usr/bin/env python3
"""docs/CAMPAGNA.md 19: the cases of the fallback-rule comparison (laptop, book data, numpy).

A case = an X node P of the White skeleton with at least 3 admissible book moves (inside the
floor: only there do the move orders differ), a start sub-skeleton rooted at P, and the exit known
or expected to exceed the threshold under P's current move.  Output (book-derived, git-ignored):
<dest>/<case>/inizio.txt, <dest>/casi.json; plus the count of such nodes in the skeleton.

    prepara_regole.py --cache C --succ F --risultati R.. --popolazione P --obiettivo W --scheletro S \
        --casi FILE --dest _libro_carico/regole
    FILE lines:  <name> <exit FEN> [<start sub-skeleton file>]   (no file: P's current move)
"""
import argparse
import json
import os
import sys

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(QUI, ".."))
import scheletro_libro as SL  # noqa: E402
from libcampagna import scheletro as SK, soglia as SO  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    for k in ("cache", "succ", "popolazione", "obiettivo", "scheletro", "casi", "dest"):
        ap.add_argument("--" + k, required=True)
    ap.add_argument("--risultati", nargs="+", required=True)
    ap.add_argument("--pavimento", type=int, default=-3)
    ap.add_argument("--quanti", type=int, default=10)
    ap.add_argument("--max-ventaglio", type=int, default=120)
    a = ap.parse_args()
    sk = SK.leggi(a.scheletro)
    g = SL.S.Grafo(a.cache)
    idx = SL.indici(g, sk.x)
    mosse = {p: [g.fen(c) for c in SL.mosse_ordinate(g, idx[p], a.obiettivo, a.pavimento)] for p in sk.x}
    almeno3 = sorted(p for p in sk.x if len(mosse[p]) >= 3)
    print("nodi di X dello scheletro: %d; con almeno 3 mosse ammesse: %d" % (len(sk.x), len(almeno3)))
    pd = SO.padri(sk)
    casi, presi = [], set()
    for r in open(a.casi):
        t = r.split()
        if not t or t[0].startswith("#") or len(casi) >= a.quanti:
            continue
        nome, u = t[0], t[1]
        if len(t) >= 3:
            inizio = SK.leggi(t[2])
            p = inizio.radice
        else:
            if u not in sk.uscite:
                continue
            ps = [q for q in SO.nodi_sopra(sk, u, pd) if q in sk.x]
            if not ps:
                continue
            p = ps[0]
            inizio = SK.sotto(sk, p, "inizio %s" % nome)
        if p in presi or p not in mosse or len(mosse[p]) < 3:
            continue
        if u not in inizio.uscite or len(inizio.uscite) > a.max_ventaglio:
            continue
        presi.add(p)
        d = os.path.join(a.dest, nome)
        os.makedirs(d, exist_ok=True)
        SK.scrivi(os.path.join(d, "inizio.txt"), inizio)
        casi.append(dict(nome=nome, nodo=p, uscita=u, mosse=len(mosse[p]), uscite_inizio=len(inizio.uscite),
                         mossa_inizio=inizio.x[p], mossa_dello_scheletro=sk.x[p]))
        print(json.dumps(casi[-1]), flush=True)
    with open(os.path.join(a.dest, "casi.json"), "w") as f:
        json.dump(dict(nodi_x=len(sk.x), nodi_almeno_3_mosse=len(almeno3), casi=casi), f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
