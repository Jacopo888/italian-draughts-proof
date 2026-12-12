#!/usr/bin/env python3
"""Pack independent manager targets; preserve CONFIG and resume survivors at the next rung.

Input: one campaign state folder per line (usually a one-target shard).
Rungs: workers,concurrent_targets,minutes,memory_GiB. Memory includes paused sessions.
This command runs only the targets explicitly listed, never builds or starts a campaign.
"""
import argparse
import concurrent.futures
import json
import os
import resource
import shlex
import subprocess
import sys
import time
import signal

sys.path.insert(0, os.path.dirname(__file__))
from libcampagna import config, durevole
from libcampagna.esegui import Campagna, Eseguibili, installa_segnali


# docs/CAMPAGNA.md 17.1 (decision of 18 November): ONE small rung, then straight to 28 workers, a
# single promotion (each promotion restarts the manager and loses its sessions: 37070).
GRADINI = ("7,4,15,38", "28,1,100,160")


def gradino(s):
    p, k, m, g = map(float, s.split(","))
    if p != int(p) or k != int(k) or min(p, k, m, g) <= 0 or p * k > 28 or k * g > 160:
        raise argparse.ArgumentTypeError("gradino: P,K,minuti,GiB positivi; P*K <= 28, K*GiB <= 160")
    return int(p), int(k), m, g


def corsa(a):
    if a.padre:
        from libcampagna.esegui import _muori_col_padre
        _muori_col_padre()
        if os.getppid() != a.padre:
            return 2
    c = Campagna(a.stato, config.leggi(a.stato), Eseguibili(a.risolutore, a.verificatore, a.gestore, a.egdb_tool, a.db),
                 ripara=True)
    installa_segnali(c)
    c.assicura_prove()
    u = c.bersagli()
    if len(u) != 1:
        raise ValueError("la scala richiede esattamente un bersaglio per stato")
    u = u[0]
    # Only the physical executor changes. Manager creation always uses the stored CONFIG,
    # including the original process count and the fixed window (168 in the campaign).
    c.processi_runtime = a.lavoratori
    c.memoria_runtime = a.memoria
    c.cfg["minuti2"], c.cfg["estensioni2"] = a.minuti, 0
    start = time.time()
    carico = list(os.getloadavg())
    if not c.st.prova(u):
        c.una_corsa(u)
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    data = dict(stato=a.stato, workers=a.lavoratori, memoria_GiB=a.memoria, limite_min=a.minuti,
                secondi=time.time() - start, cpu_s=r.ru_utime + r.ru_stime, picco_RSS_KiB=r.ru_maxrss,
                chiusa=bool(c.st.prova(u)), prova=c.st.prova(u), costo=c.st.costo(u),
                carico_inizio=carico, carico_fine=list(os.getloadavg()), nodo=os.uname().nodename)
    durevole.scrivi(a.risultato, (json.dumps(data, sort_keys=True) + "\n").encode())
    return 0 if data["chiusa"] else 1


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="comando", required=True)
    run = sub.add_parser("corsa")
    run.add_argument("stato")
    run.add_argument("--lavoratori", type=int, required=True)
    run.add_argument("--memoria", type=float, required=True)
    run.add_argument("--minuti", type=float, required=True)
    run.add_argument("--risultato", required=True)
    run.add_argument("--padre", type=int)
    ladder = sub.add_parser("scala")
    ladder.add_argument("lista")
    ladder.add_argument("--gradino", type=gradino, action="append",
                        help="workers,targets,minutes,GiB; default %s (docs/CAMPAGNA.md 17.1)" % " then ".join(GRADINI))
    ladder.add_argument("--out", required=True)
    for cmd in (run, ladder):
        cmd.add_argument("--risolutore", required=True)
        cmd.add_argument("--verificatore", required=True)
        cmd.add_argument("--gestore", required=True)
        cmd.add_argument("--egdb-tool")
        cmd.add_argument("--db")
    a = p.parse_args()
    if a.comando == "scala" and not a.gradino:
        a.gradino = [gradino(g) for g in GRADINI]
    if a.comando == "corsa":
        if not (1 <= a.lavoratori <= 28 and 0 < a.memoria <= 160 and a.minuti > 0):
            p.error("risorse della corsa non valide")
        return corsa(a)
    states = [line.strip() for line in open(a.lista) if line.strip() and not line.startswith("#")]
    if len(states) != len(set(map(os.path.realpath, states))):
        p.error("stato ripetuto nella lista")
    os.makedirs(a.out, exist_ok=True)
    extra = []
    for k in ("risolutore", "verificatore", "gestore", "egdb_tool", "db"):
        if getattr(a, k):
            extra += ["--" + k.replace("_", "-"), getattr(a, k)]
    total_start = time.monotonic()
    pending = list(enumerate(states))
    children = set()
    stopped = False
    def stop(*_):
        nonlocal stopped
        stopped = True
        for pr in list(children):
            pr.terminate()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        for rung, (workers, parallel, minutes, memory) in enumerate(a.gradino):
            def execute(item):
                i, state = item
                if stopped:
                    return item, {"chiusa": False}
                report = os.path.join(a.out, "%d.%d.json" % (rung, i))
                with open(report + ".log", "wb") as log:
                    pr = subprocess.Popen([sys.executable, "-I", "-B", __file__, "corsa", state,
                         "--lavoratori", str(workers), "--memoria", str(memory), "--minuti", str(minutes),
                         "--risultato", report, "--padre", str(os.getpid())] + extra,
                         stdout=log, stderr=subprocess.STDOUT)
                    children.add(pr)
                    rc = pr.wait()
                    children.discard(pr)
                if rc not in (0, 1) or not os.path.exists(report):
                    raise RuntimeError("corsa fallita: %s" % (report + ".log"))
                return item, json.load(open(report))
            with concurrent.futures.ThreadPoolExecutor(max_workers=parallel) as pool:
                results = list(pool.map(execute, pending))
            pending = [item for item, data in results if not data["chiusa"]]
            summary = dict(secondi=time.monotonic() - total_start, conclusi=len(states) - len(pending),
                           aperti=[i for i, _ in pending], gradino=rung, lista=states)
            durevole.scrivi(os.path.join(a.out, "riassunto.json"), (json.dumps(summary, indent=2) + "\n").encode())
            if not pending or stopped:
                break
    finally:
        for pr in list(children):
            pr.terminate()
        for pr in list(children):
            try:
                pr.wait(30)
            except subprocess.TimeoutExpired:
                pr.kill()
                pr.wait()
    return 1 if pending else 0


if __name__ == "__main__":
    sys.exit(main())
