"""Bench of laboratory 1 (docs/worklog/LAB_1_INITIAL_ESTIMATES.md).

Runs the jobs of a list (tests/lab1_insieme.txt, or the realistic list of round
3) for several variants, with up to --paralleli processes at the same time, each
pinned to its own CPU (one per physical core first), in an order shuffled with
a fixed seed. Every NON_PERDE / PERDE is checked by `dama_verify cert` (VALIDO
required); IGNOTO / PERDE_INDIZIO are censored. With --diagnosi the file
diagnosi.txt of each run (option --diagnosi si) is kept in the JSON.

  python3 -I -B solver/tests/lab1_banco.py --lista L --verify V \
      --variante base=/path/dama_solver \
      --variante "mobilita=/path/dama_solver;--iniz mobilita" \
      --paralleli 28 --json out.json [--gruppi A,B] [--parti T] [--solo id,id] \
      [--max-espansioni N] [--diagnosi]

  # summary of recorded runs only (never launches the solver):
  python3 -I -B solver/tests/lab1_banco.py --riassunto out.json [--riferimento base] [--parti T]

List format: `<id> <fen> <goal> <mode> <db> <ablation|-> <max_espansioni>`
followed by optional `tabella=<MiB>`, `secondi=<s>` (search cap),
`gruppo=<G>`, `parte=<T|V>` (tuning or held-out half). <db>: `kingsrow2`
(DAMA_EGDB_DIR, the 2-8 database), `completo` (DAMA_EGDB_FULL, the 2-10
database), `nessuno`. Use only on a cluster node reserved for it.
"""

import argparse
import json
import math
import os
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from benchmark_realistico_3 import cpus_by_core, parse_variant, run_pinned  # noqa: E402


def read_list(path):
    jobs = []
    for line in open(path):
        t = line.split("#")[0].split()
        if not t:
            continue
        extra = dict(x.split("=", 1) for x in t[7:])
        jobs.append(dict(id=t[0], fen=t[1], goal=t[2], mode=t[3], db=t[4], abl=t[5], budget=t[6],
                         table=extra.get("tabella"), seconds=extra.get("secondi"),
                         group=extra.get("gruppo", "-"), part=extra.get("parte", "-")))
    return jobs


def db_dir(kind):
    if kind == "kingsrow2":
        return os.environ.get("DAMA_EGDB_DIR")
    if kind == "completo":
        return os.environ.get("DAMA_EGDB_FULL")
    return None


def command(variant, job, out, budget):
    cmd = [variant["exe"], "risolvi"] + variant["args"] + [
        "--fen", job["fen"], "--obiettivo", job["goal"], "--modo", job["mode"],
        "--max-espansioni", budget or job["budget"], "--uscita", out]
    if job["db"] in ("kingsrow2", "completo"):
        cmd += ["--db", "kingsrow2", db_dir(job["db"])] + (["--ablazione", job["abl"]] if job["abl"] != "-" else [])
    if job["table"]:
        cmd += ["--mib-tabella", job["table"]]
    if job["seconds"]:
        cmd += ["--max-secondi", job["seconds"]]
    return cmd


def one_run(a, variant, job, rep, cpu):
    out = tempfile.mkdtemp(prefix="lab1_", dir=a.tmp)
    env = dict(os.environ)
    env.update(variant["env"])
    cmd = command(variant, job, os.path.join(out, "u"), a.max_espansioni)
    rc, wall, cpu_s, maxrss = run_pinned(cmd, cpu, env, os.path.join(out, "log"))
    first = open(os.path.join(out, "log"), errors="replace").readline().strip()
    row = dict(job=job["id"], group=job["group"], part=job["part"], goal=job["goal"], variant=variant["name"],
               repetition=rep, cpu_id=cpu, command=cmd, env=variant["env"], rc=rc, result=first,
               esito=first.split()[0] if first else "?", wall=wall, cpu=cpu_s, maxrss=maxrss, verify=None, stats=None)
    try:
        row["stats"] = dict(l.split() for l in open(os.path.join(out, "u", "statistiche.txt")) if len(l.split()) == 2)
    except OSError:
        pass
    if a.diagnosi:
        try:
            row["diagnosi"] = open(os.path.join(out, "u", "diagnosi.txt"), errors="replace").read()
        except OSError:
            pass
    if rc not in (0, 4) or row["stats"] is None:
        row["error"] = open(os.path.join(out, "log"), errors="replace").read()[-2000:]
    elif row["esito"] in ("NON_PERDE", "PERDE"):
        certs = [f for f in os.listdir(os.path.join(out, "u")) if f in ("certificato.txt", "certificato.bin")]
        vcmd = [a.verify, "cert", "--richiesta", row["esito"], job["goal"], job["fen"], os.path.join(out, "u", certs[0])]
        if job["db"] in ("kingsrow2", "completo"):
            vcmd += ["--db", "kingsrow2", db_dir(job["db"])]
        vrc, vwall, vcpu, vrss = run_pinned(vcmd, cpu, os.environ, os.path.join(out, "vlog"))
        line = open(os.path.join(out, "vlog"), errors="replace").readline().strip()
        row["verify"] = dict(rc=vrc, line=line, wall=vwall, maxrss=vrss, ok=vrc == 0 and line.startswith("VALIDO"))
    shutil.rmtree(out, ignore_errors=True)
    return row


def measure(a, variants, jobs):
    cpus = cpus_by_core()[: a.paralleli]
    if len(cpus) < a.paralleli:
        sys.exit("solo %d CPU disponibili" % len(cpus))
    tasks = []
    for rep in range(a.ripetizioni):
        block = [(rep, j, v) for j in jobs for v in variants]
        random.Random(1000 + rep).shuffle(block)
        # longest first within the shuffle would bias neighbours; keep the shuffle
        tasks += block
    rows, lock, it = [], threading.Lock(), iter(tasks)

    def worker(cpu):
        while True:
            with lock:
                t = next(it, None)
            if t is None:
                return
            rep, j, v = t
            r = one_run(a, v, j, rep, cpu)
            with lock:
                rows.append(r)
                json.dump(dict(mode="misura", paralleli=a.paralleli, variants=[x["name"] for x in variants],
                               budget=a.max_espansioni, rows=rows), open(a.json, "w"), indent=0)
                st = r["stats"] or {}
                print(r["job"], r["variant"], rep, r["result"][:40], "cpu", cpu, "wall %.1f" % r["wall"],
                      "esp", st.get("espansioni"), "prof", st.get("profondita_max"),
                      "ver", (r["verify"] or {}).get("line", "-")[:20], "ERR" if "error" in r else "", flush=True)

    ths = [threading.Thread(target=worker, args=(c,)) for c in cpus]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    return rows


# ------------------------------------------------------------------ summary
def S(r, k):
    return float((r["stats"] or {}).get(k, 0))


def solved(r):
    return r["esito"] in ("NON_PERDE", "PERDE")


def reason(r):
    if solved(r):
        return r["esito"]
    t = r["result"].split()
    return t[0] + (":" + t[1] if len(t) > 1 and t[0] == "IGNOTO" else "")


def summary(paths, ref, parts, groups):
    rows = []
    variants = []
    for p in paths:
        d = json.load(open(p))
        for v in d.get("variants") or []:
            if v not in variants:
                variants.append(v)
        rows += d["rows"]
    if parts:
        rows = [r for r in rows if r.get("part", "-") in parts.split(",")]
    if groups:
        rows = [r for r in rows if r["group"] in groups.split(",")]
    for r in rows:
        if r["variant"] not in variants:
            variants.append(r["variant"])
    ref = ref or variants[0]
    bad = [r for r in rows if "error" in r or (r["verify"] and not r["verify"]["ok"])]
    med = statistics.median
    by = {}
    for r in rows:
        by.setdefault((r["job"], r["variant"]), []).append(r)
    jobs = list(dict.fromkeys(r["job"] for r in rows))
    grp = {r["job"]: r["group"] for r in rows}
    allgroups = sorted(set(grp.values()))

    def first(j, v):
        x = by.get((j, v))
        return x[0] if x else None

    print("variante\tgruppo\tlavori\trisolti\tsolo_rif\tsolo_var\tcomuni\ttempo_rif_s\ttempo_var_s\trapporto_somme"
          "\tmedia_geom_rapporti\tmediana_t_var_s\tesp_comuni_rif_M\tesp_comuni_var_M\triesp_per_prima\tsost_per_esp"
          "\tchiusure_med\tquota_chiusure\tprof_max_med\tfine_ignoti")
    for g in allgroups + ["TUTTI"]:
        js = [j for j in jobs if g == "TUTTI" or grp[j] == g]
        for v in variants:
            xs = [first(j, v) for j in js if first(j, v)]
            if not xs:
                continue
            ns = sum(solved(r) for r in xs)
            only_r = only_v = both = 0
            tr = tv = er = ev = 0.0
            ratios, tvs = [], []
            for j in js:
                a_, b_ = first(j, ref), first(j, v)
                if not a_ or not b_:
                    continue
                if solved(a_) and solved(b_):
                    both += 1
                    ta, tb = S(a_, "tempo_totale") / 1e6, S(b_, "tempo_totale") / 1e6
                    tr += ta
                    tv += tb
                    er += S(a_, "espansioni")
                    ev += S(b_, "espansioni")
                    ratios.append(max(ta, 1e-3) / max(tb, 1e-3))
                    tvs.append(tb)
                elif solved(a_):
                    only_r += 1
                elif solved(b_):
                    only_v += 1
            ends = {}
            for r in xs:
                if not solved(r):
                    k = reason(r)
                    ends[k] = ends.get(k, 0) + 1
            line = [v, g, str(len(xs)), str(ns), str(only_r), str(only_v), str(both), "%.1f" % tr, "%.1f" % tv,
                    "%.2f" % (tr / tv) if tv else "-",
                    "%.2f" % statistics.geometric_mean(ratios) if ratios else "-",
                    "%.2f" % med(tvs) if tvs else "-", "%.2f" % (er / 1e6), "%.2f" % (ev / 1e6),
                    "%.3f" % med(S(r, "riespansioni") / max(1, S(r, "prime_espansioni")) for r in xs),
                    "%.3f" % med((S(r, "tt_sostituzioni_copie") + S(r, "tt_sostituzioni_terminali") +
                                  S(r, "tt_sostituzioni_aperte")) / max(1, S(r, "espansioni")) for r in xs),
                    "%d" % med(S(r, "chiusure") for r in xs),
                    "%.3f" % med(S(r, "tempo_chiusure") / max(1, S(r, "tempo_totale")) for r in xs),
                    "%d" % med(S(r, "profondita_max") for r in xs),
                    ",".join("%s=%d" % kv for kv in sorted(ends.items()))]
            print("\t".join(line))
    # per job table
    print("\nlavoro\tgruppo\t" + "\t".join(variants) + "\t[esito espansioni_M tempo_totale_s profondita_max]")
    for j in jobs:
        cells = [j, grp[j]]
        for v in variants:
            r = first(j, v)
            if not r:
                cells.append("-")
                continue
            e = reason(r).replace("IGNOTO:", "?").replace("NON_PERDE", "NP").replace("PERDE", "PE")
            cells.append("%s %.2f %.1f %d" % (e, S(r, "espansioni") / 1e6, S(r, "tempo_totale") / 1e6,
                                             S(r, "profondita_max")))
        print("\t".join(cells))
    # time-to-solve distribution of every variant on the jobs solved by all variants
    common = [j for j in jobs if all(first(j, v) and solved(first(j, v)) for v in variants)]
    print("\nlavori risolti da tutte le varianti: %d" % len(common))
    print("variante\tsomma_s\tp25_s\tmediana_s\tp75_s\tmassimo_s\tsomma_esp_M")
    for v in variants:
        ts = sorted(S(first(j, v), "tempo_totale") / 1e6 for j in common)
        if not ts:
            continue
        q = lambda f: ts[min(len(ts) - 1, int(f * len(ts)))]
        print("%s\t%.1f\t%.2f\t%.2f\t%.2f\t%.2f\t%.2f" % (v, sum(ts), q(0.25), q(0.5), q(0.75), ts[-1],
                                                     sum(S(first(j, v), "espansioni") for j in common) / 1e6))
    ver = sum(1 for r in rows if r["verify"] and r["verify"]["ok"])
    print("\ncertificati VALIDO: %d; esecuzioni con errore o certificato rifiutato: %d" % (ver, len(bad)))
    for r in bad[:10]:
        print("ERRORE", r["job"], r["variant"], r.get("error", "")[:300], r["verify"])
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lista", default=os.path.join(HERE, "lab1_insieme.txt"))
    ap.add_argument("--variante", action="append", default=[])
    ap.add_argument("--verify")
    ap.add_argument("--paralleli", type=int, default=1)
    ap.add_argument("--ripetizioni", type=int, default=1)
    ap.add_argument("--json")
    ap.add_argument("--gruppi", default="")
    ap.add_argument("--parti", default="")
    ap.add_argument("--solo", default="")
    ap.add_argument("--max-espansioni", default="")
    ap.add_argument("--diagnosi", action="store_true")
    ap.add_argument("--riassunto", nargs="*")
    ap.add_argument("--riferimento", default="")
    ap.add_argument("--tmp", default=tempfile.gettempdir())
    a = ap.parse_args()
    if a.riassunto:
        return summary(a.riassunto, a.riferimento, a.parti, a.gruppi)
    if not a.variante or not a.json or not a.verify:
        ap.error("servono --variante, --json, --verify")
    variants = [parse_variant(s) for s in a.variante]
    jobs = read_list(a.lista)
    if a.gruppi:
        jobs = [j for j in jobs if j["group"] in a.gruppi.split(",")]
    if a.parti:
        jobs = [j for j in jobs if j["part"] in a.parti.split(",")]
    if a.solo:
        jobs = [j for j in jobs if j["id"] in a.solo.split(",")]
    for j in jobs:
        if j["db"] in ("kingsrow2", "completo") and not db_dir(j["db"]):
            sys.exit("manca la cartella del database per %s (%s)" % (j["id"], j["db"]))
    rows = measure(a, variants, jobs)
    bad = [r for r in rows if "error" in r or (r["verify"] and not r["verify"]["ok"])]
    print("esecuzioni %d, errori %d" % (len(rows), len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
