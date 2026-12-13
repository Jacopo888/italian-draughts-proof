#!/usr/bin/env python3
"""The "cost alone" measure on a cluster node (docs/worklog/MOVE_ORDERING.md, section 8.8).

    python3 -I -B tools/ordine_mosse/da_sola.py --lista L --solver S --db DIR --budget B --stadio A
            --paralleli P --registro OUT/registro.jsonl --precedenti 'GLOB' --tmp T [--solo-aperti]
            [--controllo N --budget-controllo B2] [--fine EPOCH]

One job of the solver per target (`risolvi`, mode indizi, the recommended worker options, database
2-10), budget B expansions, each pinned to one CPU (one per physical core first; helpers of
solver/tests, read only).  One JSON line per target appended to the registry as soon as the job
ends (flush + fsync): esito, expansions, root pn/dn of figli.txt, rc, wall, cpu, max RSS.
Resume: targets already in any registry matching --precedenti for this stage are skipped.
--solo-aperti: only the targets whose stage-A record is IGNOTO (stage B).
--controllo N: rerun the first N targets closed in stage A with budget B2 and record both expansion
counts (the search must not depend on the budget: same expansions).
--fine: do not start a target after this epoch second (the walltime guard).
Certificates are not checked: only the expansion counts are measured.  Standard library only.
"""

import argparse
import glob
import json
import os
import shutil
import sys
import tempfile
import threading
import time

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(QUI, "..", "..", "solver", "tests"))
from benchmark_realistico_3 import cpus_by_core, run_pinned  # noqa: E402

OPZ = ("--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 "
       "--mib-archivio 2048 --mib-tabella-max 4096 --tabella-crescente 500000 --lab-pezzi 3/2 --lab-pezzi-dn 3/2")


def leggi_lista(p):
    out = []
    for line in open(p):
        t = line.split()
        if len(t) >= 3:
            out.append({"id": t[0], "fen": t[1], "goal": t[2]})
    return out


def leggi_registri(pattern):
    out = []
    for p in sorted(glob.glob(pattern)):
        for line in open(p):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass     # a torn last line after a kill
    return out


def un_lavoro(a, b, budget, cpu, stadio):
    out = tempfile.mkdtemp(prefix="dasola_", dir=a.tmp)
    u = os.path.join(out, "u")
    cmd = [a.solver, "risolvi"] + OPZ.split() + [
        "--fen", b["fen"], "--obiettivo", b["goal"], "--modo", "indizi", "--max-espansioni", str(budget),
        "--uscita", u, "--db", "kingsrow2", a.db]
    rc, wall, cpu_s, rss = run_pinned(cmd, cpu, os.environ, os.path.join(out, "log"))
    prima = open(os.path.join(out, "log"), errors="replace").readline().strip()
    r = {"id": b["id"], "fen": b["fen"], "goal": b["goal"], "stadio": stadio, "budget": budget, "rc": rc,
         "risultato": prima[:80], "esito": prima.split()[0] if prima else "?", "wall": round(wall, 2),
         "cpu": round(cpu_s, 2), "maxrss": rss, "cpu_id": cpu, "espansioni": None, "pn": None, "dn": None}
    try:
        st = dict(l.split() for l in open(os.path.join(u, "statistiche.txt")) if len(l.split()) == 2)
        r["espansioni"] = int(st.get("espansioni", 0))
    except (OSError, ValueError):
        pass
    try:
        for l in open(os.path.join(u, "figli.txt")):
            t = l.split()
            if t and t[0] == "radice":
                kv = dict(zip(t[2::2], t[3::2]))
                r["pn"], r["dn"] = kv.get("pn"), kv.get("dn")
                break
    except OSError:
        pass
    if rc not in (0, 4) or r["espansioni"] is None:
        r["errore"] = open(os.path.join(out, "log"), errors="replace").read()[-1500:]
    shutil.rmtree(out, ignore_errors=True)
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lista", required=True)
    ap.add_argument("--solver", required=True)
    ap.add_argument("--db", required=True)
    ap.add_argument("--budget", type=int, required=True)
    ap.add_argument("--stadio", required=True)
    ap.add_argument("--paralleli", type=int, default=1)
    ap.add_argument("--registro", required=True)
    ap.add_argument("--precedenti", default="")
    ap.add_argument("--tmp", default=tempfile.gettempdir())
    ap.add_argument("--solo-aperti", action="store_true")
    ap.add_argument("--controllo", type=int, default=0)
    ap.add_argument("--budget-controllo", type=int, default=0)
    ap.add_argument("--fine", type=float, default=0)
    a = ap.parse_args()
    lista = leggi_lista(a.lista)
    prec = leggi_registri(a.precedenti) if a.precedenti else []
    fatti = {r["id"] for r in prec if r.get("stadio") == a.stadio and "errore" not in r}
    if a.controllo:
        chiusi = [r for r in prec if r.get("stadio") == "A" and r["esito"] in ("NON_PERDE", "PERDE_INDIZIO", "PERDE")]
        ids = [r["id"] for r in sorted(chiusi, key=lambda r: r["id"])[:a.controllo]]
        lista = [b for b in lista if b["id"] in ids]
    elif a.solo_aperti:
        aperti = {r["id"] for r in prec if r.get("stadio") == "A" and r["esito"] == "IGNOTO"}
        lista = [b for b in lista if b["id"] in aperti]
    lista = [b for b in lista if b["id"] not in fatti]
    print("stadio %s: budget %d, bersagli da fare %d (già fatti %d), paralleli %d" % (
        a.stadio, a.budget, len(lista), len(fatti), a.paralleli), flush=True)
    cpus = cpus_by_core()[:a.paralleli]
    lock, it = threading.Lock(), iter(lista)
    reg = open(a.registro, "a")

    def lavora(cpu):
        while True:
            with lock:
                if a.fine and time.time() > a.fine:
                    return
                b = next(it, None)
            if b is None:
                return
            r = un_lavoro(a, b, a.budget, cpu, a.stadio)
            with lock:
                reg.write(json.dumps(r) + "\n")
                reg.flush()
                os.fsync(reg.fileno())
                print(r["id"], r["esito"], r["espansioni"], "pn", r["pn"], "dn", r["dn"], "wall %.0f" % r["wall"],
                      "ERR" if "errore" in r else "", flush=True)

    th = [threading.Thread(target=lavora, args=(c,)) for c in cpus]
    for t in th:
        t.start()
    for t in th:
        t.join()
    reg.close()


if __name__ == "__main__":
    main()
