#!/usr/bin/env python3
"""docs/CAMPAGNA.md 16.5: how big is a fan?  For a deterministic sample of X nodes of a skeleton
with at least two admissible book moves, rebuild the skeleton with the second move forced (all other
X moves kept, as the threshold fallback does) and count the exits below the node before and after.
Book data only (laptop, numpy); nothing is solved.  Output: one JSON line per node.

    ventagli_libro.py --cache C --succ F --risultati R.. --popolazione P --obiettivo W \
        --scheletro S --campione 20 --uscita OUT.jsonl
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
    for k in ("cache", "succ", "popolazione", "obiettivo", "scheletro", "uscita"):
        ap.add_argument("--" + k, required=True)
    ap.add_argument("--risultati", nargs="+", required=True)
    ap.add_argument("--campione", type=int, default=20)
    ap.add_argument("--pavimento", type=int, default=-3)
    ap.add_argument("--H", type=float, default=1e11)
    a = ap.parse_args()
    sk = SK.leggi(a.scheletro)
    g = SL.S.Grafo(a.cache)
    fu = SL.S.Fuori(g, a.succ)
    car = SL.S.Caratteri(g)
    mod = SL.ModelloAffondato(a.risultati, a.popolazione)
    mod.vietate = frozenset()
    idx = SL.indici(g, sk.x)
    candidati = []
    for p in sorted(sk.x):
        m = SL.mosse_ordinate(g, idx[p], a.obiettivo, a.pavimento)
        if len(m) >= 2:
            candidati.append((p, [g.fen(c) for c in m]))
    passo = max(1, len(candidati) // a.campione)
    scelti = candidati[::passo][:a.campione]
    originali = {u: list(f) for u, f in g._figli.items()}
    with open(a.uscita, "w") as out:
        for p, m in scelti:
            g._figli = {u: list(f) for u, f in originali.items()}
            seconda = [x for x in m if x != sk.x[p]][0]
            SL.congela_scelte(g, a.obiettivo, dict(sk.x), {p: seconda})
            sch, costo = SL.costruisci(g, fu, car, mod, a.obiettivo, a.pavimento, a.H, forzato=True)
            nuovo = SL.in_formato(g, a.obiettivo, sch, "ventagli")
            r = dict(nodo=p, mosse=len(m), ventaglio_prima=len(SO.ventaglio(sk, p)),
                     ventaglio_dopo=len(SO.ventaglio(nuovo, p)),
                     nodi_x_dopo=len([n for n in SK.raggiungibili(nuovo, p) if n in nuovo.x]),
                     uscite_totali=len(nuovo.uscite))
            out.write(json.dumps(r) + "\n")
            out.flush()
            print(json.dumps(r), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
