"""Per-section breakdown of the benchmark (docs/worklog/SOLVER_OPTIMISATION.md).
Needs a solver built with -DSOLVER_PROFILE=ON (rdtsc section timers, prof.hpp):
runs every job of the list serially, collects the `PROFILO` lines printed on
stderr at the end of each job, and prints the table per job (--per-lavoro) and
the total: cycles, share, calls, nanoseconds per expansion. Section times are
exclusive (self time). The timers themselves cost some tens of cycles per
section entry: compare shares, not absolute speed, with a build without them.

  python3 -I -B solver/tests/benchmark_profilo.py --solver ~/dama-build/solver-prof/dama_solver [--lista F] [--tsv out.tsv]
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--solver", required=True)
    ap.add_argument("--lista", default=os.path.join(HERE, "benchmark_posizioni.txt"))
    ap.add_argument("--solo", default="")
    ap.add_argument("--per-lavoro", action="store_true")
    ap.add_argument("--tsv")
    a = ap.parse_args()
    db = os.environ.get("DAMA_EGDB_DIR")
    keep = set(a.solo.split(",")) if a.solo else None
    order = []
    tot = {}
    calls = {}
    tot_exp = 0
    hz_sum = 0.0
    nj = 0
    for line in open(a.lista):
        t = line.split("#")[0].split()
        if not t:
            continue
        pid, fen, goal, mode, dbk, abl, budget = t[:7]
        extra = dict(x.split("=", 1) for x in t[7:])
        if keep is not None and pid not in keep:
            continue
        if dbk == "kingsrow2" and not db:
            print("%s\tSALTATO (DAMA_EGDB_DIR non impostata)" % pid, file=sys.stderr)
            continue
        out = tempfile.mkdtemp(prefix="prof_")
        cmd = [a.solver, "risolvi", "--fen", fen, "--obiettivo", goal, "--modo", mode, "--max-espansioni", budget,
               "--uscita", out]
        if dbk == "kingsrow2":
            cmd += ["--db", "kingsrow2", db] + (["--ablazione", abl] if abl != "-" else [])
        if "tabella" in extra:
            cmd += ["--mib-tabella", extra["tabella"]]
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        shutil.rmtree(out, ignore_errors=True)
        exp = 0
        hz = 0.0
        sec = {}
        for l in p.stderr.decode().splitlines():
            w = l.split()
            if len(w) >= 3 and w[0] == "PROFILO":
                if w[1] == "hz":
                    hz = float(w[2])
                elif w[1] == "espansioni":
                    exp = int(w[2])
                elif w[1] == "sezione":
                    sec[w[2]] = (int(w[3]), int(w[4]))
        if not sec:
            print("%s: nessuna riga PROFILO (compilato con SOLVER_PROFILE?) rc=%d" % (pid, p.returncode), file=sys.stderr)
            return 1
        nj += 1
        hz_sum += hz
        tot_exp += exp
        for k, (c, n) in sec.items():
            if k not in tot:
                order.append(k)
                tot[k] = 0
                calls[k] = 0
            tot[k] += c
            calls[k] += n
        if a.per_lavoro:
            s = sum(c for c, _ in sec.values())
            print("== %s espansioni %d secondi %.3f" % (pid, exp, s / hz if hz else 0))
            for k, (c, n) in sec.items():
                print("  %-16s %6.1f%% %10.1f ns/esp" % (k, 100.0 * c / s if s else 0, 1e9 * c / hz / exp if exp and hz else 0))
    hz = hz_sum / nj if nj else 1e9
    s = sum(tot.values())
    rows = []
    print("sezione\tcicli\tquota\tchiamate\tns_per_espansione")
    for k in order:
        r = [k, str(tot[k]), "%.1f%%" % (100.0 * tot[k] / s if s else 0), str(calls[k]),
             "%.1f" % (1e9 * tot[k] / hz / tot_exp if tot_exp else 0)]
        rows.append(r)
        print("\t".join(r))
    print("TOTALE\t%d\t100%%\t-\t%.1f" % (s, 1e9 * s / hz / tot_exp if tot_exp else 0))
    print("espansioni %d, secondi %.3f, frequenza TSC stimata %.0f Hz" % (tot_exp, s / hz, hz))
    if a.tsv:
        with open(a.tsv, "w") as f:
            f.write("sezione\tcicli\tquota\tchiamate\tns_per_espansione\n")
            for r in rows:
                f.write("\t".join(r) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
