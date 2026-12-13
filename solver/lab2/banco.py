#!/usr/bin/env python3
"""Laboratory 2 (docs/worklog/LAB_2_LEARNED_ESTIMATES.md): single jobs on a cluster node.

    banco.py --lista L --variante name=exe;opts [...] --verify V --paralleli N --json J --tmp T
             [--dump DIR [--dump-gruppi G]] [--max-espansioni B] [--escludi F1,F2]
    banco.py --riassunto J1 [J2 ...] [--riferimento name]

List format: that of solver/tests/lab1_banco.py (id fen goal mode db ablation budget
[tabella=MiB secondi=s gruppo=G]). Every (job, variant) runs once, pinned to one CPU (one per
physical core first). NON_PERDE / PERDE certificates go to the unmodified checker. With
--dump each run also writes its training rows (--lab2-dump), appended to DIR/<variant>.pacco.gz
(records: u32 length, u8 id length, id, dump bytes). --escludi: list files whose positions
must not be run (the test ladders: training never sees them).
"""

import argparse
import collections
import gzip
import json
import math
import os
import random
import shutil
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tests"))
from benchmark_realistico_3 import cpus_by_core, parse_variant, run_pinned  # noqa: E402
from lab1_banco import db_dir, read_list  # noqa: E402

STATS = ("espansioni", "prime_espansioni", "profondita_max", "tempo_ricerca", "tempo_totale", "classificazioni",
         "sostituzioni", "tt_inserimenti")


def command(variant, job, out, budget, dump, gruppi):
    cmd = [variant["exe"], "risolvi"] + variant["args"] + [
        "--fen", job["fen"], "--obiettivo", job["goal"], "--modo", job["mode"],
        "--max-espansioni", budget or job["budget"], "--uscita", out]
    if job["db"] in ("kingsrow2", "completo"):
        cmd += ["--db", "kingsrow2", db_dir(job["db"])] + (["--ablazione", job["abl"]] if job["abl"] != "-" else [])
    if job["table"]:
        cmd += ["--mib-tabella", job["table"]]
    if job["seconds"]:
        cmd += ["--max-secondi", job["seconds"]]
    if dump:
        cmd += ["--lab2-dump", dump, "--lab2-dump-gruppi", str(gruppi)]
    return cmd


def one_run(a, variant, job, cpu, packs, lock):
    out = tempfile.mkdtemp(prefix="lab2_", dir=a.tmp)
    env = dict(os.environ)
    env.update(variant["env"])
    dump = os.path.join(out, "righe.dump") if a.dump else None
    cmd = command(variant, job, os.path.join(out, "u"), a.max_espansioni, dump, a.dump_gruppi)
    rc, wall, cpu_s, maxrss = run_pinned(cmd, cpu, env, os.path.join(out, "log"))
    first = open(os.path.join(out, "log"), errors="replace").readline().strip()
    row = dict(job=job["id"], group=job["group"], goal=job["goal"], fen=job["fen"], variant=variant["name"], cpu_id=cpu,
               rc=rc, result=first, esito=first.split()[0] if first else "?", wall=wall, cpu=cpu_s, maxrss=maxrss,
               verify=None, stats=None)
    try:
        st = dict(l.split() for l in open(os.path.join(out, "u", "statistiche.txt")) if len(l.split()) == 2)
        row["stats"] = {k: st[k] for k in STATS if k in st}
    except OSError:
        pass
    prof = {}  # section timers of a SOLVER_PROFILE build (stderr): cycles per section
    for l in open(os.path.join(out, "log"), errors="replace"):
        t = l.split()
        if len(t) >= 4 and t[0] == "PROFILO" and t[1] == "sezione":
            prof[t[2]] = float(t[3])
        elif len(t) == 3 and t[0] == "PROFILO" and t[1] == "hz":
            prof["hz"] = float(t[2])
    if prof:
        row["profilo"] = prof
    if rc not in (0, 4) or row["stats"] is None:
        row["error"] = open(os.path.join(out, "log"), errors="replace").read()[-2000:]
    elif row["esito"] in ("NON_PERDE", "PERDE"):
        certs = [f for f in os.listdir(os.path.join(out, "u")) if f in ("certificato.txt", "certificato.bin")]
        vcmd = [a.verify, "cert", "--richiesta", row["esito"], job["goal"], job["fen"], os.path.join(out, "u", certs[0])]
        if job["db"] in ("kingsrow2", "completo"):
            vcmd += ["--db", "kingsrow2", db_dir(job["db"])]
        vrc, vwall, _, _ = run_pinned(vcmd, cpu, os.environ, os.path.join(out, "vlog"))
        line = open(os.path.join(out, "vlog"), errors="replace").readline().strip()
        row["verify"] = dict(rc=vrc, line=line[:60], wall=vwall, ok=vrc == 0 and line.startswith("VALIDO"))
    if dump and os.path.exists(dump):
        blob = open(dump, "rb").read()
        jid = (job["id"] + ":" + variant["name"]).encode()
        rec = (len(blob) + 1 + len(jid)).to_bytes(4, "little") + bytes([len(jid)]) + jid + blob
        with lock:
            with open(packs[variant["name"]], "ab") as f:
                f.write(rec)
        row["dump_bytes"] = len(blob)
    shutil.rmtree(out, ignore_errors=True)
    return row


def measure(a, variants, jobs):
    cpus = cpus_by_core()[: a.paralleli]
    if len(cpus) < a.paralleli:
        sys.exit("solo %d CPU disponibili" % len(cpus))
    packs = {}
    if a.dump:
        os.makedirs(a.dump, exist_ok=True)
        for v in variants:
            packs[v["name"]] = os.path.join(a.dump, v["name"] + ".pacco")
            open(packs[v["name"]], "wb").close()
    tasks = [(j, v) for j in jobs for v in variants]
    random.Random(1000).shuffle(tasks)
    if a.lunghi_prima:  # larger budgets first (fewer idle cores at the end)
        tasks.sort(key=lambda t: -int(a.max_espansioni or t[0]["budget"]))
    rows, lock, it = [], threading.Lock(), iter(tasks)

    def worker(cpu):
        while True:
            with lock:
                t = next(it, None)
            if t is None:
                return
            j, v = t
            r = one_run(a, v, j, cpu, packs, lock)
            with lock:
                rows.append(r)
                json.dump(dict(variants=[x["name"] for x in variants], budget=a.max_espansioni, rows=rows),
                          open(a.json, "w"), indent=0)
                st = r["stats"] or {}
                print(r["job"], r["variant"], r["result"][:30], "cpu", cpu, "wall %.1f" % r["wall"], "esp",
                      st.get("espansioni"), "ver", (r["verify"] or {}).get("line", "-")[:12], "ERR" if "error" in r else "",
                      flush=True)

    ths = [threading.Thread(target=worker, args=(c,)) for c in cpus]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    for p in packs.values():  # compress the packs
        with open(p, "rb") as f, gzip.open(p + ".gz", "wb", compresslevel=6) as g:
            shutil.copyfileobj(f, g)
        os.remove(p)
    return rows


# ------------------------------------------------------------------ summary
def solved(r):
    return r["esito"] in ("NON_PERDE", "PERDE", "PERDE_INDIZIO")


def esp(r):
    return int((r["stats"] or {}).get("espansioni", 0))


def gm(xs):
    return math.exp(sum(math.log(x) for x in xs) / len(xs)) if xs else float("nan")


def summary(paths, ref, soglia=None, insieme=False):
    rows = []
    for p in paths:
        rows += json.load(open(p))["rows"]
    if insieme:  # one table per list: the first letter of the job id (P ladder, Q held-out ladder)
        for r in rows:
            r["group"] = r["job"][0] + ":" + r["group"]
    if soglia:  # a run with a larger budget read at a smaller one (same table: same search)
        for r in rows:
            if solved(r) and esp(r) > soglia:
                r["esito"] = "IGNOTO"
    variants = []
    for r in rows:
        if r["variant"] not in variants:
            variants.append(r["variant"])
    ref = ref or variants[0]
    by = collections.defaultdict(dict)
    for r in rows:
        by[r["job"]][r["variant"]] = r
    bad = [r for r in rows if "error" in r or (r["verify"] and not r["verify"]["ok"])]
    ncert = sum(1 for r in rows if r["verify"])
    print("esecuzioni %d, errori o certificati rifiutati %d, certificati verificati %d (tutti VALIDO: %s)" %
          (len(rows), len(bad), ncert, "si" if not bad else "NO"))
    groups = sorted({r["group"] for r in rows}, key=lambda s: (s[:2] if ":" in s else "", len(s), s)) + ["tutti"]
    print("| gradino | variante | lavori | risolti | NON_PERDE | PERDE_INDIZIO | in piu / in meno di %s | "
          "esp. sui comuni (M) | media geom. rapporto (comuni >= 10^6) | us per espansione |" % ref)
    print("|---|---|---:|---:|---:|---:|---|---:|---:|---:|")
    for g in groups:
        jobs = [j for j in by if g == "tutti" or next(iter(by[j].values()))["group"] == g]
        for v in variants:
            rs = [by[j][v] for j in jobs if v in by[j]]
            if not rs:
                continue
            comuni = [j for j in jobs if v in by[j] and ref in by[j] and solved(by[j][v]) and solved(by[j][ref])]
            more = sum(1 for j in jobs if v in by[j] and ref in by[j] and solved(by[j][v]) and not solved(by[j][ref]))
            less = sum(1 for j in jobs if v in by[j] and ref in by[j] and not solved(by[j][v]) and solved(by[j][ref]))
            ratios = [esp(by[j][ref]) / esp(by[j][v]) for j in comuni if max(esp(by[j][ref]), esp(by[j][v])) >= 10 ** 6]
            us = [1e6 * r["cpu"] / esp(r) for r in rs if esp(r) >= 10 ** 6]
            us.sort()
            print("| %s | %s | %d | %d | %d | %d | %s | %.1f | %s | %s |" % (
                g, v, len(rs), sum(map(solved, rs)), sum(r["esito"] == "NON_PERDE" for r in rs),
                sum(r["esito"] == "PERDE_INDIZIO" for r in rs), "%d / %d" % (more, less) if v != ref else "-",
                sum(esp(by[j][v]) for j in comuni) / 1e6, "%.2f (%d)" % (gm(ratios), len(ratios)) if ratios else "-",
                "%.2f" % us[len(us) // 2] if us else "-"))
    return by, variants


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lista")
    ap.add_argument("--variante", action="append", default=[])
    ap.add_argument("--verify")
    ap.add_argument("--paralleli", type=int, default=1)
    ap.add_argument("--json")
    ap.add_argument("--tmp", default=tempfile.gettempdir())
    ap.add_argument("--dump")
    ap.add_argument("--dump-gruppi", type=int, default=2000)
    ap.add_argument("--max-espansioni", default="")
    ap.add_argument("--escludi", default="")
    ap.add_argument("--lunghi-prima", action="store_true")
    ap.add_argument("--riassunto", nargs="*")
    ap.add_argument("--riferimento", default="")
    ap.add_argument("--soglia", type=int, default=0)
    ap.add_argument("--insieme", action="store_true")
    a = ap.parse_args()
    if a.riassunto:
        summary(a.riassunto, a.riferimento, a.soglia, a.insieme)
        return
    jobs = read_list(a.lista)
    if a.escludi:
        banned = set()
        for p in a.escludi.split(","):
            banned |= {j["fen"] for j in read_list(p)}
        before = len(jobs)
        jobs = [j for j in jobs if j["fen"] not in banned]
        print("esclusi %d lavori con posizioni delle liste di prova" % (before - len(jobs)), flush=True)
    variants = [parse_variant(v) for v in a.variante]
    measure(a, variants, jobs)


if __name__ == "__main__":
    main()
