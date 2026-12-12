#!/usr/bin/env python3
"""Audit 2: end-to-end test of `dama_verify cert` on real draughts positions.

For a small start position the whole reachable game graph is built with the
reference generator of ref/ (independent of verify/), and the true values are
computed here (infinite play = draw, no moves = loss):
    NP_X = greatest fixed point, PE_X = least fixed point (ranks = stages).
Then, for random roots in the graph:
  * correct NON_PERDE / PERDE text certificates are built and must be VALIDO;
  * mutated certificates (record dropped, witness changed, rank lowered,
    genre flipped, goal / type swapped, false claims built greedily) are run;
    every VALIDO must be (a) a true claim and (b) pass an independent local
    check written here with the ref/ generator;
  * a share of the certificates is converted to binary with `converti` and
    checked again: the verdict must be the same;
  * with --db (Kingsrow 2-8 folder) and `foglia` records: every leaf value the
    checker accepts is compared with the true value.

usage: fuzz_dama.py <dama_verify> <workdir> <fen> <iterations> [seed] [--db <dir>]
"""
import os
import random
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REF = os.path.join(HERE, "..", "..", "..", "ref")
sys.path.insert(0, os.path.abspath(REF))

from certificati import IstanzaDama  # noqa: E402
from fen import parse_fen, to_fen  # noqa: E402
from position import Position  # noqa: E402
from rules import all_complete_captures  # noqa: E402

RULES = None
_IST = IstanzaDama(None)


class LazySucc(dict):
    """succ of the reachable graph; positions outside it (mutations) are generated on demand by ref/."""
    def __missing__(self, q):
        v = _IST.succ(q)
        self[q] = v
        return v


class LazySide(dict):
    def __missing__(self, q):
        v = _IST.tratto(q)
        self[q] = v
        return v


def other(x):
    return "B" if x == "W" else "W"


def build(fen, limit=60000):
    ist = IstanzaDama(None)
    fen = to_fen(parse_fen(fen))
    order, seen = [fen], {fen}
    i = 0
    while i < len(order):
        for s in ist.succ(order[i]):
            if s not in seen:
                seen.add(s)
                order.append(s)
                if len(order) > limit:
                    raise SystemExit("graph too large")
        i += 1
    succ = {q: ist.succ(q) for q in order}
    side = {q: ist.tratto(q) for q in order}
    return order, side, succ


def solve(order, side, succ, x):
    """PE_X with ranks (stage), by retrograde counting; NP_X = complement."""
    pred = {q: [] for q in order}
    for q in order:
        for s in succ[q]:
            pred[s].append(q)
    rank = {}
    cnt = {q: len(succ[q]) for q in order}
    frontier = [q for q in order if side[q] == x and not succ[q]]
    k = 0
    for q in frontier:
        rank[q] = 0
    while frontier:
        k += 1
        nxt = []
        for s in frontier:
            for q in pred[s]:
                if q in rank:
                    continue
                if side[q] == x:
                    cnt[q] -= 1
                    if cnt[q] == 0:
                        rank[q] = k
                        nxt.append(q)
                else:
                    rank[q] = k
                    nxt.append(q)
        # stage semantics: a node entering at stage k has its needed successors at stages < k
        frontier = list(dict.fromkeys(nxt))
    pe = set(rank)
    np_ = set(order) - pe
    return np_, pe, rank


def rules_hash(exe):
    return subprocess.run([exe, "impronta-regole"], capture_output=True, text=True).stdout.strip()


def header(kind, x, root, db):
    h = ["CERTIFICATO 1", "istanza dama", "tipo " + kind, "obiettivo " + x, "radice " + root,
         "regole " + RULES, "database " + db]
    return h


def correct_np(rng, G, x, root):
    order, side, succ, sol = G
    np_ = sol[x][0]
    recs, todo, seen = {}, [root], {root}
    while todo:
        q = todo.pop()
        if side[q] == x:
            w = rng.choice([s for s in succ[q] if s in np_])
            recs[q] = ("scelta", w, 0)
            nxt = [w]
        else:
            recs[q] = ("tutte", None, 0)
            nxt = succ[q]
        for s in nxt:
            if s not in seen:
                seen.add(s)
                todo.append(s)
    return recs


def correct_pe(rng, G, x, root):
    order, side, succ, sol = G
    pe, rank = sol[x][1], sol[x][2]
    recs, todo, seen = {}, [root], {root}
    while todo:
        q = todo.pop()
        if side[q] != x:
            w = rng.choice([s for s in succ[q] if s in pe and rank[s] < rank[q]])
            recs[q] = ("scelta", w, rank[q])
            nxt = [w]
        else:
            recs[q] = ("tutte", None, rank[q])
            nxt = succ[q]
        for s in nxt:
            if s not in seen:
                seen.add(s)
                todo.append(s)
    return recs


def greedy(rng, G, kind, x, root):
    """A best-effort certificate for a possibly false claim: every reachable node, arbitrary witnesses."""
    order, side, succ, sol = G
    choice = x if kind == "NON_PERDE" else other(x)
    recs, todo, seen = {}, [root], {root}
    while todo and len(recs) < 3000:
        q = todo.pop()
        if side[q] == choice and succ[q]:
            w = rng.choice(succ[q])
            recs[q] = ("scelta", w, rng.randint(0, 50))
            nxt = [w]
        else:
            recs[q] = ("tutte", None, rng.randint(0, 50))
            nxt = succ[q]
        for s in nxt:
            if s not in seen:
                seen.add(s)
                todo.append(s)
    return recs


def text_of(kind, x, root, recs, db="nessuno"):
    lines = header(kind, x, root, db)
    for q, (g, w, r) in recs.items():
        rk = (" rango %d" % r) if kind == "PERDE" else ""
        if g == "scelta":
            lines.append("scelta %s %s%s" % (q, w, rk))
        else:
            lines.append("%s %s%s" % (g, q, rk))
    lines.append("fine")
    return "\n".join(lines) + "\n"


def local_ok(G, kind, x, root, recs):
    """Independent local check (no database leaves)."""
    order, side, succ, sol = G
    if root not in recs:
        return False
    choice = x if kind == "NON_PERDE" else other(x)
    for q, (g, w, r) in recs.items():
        if g == "scelta":
            if side[q] != choice or w not in succ[q] or w not in recs:
                return False
            if kind == "PERDE" and not recs[w][2] < r:
                return False
        elif g == "tutte":
            if side[q] == choice:
                return False
            for s in succ[q]:
                if s not in recs:
                    return False
                if kind == "PERDE" and not recs[s][2] < r:
                    return False
        else:
            return False
    return True


def mutate(rng, G, recs, kind, x):
    order, side, succ, sol = G
    recs = dict(recs)
    keys = list(recs)
    m = rng.randrange(6)
    q = rng.choice(keys)
    g, w, r = recs[q]
    if m == 0 and len(keys) > 1:
        del recs[q]
    elif m == 1 and g == "scelta":
        recs[q] = (g, rng.choice(succ[q]), r)
    elif m == 2:
        recs[q] = (g, w, max(0, r - rng.randint(1, 3)))
    elif m == 3:
        if g == "scelta":
            recs[q] = ("tutte", None, r)
        elif succ[q]:
            recs[q] = ("scelta", rng.choice(succ[q]), r)
    elif m == 4:
        s = rng.choice(order)
        if s not in recs:
            recs[s] = ("tutte", None, rng.randint(0, 9))
    else:
        # flip the side to move of one record's node (a different position)
        p = parse_fen(q)
        f = to_fen(Position(other(p.side), p.board_copy()))
        if f not in recs:
            del recs[q]
            recs[f] = (g, w, r)
    return recs


def run(exe, d, name, text, kind, x, root, db=None, binary=False):
    path = os.path.join(d, name + ".txt")
    with open(path, "w") as f:
        f.write(text)
    if binary:
        b = os.path.join(d, name + ".bin")
        c = subprocess.run([exe, "converti", path, b], capture_output=True, text=True)
        if c.returncode != 0:
            return None
        path = b
    cmd = [exe, "cert", "--richiesta", kind, x, root]
    if db:
        cmd += ["--db", "kingsrow2", db]
    cmd.append(path)
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.stdout.startswith("VALIDO") != (p.returncode == 0):
        raise SystemExit("exit code / verdict mismatch: %r %d" % (p.stdout, p.returncode))
    return p.stdout


def main():
    global RULES
    args = sys.argv[1:]
    db = None
    if "--db" in args:
        i = args.index("--db")
        db = args[i + 1]
        del args[i:i + 2]
    exe, work, fen, n = args[0], args[1], args[2], int(args[3])
    seed = int(args[4]) if len(args) > 4 else 1
    rng = random.Random(seed)
    os.makedirs(work, exist_ok=True)
    RULES = rules_hash(exe)
    order, side, succ = build(fen)
    sol = {x: solve(order, side, succ, x) for x in "WB"}
    for x in "WB":
        assert sol[x][0] | sol[x][1] == set(order)
    side = LazySide(side)
    succ = LazySucc(succ)
    G = (order, side, succ, sol)
    print("graph: %d positions; NP_W %d NP_B %d" % (len(order), len(sol["W"][0]), len(sol["B"][0])))
    stats = dict(valid=0, invalid=0, bad=0, binsame=0)
    for it in range(n):
        root = rng.choice(order)
        x = rng.choice("WB")
        kind = "NON_PERDE" if root in sol[x][0] else "PERDE"
        recs = correct_np(rng, G, x, root) if kind == "NON_PERDE" else correct_pe(rng, G, x, root)
        r = rng.random()
        if r < 0.15:
            pass
        elif r < 0.75:
            for _ in range(rng.randint(1, 3)):
                recs = mutate(rng, G, recs, kind, x)
        elif r < 0.9:
            kind = "PERDE" if kind == "NON_PERDE" else "NON_PERDE"  # false claim, best effort
            recs = greedy(rng, G, kind, x, root)
        else:
            x = other(x)
            kind = "NON_PERDE" if rng.random() < 0.5 else "PERDE"
            recs = greedy(rng, G, kind, x, root)
        text = text_of(kind, x, root, recs)
        binary = rng.random() < 0.3
        out = run(exe, work, "c", text, kind, x, root, binary=False)
        valid = out.startswith("VALIDO")
        if binary:
            out2 = run(exe, work, "c", text, kind, x, root, binary=True)
            # the first error may differ (file order vs key order); the verdict may not
            if out2 is not None and out2.startswith("VALIDO") != out.startswith("VALIDO"):
                print("BINARY/TEXT verdict differ:", out.splitlines()[0], "|", out2.splitlines()[0])
                stats["bad"] += 1
            else:
                stats["binsame"] += 1
        truth = root in (sol[x][0] if kind == "NON_PERDE" else sol[x][1])
        mine = local_ok(G, kind, x, root, recs)
        if valid:
            stats["valid"] += 1
            if not truth or not mine:
                stats["bad"] += 1
                keep = os.path.join(work, "bad%d.txt" % stats["bad"])
                with open(keep, "w") as f:
                    f.write(text)
                print("UNSOUND?", kind, x, root, "truth", truth, "local", mine, "->", keep)
        else:
            stats["invalid"] += 1
            if mine:
                print("rejected but locally valid:", out.strip().splitlines()[0])
    print(stats)

    if db:
        # leaves: each reachable position that passes the structural part of 3.3
        leaves = []
        for q in order:
            p = parse_fen(q)
            if not succ[q] or all_complete_captures(p):
                continue
            if all_complete_captures(Position(other(p.side), p.board_copy())):
                continue
            leaves.append(q)
        rng.shuffle(leaves)
        leaves = leaves[:int(os.environ.get("LEAVES", "20"))]
        wrong = checked = 0
        for q in leaves:
            ok = {}
            for x in "WB":
                text = text_of("NON_PERDE", x, q, {q: ("foglia", None, 0)}, db="kingsrow2 " + DBHASH)
                out = run(exe, work, "f", text, "NON_PERDE", x, q, db=db)
                ok[x] = out.startswith("VALIDO")
                if not ok[x] and "E_FOGLIA_FALSA" not in out:
                    ok[x] = None  # not a leaf
            if ok["W"] is None or ok["B"] is None:
                continue
            checked += 1
            for x in "WB":
                if ok[x] and q not in sol[x][0]:
                    wrong += 1
                    print("DATABASE LEAF ACCEPTED FOR A FALSE CLAIM: NON_PERDE", x, q)
        print("leaves checked %d, false leaves accepted %d" % (checked, wrong))


DBHASH = os.environ.get("DBHASH", "")

if __name__ == "__main__":
    main()
