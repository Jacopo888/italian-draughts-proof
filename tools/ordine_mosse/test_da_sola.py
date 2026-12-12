#!/usr/bin/env python3
"""Test of tools/ordine_mosse/da_sola.py with a fake solver (Linux: taskset; skipped elsewhere).

    python3 -I -B tools/ordine_mosse/test_da_sola.py

The fake solver writes the files of `dama_solver risolvi` (first line, statistiche.txt, figli.txt):
a target "closes" after a number of expansions fixed by its FEN, else stops IGNOTO at the budget.
Checks: one registry line per target, resume after a kill without repeating a target, the check
stage, stage B only on the targets open after A, and a cost independent of the budget.
"""

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(QUI, "da_sola.py")

FINTO = r'''#!/usr/bin/env python3
import hashlib, os, sys, time
a = sys.argv
fen = a[a.index("--fen") + 1]; budget = int(a[a.index("--max-espansioni") + 1]); u = a[a.index("--uscita") + 1]
costo = int(hashlib.sha256(fen.encode()).hexdigest()[:6], 16) % 3000      # 0 .. 2999
os.makedirs(u)
time.sleep(float(os.environ.get("FINTO_DORME", "0")))
if costo <= budget:
    print("NON_PERDE certificato.txt"); esp = costo; pn, dn = 0, 9223372036854775808; rc = 0
else:
    print("IGNOTO budget_espansioni"); esp = budget; pn, dn = 17, 5; rc = 4
open(os.path.join(u, "statistiche.txt"), "w").write("espansioni %d\n" % esp)
open(os.path.join(u, "figli.txt"), "w").write("radice %s pn %d dn %d espansioni %d\n" % (fen, pn, dn, esp))
sys.exit(rc)
'''


class Condivisione(unittest.TestCase):
    """da_sola_analisi.condividi: equal shares, stop at the first move that closes."""

    def test_condivisione(self):
        sys.path.insert(0, QUI)
        import da_sola_analisi as D
        mosse = {"a": (10, False), "b": (30, True), "c": (100, True)}
        # a, b, c together: a ends at 10 (30 spent), then b and c: b needs 20 more (40 spent): 70
        self.assertEqual(D.condividi(["a", "b", "c"], [], mosse), (70.0, True))
        # only a: it ends without closing
        self.assertEqual(D.condividi(["a"], [], mosse), (10.0, False))
        # a first, c takes its place: 10 + 100
        self.assertEqual(D.condividi(["a"], ["c"], mosse), (110.0, True))
        # a and c, b waits: a ends (20), b joins: b 30 with c (c had 90 left) -> 30*2 = 60: 80
        self.assertEqual(D.condividi(["a", "c"], ["b"], mosse), (80.0, True))


@unittest.skipUnless(shutil.which("taskset"), "serve taskset (Linux)")
class DaSola(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.solver = os.path.join(self.d, "solver")
        with open(self.solver, "w") as f:
            f.write(FINTO)
        os.chmod(self.solver, 0o755)
        self.lista = os.path.join(self.d, "lista.txt")
        with open(self.lista, "w") as f:
            for i in range(30):
                f.write("b%03d W:W%d:B%d B\n" % (i, 21 + i % 12, 1 + i % 12))
        os.makedirs(os.path.join(self.d, "out", "1"))
        os.makedirs(os.path.join(self.d, "out", "2"))

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def run_da_sola(self, job, *extra, attendi=True, env=None):
        argv = [sys.executable, "-I", "-B", SCRIPT, "--lista", self.lista, "--solver", self.solver, "--db", "/nessuno",
                "--registro", os.path.join(self.d, "out", job, "registro.jsonl"),
                "--precedenti", os.path.join(self.d, "out", "*", "registro.jsonl"), "--tmp", self.d] + list(extra)
        e = dict(os.environ, **(env or {}))
        if attendi:
            return subprocess.run(argv, capture_output=True, text=True, env=e, timeout=300)
        return subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=e, start_new_session=True)

    def registro(self):
        out = []
        for j in ("1", "2"):
            p = os.path.join(self.d, "out", j, "registro.jsonl")
            if os.path.exists(p):
                with open(p) as f:
                    out += [json.loads(l) for l in f if l.strip()]
        return out

    def test_stadi_ripresa_controllo(self):
        # stage A killed half-way in job 1, resumed in job 2: every target exactly once
        p = self.run_da_sola("1", "--stadio", "A", "--budget", "1000", "--paralleli", "2", attendi=False,
                             env={"FINTO_DORME": "0.2"})
        t0 = time.time()
        while time.time() - t0 < 60 and len(self.registro()) < 8:
            time.sleep(0.2)
        os.killpg(p.pid, signal.SIGKILL)
        p.wait()
        prima = len(self.registro())
        self.assertGreater(prima, 0)
        self.assertLess(prima, 30)
        r = self.run_da_sola("2", "--stadio", "A", "--budget", "1000", "--paralleli", "2")
        self.assertEqual(r.returncode, 0, r.stderr)
        a = [x for x in self.registro() if x["stadio"] == "A"]
        self.assertEqual(sorted(x["id"] for x in a), ["b%03d" % i for i in range(30)])
        for x in a:
            self.assertIn(x["esito"], ("NON_PERDE", "IGNOTO"))
            self.assertIsNotNone(x["pn"])
            self.assertEqual(x["espansioni"] <= 1000, True)
        # check stage: 4 targets closed in A, again with a larger budget, same expansions
        r = self.run_da_sola("2", "--stadio", "C", "--budget", "100000", "--controllo", "4", "--paralleli", "2")
        self.assertEqual(r.returncode, 0, r.stderr)
        c = {x["id"]: x["espansioni"] for x in self.registro() if x["stadio"] == "C"}
        self.assertEqual(len(c), 4)
        for x in a:
            if x["id"] in c:
                self.assertEqual(c[x["id"]], x["espansioni"])
        # stage B: only the targets open after A
        r = self.run_da_sola("2", "--stadio", "B", "--budget", "100000", "--solo-aperti", "--paralleli", "2")
        self.assertEqual(r.returncode, 0, r.stderr)
        aperti = {x["id"] for x in a if x["esito"] == "IGNOTO"}
        self.assertTrue(aperti)
        b = [x for x in self.registro() if x["stadio"] == "B"]
        self.assertEqual({x["id"] for x in b}, aperti)
        self.assertTrue(all(x["esito"] == "NON_PERDE" for x in b))   # every fake cost is < 100000


if __name__ == "__main__":
    unittest.main()
