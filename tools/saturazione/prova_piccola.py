"""Check of the saturation registry (docs/worklog/TABLE_SATURATION.md) on a random game graph, where the answer is known.

usage: prova_piccola.py SOLVER_PAR [--threads N] [--nodes N]

SOLVER_PAR is a measurement build (-DSOLVER_PAR_PROFILE=ON). Every key is sampled (DAMA_SATURA_BITS=0), so the
registry must account for every expansion and every eviction the table itself counts:
  exp == espansioni; first + redo_evict + redo_other == prime_espansioni; kept == riespansioni; kept_unseen == 0;
  evict_open_exp + evict_open_new == tt_sostituzioni_aperte.
With a table larger than the graph nothing is evicted: redo_evict == 0, exit_lost == 0. With a tiny table the
search loses open entries: redo_evict > 0, and never more than the evictions and lost write-backs.
A third run samples 1 key in 16 on the tiny table: its shares must be near the full count's.
"""
import argparse
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from riassunto import read  # noqa: E402


def graph(path, n, seed, width=int(os.environ.get("PP_WIDTH", 200))):
    # A lattice: level l has `width` nodes, node (l, j) moves to (l + 1, j + k mod width), k = 0, 1, 2; sides
    # alternate by level; the last level has no moves (the side to move loses), its sides at random. Its value is
    # a function of the whole lattice, so a proof visits a large part of it, through many transpositions.
    rnd = random.Random(seed)
    levels = max(2, n // width)
    rows = []
    for l in range(levels):
        for j in range(width):
            if l == levels - 1:
                rows.append(f"nodo n{l}_{j} {rnd.choice('WB')} ->")
            else:
                kids = " ".join(f"n{l + 1}_{(j + k) % width}" for k in range(3))
                rows.append(f"nodo n{l}_{j} {'W' if l % 2 == 0 else 'B'} -> {kids}")
    path.write_text("GRAFO 1\n" + "\n".join(rows) + "\nfine\n")


def run(solver, g, dest, mib, threads, bits, cap):
    env = dict(os.environ, DAMA_SATURA="1", DAMA_SATURA_BITS=str(bits), DAMA_SATURA_TRATTO=str(cap // 8))
    cmd = [solver, "risolvi", "--threads", str(threads), "--grafo", str(g), "--radice", "n0_0", "--obiettivo", "W",
           "--modo", "certo", "--max-espansioni", str(cap), "--mib-tabella", str(mib), "--mib-archivio", "256",
           "--chiusura-finale", "no", "--uscita", str(dest)]
    r = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=3600)
    if r.returncode not in (0, 4):
        raise AssertionError((r.returncode, r.stdout, r.stderr))
    return r.stdout.split()[0], read(dest / "saturazione.tsv")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("solver")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--nodes", type=int, default=400000)
    ap.add_argument("--cap", type=int, default=3000000)
    a = ap.parse_args()
    ok = True
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        g = d / "g.txt"
        graph(g, a.nodes, 20261120)
        shares = {}
        for name, mib, bits in (("large", 256, 0), ("tiny", 1, 0), ("tiny_sampled", 1, 4)):
            verdict, s = run(a.solver, g, d / name, mib, a.threads, bits, a.cap)
            t, c = s["total"], s["sum"]
            exact = bits == 0
            checks = {
                "exp == espansioni": c["exp"] == t["espansioni"],
                "first+redo == prime_espansioni":
                    c["first"] + c["redo_evict"] + c["redo_other"] + c.get("redo_indizio", 0) == t["prime_espansioni"],
                "kept == riespansioni": c["kept"] == t["riespansioni"],
                "kept_unseen == 0": c["kept_unseen"] == 0,
                "evictions == tt_sostituzioni_aperte":
                    c["evict_open_exp"] + c["evict_open_new"] == t["tt_sostituzioni_aperte"],
            } if exact else {}
            if name == "large":
                checks["no open eviction"] = t["tt_sostituzioni_aperte"] == 0 and c["redo_evict"] == 0 and c["exit_lost"] == 0
            if name == "tiny":
                checks["redo after eviction seen, each one after an eviction"] = (
                    0 < c["redo_evict"] <= c["evict_open_exp"] + c["exit_lost"])
            shares[name] = {k: c[k] / max(1, c["exp"]) for k in ("first", "kept", "redo_evict", "redo_other")}
            if name == "tiny_sampled":
                checks["sampled shares within 0.05 of the full count"] = all(
                    abs(shares[name][k] - shares["tiny"][k]) < 0.05 for k in shares[name])
            print(name, verdict, "exp", c["exp"], "of", t["espansioni"], "open evictions", t["tt_sostituzioni_aperte"],
                  "shares", {k: round(v, 4) for k, v in shares[name].items()},
                  "lost work per eviction", round(c["lost_work"] / max(1, c["evict_open_exp"]), 2), flush=True)
            for k, v in checks.items():
                print("  ", "OK " if v else "FAIL", k)
                ok &= v
    print("PROVA_PICCOLA", "OK" if ok else "FALLITA")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
