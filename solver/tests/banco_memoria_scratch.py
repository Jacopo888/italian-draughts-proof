"""Cluster-only isolated component-buffer comparison; reuses the byte checks."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_continuazione as t

with t.Workdir("memoria_componente") as wd:
    t.CERTS = os.path.join(wd, "certificati")
    os.makedirs(t.CERTS)
    t.pause_scratch(wd)
    results = t.verify_many(t.A.verify, t.VER)
    for rc, first in results:
        if rc or not first.startswith("VALIDO"):
            t.R.error("certificato della componente rifiutato: %s" % first)
        else:
            t.R.count("certificati della componente verificati")
sys.exit(t.R.finish())
