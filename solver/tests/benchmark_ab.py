"""A/B benchmark of two solver builds on the same machine, back to back
(docs/worklog/SOLVER_OPTIMISATION.md). For every repetition and every job of the
list, runs the two executables one after the other (alternating which one goes
first), measures the CPU time of each process (user + sys, from wait4) and reads
statistiche.txt. Prints, per job, the medians and the ratio base/nuovo, then the
totals; checks that every counter that does not measure time or memory is
identical between the two builds and between repetitions (the proof that a
"pure speed" change does the same search: same expansions, same order, same
certificate). Exit status 1 if any counter differs.

  python3 -I -B solver/tests/benchmark_ab.py --base ~/dama-build/solver-base/dama_solver \
      --nuovo ~/dama-build/solver-opt/dama_solver [--ripetizioni 3] [--lista FILE] [--tsv out.tsv] [--solo ID,ID]

With only --base it measures one build. The kingsrow2 lines need DAMA_EGDB_DIR.
List format: the one of tests/benchmark_posizioni.txt, with an optional 8th
column `tabella=<MiB>` (passed as --mib-tabella).
"""

import argparse
import os
import shlex
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def volatile(k):
    # certificato_impronta includes the hash of the executable (`generatore`):
    # tests/test_contatori_benchmark.py compares the certificate without it.
    return k.startswith("tempo_") or k.startswith("memoria_") or k in (
        "tt_byte", "database_indice_byte", "impronta", "certificato_impronta")


def read_list(path):
    jobs = []
    for line in open(path):
        t = line.split("#")[0].split()
        if not t:
            continue
        extra = {}
        for x in t[7:]:
            k, v = x.split("=", 1)
            extra[k] = v
        jobs.append((t[0], t[1], t[2], t[3], t[4], t[5], t[6], extra))
    return jobs


def run_one(solver, job, db, prefix):
    pid, fen, goal, mode, dbk, abl, budget, extra = job
    out = tempfile.mkdtemp(prefix="ab_")
    cmd = shlex.split(prefix) + [solver, "risolvi", "--fen", fen, "--obiettivo", goal, "--modo", mode,
                                 "--max-espansioni", budget, "--uscita", out]
    if dbk == "kingsrow2":
        cmd += ["--db", "kingsrow2", db] + (["--ablazione", abl] if abl != "-" else [])
    if "tabella" in extra:
        cmd += ["--mib-tabella", extra["tabella"]]
    t0 = time.monotonic()
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    so, se = p.communicate()
    wall = time.monotonic() - t0
    # communicate() reaped the child: rusage of the children of this process instead
    st = {}
    try:
        for l in open(os.path.join(out, "statistiche.txt")):
            kv = l.split()
            if len(kv) == 2:
                st[kv[0]] = kv[1]
    except OSError:
        st = None
    shutil.rmtree(out, ignore_errors=True)
    esito = so.decode().split()[0] if so else "?"
    return esito, st, wall, se.decode()


def cpu_children():
    r = os.times()
    return r.children_user + r.children_system


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--nuovo")
    ap.add_argument("--ripetizioni", type=int, default=3)
    ap.add_argument("--lista", default=os.path.join(HERE, "benchmark_posizioni.txt"))
    ap.add_argument("--solo", default="", help="comma-separated job ids")
    ap.add_argument("--tsv")
    ap.add_argument("--prefisso", default="")
    ap.add_argument("--statistica", choices=["mediana", "minimo"], default="mediana",
                    help="aggregate of the repetitions (minimo: more robust on a loaded machine)")
    a = ap.parse_args()
    agg = (lambda xs: statistics.median(list(xs))) if a.statistica == "mediana" else (lambda xs: min(xs))
    db = os.environ.get("DAMA_EGDB_DIR")
    jobs = read_list(a.lista)
    if a.solo:
        keep = set(a.solo.split(","))
        jobs = [j for j in jobs if j[0] in keep]
    bins = [("base", a.base)] + ([("nuovo", a.nuovo)] if a.nuovo else [])
    res = {}  # (job, name) -> list of (cpu, tempo_ricerca, st, esito)
    bad = []
    for rep in range(a.ripetizioni):
        for j in jobs:
            if j[4] == "kingsrow2" and not db:
                continue
            order = bins if rep % 2 == 0 else list(reversed(bins))
            for name, b in order:
                c0 = cpu_children()
                esito, st, wall, err = run_one(b, j, db, a.prefisso)
                cpu = cpu_children() - c0
                if st is None:
                    print("ERRORE %s %s: %s" % (j[0], name, err[:300]), file=sys.stderr)
                    bad.append(j[0])
                    continue
                res.setdefault((j[0], name), []).append((cpu, int(st["tempo_ricerca"]) / 1e6, st, esito, wall))
        print("ripetizione %d/%d fatta" % (rep + 1, a.ripetizioni), file=sys.stderr, flush=True)
    hdr = ["id", "esito", "espansioni"]
    for name, _ in bins:
        hdr += ["cpu_" + name, "ricerca_" + name, "esp_al_s_" + name]
    if a.nuovo:
        hdr += ["rapporto_cpu", "rapporto_ricerca"]
    hdr += ["contatori"]
    print("\t".join(hdr))
    rows = []
    tot = {name: [0.0, 0.0] for name, _ in bins}
    tot_exp = 0
    for j in jobs:
        if (j[0], "base") not in res:
            continue
        ref = res[(j[0], "base")][0]
        same = True
        diffs = []
        for name, _ in bins:
            for r in res.get((j[0], name), []):
                if r[3] != ref[3]:
                    same = False
                    diffs.append("esito %s:%s" % (name, r[3]))
                keys = set(r[2]) | set(ref[2])
                for k in sorted(keys):
                    if volatile(k):
                        continue
                    if r[2].get(k) != ref[2].get(k):
                        same = False
                        diffs.append("%s %s:%s!=%s" % (k, name, r[2].get(k), ref[2].get(k)))
        exp = int(ref[2]["espansioni"])
        tot_exp += exp
        row = [j[0], ref[3], str(exp)]
        med = {}
        for name, _ in bins:
            rr = res.get((j[0], name), [])
            c = agg(x[0] for x in rr)
            s = agg(x[1] for x in rr)
            med[name] = (c, s)
            tot[name][0] += c
            tot[name][1] += s
            row += ["%.3f" % c, "%.3f" % s, "%.0f" % (exp / s if s > 0 else 0)]
        if a.nuovo:
            row += ["%.3f" % (med["base"][0] / med["nuovo"][0] if med["nuovo"][0] else 0),
                    "%.3f" % (med["base"][1] / med["nuovo"][1] if med["nuovo"][1] else 0)]
        row += ["uguali" if same else "DIVERSI " + " ".join(diffs[:6])]
        if not same:
            bad.append(j[0])
        rows.append(row)
        print("\t".join(row), flush=True)
    row = ["TOTALE", "-", str(tot_exp)]
    for name, _ in bins:
        c, s = tot[name]
        row += ["%.3f" % c, "%.3f" % s, "%.0f" % (tot_exp / s if s else 0)]
    if a.nuovo:
        row += ["%.3f" % (tot["base"][0] / tot["nuovo"][0] if tot["nuovo"][0] else 0),
                "%.3f" % (tot["base"][1] / tot["nuovo"][1] if tot["nuovo"][1] else 0)]
    row += ["uguali" if not bad else "DIVERSI: " + ",".join(sorted(set(bad)))]
    print("\t".join(row))
    if a.tsv:
        with open(a.tsv, "w") as f:
            f.write("\t".join(hdr) + "\n" + "\n".join("\t".join(r) for r in rows + [row]) + "\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
