"""Find a small deterministic counterexample to full == light reporting.

No database or timings. Temporary worker output stays in the authorised test
directory; only a graph fixture is kept in manager/tests/fixtures.
"""
import os
import sys
import random
import subprocess
import tempfile
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "ref"))
import generatore

solver = os.environ["DAMA_SOLVER"]
tmp = os.environ["DAMA_GESTORE_TMP"]
os.makedirs(tmp, exist_ok=True)
with tempfile.TemporaryDirectory(dir=tmp) as d:
    for i in range(240):
        seed = 2026111500 + i
        g = generatore.grafo_casuale(random.Random(seed), 30, p_db=0.0)
        p = os.path.join(d, "g.txt")
        with open(p, "w") as f:
            f.write(g.testo())
        root = g.ordine[0]
        budget = (1, 2, 3, 5, 8, 13)[i % 6]
        base = [solver, "risolvi", "--grafo", p, "--radice", root, "--obiettivo", "W",
                "--modo", "certo", "--max-espansioni", str(budget), "--voci-tabella", "64",
                "--guardia", "1", "--espansioni-forzate", "4", "--certificati-figli"]
        results = []
        for report in ("completo", "leggero"):
            out = os.path.join(d, report)
            shutil.rmtree(out, ignore_errors=True)
            r = subprocess.run(base + ["--resoconto", report, "--uscita", out], capture_output=True, text=True)
            if r.returncode not in (0, 4):
                raise RuntimeError(r.stderr)
            with open(os.path.join(out, "esito.txt")) as f:
                results.append(next(s.strip() for s in f if s.startswith("esito ")))
        if results[0] != results[1]:
            def different():
                with open(p, "w") as f:
                    f.write(g.testo())
                found = []
                for report in ("completo", "leggero"):
                    out = os.path.join(d, report)
                    shutil.rmtree(out, ignore_errors=True)
                    r = subprocess.run(base + ["--resoconto", report, "--uscita", out], capture_output=True, text=True)
                    if r.returncode not in (0, 4):
                        return False
                    with open(os.path.join(out, "esito.txt")) as f:
                        found.append(next(s.strip() for s in f if s.startswith("esito ")))
                return found == results

            changed = True
            while changed:
                changed = False
                for node in g.ordine:
                    for edge in list(g.succ[node]):
                        previous = list(g.succ[node])
                        g.succ[node].remove(edge)
                        if different():
                            changed = True
                        else:
                            g.succ[node] = previous
            seen, stack = {root}, [root]
            while stack:
                for child in g.succ[stack.pop()]:
                    if child not in seen:
                        seen.add(child)
                        stack.append(child)
            order = list(g.ordine)
            g.ordine = [n for n in g.ordine if n in seen]
            if not different():
                g.ordine = order
            with open(p, "w") as f:
                f.write(g.testo())
            dest = os.path.join(ROOT, "manager", "tests", "fixtures")
            os.makedirs(dest, exist_ok=True)
            shutil.copyfile(p, os.path.join(dest, "gestore3_resoconto.grafo"))
            print("FOUND", seed, root, budget, results, flush=True)
            break
    else:
        print("No outcome counterexample in 240 graphs; do not claim one.", flush=True)
        sys.exit(1)
