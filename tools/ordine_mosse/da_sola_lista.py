#!/usr/bin/env python3
"""The targets of the "cost alone" measure (docs/worklog/MOVE_ORDERING.md, section 8.8).

    python -I -B tools/ordine_mosse/da_sola_lista.py [--stima]

For every X-node of the three pools (the 74 nodes of the tables) and every legal move of X there,
the child position (opponent to move, goal: X does not lose) is one independent target.  Checks,
before anything is written:
  - each child is a legal successor of its node by ref/ (same position, same numbering);
  - the side to move in the child is the opponent of X of its run (same colour);
  - the set of children is exactly the set of positions the Kingsrow batch scored (lotto.jsonl);
  - children with at most 10 pieces would be decided by the database: excluded and listed.
Writes tools/ordine_mosse/_carico_da_sola/bersagli.txt (git-ignored: the pilots' positions come
from the opening book), one line "id fen goal", and mappa.tsv (id, run, node, child).
--stima: expected node time from the costs observed inside the manager (2.7 us per expansion).
"""

import argparse
import collections
import os
import sys

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, QUI)
import analizza as A  # noqa: E402
import kingsrow_lettura as L  # noqa: E402

CARICO = os.path.join(QUI, "_carico_da_sola")
TETTO_A, TETTO_B = 10 ** 8, 10 ** 9


def bersagli():
    tutte = A.carica(A.ESTRATTI)
    out = collections.OrderedDict()
    for nome, (js, u) in A.insiemi(tutte).items():
        for j in js:
            x = j["riepilogo"]["x"]
            for n in j["nodi_x"]:
                legali = {L.rf.to_fen(s) for s in L.rules.successors(L.rf.parse_fen(n["nodo"]))}
                assert n["nodo"][0] == x, "il nodo non ha X al tratto: %s" % n["nodo"]
                assert {f["nodo"] for f in n["figli"]} == legali, "figli diversi dalle mosse legali: %s" % n["nodo"]
                for f in n["figli"]:
                    assert f["nodo"][0] != x
                    rec = out.setdefault(f["nodo"], {"fen": f["nodo"], "goal": x, "usi": []})
                    assert rec["goal"] == x, "stessa posizione con due obiettivi"
                    rec["usi"].append((j["file"], n["nodo"], nome, u, f))
    return list(out.values())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stima", action="store_true")
    a = ap.parse_args()
    bs = bersagli()
    lotto = {r["fen"] for r in L.leggi_log(os.path.join(L.CARTELLA, "lotto.jsonl"))
             if r.get("tipo") == "mossa" and r.get("ok") and r.get("scopo") == "lotto"}
    fens = {b["fen"] for b in bs}
    print("bersagli %d; nel lotto Kingsrow %d; uguali: %s" % (len(fens), len(lotto), fens == lotto))
    assert fens == lotto, "l'elenco non corrisponde alle posizioni valutate da Kingsrow"
    piccoli = [b for b in bs if L.rf.parse_fen(b["fen"]).pieces() and
               sum(1 for _ in L.rf.parse_fen(b["fen"]).pieces()) <= 10]
    print("con al più 10 pezzi (decisi dal database, esclusi): %d" % len(piccoli))
    bs = [b for b in bs if b not in piccoli]
    os.makedirs(CARICO, exist_ok=True)
    with open(os.path.join(CARICO, "bersagli.txt"), "w", newline="\n") as f, \
            open(os.path.join(CARICO, "mappa.tsv"), "w", newline="\n") as g:
        for i, b in enumerate(bs):
            f.write("b%03d %s %s\n" % (i, b["fen"], b["goal"]))
            for run, nodo, nome, _, _ in b["usi"]:
                g.write("b%03d\t%s\t%s\t%s\n" % (i, run, nodo, b["fen"]))
    print("scritti %s (%d righe)" % (os.path.join(CARICO, "bersagli.txt"), len(bs)))
    if a.stima:
        # cost inside the manager: closing moves their cost, open ones at least their partial cost
        # (assumed to reach the cap: the pessimistic case for time)
        sa = sb = 0.0
        nb = 0
        for b in bs:
            f = b["usi"][0][4]
            u = b["usi"][0][3]
            c = f[u + "_tot"] if (f["prova"] or f["verdetto"] == "dimostrata") else float("inf")
            sa += min(c, TETTO_A)
            if c > TETTO_A:
                nb += 1
                sb += min(c, TETTO_B)
        print("stima, 2.7 us per espansione: stadio A %.0f min a 28 lavori; stadio B %d bersagli, %.0f min a 20 "
              "lavori (aperte nel gestore contate al tetto)" % (sa * 2.7e-6 / 28 / 60, nb, sb * 2.7e-6 / 20 / 60))


if __name__ == "__main__":
    main()
