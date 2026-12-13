#!/usr/bin/env python3
"""Reliability of the book scores (docs/worklog/BOOK_AS_GUIDE.md, part 2): reads the result of
solver/lab2/banco.py on the list of `libro.py campione` and the book graph, prints the tables.

    analizza_affidabilita.py --risultati affidabilita.json --lista affidabilita.txt --grafo grafo.tsv

Outcome of a goal: "regge" (NON_PERDE with a VALIDO certificate: X does not lose), "cade"
(PERDE_INDIZIO: X loses if the database labels are right), "?" (not settled at the budget).
Per position: patta (both hold), vince_N / vince_B (only that side holds), ? otherwise.
"""

import argparse
import json
import sys
from collections import Counter, defaultdict


def leggi_valori(grafo, fens):
    val = {}
    with open(grafo) as f:
        for r in f:
            if r.startswith("#"):
                continue
            t = r.split(" ", 4)
            if t[1] in fens:
                val[t[1]] = int(t[2])
    return val


def esito(row):
    e = row.get("esito")
    if e == "NON_PERDE":
        return "regge" if (row.get("verify") or {}).get("ok") else "certificato_rifiutato"
    if e in ("PERDE_INDIZIO", "PERDE"):
        return "cade"
    return "?"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--risultati", required=True)
    ap.add_argument("--lista", required=True)
    ap.add_argument("--grafo", required=True)
    a = ap.parse_args()
    d = json.load(open(a.risultati))
    lista = {}
    for r in open(a.lista):
        t = r.split()
        if t:
            lista[t[0]] = t[1]
    val = leggi_valori(a.grafo, set(lista.values()))
    per = defaultdict(dict)   # job stem -> goal -> outcome
    espansioni = defaultdict(list)
    rifiutati = 0
    for row in d["rows"]:
        jid = row["job"]
        e = esito(row)
        if e == "certificato_rifiutato":
            rifiutati += 1
        per[jid[:-1]][jid[-1]] = e
        if row.get("stats"):
            espansioni[e].append(int(row["stats"].get("espansioni", 0)))
    print("lavori %d, certificati NON_PERDE rifiutati %d" % (len(d["rows"]), rifiutati))
    # part A: positions by score class
    tab = defaultdict(Counter)
    errori = []
    for stem, g in sorted(per.items()):
        if not stem.startswith("p"):
            continue
        fen = lista[stem + "W"]
        v = val[fen]
        pezzi, classe = stem.split("_")[0], stem.split("_")[1]
        w, b = g.get("W", "?"), g.get("B", "?")
        if w == "regge" and b == "regge":
            ver = "patta"
        elif w == "regge" and b == "cade":
            ver = "vince_B"     # White wins (Black falls)
        elif b == "regge" and w == "cade":
            ver = "vince_N"
        elif "?" in (w, b):
            ver = "?"
        else:
            ver = "incoerente"
        segno = "N" if v > 0 else ("B" if v < 0 else "0")
        tab[("c", classe, segno)][ver] += 1
        tab[("n", pezzi, classe)][ver] += 1
        # sign errors: the book favours one side by >= 30 and that side falls
        if abs(v) >= 30 and ((v > 0 and b == "cade") or (v < 0 and w == "cade")):
            errori.append((stem, v, w, b, fen))
    print("\n| classe | segno del libro | patta | vince il Bianco | vince il Nero | non risolto |")
    print("|---|---|---:|---:|---:|---:|")
    for (t, k1, k2), c in sorted(tab.items()):
        if t != "c":
            continue
        print("| %s | %s | %d | %d | %d | %d |" % (k1, k2, c["patta"], c["vince_B"], c["vince_N"], c["?"] + c["incoerente"]))
    print("\n| pezzi | classe | patta | vince il Bianco | vince il Nero | non risolto |")
    print("|---|---|---:|---:|---:|---:|")
    for (t, k1, k2), c in sorted(tab.items()):
        if t != "n":
            continue
        print("| %s | %s | %d | %d | %d | %d |" % (k1[1:], k2, c["patta"], c["vince_B"], c["vince_N"], c["?"] + c["incoerente"]))
    print("\nerrori di segno (|v| >= 30 e cade il lato favorito):")
    for e in errori:
        print("  ", e)
    # per goal: does the side the book favours hold, does the other fall?
    print("\nper obiettivo (posizioni p*): esito secondo il punteggio visto da X")
    fasce = [(-10 ** 9, -100), (-100, -30), (-30, -3), (-3, 4), (4, 30), (30, 100), (100, 10 ** 9)]
    cnt = defaultdict(Counter)
    for stem, g in per.items():
        if not stem.startswith("p"):
            continue
        v = val[lista[stem + "W"]]
        for x, e in g.items():
            s = v if x == "B" else -v
            for lo, hi in fasce:
                if lo <= s < hi:
                    cnt[(lo, hi)][e] += 1
    print("| punteggio visto da X | regge | cade | non risolto |")
    print("|---|---:|---:|---:|")
    for lo, hi in fasce:
        c = cnt[(lo, hi)]
        print("| [%s, %s) | %d | %d | %d |" % (lo if lo > -10 ** 9 else "-inf", hi if hi < 10 ** 9 else "+inf",
                                            c["regge"], c["cade"], c["?"]))
    # part B: parent, book child, other child (goal: side to move at the parent)
    print("\nmosse (genitore g, figlia del libro l, figlia fuori dal libro a; X = chi muove in g):")
    trip = defaultdict(dict)
    for stem, g in per.items():
        if stem.startswith("m"):
            base, kind = stem[:-1], stem[-1]
            trip[base][kind] = list(g.values())[0]
    c = Counter()
    for base, t in sorted(trip.items()):
        c[(t.get("g", "?"), t.get("l", "?"), t.get("a", "?"))] += 1
    print("| genitore | figlia del libro | altra figlia | casi |")
    print("|---|---|---|---:|")
    for k, n in sorted(c.items(), key=lambda kv: -kv[1]):
        print("| %s | %s | %s | %d |" % (k + (n,)))
    print("\nespansioni (mediana) per esito:", {k: sorted(v)[len(v) // 2] for k, v in espansioni.items() if v})
    return 0


if __name__ == "__main__":
    sys.exit(main())
