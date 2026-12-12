#!/usr/bin/env python3
"""docs/CAMPAGNA.md 16.6: material of the small fallback measurement (laptop, book data, numpy).

For each known hard exit of the skeleton: its X parent p, the admissible book moves of p (best score
first, inside the floor), the skeleton rebuilt with the rule's first fallback step (move 2 at p, all
other X moves kept), and the sub-skeleton rooted at p: the FAN that the rule would try next.
Book-derived output, git-ignored: <dest>/<name>/sotto.txt and <dest>/elenco.json.

    prepara_ripiego.py --cache C --succ F --risultati R.. --popolazione P --obiettivo W \
        --scheletro S --duri FILE(name FEN per line) --dest _libro_carico/ripiego_misura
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
    for k in ("cache", "succ", "popolazione", "obiettivo", "scheletro", "duri", "dest"):
        ap.add_argument("--" + k, required=True)
    ap.add_argument("--risultati", nargs="+", required=True)
    ap.add_argument("--pavimento", type=int, default=-3)
    ap.add_argument("--H", type=float, default=1e11)
    ap.add_argument("--quanti", type=int, default=10, help="fans to write (list order)")
    ap.add_argument("--max-ventaglio", type=int, default=0, help="0 = any; else skip larger fans (cost)")
    a = ap.parse_args()
    sk = SK.leggi(a.scheletro)
    duri = [r.split()[:2] for r in open(a.duri) if r.strip() and not r.startswith("#")]
    g = SL.S.Grafo(a.cache)
    fu = SL.S.Fuori(g, a.succ)
    car = SL.S.Caratteri(g)
    mod = SL.ModelloAffondato(a.risultati, a.popolazione)
    mod.vietate = frozenset()
    pd = SO.padri(sk)
    originali = {u: list(f) for u, f in g._figli.items()}
    elenco, fatti = [], set()
    scritti = 0
    for nome, u in duri:
        if scritti >= a.quanti:
            break
        if u not in sk.uscite:
            print("%s: non e' un'uscita dello scheletro" % nome)
            continue
        for p in SO.nodi_sopra(sk, u, pd):
            if p not in sk.x:
                elenco.append(dict(nome=nome, uscita=u, nodo=p, mosse=0, nota="nessun nodo di X sopra"))
                continue
            g._figli = {k: list(f) for k, f in originali.items()}   # the previous rebuild froze moves
            idx = SL.indici(g, [p])[p]
            m = [g.fen(c) for c in SL.mosse_ordinate(g, idx, a.obiettivo, a.pavimento)]
            m = [sk.x[p]] + [x for x in m if x != sk.x[p]]
            r = dict(nome=nome, uscita=u, nodo=p, mosse=len(m), ventaglio_prima=len(SO.ventaglio(sk, p)))
            if len(m) < 2 or p in fatti:
                r["nota"] = "una sola mossa ammessa: la regola raddoppia soltanto" if len(m) < 2 else "nodo gia' preso"
                elenco.append(r)
                continue
            fatti.add(p)
            g._figli = {k: list(f) for k, f in originali.items()}
            SL.congela_scelte(g, a.obiettivo, dict(sk.x), {p: m[1]})
            sch, _ = SL.costruisci(g, fu, car, mod, a.obiettivo, a.pavimento, a.H, forzato=True)
            nuovo = SL.in_formato(g, a.obiettivo, sch, "ripiego misura")
            sotto = SK.sotto(nuovo, p, "ripiego %s mossa 2 di %d" % (nome, len(m)))
            if a.max_ventaglio and len(sotto.uscite) > a.max_ventaglio:
                r.update(ventaglio_dopo=len(sotto.uscite), nota="ventaglio oltre --max-ventaglio: escluso")
                elenco.append(r)
                continue
            d = os.path.join(a.dest, nome)
            os.makedirs(d, exist_ok=True)
            SK.scrivi(os.path.join(d, "sotto.txt"), sotto)
            r.update(mossa=m[1], ventaglio_dopo=len(sotto.uscite), nodi_x_dopo=len(sotto.x),
                     scheletro=SK.impronta(sotto))
            elenco.append(r)
            scritti += 1
            print(json.dumps(r), flush=True)
    with open(os.path.join(a.dest, "elenco.json"), "w") as f:
        json.dump(elenco, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
