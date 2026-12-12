"""CPU/expansion and split costs. Cluster only; no test thresholds on time."""
import concurrent.futures
import json
import os
import pathlib
import random
import re
import shutil
import subprocess
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import parse_args
A = parse_args()
OUT = pathlib.Path(os.environ["OUT"])
TMP = pathlib.Path(os.environ["SCRATCH"]) / "banco"
TMP.mkdir()
roots = [l.split() for l in open(pathlib.Path(A.root) / "manager/bench/minipilota_scala_dure.txt")
         if l.startswith(("P16_0W ", "P16_1B ", "P18_4W "))]
jobs = [(r, option, rep) for r in roots for option in ("fissa96", "fissa4096", "cresce") for rep in range(3)]
random.Random(14513).shuffle(jobs)


def one(job):
    root, option, rep = job
    tag = "%s_%s_%d" % (root[0], option, rep)
    d = TMP / tag
    cmd = [A.solver, "risolvi", "--fen", root[1], "--obiettivo", root[2], "--db", "kingsrow2", os.environ["DAMA_EGDB_FULL"],
           "--max-espansioni", "4000001", "--espansioni-tabella", "256000000", "--resoconto", "leggero",
           "--uscita", str(d), "--lab-mobilita", "entrambi", "--lab-valutazione", "quiete", "--lab-val-a", "32",
           "--lab-val-b", "4", "--epsilon", "1/4", "--lab-pezzi", "3/2", "--lab-pezzi-dn", "3/2"]
    cmd += ["--mib-tabella", "96" if option == "fissa96" else "4096"]
    if option == "cresce":
        cmd += ["--tabella-crescente", "500000"]
    env = dict(os.environ, DAMA_SOLVER_DIAGNOSI_CRESCITA="1")
    load_start = pathlib.Path("/proc/loadavg").read_text().split()[:3]
    p = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=180)
    (OUT / (tag + ".stderr")).write_text(p.stderr)
    stats = dict(l.split(" ", 1) for l in (d / "statistiche.txt").read_text().splitlines())
    cpu = int(stats["tempo_cpu_utente"]) + int(stats["tempo_cpu_sistema"])
    exp = int(stats["espansioni"])
    splits = re.findall(r"crescita espansioni (\d+) voci (\d+) -> (\d+) us (\d+) cpu_us (\d+) totale_cpu_us (\d+)", p.stderr)
    row = dict(target=root[0], option=option, rep=rep, rc=p.returncode, exp=exp, cpu_us=cpu,
               us_per_exp=cpu / exp, tt_bytes=int(stats["tt_byte"]), resident=int(stats["memoria_tabella_residente"]),
               splits=[list(map(int, x)) for x in splits], load_start=load_start,
               load_end=pathlib.Path("/proc/loadavg").read_text().split()[:3])
    shutil.rmtree(d)
    return row


with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    rows = list(pool.map(one, jobs))
(OUT / "banco.json").write_text(json.dumps(rows, indent=2))
for row in rows:
    print(row["target"], row["option"], row["rep"], "esp", row["exp"], "CPU us/esp", round(row["us_per_exp"], 3),
          "TT", row["tt_bytes"], "split CPU us", sum(x[4] for x in row["splits"]))
