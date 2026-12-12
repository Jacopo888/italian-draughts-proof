#!/usr/bin/env python3
"""Prepare ONLY the fixed benchmark inputs in an ignored directory. Reads pilot results."""
import argparse
import csv
import hashlib
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "campagna"))
from libcampagna import scheletro as SK

NAMES = ("AW_19_20_26", "AW_21_22_07", "AW_21_22_08", "AW_21_22_02", "AW_21_22_12",
         "AW_21_22_27", "AW_21_22_35", "AW_19_20_28")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pilota", required=True)
    p.add_argument("--popolazione", required=True)
    p.add_argument("--registro-singoli", required=True)
    p.add_argument("--dest", default=str(ROOT / "campagna/_privati"))
    a = p.parse_args()
    dest = pathlib.Path(a.dest)
    dest.mkdir(parents=True, exist_ok=True)
    cases = {}
    for line in open(a.pilota):
        t = line.split()
        if t and t[0] in NAMES:
            cases[t[0]] = dict(nome=t[0], fen=t[1], obiettivo=t[2])
    if set(cases) != set(NAMES):
        raise ValueError("mancano bersagli della lista fissata")
    data = [cases[n] for n in NAMES]
    (dest / "bersagli.json").write_text(json.dumps(data, indent=2) + "\n")
    singles = {}
    for line in open(a.registro_singoli):
        t = line.split()
        if len(t) > 8 and t[1] == "ESITO" and t[3:5] == ["1", "NON_PERDE"] and 1000000 <= int(t[6]) <= 10000000:
            singles[t[2]] = dict(fen=t[2], esp=int(t[6]), obiettivo="W")
    (dest / "singoli.json").write_text(json.dumps(list(singles.values())[:6], indent=2) + "\n")
    # A real one-level sub-skeleton: the book parent and ALL legal replies, including a
    # known manager target. Choose fewest replies among the six quick measured targets.
    parents = []
    with open(a.popolazione) as f:
        rows = csv.DictReader((line for line in f if not line.startswith("#")), delimiter="\t")
        quick = {v["fen"]: v for v in data[:6]}
        for row in rows:
            if row["fen"] not in quick or row["goal"] != "W" or row["tipo"] != "A":
                continue
            parent = row["padre"]
            r = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "ref/dama_ref.py"), "succ", parent],
                               check=True, capture_output=True, text=True)
            children = sorted(r.stdout.splitlines())
            if row["fen"] not in children:
                raise ValueError("il padre non conduce all'uscita")
            parents.append((len(children), quick[row["fen"]]["nome"], parent, children))
    _, name, parent, children = min(parents)
    sk = SK.Scheletro("dama", "W", parent, "prova: padre del libro, tutte le risposte legali")
    sk.y[parent] = children
    sk.uscite = {fen: dict(tipo="A", pezzi=None) for fen in children}
    SK.scrivi(str(dest / "sotto.txt"), sk)
    chosen = cases[name]
    (dest / "composizione.json").write_text(json.dumps(dict(bersaglio=chosen, uscite=len(children)), indent=2) + "\n")
    for name in ("bersagli.json", "singoli.json", "sotto.txt", "composizione.json"):
        print(name, hashlib.sha256((dest / name).read_bytes()).hexdigest())
    print("sotto-scheletro:", len(children), "uscite; gestore:", chosen["nome"])


if __name__ == "__main__":
    main()
