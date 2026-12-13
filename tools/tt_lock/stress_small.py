"""Stress of the TT bucket gate on small cyclic graphs with tiny tables (docs/worklog/TABLE_LOCK.md, review).

python3 -IB tools/tt_lock/stress_small.py <dama_solver_par> <dama_verify> [--reps N] [--threads T] [--seed S]

Graphs: the cyclic fixtures of solver/tests/parallel_fixtures.py (cycle_escape, cross_cycle, deep_diamond) and
random cyclic graphs (fixed seeds). Each graph gets a reference result from a 1-thread run with a large table.
Then every (table size, gate) combination runs it --reps times with many threads and a table of 1, 2 or 4
buckets (--voci-tabella 4/8/16), with DAMA_SATURA_RIMPIAZZO=1 and the gate off or on. A run fails if it
crashes, exceeds the timeout (hang), returns a result other than the reference or IGNOTO, or produces a
certificate the verifier rejects. The environment of the caller is passed through (ThreadSanitizer options).
"""
import argparse
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
from collections import Counter


def diamond():
    rows = ["nodo root W -> stem0"]
    rows += [f"nodo stem{i} W -> stem{i+1}" for i in range(12)]
    rows += ["nodo stem12 B -> lead0 donated", "nodo donated W -> fork2", "nodo fork2 B -> sub0 other0"]
    for prefix in ("lead", "sub", "other"):
        rows += [f"nodo {prefix}{i} W -> {prefix}{i+1}" for i in range(60)]
        rows += [f"nodo {prefix}60 W -> meet"]
    return rows + ["nodo meet B -> loop", "nodo loop W -> meet"]


def random_graph(seed, n):
    rng = random.Random(seed)
    names = ["root"] + [f"n{i}" for i in range(1, n)]
    rows = []
    for i, name in enumerate(names):
        side = rng.choice("WB")
        if i and rng.random() < 0.08:
            rows.append(f"nodo {name} {side} ->")  # no moves: the side to move loses
            continue
        k = rng.choice((1, 2, 2, 3, 3, 4))
        kids = sorted({rng.choice(names) for _ in range(k)} - {name}) or [names[(i + 1) % n]]
        rows.append(f"nodo {name} {side} -> " + " ".join(kids))
    return rows


def solve(a, d, name, rows, threads, table, gate, cap, tag):
    graph = d / (name + ".txt")
    if not graph.exists():
        graph.write_text("GRAFO 1\n" + "\n".join(rows) + "\nfine\n")
    dest = d / f"{name}.{tag}"
    size = ["--voci-tabella", str(table)] if table else ["--mib-tabella", "16"]
    cmd = [a.solver, "risolvi", "--threads", str(threads), "--grafo", str(graph), "--radice", "root",
           "--obiettivo", "W", "--modo", "certo", "--max-espansioni", str(cap), *size, "--mib-archivio", "16",
           "--uscita", str(dest)]
    env = dict(os.environ, DAMA_TT_BUCKET_GATE=str(gate), DAMA_SATURA_RIMPIAZZO="1")
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=a.timeout, env=env)
    except subprocess.TimeoutExpired:
        return "HANG", None
    words = r.stdout.split()
    if r.returncode not in (0, 4) or not words:
        return "CRASH", (r.returncode, r.stdout[-500:], r.stderr[-1500:])
    got = words[0]
    if got in ("NON_PERDE", "PERDE"):
        check = subprocess.run([a.verify, "cert", "--richiesta", got, "W", "root", "--grafo", str(graph),
                                str(dest / words[1])], capture_output=True, text=True, timeout=120)
        if check.returncode or check.stdout.splitlines()[:1] != ["VALIDO"]:
            return "REJECTED", (check.stdout[-500:], check.stderr[-500:])
    stats = dict(l.split(" ", 1) for l in (dest / "statistiche.txt").read_text().splitlines() if " " in l)
    subprocess.run(["rm", "-rf", str(dest)])
    return got, int(stats.get("tt_sostituzioni_copie", "0"))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("solver")
    p.add_argument("verify")
    p.add_argument("--reps", type=int, default=20)
    p.add_argument("--threads", type=int, default=7)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--graphs", type=int, default=6, help="random graphs")
    p.add_argument("--timeout", type=int, default=300)
    p.add_argument("--cap", type=int, default=300000)
    a = p.parse_args()
    graphs = {
        "cycle_escape": ["nodo root B -> a b", "nodo a W -> root", "nodo b B -> a lost", "nodo lost W ->"],
        "cross_cycle": ["nodo root B -> a b", "nodo a B -> b root", "nodo b B -> a root"],
        "diamond": diamond(),
    }
    for g in range(a.graphs):
        graphs[f"rand{a.seed}_{g}"] = random_graph(a.seed * 1000 + g, 30 + 25 * g)
    failures = 0
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        for name, rows in graphs.items():
            ref, _ = solve(a, d, name, rows, 1, 0, 0, 10_000_000, "ref")
            if ref not in ("NON_PERDE", "PERDE"):
                print(f"{name}: reference {ref}, graph skipped", flush=True)
                continue
            for table in (4, 8, 16):
                for gate in (0, 1):
                    c, copies = Counter(), 0
                    for rep in range(a.reps):
                        got, info = solve(a, d, name, rows, a.threads, table, gate, a.cap, f"{table}.{gate}.{rep}")
                        c[got] += 1
                        if got in ("NON_PERDE", "PERDE", "IGNOTO"):
                            copies += info or 0
                        if got not in (ref, "IGNOTO"):
                            failures += 1
                            print(f"FAIL {name} entries={table} gate={gate} rep={rep}: {got} (reference {ref}) {info}",
                                  flush=True)
                    print(f"{name} ref={ref} entries={table} gate={gate} {dict(c)} copy_evictions={copies}", flush=True)
    print("STRESS FAILURES", failures)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
