"""Shared helpers of the solver tests (docs/RISOLUTORE.md section 10).

Every certificate produced by any test goes through `dama_verify cert`; for the
abstract instance and the fake tables also through the Python checker of ref/
(in process), which must give the same verdict (10, general rule).
"""

import argparse
import concurrent.futures as cf
import os
import shutil
import subprocess
import sys
import tempfile

WORKERS = int(os.environ.get("DAMA_SOLVER_PROCESSI", "2"))  # parallel checker processes (machine shared)


def parse_args(extra=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--solver", required=True)
    ap.add_argument("--verify", required=True)
    ap.add_argument("--root", required=True)
    if extra:
        extra(ap)
    a = ap.parse_args()
    a.root = os.path.abspath(a.root)
    sys.path.insert(0, os.path.join(a.root, "ref"))
    return a


def scale(default):
    """Test sizes scale with DAMA_SOLVER_SCALA (a float, default 1)."""
    try:
        f = float(os.environ.get("DAMA_SOLVER_SCALA", "1"))
    except ValueError:
        f = 1.0
    return max(1, int(round(default * f)))


class Workdir:
    """A temporary folder under the build tree (not on C:), removed at the end."""

    def __init__(self, tag):
        base = os.path.join(os.path.expanduser("~"), "dama-build", "solver", "test_tmp")
        os.makedirs(base, exist_ok=True)
        self.path = tempfile.mkdtemp(prefix=tag + "_", dir=base)

    def __enter__(self):
        return self.path

    def __exit__(self, *exc):
        if os.environ.get("DAMA_SOLVER_TIENI") != "1":
            shutil.rmtree(self.path, ignore_errors=True)


def run(cmd, timeout=None):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


def read_summary(path):
    """riepilogo.txt of `dama_solver lotto` -> list of dicts."""
    out = []
    with open(path) as f:
        for line in f:
            t = line.split()
            d = {"i": int(t[0]), "root": t[1], "goal": t[2], "mode": t[3], "esito": t[4], "motivo": t[5],
                 "cert": t[6], "hash": t[7], "autoverifica": t[8]}
            k = 9
            while k + 1 < len(t):
                d[t[k]] = t[k + 1]
                k += 2
            out.append(d)
    return out


def verify_cmd(verify, tipo, goal, root, cert, grafo=None, db=None, pacchetto=None):
    cmd = [verify, "cert", "--richiesta", tipo, goal, root]
    if grafo:
        cmd += ["--grafo", grafo]
    if db:
        cmd += ["--db"] + list(db)
    if pacchetto:
        cmd += ["--pacchetto", pacchetto]
    cmd.append(cert)
    return cmd


def verify_many(verify, jobs):
    """jobs: list of (tipo, goal, root, cert, grafo, db, pacchetto) -> list of (rc, first line)."""
    def one(j):
        rc, out, err = run(verify_cmd(verify, *j))
        first = out.splitlines()[0] if out else ("STDERR " + err.strip())
        return rc, first
    with cf.ThreadPoolExecutor(max_workers=WORKERS) as ex:
        return list(ex.map(one, jobs))


_ref_cache = {}


def ref_check(tipo, goal, root, cert_path, grafo_path=None, finta_path=None, pacchetto=()):
    """The Python checker of ref/, in process. Returns the first output line."""
    import certificati
    from grafo import leggi_grafo
    with open(cert_path, "rb") as f:
        main = f.read()
    files = []
    for p in pacchetto:
        with open(p, "rb") as f:
            files.append(f.read())
    if grafo_path is not None:
        key = ("g", grafo_path)
        if key not in _ref_cache:
            with open(grafo_path, "rb") as f:
                _ref_cache[key] = certificati.IstanzaAstratta(leggi_grafo(f.read()))
        ist = _ref_cache[key]
    else:
        key = ("d", finta_path)
        if key not in _ref_cache:
            tab = None
            if finta_path is not None:
                with open(finta_path, "rb") as f:
                    tab = certificati.TabellaFinta(f.read())
            _ref_cache[key] = certificati.IstanzaDama(certificati.impronta_regole(), tab)
        ist = _ref_cache[key]
    esito = certificati.verifica(ist, (tipo, goal, root), main, files)
    return esito.riga()


class Report:
    def __init__(self, name):
        self.name = name
        self.fail = []
        self.counts = {}

    def count(self, key, n=1):
        self.counts[key] = self.counts.get(key, 0) + n

    def error(self, msg):
        self.fail.append(msg)
        if len(self.fail) <= 40:
            print("ERRORE:", msg, flush=True)

    def finish(self):
        print("== %s" % self.name)
        for k in sorted(self.counts):
            print("  %s: %d" % (k, self.counts[k]))
        if self.fail:
            print("  ERRORI: %d" % len(self.fail))
            return 1
        print("  OK")
        return 0
