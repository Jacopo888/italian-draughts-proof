#!/usr/bin/env python3
"""Audit 2: Kingsrow values against the true values on small reachable graphs.

The whole graph reachable from <fen> is built with ref/ (reference rules), the
true value of every position is computed by fixed points (infinite play =
draw), and every position that passes the structural part of the leaf
predicate (CERTIFICATE_SPEC 3.3 steps 1-4: moves exist, no capture for either side,
both sides have pieces) is looked up with `egdb_tool --pigra batch`.
Prints the mismatches (a leaf whose label is not the true value) and counts.

usage: dbtruth.py <egdb_tool> <db dir> <fen> [<fen> ...]
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..", "ref")))
sys.path.insert(0, HERE)

from fen import parse_fen  # noqa: E402
from position import Position  # noqa: E402
from rules import all_complete_captures  # noqa: E402
from fuzz_dama import build, other, solve  # noqa: E402


def main():
    tool, db, fens = sys.argv[1], sys.argv[2], sys.argv[3:]
    for fen in fens:
        order, side, succ = build(fen, limit=400000)
        sol = {x: solve(order, side, succ, x) for x in "WB"}
        leaves = []
        for q in order:
            p = parse_fen(q)
            if not succ[q] or all_complete_captures(p):
                continue
            if all_complete_captures(Position(other(p.side), p.board_copy())):
                continue
            if not any(c == "W" for _r, (c, _k) in p.pieces()) or not any(c == "B" for _r, (c, _k) in p.pieces()):
                continue
            leaves.append(q)
        out = subprocess.run([tool, "--pigra", "batch", db], input="\n".join(leaves) + "\n",
                             capture_output=True, text=True).stdout.split()
        assert len(out) == len(leaves), (len(out), len(leaves))
        counts = {}
        bad = 0
        for q, v in zip(leaves, out):
            x = side[q]
            if q in sol[other(x)][1]:
                t = "WIN"
            elif q in sol[x][1]:
                t = "LOSS"
            else:
                t = "DRAW"
            counts[(t, v)] = counts.get((t, v), 0) + 1
            if v in ("WIN", "LOSS", "DRAW") and v != t:
                bad += 1
                if bad <= 10:
                    print("MISMATCH", q, "true", t, "kingsrow", v)
        print(fen, "positions", len(order), "leaves", len(leaves), "mismatches", bad,
              "table(true,kingsrow)", sorted(counts.items()))


if __name__ == "__main__":
    main()
