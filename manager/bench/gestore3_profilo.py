"""Synthetic campaign-scale profile. Run timings only in a cluster job.

Shapes: a long unresolved chain (fixed-point worst case), a broad frontier
(selection/window fill), and a journal state with ten attempts per node.
Every result includes construction time, decision time and peak RSS.
"""
import argparse
import importlib.util
import cProfile
import hashlib
import io
import json
import os
import pstats
import resource
import sys
import time


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manager", required=True)
    ap.add_argument("--shape", choices=("chain", "frontier", "state"), required=True)
    ap.add_argument("--nodes", type=int, required=True, help="upper nodes (state: each has --attempts jobs)")
    ap.add_argument("--attempts", type=int, default=10)
    ap.add_argument("--decisions", type=int, default=1)
    ap.add_argument("--flag-only", action="store_true")
    ap.add_argument("--profile")
    ap.add_argument("--scansioni", action="store_true",
                    help="the fixed points as they were before this review (quadratic scans), for before/after")
    a = ap.parse_args()
    sys.path.insert(0, os.path.abspath(a.manager))
    from gestore.continuo import GestoreContinuo
    from gestore.config import Config
    from gestore.istanza import Classe
    from gestore.principale import Stato
    from gestore.registro import Voce
    from gestore.superiore import Superiore
    if a.scansioni:
        spec = importlib.util.spec_from_file_location("points", os.path.join(os.path.dirname(__file__), "gestore3_punti.py"))
        points = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(points)
        Superiore.punto_fisso_np = points.punto_fisso_np
        Superiore.punto_fisso_pe = points.punto_fisso_pe
        Superiore.punto_fisso_indizi = points.punto_fisso_indizi
    n = a.nodes
    t0 = time.perf_counter()
    if a.shape == "state":
        s = Stato()
        for i in range(n):
            s.applica(Voce(i + 1, 1, "NODO", ["n%d" % i, "-"]))
        for i in range(n * a.attempts):
            node = "n%d" % (i // a.attempts)
            id_ = "%064x" % i
            s.applica(Voce(n + i * 2 + 1, 1, "LAVORO", [id_, node, "indizi", "1000", str(i % a.attempts + 1), "-"]))
            s.applica(Voce(n + i * 2 + 2, 1, "ESITO", [id_, "IGNOTO", "-", "-"]))
        built = time.perf_counter()
        print(json.dumps({"stage": "built", "nodes": n, "jobs": n * a.attempts,
                          "build_s": built - t0, "rss_peak_gib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 * 1024)}), flush=True)
        text = json.dumps(s.a_dati(), separators=(",", ":"))
        signature = hashlib.sha256(text.encode()).hexdigest()
        end = time.perf_counter()
    else:
        class Instance:
            def tratto(self, node):
                return "B" if a.shape == "frontier" and node == 0 else "W"

            def successori(self, node):
                return list(range(1, n)) if a.shape == "frontier" and node == 0 else [node + 1]

        g = GestoreContinuo(".")
        g.cfg, g.st = Config(), Stato()
        g.cfg.politica, g.cfg.obiettivo, g.cfg.budget_max = "pn", "W", 1000000
        g.G = Superiore(Instance(), "W", "indizi")
        cl = Classe("NON_FOGLIA")
        for i in range(n):
            g.G.aggiungi(i, None, cl)
        if a.shape == "frontier":
            g.G.segna_interno(0)
        else:
            for i in range(n - 1):
                g.G.segna_interno(i)
        estimates = {}
        g.stima = lambda node: estimates.get(node, (1, 1))
        built = time.perf_counter()
        print(json.dumps({"stage": "built", "nodes": n, "build_s": built - t0,
                          "rss_peak_gib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 * 1024)}), flush=True)
        profile = cProfile.Profile() if a.profile else None
        if profile:
            profile.enable()
        chosen = []
        for _ in range(a.decisions):
            _, st, np_, pe = g.valuta()
            rows = g.decidi(st, np_, pe)
            node = rows[0][1][1] if rows else None
            chosen.append(node)
            if node is not None:
                if a.flag_only:
                    g.in_volo[node] += 1
                else:
                    estimates[node] = (2, 2)
                    g.versione += 1
        if profile:
            profile.disable()
            out = io.StringIO()
            pstats.Stats(profile, stream=out).strip_dirs().sort_stats("cumulative").print_stats(20)
            with open(a.profile, "w") as f:
                f.write(out.getvalue())
        end = time.perf_counter()
        signature = hashlib.sha256(json.dumps(chosen).encode()).hexdigest()
    print(json.dumps({"shape": a.shape, "nodes": n, "jobs": n * a.attempts if a.shape == "state" else None,
                      "decisions": a.decisions, "flag_only": a.flag_only,
                      "build_s": built - t0, "work_s": end - built,
                      "rss_peak_gib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 * 1024),
                      "selection_sha": signature}, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
