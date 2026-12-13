#!/usr/bin/env python3
"""docs/CAMPAIGN.md 7: choose the sub-skeleton of the end-to-end test.  Internal nodes of the
skeleton whose exits are ALL already measured (stage 1 resolved, or a manager run that closed),
with a few dozen exits.  Reads book-derived files: run it on the laptop, write under _libro/.

    scegli_prova.py --scheletro _libro/scheletro_W.txt --singoli J.json ... --gestore R.json ...
                    [--min 20] [--max 60]
"""

import argparse
import json
import os
import sys

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(QUI, ".."))
from libcampagna import scheletro as SK  # noqa: E402


def pezzi(f):
    _, w, b = f.split(":")
    return len([x for x in w[1:].split(",") if x]) + len([x for x in b[1:].split(",") if x])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scheletro", required=True)
    ap.add_argument("--singoli", nargs="+", default=[])
    ap.add_argument("--gestore", nargs="*", default=[], help="riassunti.json of manager runs")
    ap.add_argument("--min", type=int, default=20)
    ap.add_argument("--max", type=int, default=60)
    ap.add_argument("--elenco", help="write the chosen candidates here")
    a = ap.parse_args()
    sk = SK.leggi(a.scheletro)
    x = sk.obiettivo
    singolo = {}
    for p in a.singoli:
        for r in json.load(open(p))["rows"]:
            if r["goal"] != x:
                continue
            ok = r["esito"] == "NON_PERDE" and (r.get("verify") or {}).get("ok")
            esp = int((r.get("stats") or {}).get("espansioni", 0))
            if ok:
                singolo[r["fen"]] = min(esp, singolo.get(r["fen"], esp))
            else:
                singolo.setdefault(r["fen"] + "#no", esp)
    gest = {}
    for p in a.gestore:
        for r in json.load(open(p)):
            m = r.get("meta") or {}
            if m.get("codice") == 0 and m.get("fen"):
                gest[m["fen"]] = m
    sotto = SK.conta_sottoalberi(sk)
    u = set(sk.uscite)
    noti = {e for e in u if e in singolo or pezzi(e) <= 10}
    print("uscite %d, risolte da un lavoro singolo misurate %d, <=10 pezzi %d, chiuse dal gestore (misurate) %d" % (
        len(u), sum(1 for e in u if e in singolo), sum(1 for e in u if pezzi(e) <= 10), sum(1 for e in u if e in gest)))
    cand = []
    for n, es in sotto.items():
        if not (a.min <= len(es) <= a.max):
            continue
        ignoti = [e for e in es if e not in noti]
        g = [e for e in ignoti if e in gest]
        if len(ignoti) == len(g) and len(g) <= 1:
            costo = sum(singolo.get(e, 0) for e in es)
            cand.append((len(g), -len(es), costo, n, len(es)))
    cand.sort(key=lambda t: (-t[0], t[2]))
    righe = []
    for g, _, costo, n, k in cand[:15]:
        righe.append("%s uscite %d gestore %d espansioni_singoli %.3g" % (n, k, g, costo))
        print(righe[-1])
    if a.elenco:
        open(a.elenco, "w").write("\n".join(righe) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
