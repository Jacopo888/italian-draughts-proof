"""Set A: ablation on the real 2-8 piece database (RISOLUTORE 10.3, 10.8; DESIGN 8 ter 3).

Roots: valid leaves of the full database with k pieces (seeded sample), both goals,
stratified by goal x label (non_perde_X / perde_X) x k. Each root is solved with
the database limited to k - m pieces (--ablazione), in mode `indizi` (stratum
non_perde) and `certo` (both strata).
"Solved" = certain outcome in the suitable mode (NON_PERDE for the non_perde_X
stratum, either mode; PERDE in mode certo for the perde_X stratum).
Quotas (DESIGN 8 ter 3; NOT weakened): on strata with at least 20 cases,
m = 1 >= 95 %, m = 2 >= 80 %; m = 3 measured only. Every certificate:
dama_verify cert --db kingsrow2. A failed quota fails the test and is printed plainly,
together with the budget actually used.

Environment (defaults in brackets):
  DAMA_EGDB_DIR               database folder (required, else exit 77 = SKIPPED)
  DAMA_SOLVER_A_PEZZI         k range, e.g. 3-8                        [3-5]
  DAMA_SOLVER_A_CASI          cases per stratum (goal x label x k)     [20]
  DAMA_SOLVER_A_M             values of m                              [1,2]
  DAMA_SOLVER_A_MAX_SECONDI   time cap per job, seconds; 0 = none      [60]
  DAMA_SOLVER_A_MAX_ESPANSIONI expansions per job; "spec" = 10^7 for m=1,
                              10^8 for m >= 2 (RISOLUTORE 10.8)        [spec]
  DAMA_SOLVER_A_PROCESSI      parallel solver processes (and checkers) [2]
  DAMA_SOLVER_A_USCITA        folder for the TSV reports               [~/dama-build/solver/ablazione_report]
  DAMA_SOLVER_GUARDIA         guard L                                  [solver default]
  DAMA_SOLVER_A_MIB_TABELLA   table per process, MiB                   [256]
  DAMA_SOLVER_A_QUOTE_GLOBALI=1  also require >= 1000 NON_PERDE and >= 300 PERDE certificates
Reports: strati.tsv (one line per m x goal x label x k: solved, total, median and
max expansions, expansions per second, outcome reasons), lavori.tsv (one line per job).
"""

import concurrent.futures as cf
import os
import random
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Report, Workdir, parse_args, read_summary, run  # noqa: E402

A = parse_args(lambda ap: ap.add_argument("--seme", type=int, default=101))
R = Report("ablazione_A")
QUOTA = {1: 0.95, 2: 0.80}


def classify(fens, d):
    import subprocess
    p = subprocess.run([A.solver, "classifica", "--db", "kingsrow2", d], input="\n".join(fens).encode(),
                       stdout=subprocess.PIPE)
    out = {}
    for line in p.stdout.decode().splitlines():
        t = line.split(" ", 1)
        out[t[0]] = t[1]
    return out


def random_position(rng, n):
    while True:
        squares = rng.sample(range(1, 33), n)
        nw = rng.randint(1, n - 1)
        if nw > 5 or n - nw > 5:
            continue
        w, b = [], []
        for i, s in enumerate(squares):
            king = rng.random() < 0.35
            if i < nw:
                king = king or s <= 4
                w.append(("K" if king else "") + str(s))
            else:
                king = king or s >= 29
                b.append(("K" if king else "") + str(s))
        return "%s:W%s:B%s" % (rng.choice("WB"), ",".join(w), ",".join(b))


def label(fen, value, x):
    side = fen[0]
    if value == "P":
        return "non_perde"
    mover_wins = value == "V"
    x_wins = mover_wins if side == x else not mover_wins
    return "non_perde" if x_wins else "perde"


def budget(m):
    v = os.environ.get("DAMA_SOLVER_A_MAX_ESPANSIONI", "spec")
    if v == "spec":
        return "10000000" if m == 1 else "100000000"
    return v


def main():
    d = os.environ.get("DAMA_EGDB_DIR")
    if not d:
        print("SALTATO: DAMA_EGDB_DIR non impostata: l'insieme A richiede il database reale")
        return 77
    lo, hi = (int(v) for v in os.environ.get("DAMA_SOLVER_A_PEZZI", "3-5").split("-"))
    per = int(os.environ.get("DAMA_SOLVER_A_CASI", "20"))
    ms = [int(v) for v in os.environ.get("DAMA_SOLVER_A_M", "1,2").split(",")]
    cap = os.environ.get("DAMA_SOLVER_A_MAX_SECONDI", "60")
    procs = max(1, int(os.environ.get("DAMA_SOLVER_A_PROCESSI", "2")))
    mib = os.environ.get("DAMA_SOLVER_A_MIB_TABELLA", "256")
    outdir = os.environ.get("DAMA_SOLVER_A_USCITA", os.path.join(os.path.expanduser("~"), "dama-build", "solver",
                                                                  "ablazione_report"))
    os.makedirs(outdir, exist_ok=True)
    print("  configurazione: pezzi %d-%d, %d casi per strato, m %s, max_secondi %s, max_espansioni %s, processi %d"
          % (lo, hi, per, ms, cap if cap != "0" else "nessuno", ",".join(budget(m) for m in ms), procs), flush=True)
    rng = random.Random(A.seme)
    cases = []  # (fen, k, goal, label)
    for k in range(lo, hi + 1):
        need = {(x, l): per for x in "WB" for l in ("non_perde", "perde")}
        tries = 0
        while any(v > 0 for v in need.values()) and tries < 400:
            tries += 1
            cl = classify([random_position(rng, k) for _ in range(400)], d)
            for f, c in cl.items():
                t = c.split()
                if t[0] != "FOGLIA":
                    continue
                for x in "WB":
                    lab = label(f, t[1], x)
                    if need[(x, lab)] > 0:
                        need[(x, lab)] -= 1
                        cases.append((f, k, x, lab))
    print("  casi: %d" % len(cases), flush=True)
    rows_all = {}  # (m, fen, goal, mode) -> row
    certs = []
    totals = {"NON_PERDE": 0, "PERDE": 0}
    with Workdir("ablazione") as wd:
        lots = []  # (m, ablation, chunk index, jobs file, folder)
        for m in ms:
            groups = {}
            for (f, k, x, lab) in cases:
                groups.setdefault(k - m, []).append((f, x, lab))
            for kab, items in sorted(groups.items()):
                jobs = []
                for (f, x, lab) in items:
                    if lab == "non_perde":
                        jobs.append("%s %s indizi" % (f, x))
                    jobs.append("%s %s certo" % (f, x))
                for c in range(procs):
                    part = jobs[c::procs]
                    if not part:
                        continue
                    jl = os.path.join(wd, "lavori_m%d_k%d_%d.txt" % (m, kab, c))
                    with open(jl, "w") as fh:
                        fh.write("\n".join(part) + "\n")
                    lots.append((m, kab, c, jl, os.path.join(wd, "m%d_k%d_%d" % (m, kab, c))))

        def run_lot(lot):
            m, kab, c, jl, folder = lot
            os.makedirs(folder)
            cmd = [A.solver, "lotto", "--lavori", jl, "--uscita", folder, "--max-espansioni", budget(m),
                   "--mib-tabella", mib, "--mib-archivio", "1024", "--db", "kingsrow2", d,
                   "--ablazione", str(max(kab, 0))]
            if cap != "0":
                cmd += ["--max-secondi", cap]
            if os.environ.get("DAMA_SOLVER_GUARDIA"):
                cmd += ["--guardia", os.environ["DAMA_SOLVER_GUARDIA"]]
            rc, out, err = run(cmd)
            return lot, rc, err

        with cf.ThreadPoolExecutor(max_workers=procs) as ex:
            for lot, rc, err in ex.map(run_lot, lots):
                m, kab, c, jl, folder = lot
                if rc != 0:
                    R.error("lotto m=%d ablazione %d rc=%d %s" % (m, kab, rc, err[:300]))
                for row in read_summary(os.path.join(folder, "riepilogo.txt")):
                    row["m"] = m
                    rows_all[(m, row["root"], row["goal"], row["mode"])] = row
                    if row["cert"] != "-":
                        certs.append((row["esito"], row["goal"], row["root"], os.path.join(folder, row["cert"]), None,
                                      ("kingsrow2", d), None))
                        totals[row["esito"]] += 1
                print("  m=%d ablazione %d parte %d: fatto" % (m, kab, c), flush=True)
        # ---- verification
        def ver(j):
            rc, out, err = run([A.verify, "cert", "--richiesta", j[0], j[1], j[2], "--db", "kingsrow2", d, j[3]])
            return out.splitlines()[0] if out else "STDERR " + err.strip()
        with cf.ThreadPoolExecutor(max_workers=procs) as ex:
            for j, first in zip(certs, ex.map(ver, certs)):
                R.count("certificati verificati con dama_verify --db kingsrow2")
                if first != "VALIDO":
                    R.error("CERTIFICATO RIFIUTATO %s -> %s" % (j[:4], first))
    # ---- per job and per stratum reports
    jobs_tsv = ["m\tk\tobiettivo\tetichetta\tmodo\tradice\tesito\tmotivo\tespansioni\tsecondi"]
    strata = {}
    for (f, k, x, lab) in cases:
        for m in ms:
            rows = [rows_all[(m, f, x, mode)] for mode in ("indizi", "certo") if (m, f, x, mode) in rows_all]
            if not rows:
                continue
            for r in rows:
                jobs_tsv.append("\t".join(str(v) for v in (m, k, x, lab, r["mode"], f, r["esito"], r["motivo"],
                                                          r["espansioni"], int(r["tempo_totale"]) / 1e6)))
            if lab == "non_perde":
                solved = any(r["esito"] == "NON_PERDE" for r in rows)
                if any(r["esito"] == "PERDE" for r in rows):
                    R.error("ALLARME: etichetta non_perde_%s ma PERDE certificato: %s (m=%d)" % (x, f, m))
                if any(r["esito"] == "PERDE_INDIZIO" for r in rows):
                    R.count("discordanze del database (PERDE_INDIZIO su etichetta non_perde)")
                used = [r for r in rows if r["mode"] == "indizi"] or rows
            else:
                c = [r for r in rows if r["mode"] == "certo"]
                solved = bool(c) and c[0]["esito"] == "PERDE"
                if any(r["esito"] == "NON_PERDE" for r in rows):
                    R.count("risultati sul database: etichetta perde_X ma NON_PERDE certificato")
                    print("  RISULTATO SUL DATABASE: %s obiettivo %s etichetta perde ma NON_PERDE (m=%d)" % (f, x, m))
                used = c or rows
            s = strata.setdefault((m, x, lab, k), {"solved": 0, "n": 0, "exp": [], "sec": 0.0, "reasons": {}})
            s["n"] += 1
            s["solved"] += 1 if solved else 0
            r = used[0]
            s["exp"].append(int(r["espansioni"]))
            s["sec"] += int(r["tempo_totale"]) / 1e6
            why = r["esito"] if r["esito"] != "IGNOTO" else "IGNOTO_" + r["motivo"]
            s["reasons"][why] = s["reasons"].get(why, 0) + 1
    tsv = ["m\tobiettivo\tetichetta\tk\trisolti\ttotale\tfrazione\tquota\tespansioni_mediana\tespansioni_max"
           "\tespansioni_al_secondo\tesiti"]
    print("  frazioni risolte (m, obiettivo, etichetta, pezzi): risolti / casi   [budget per lavoro: max_espansioni %s,"
          " max_secondi %s]" % (",".join(budget(m) for m in ms), cap if cap != "0" else "nessuno"))
    failed = []
    for key in sorted(strata):
        s = strata[key]
        q = QUOTA.get(key[0])
        ok = q is None or s["n"] < 20 or s["solved"] >= q * s["n"]
        eps = sum(s["exp"]) / s["sec"] if s["sec"] > 0 else 0
        tsv.append("\t".join(str(v) for v in key[:3] + (key[3], s["solved"], s["n"], "%.3f" % (s["solved"] / s["n"]),
                                                       "-" if q is None else "%.2f" % q,
                                                       int(statistics.median(s["exp"])), max(s["exp"]), "%.0f" % eps,
                                                       ",".join("%s:%d" % kv for kv in sorted(s["reasons"].items())))))
        print("    m=%d %s %-9s k=%d: %d / %d = %.1f %%%s" % (key + (s["solved"], s["n"], 100.0 * s["solved"] / s["n"],
                                                               "" if ok else "   QUOTA NON RAGGIUNTA (%.0f %%)" % (100 * q))))
        R.count("casi m=%d" % key[0], s["n"])
        R.count("risolti m=%d" % key[0], s["solved"])
        if not ok:
            failed.append(key)
            R.error("quota non raggiunta: m=%d %s %s k=%d: %d/%d < %.0f %% (budget max_espansioni %s, max_secondi %s)"
                    % (key + (s["solved"], s["n"], 100 * q, budget(key[0]), cap)))
    with open(os.path.join(outdir, "strati.tsv"), "w") as fh:
        fh.write("\n".join(tsv) + "\n")
    with open(os.path.join(outdir, "lavori.tsv"), "w") as fh:
        fh.write("\n".join(jobs_tsv) + "\n")
    print("  certificati: NON_PERDE %d, PERDE %d; rapporti in %s" % (totals["NON_PERDE"], totals["PERDE"], outdir))
    if failed and cap != "0":
        print("  NOTA: le quote mancate sono misurate con il limite di %s s per lavoro, non con i soli budget della"
              " specifica (10^7 / 10^8 espansioni)" % cap)
    if os.environ.get("DAMA_SOLVER_A_QUOTE_GLOBALI") == "1":
        if totals["NON_PERDE"] < 1000 or totals["PERDE"] < 300:
            R.error("quote globali non raggiunte: NON_PERDE %d (>= 1000), PERDE %d (>= 300)" % (totals["NON_PERDE"], totals["PERDE"]))
    return R.finish()


if __name__ == "__main__":
    sys.exit(main())
