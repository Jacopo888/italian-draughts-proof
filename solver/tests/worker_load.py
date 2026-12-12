"""Bounded simultaneous worker run. All children are reaped, including errors.
Use only in a cluster job reserving --workers CPUs, never on the laptop.
"""
import argparse
import json
import os
import subprocess
import time

ap = argparse.ArgumentParser()
ap.add_argument("--solver", required=True)
ap.add_argument("--verify", required=True)
ap.add_argument("--workers", type=int, default=28)
ap.add_argument("--out", required=True)
a = ap.parse_args()
db = os.environ["DAMA_EGDB_DIR"]
fen = "W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12"
os.makedirs(a.out, exist_ok=True)
ps = []
files = []
peak_pss = peak_rss = peak_private = 0
t0 = time.monotonic()
try:
    for i in range(a.workers):
        d = os.path.join(a.out, str(i))
        log = open(os.path.join(a.out, str(i) + ".log"), "wb")
        files.append(log)
        cmd = [a.solver, "risolvi", "--fen", fen, "--obiettivo", "W", "--modo", "indizi",
               "--db", "kingsrow2", db, "--ablazione", "6", "--mib-tabella", "2048",
               "--max-espansioni", "1000000", "--max-secondi", "180", "--uscita", d]
        ps.append(subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT))
    while any(p.poll() is None for p in ps):
        pss = rss = private = 0
        for p in ps:
            try:
                for line in open("/proc/%d/smaps_rollup" % p.pid):
                    k = line.split(":", 1)[0]
                    if k in ("Pss", "Rss", "Private_Clean", "Private_Dirty"):
                        value = int(line.split()[1]) * 1024
                        if k == "Pss": pss += value
                        elif k == "Rss": rss += value
                        else: private += value
            except (OSError, ProcessLookupError):
                pass
        peak_pss = max(peak_pss, pss)
        peak_rss = max(peak_rss, rss)
        peak_private = max(peak_private, private)
        if time.monotonic() - t0 > 240:
            raise TimeoutError("worker group exceeded its bound")
        time.sleep(.1)
    rows = []
    for i, p in enumerate(ps):
        assert p.wait() in (0, 4), (i, p.returncode)
        st = dict(l.split() for l in open(os.path.join(a.out, str(i), "statistiche.txt")) if len(l.split()) == 2)
        if p.returncode == 0:
            first = open(os.path.join(a.out, str(i) + ".log")).readline().split()
            cert = os.path.join(a.out, str(i), first[1])
            v = subprocess.run([a.verify, "cert", "--richiesta", first[0], "W", fen, cert,
                                "--db", "kingsrow2", db], capture_output=True, check=True)
            assert v.stdout.startswith(b"VALIDO"), v.stdout
        rows.append(st)
    wall = time.monotonic() - t0
    result = dict(workers=a.workers, wall=wall, expansions_per_second=sum(int(r["espansioni"]) for r in rows)/wall,
                  peak_group_pss=peak_pss, peak_group_rss=peak_rss, peak_group_private=peak_private,
                  max_worker_peak_rss=max(int(r["memoria_picco_rss"]) for r in rows), rows=rows)
    with open(os.path.join(a.out, "summary.json"), "w") as f:
        json.dump(result, f, indent=2)
    print(json.dumps({k:v for k,v in result.items() if k != "rows"}, indent=2))
finally:
    for p in ps:
        if p.poll() is None: p.kill()
    for p in ps: p.wait()
    for f in files: f.close()
