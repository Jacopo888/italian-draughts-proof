"""Stored output reference for the pilot options, frozen before speed changes.

Only generator/build provenance, time and memory are normalized. Certificate
hashes embedded in names and result files are rewritten to the hashes of the
same certificates without their generator line. All remaining result bytes
and every deterministic statistic are covered. Run --genera FILE exclusively
with the frozen baseline executable, then review/store FILE.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Report, Workdir, parse_args, run, verify_cmd

HERE = os.path.dirname(os.path.abspath(__file__))
A = parse_args(lambda ap: ap.add_argument("--genera"))
R = Report("raccomandate")
OPTIONS = ["--lab-mobilita", "entrambi", "--lab-valutazione", "quiete", "--lab-val-a", "32", "--lab-val-b", "4",
           "--epsilon", "1/4", "--mib-tabella", "32", "--formato", "testo", "--certificati-figli"]


from worker_files import snapshot


def main():
    expected = {} if A.genera else json.load(open(os.path.join(HERE, "raccomandate_attese.json")))
    actual = {}
    db = os.environ.get("DAMA_EGDB_DIR")
    for line in open(os.path.join(HERE, "benchmark_posizioni.txt")):
        t = line.split("#", 1)[0].split()
        if not t:
            continue
        name, fen, goal, mode, dbk, abl, _ = t
        if dbk == "kingsrow2" and not db:
            continue
        dbargs = ["--db", "kingsrow2", db, "--ablazione", abl] if dbk == "kingsrow2" else []
        with Workdir("raccomandate") as w:
            d = os.path.join(w, "o")
            rc, so, se = run([A.solver, "risolvi", "--fen", fen, "--obiettivo", goal, "--modo", mode,
                              "--max-espansioni", "200003", "--uscita", d] + OPTIONS + dbargs)
            if rc not in (0, 4):
                R.error("%s codice %d: %s" % (name, rc, se[:200]))
                continue
            actual[name] = snapshot(d)
            # Verify every root and child certificate, including their own roots.
            for base, _, names in os.walk(d):
                for n in names:
                    p = os.path.join(base, n)
                    b = open(p, "rb").read()
                    if not b.startswith(b"CERTIFICATO "):
                        continue
                    fields = dict(l.split(" ", 1) for l in b.decode().splitlines() if " " in l)
                    vrc, vso, vse = run(verify_cmd(A.verify, fields["tipo"], fields["obiettivo"], fields["radice"], p,
                                                   db=("kingsrow2", db) if dbargs else None))
                    if vrc or not vso.startswith("VALIDO"):
                        R.error("%s: certificato rifiutato %s" % (name, vso + vse))
                    else:
                        R.count("certificati verificati")
            if not A.genera and actual[name] != expected.get(name):
                different = sorted(k for k in set(actual[name]) | set(expected.get(name, {}))
                                   if actual[name].get(k) != expected.get(name, {}).get(k))
                R.error("%s diverso dal riferimento: %s" % (name, ", ".join(different)))
            else:
                R.count("lavori identici al riferimento")
    if A.genera:
        with open(A.genera, "w") as f:
            json.dump(actual, f, indent=2, sort_keys=True)
            f.write("\n")
    return R.finish()


if __name__ == "__main__":
    sys.exit(main())
