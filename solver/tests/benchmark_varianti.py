"""Alternating, certificate-checked measurements, including algorithmic variants.

Budget-exhausted jobs are censored: their time is NEVER reported as solve time.
Each run retains counters, timings and RSS in JSON, plus verifier output.
"""
import argparse
import json
import os
import resource
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from benchmark_ab import read_list

ap = argparse.ArgumentParser()
ap.add_argument("--variante", action="append", required=True, help="name=executable (wrapper allowed)")
ap.add_argument("--lista", required=True)
ap.add_argument("--verify", required=True)
ap.add_argument("--ripetizioni", type=int, default=3)
ap.add_argument("--json", required=True)
a = ap.parse_args()
variants = [s.split("=", 1) for s in a.variante]
db = os.environ.get("DAMA_EGDB_DIR")
rows = []
for rep in range(a.ripetizioni):
    for job in read_list(a.lista):
        jid, fen, goal, mode, dbk, abl, budget, extra = job
        for name, exe in (variants if rep % 2 == 0 else variants[::-1]):
            out = tempfile.mkdtemp(prefix="variant_")
            cmd = [exe, "risolvi", "--fen", fen, "--obiettivo", goal, "--modo", mode,
                   "--max-espansioni", budget, "--uscita", out]
            if dbk == "kingsrow2":
                cmd += ["--db", "kingsrow2", db]
                if abl != "-":
                    cmd += ["--ablazione", abl]
            if "tabella" in extra:
                cmd += ["--mib-tabella", extra["tabella"]]
            if "secondi" in extra:
                cmd += ["--max-secondi", extra["secondi"]]
            cpu0 = resource.getrusage(resource.RUSAGE_CHILDREN)
            t0 = time.monotonic()
            p = subprocess.run(cmd, capture_output=True)
            wall = time.monotonic() - t0
            cpu1 = resource.getrusage(resource.RUSAGE_CHILDREN)
            cpu = cpu1.ru_utime + cpu1.ru_stime - cpu0.ru_utime - cpu0.ru_stime
            assert p.returncode in (0, 4), (cmd, p.returncode, p.stderr.decode())
            st = dict(line.split() for line in open(out + "/statistiche.txt") if len(line.split()) == 2)
            esito = p.stdout.decode().split()[0]
            checks = []
            if esito in ("NON_PERDE", "PERDE"):
                certs = [f for f in os.listdir(out) if f in ("certificato.txt", "certificato.bin")]
                assert len(certs) == 1, (jid, esito, certs)
                vcmd = [a.verify, "cert", "--richiesta", esito, goal, fen, out + "/" + certs[0]]
                if dbk == "kingsrow2":
                    vcmd += ["--db", "kingsrow2", db]
                vt = time.monotonic()
                v = subprocess.run(vcmd, capture_output=True)
                checks = [v.stdout.decode(), time.monotonic() - vt]
                assert v.returncode == 0 and v.stdout.startswith(b"VALIDO"), (jid, name, checks, v.stderr.decode())
            row = dict(job=jid, variant=name, repetition=rep, esito=esito,
                       result=p.stdout.decode().strip(), wall=wall, cpu=cpu,
                       stats=st, verify=checks, command=cmd)
            rows.append(row)
            with open(a.json, "w") as f:
                json.dump(rows, f, indent=2)
            print(jid, name, rep, esito, "search", int(st["tempo_ricerca"]) / 1e6,
                  "wall", round(wall, 3), "exp", st["espansioni"], flush=True)
            shutil.rmtree(out)
print("job\tvariant\tsolved\tsearch_median\tclosure_median\twall_median\tcpu_median\texp_s\trss_MiB")
for jid in dict.fromkeys(r["job"] for r in rows):
    for name, _ in variants:
        rr = [r for r in rows if r["job"] == jid and r["variant"] == name]
        med = lambda k: statistics.median(float(r["stats"][k]) for r in rr)
        print("%s\t%s\t%d/%d\t%.6f\t%.6f\t%.6f\t%.6f\t%.0f\t%.1f" % (
            jid, name, sum(r["esito"] in ("NON_PERDE", "PERDE") for r in rr), len(rr),
            med("tempo_ricerca") / 1e6, med("tempo_chiusure") / 1e6,
            statistics.median(r["wall"] for r in rr),
            statistics.median(r["cpu"] for r in rr),
            statistics.median(int(r["stats"]["espansioni"]) / max(1, int(r["stats"]["tempo_ricerca"])) * 1e6 for r in rr),
            med("memoria_picco_rss") / (1 << 20)))
