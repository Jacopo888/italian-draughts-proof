"""`dama_solver servizio` against `dama_solver risolvi`: same files, and the cost.

Runs the same jobs twice, with at most --paralleli at a time: (a) one
`risolvi` process per job, (b) as children of one `dama_solver servizio`.
Every output file must be equal byte for byte, except the time and memory
measurements: statistiche.txt without `tempo_*`, `memoria_picco_rss`,
`database_indice_byte` (RSS growth while the database is opened: it varies from
one `risolvi` to the next, and the children of the server report the server's)
and its `impronta` line; configurazione.txt without `data`, `riga_di_comando` and
`impronta` (they name the time and the output folder). esito.txt, the
certificates, figli.txt, figli/ and indizio.txt are compared in full.

    python3 -I -B confronta_servizio.py --solver S --db DIR --lista candidati.txt [--solo p001,p002] \
        --obiettivi W,B --variante costante= --variante "mobilita=--iniz mobilita" --budget 1000000 \
        --mib-tabella 4096 --paralleli 28 --tmp DIR

Exit 0 if every job is equal. Untrusted test tool.
"""

import argparse
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from esplora import Pool  # noqa: E402


def contenuto(d):
    out = {}
    for radice, _, fs in os.walk(d):
        for f in fs:
            p = os.path.join(radice, f)
            rel = os.path.relpath(p, d)
            if rel in ("stdout", "stderr"):
                continue
            dati = open(p, "rb").read()
            if rel == "statistiche.txt":
                dati = b"\n".join(r for r in dati.split(b"\n")
                                  if not r.startswith((b"tempo_", b"memoria_picco_rss ", b"impronta ",
                                                       b"database_indice_byte ")))
            elif rel == "configurazione.txt":
                dati = b"\n".join(r for r in dati.split(b"\n")
                                  if not r.startswith((b"data ", b"riga_di_comando ", b"impronta ")))
            out[rel] = dati
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--solver", required=True)
    ap.add_argument("--db")
    ap.add_argument("--lista", required=True)
    ap.add_argument("--solo")
    ap.add_argument("--obiettivi", default="W,B")
    ap.add_argument("--variante", action="append", default=[])
    ap.add_argument("--budget", type=int, default=10 ** 6)
    ap.add_argument("--mib-tabella", type=int, default=4096)
    ap.add_argument("--paralleli", type=int, default=28)
    ap.add_argument("--tmp", required=True)
    a = ap.parse_args()
    solo = set(a.solo.split(",")) if a.solo else None
    pos = [r.split()[:2] for r in open(a.lista) if r.strip() and not r.startswith("#")]
    pos = [(i, f) for i, f in pos if solo is None or i in solo]
    db = ["--db", "kingsrow2", a.db] if a.db else []
    lavori = []
    for pid, fen in pos:
        for x in a.obiettivi.split(","):
            for v in a.variante or ["base="]:
                nome, _, opz = v.partition("=")
                lavori.append(("%s_%s_%s" % (pid, x, nome), ["--obiettivo", x, "--fen", fen] + db + [
                    "--max-espansioni", str(a.budget), "--mib-tabella", str(a.mib_tabella),
                    "--certificati-figli"] + opz.split()))
    shutil.rmtree(a.tmp, ignore_errors=True)
    for m in ("a", "b"):
        os.makedirs(os.path.join(a.tmp, m))
    # (a) one process per job
    cpu = {"a": 0.0, "b": 0.0}

    def fine(c, m):
        cpu["a"] += m["user"] + m["sys"]

    t0 = time.monotonic()
    Pool(a.paralleli).esegui([{"argv": [a.solver, "risolvi"] + args + ["--uscita", os.path.join(a.tmp, "a", n)],
                               "stdout": os.path.join(a.tmp, "a", n + ".stdout")} for n, args in lavori], fine)
    wall_a = time.monotonic() - t0
    # (b) one server, at most --paralleli requests at a time
    t0 = time.monotonic()
    s = subprocess.Popen([a.solver, "servizio"] + db, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                         bufsize=1)
    assert s.stdout.readline().startswith("pronto ")
    t_pronto = time.monotonic() - t0
    coda = list(lavori)
    attivi = 0
    codici = {}
    while coda or attivi:
        while coda and attivi < a.paralleli:
            n, args = coda.pop(0)
            d = os.path.join(a.tmp, "b", n)
            os.makedirs(d)
            s.stdin.write("\t".join(["lavoro", n, os.path.join(d, "stdout"), os.path.join(d, "stderr")] + args +
                                    ["--uscita", d]) + "\n")
            s.stdin.flush()
            attivi += 1
        r = s.stdout.readline().split()
        if r and r[0] == "fine":
            attivi -= 1
            codici[r[1]] = int(r[2])
            cpu["b"] += float(r[3]) + float(r[4])
    s.stdin.close()
    s.wait()
    wall_b = time.monotonic() - t0
    diversi = 0
    for n, _ in lavori:
        ca = contenuto(os.path.join(a.tmp, "a", n))
        cb = contenuto(os.path.join(a.tmp, "b", n))
        if ca != cb:
            diversi += 1
            k = sorted(set(ca) ^ set(cb)) or [f for f in sorted(ca) if ca[f] != cb.get(f)]
            dett = ""
            if k and k[0] in ca and k[0] in cb:
                ra, rb = ca[k[0]].splitlines(), cb[k[0]].splitlines()
                dett = " ".join("%s|%s" % (x.decode(), y.decode()) for x, y in zip(ra, rb) if x != y)[:300]
            print("DIVERSO %s: %s %s" % (n, " ".join(k[:6]), dett))
    print("lavori %d, diversi %d" % (len(lavori), diversi))
    print("risolvi: %.1f s, CPU dei lavori %.1f s" % (wall_a, cpu["a"]))
    print("servizio: %.1f s (apertura %.1f s), CPU dei lavori %.1f s" % (wall_b, t_pronto, cpu["b"]))
    shutil.rmtree(a.tmp, ignore_errors=True)
    return 0 if diversi == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
