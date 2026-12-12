#!/usr/bin/env python3
"""Laboratory 2: two solver binaries make the same search with the model (A/B of a change
that must not change any result). For each position and goal: the job with the learned
estimates on both binaries, then compares the first output line, the counters of
statistiche.txt (without times and memory), figli.txt, the certificate and the training rows
(--lab2-dump, every byte: features, states, work, factors).

    identico.py --a OLD --b NEW --modello M [--tau 3/8] [--db DIR] --fen-da N LO HI SEED PMIN PMAX
                [--budget B] --tmp T
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile

SKIP = ("tempo", "memoria", "cpu", "byte", "velocita", "secondi", "impronta")
LAB1 = ["--lab-mobilita", "entrambi", "--lab-valutazione", "quiete", "--lab-val-a", "32", "--lab-val-b", "4",
        "--epsilon", "1/4"]


def run(exe, fen, goal, a, out):
    cmd = [exe, "risolvi", "--fen", fen, "--obiettivo", goal, "--max-espansioni", str(a.budget), "--mib-tabella", "256",
           "--uscita", out, "--lab2-modello", a.modello, "--lab2-tau", a.tau, "--lab2-dump", out + ".dump",
           "--lab2-dump-gruppi", "300"] + LAB1
    if a.db:
        cmd += ["--db", "kingsrow2", a.db]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    res = {"line": p.stdout.decode().splitlines()[:1], "rc": p.returncode}
    try:
        res["stats"] = [l for l in open(os.path.join(out, "statistiche.txt")) if not any(s in l for s in SKIP)]
    except OSError:
        res["stats"] = None
    for f in ("figli.txt", "certificato.txt", "certificato.bin"):
        q = os.path.join(out, f)
        res[f] = open(q, "rb").read() if os.path.exists(q) else None
    res["dump"] = open(out + ".dump", "rb").read() if os.path.exists(out + ".dump") else None
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    ap.add_argument("--modello", required=True)
    ap.add_argument("--tau", default="3/8")
    ap.add_argument("--db")
    ap.add_argument("--fen-da", nargs=6, required=True)
    ap.add_argument("--budget", type=int, default=300000)
    ap.add_argument("--tmp", default=tempfile.gettempdir())
    a = ap.parse_args()
    out = subprocess.run([a.b, "campiona-gioco"] + a.fen_da + ["4", "1"], stdout=subprocess.PIPE, check=True)
    fens = [l.split()[0] for l in out.stdout.decode().splitlines() if l.strip()]
    w = tempfile.mkdtemp(prefix="identico_", dir=a.tmp)
    same = diff = rows = 0
    try:
        for i, fen in enumerate(fens):
            for goal in ("W", "B"):
                ra = run(a.a, fen, goal, a, os.path.join(w, "a%d%s" % (i, goal)))
                rb = run(a.b, fen, goal, a, os.path.join(w, "b%d%s" % (i, goal)))
                if ra == rb and ra["stats"] is not None:
                    same += 1
                    rows += (len(ra["dump"]) - ra["dump"].index(b"\n") - 1) // 88 if ra["dump"] else 0
                else:
                    diff += 1
                    print("DIVERSO", fen, goal, ra["line"], rb["line"],
                          [k for k in ra if ra[k] != rb[k]], flush=True)
    finally:
        shutil.rmtree(w, ignore_errors=True)
    print("identici %d, diversi %d, righe di addestramento confrontate %d" % (same, diff, rows))
    sys.exit(1 if diff or not same else 0)


if __name__ == "__main__":
    main()
