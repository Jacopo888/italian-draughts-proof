#!/usr/bin/env python3
"""Quota of idle cores (docs/CAMPAGNA.md 15): core-seconds NOT used / core-seconds available.

Reads only results already produced; no search, no timing on the laptop.

    core_fermi.py scala <dir> [<dir> ...]     reports of campagna/scala.py (<rung>.<i>.json)
    core_fermi.py pilota <avanzamento.txt> ...  one target per 28-core job (tools/libro pilots)

`scala`: within one invocation of scala.py a rung runs its pending targets with K parallel slots
(ThreadPoolExecutor, in list order); the rung's wall time is rebuilt by replaying that schedule with
the measured seconds of every run.  Available = cores x wall.  Used = CPU of every run (manager,
workers, checker: RUSAGE_CHILDREN of the run).  A slot left empty at the end of a rung (fewer
targets than slots) counts as idle: that is exactly what a shared pool could fill.

`pilota`: one target per job, all 28 cores reserved for the whole run: available = 28 x wall.
"""
import argparse
import datetime
import glob
import heapq
import json
import os
import re
import sys

NUCLEI = 28


def gradini(cartella):
    per = {}
    for p in glob.glob(os.path.join(cartella, "*.*.json")):
        m = re.match(r"(\d+)\.(\d+)\.json$", os.path.basename(p))
        if m:
            d = json.load(open(p))
            if d["secondi"] >= 2:               # a target already closed is only looked at: not a run
                per.setdefault(int(m.group(1)), []).append((int(m.group(2)), d))
    out = []
    for g in sorted(per):
        corse = [d for _, d in sorted(per[g])]
        w = corse[0]["workers"]
        k = max(1, NUCLEI // w)
        slot = [0.0] * min(k, len(corse))
        heapq.heapify(slot)
        for d in corse:                         # replay of pool.map: next item to the first free slot
            t = heapq.heappop(slot)
            heapq.heappush(slot, t + d["secondi"])
        parete = max(slot)
        cpu = sum(d["cpu_s"] for d in corse)
        out.append(dict(cartella=os.path.basename(cartella.rstrip("/")), gradino=g, lavoratori=w, paralleli=k,
                        corse=len(corse), chiuse=sum(1 for d in corse if d["chiusa"]), parete_s=parete,
                        cpu_s=cpu, disponibili=NUCLEI * parete,
                        per_corsa=[(os.path.basename(d["stato"]), round(d["secondi"]), round(d["cpu_s"]),
                                    round(d["cpu_s"] / (w * d["secondi"]), 3), d["chiusa"]) for d in corse]))
    return out


def ora(s):
    return datetime.datetime.strptime(s, "%Y-%m-%d %H:%M:%S")


def pilota(percorso):
    inizio, out = {}, []
    for r in open(percorso):
        t = r.split()
        if len(t) >= 4 and t[0] == "inizio" and t[1] != "lavoro":
            inizio[t[1]] = ora(t[2] + " " + t[3])
        elif len(t) >= 4 and t[0] == "fine" and t[1] in inizio:
            m = re.search(r"CPU ([0-9.]+) s", r)
            if not m:
                continue
            parete = (ora(t[2] + " " + t[3]) - inizio[t[1]]).total_seconds()
            out.append(dict(bersaglio=t[1], parete_s=parete, cpu_s=float(m.group(1)),
                            chiuso="NON_PERDE" in r, disponibili=NUCLEI * parete))
    return out


def quota(righe):
    d = sum(r["disponibili"] for r in righe)
    return 1 - sum(r["cpu_s"] for r in righe) / d if d else float("nan")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("modo", choices=("scala", "pilota"))
    ap.add_argument("percorsi", nargs="+")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    tutte = []
    if a.modo == "scala":
        for c in a.percorsi:
            for g in gradini(c):
                tutte.append(g)
                print("%-15s gradino %d: %d x %2d lavoratori, %d corse (%d chiuse), parete %6.0f s, CPU %8.0f s, "
                      "core fermi %.1f%%" % (g["cartella"], g["gradino"], g["paralleli"], g["lavoratori"], g["corse"],
                                             g["chiuse"], g["parete_s"], g["cpu_s"], 100 * quota([g])))
                for n, s, c, u, ch in g["per_corsa"]:
                    print("      %-14s %6d s  CPU %7d s  uso dei suoi core %5.1f%%%s" % (n, s, c, 100 * u, "  chiusa" if ch else ""))
    else:
        for p in a.percorsi:
            r = pilota(p)
            tutte += r
            print("%s: %d bersagli, %.1f h28, core fermi %.1f%% (chiusi %.1f%%, aperti %.1f%%)" % (
                p, len(r), sum(x["parete_s"] for x in r) / 3600, 100 * quota(r),
                100 * quota([x for x in r if x["chiuso"]]), 100 * quota([x for x in r if not x["chiuso"]])))
    print("TOTALE: core-secondi disponibili %.0f, usati %.0f, core fermi %.1f%%" % (
        sum(r["disponibili"] for r in tutte), sum(r["cpu_s"] for r in tutte), 100 * quota(tutte)))
    if a.json:
        json.dump(tutte, sys.stdout, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
