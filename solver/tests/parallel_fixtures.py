"""Directed donation, transposition and cyclic-witness checks for the standalone pilot."""
import argparse
from pathlib import Path
import subprocess
import tempfile


def fixture(directory, name, rows, expected, recursive=False, cap=100000, threads=7, extra=()):
    graph = directory / (name + ".txt")
    graph.write_text("GRAFO 1\n" + "\n".join(rows) + "\nfine\n")
    dest = directory / name
    cmd = [args.solver, "risolvi", "--threads", str(threads), "--grafo", graph, "--radice", "root",
           "--obiettivo", "W", "--modo", "certo", "--max-espansioni", str(cap),
           "--mib-tabella", "1", "--mib-archivio", "16", *extra, "--uscita", dest]
    run = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if run.returncode not in (0, 4) or run.stdout.split()[0] != expected:
        raise AssertionError((name, run.returncode, run.stdout, run.stderr))
    stats = dict(line.split(" ", 1) for line in (dest / "statistiche.txt").read_text().splitlines())
    if int(stats["espansioni"]) > cap + int(stats["espansioni_supplementari"]):
        raise AssertionError("job-wide cap exceeded")
    if expected != "IGNOTO":
        cert = dest / run.stdout.split()[1]
        check = subprocess.run([args.verify, "cert", "--richiesta", expected, "W", "root",
                                "--grafo", graph, cert], capture_output=True, text=True, timeout=60)
        if check.returncode or check.stdout.splitlines()[0] != "VALIDO":
            raise AssertionError(("rejected witness", name, check.stdout, check.stderr))
    workers = [line.split("\t") for line in (dest / "parallel.tsv").read_text().splitlines()
               if line.startswith("worker\t")]
    if threads == 1:
        assert len(workers) == 1 and int(workers[0][2]) == int(stats["espansioni"])
    if recursive and (max(int(w[5]) for w in workers) < 2 or max(int(w[6]) for w in workers) < 12):
        raise AssertionError(("no recursive deep donation", workers))
    print(name, expected, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("solver")
    parser.add_argument("verify")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        # Lead branch keeps the principal busy. Only its helper can offer the
        # replies under fork2. Both branches meet in a non-loss component.
        rows = ["nodo root W -> stem0"]
        rows += [f"nodo stem{i} W -> stem{i+1}" for i in range(12)]
        rows += ["nodo stem12 B -> lead0 donated", "nodo donated W -> fork2",
                 "nodo fork2 B -> sub0 other0"]
        for prefix in ("lead", "sub", "other"):
            rows += [f"nodo {prefix}{i} W -> {prefix}{i+1}" for i in range(600)]
            rows += [f"nodo {prefix}600 W -> meet"]
        fixture(tmp, "deep_diamond", rows + ["nodo meet B -> loop", "nodo loop W -> meet"], "NON_PERDE", True)
        fixture(tmp, "cycle_escape", ["nodo root B -> a b", "nodo a W -> root",
                "nodo b B -> a lost", "nodo lost W ->"], "PERDE")
        fixture(tmp, "cross_cycle", ["nodo root B -> a b", "nodo a B -> b root",
                "nodo b B -> a root"], "NON_PERDE")
        fixture(tmp, "exact_cap", rows + ["nodo meet B -> loop", "nodo loop W -> meet"], "IGNOTO", cap=16)
        fixture(tmp, "direct_cycle", ["nodo root B -> a", "nodo a W -> root"], "NON_PERDE", threads=1,
                extra=("--sample-period", "1"))
        fixture(tmp, "direct_cap", rows + ["nodo meet B ->"], "IGNOTO", cap=16, threads=1,
                extra=("--resoconto", "leggero"))
