"""Warm process opening and a thousand jobs sharing one Instance/database."""
import argparse
import json
import os
import statistics
import subprocess
import tempfile
import time

ap = argparse.ArgumentParser()
ap.add_argument("--solver", required=True)
ap.add_argument("--verify", required=True)
ap.add_argument("--json", required=True)
a = ap.parse_args()
db = os.environ["DAMA_EGDB_DIR"]
rows = {}
for reader in ("raw", "egdb"):
    times = []
    for _ in range(9):
        t0 = time.monotonic()
        subprocess.run([a.solver, "classifica", "--db", "kingsrow2", db, "--lettore-db", reader],
                       input=b"", capture_output=True, check=True)
        times.append(time.monotonic() - t0)
    rows[reader] = dict(samples=times, median=statistics.median(times))
with tempfile.TemporaryDirectory(prefix="opening_") as work:
    jobs = os.path.join(work, "jobs.txt")
    with open(jobs, "w") as f:
        f.write("W:W30:BK26,K27 W certo\n" * 1000)
    t0 = time.monotonic()
    subprocess.run([a.solver, "lotto", "--lavori", jobs, "--db", "kingsrow2", db,
                    "--max-espansioni", "1", "--uscita", work], capture_output=True, check=True)
    rows["lotto1000_seconds"] = time.monotonic() - t0
    lines = list(open(os.path.join(work, "riepilogo.txt")))
    assert len(lines) == 1000
    for line in lines:
        t = line.split()
        assert t[4] == "PERDE" and t[8] == "OK", line
        v = subprocess.run([a.verify, "cert", "--richiesta", "PERDE", "W", t[1], os.path.join(work, t[6])],
                           capture_output=True, check=True)
        assert v.stdout.startswith(b"VALIDO"), v.stdout
with open(a.json, "w") as f:
    json.dump(rows, f, indent=2)
print(json.dumps(rows, indent=2))
