"""Set V2: real positions small enough for the ref oracle (SOLVER 10.2).

Truth: ref/oracolo.py on an explicit graph built with the ref rules:
  - every valid position with one piece per side (both sides to move): the
    closed set of positions with at most one piece per side, built once;
  - a seeded sample of 3-piece and 4-piece positions (and the R1-R5 positions of
    CERTIFICATE_SPEC 8.3), each on its own reachable graph (ref/generatore.py), kept
    when the graph has at most DAMA_SOLVER_MAX_GRAFO (default 20000) positions.
Runs: `database nessuno`, then a fake table with the true values of all the
positions with one piece per side (labels certified). Both goals, both modes.
Expected: the true value, never IGNOTO / PERDE_INDIZIO. Every certificate goes to
dama_verify (with the table when used); the ref checker checks the fake-table
certificates and a sample of the others.
"""

import itertools
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Report, Workdir, parse_args, read_summary, ref_check, run, scale, verify_many  # noqa: E402

A = parse_args(lambda ap: ap.add_argument("--seme", type=int, default=11))
import oracolo  # noqa: E402
import generatore  # noqa: E402
from certificati import IstanzaDama, impronta_regole  # noqa: E402
from grafo import Grafo  # noqa: E402

R = Report("reali_V")
MAXG = int(os.environ.get("DAMA_SOLVER_MAX_GRAFO", "20000"))
# The former default guard (10^6) wasted up to 10^6 expansions per stall on these
# endgames (see README); the tests pin L = 10^4, now also the default.
GUARD = os.environ.get("DAMA_SOLVER_GUARDIA", "10000")


def one_piece_positions():
    out = []
    for s1, s2 in itertools.permutations(range(1, 33), 2):
        for kw, kb in itertools.product((False, True), repeat=2):
            if (not kw and s1 <= 4) or (not kb and s2 >= 29):
                continue
            for side in "WB":
                out.append("%s:W%s%d:B%s%d" % (side, "K" if kw else "", s1, "K" if kb else "", s2))
    return out


def truth_closed(fens):
    """Oracle values of every position reachable from `fens` (one explicit graph)."""
    ist = IstanzaDama(impronta_regole())
    ids, order = {}, []
    for f in fens:
        if f not in ids:
            ids[f] = "n%d" % len(order)
            order.append(f)
    i = 0
    while i < len(order):
        for s in ist.succ(order[i]):
            if s not in ids:
                ids[s] = "n%d" % len(order)
                order.append(s)
        i += 1
    g = Grafo()
    for f in order:
        g.aggiungi(ids[f], ist.tratto(f), [ids[s] for s in ist.succ(f)])
    np_ = {x: oracolo.np_set(g, x) for x in "WB"}
    return {f: {x: ("NON_PERDE" if ids[f] in np_[x] else "PERDE") for x in "WB"} for f in order}


def random_position(rng, n, kings_p=0.5):
    while True:
        squares = rng.sample(range(1, 33), n)
        nw = rng.randint(1, n - 1)
        w, b = [], []
        for i, s in enumerate(squares):
            king = rng.random() < kings_p
            if i < nw:
                king = king or s <= 4
                w.append(("K" if king else "") + str(s))
            else:
                king = king or s >= 29
                b.append(("K" if king else "") + str(s))
        return "%s:W%s:B%s" % (rng.choice("WB"), ",".join(w), ",".join(b))


def canonical(fen):
    from fen import parse_fen, to_fen
    return to_fen(parse_fen(fen))


def main():
    rng = random.Random(A.seme)
    truth = {}
    print("  verita': posizioni con un pezzo per parte ...", flush=True)
    two = [canonical(f) for f in one_piece_positions()]
    t2 = truth_closed(two)
    truth.update({f: t2[f] for f in two})
    print("  verita': %d posizioni a 2 pezzi" % len(two), flush=True)
    sample = ["W:W30:BK26,K27", "W:W30:BK22", "W:WK14:B13", "B:WK14:B10", "B:W30:BK22,K27"]  # R1-R5
    for n, k in ((3, scale(120)), (4, scale(30))):
        got = 0
        tries = 0
        while got < k and tries < 20 * k:
            tries += 1
            f = canonical(random_position(rng, n))
            rc, out, _ = run([A.solver, "raggiungibili", f, "--max", str(MAXG)])
            if out.split()[1].startswith(">"):
                continue
            sample.append(f)
            got += 1
    for f in sample:
        if f in truth:
            continue
        g, idfen, fenid = generatore.grafo_raggiungibile(f)
        truth[f] = {x: ("NON_PERDE" if "n0" in oracolo.np_set(g, x) else "PERDE") for x in "WB"}
    print("  verita': %d posizioni campione (3-4 pezzi, R1-R5)" % len(sample), flush=True)
    roots = two + [f for f in sample if f not in two]
    with Workdir("reali") as wd:
        table = os.path.join(wd, "tabella_2pezzi.txt")
        lines = []
        for f in two:
            side = f[0]
            other = "B" if side == "W" else "W"
            v = "P" if t2[f][side] == "NON_PERDE" and t2[f][other] == "NON_PERDE" else ("V" if t2[f][side] == "NON_PERDE" else "S")
            lines.append("%s %s cert" % (f, v))
        with open(table, "w", newline="\n") as fh:
            fh.write("TABELLA-FINTA 1\ncopertura 1\n" + "\n".join(sorted(lines)) + "\nfine\n")
        jl = os.path.join(wd, "lavori.txt")
        with open(jl, "w") as fh:
            for f in roots:
                for x in "WB":
                    for m in ("indizi", "certo"):
                        fh.write("%s %s %s\n" % (f, x, m))
        for db in ([], ["--db", "finta", table]):
            tag = "finta" if db else "nessuno"
            folder = os.path.join(wd, tag)
            os.makedirs(folder)
            rc, out, err = run([A.solver, "lotto", "--lavori", jl, "--uscita", folder, "--max-espansioni", "10000000",
                                "--voci-tabella", str(1 << 20), "--guardia", GUARD] + db)
            if rc != 0:
                R.error("lotto %s rc=%d %s" % (tag, rc, err[:300]))
            rows = read_summary(os.path.join(folder, "riepilogo.txt"))
            jobs = []
            for row in rows:
                n = row["root"].count(",") + 2
                R.count("%s: casi con %d pezzi" % (tag, n if n <= 4 else 5))
                exp = truth[row["root"]][row["goal"]]
                if row["esito"] != exp:
                    R.error("%s %s %s %s: esito %s, verita' %s" % (tag, row["root"], row["goal"], row["mode"], row["esito"], exp))
                if row["cert"] != "-":
                    jobs.append((row["esito"], row["goal"], row["root"], os.path.join(folder, row["cert"]), None,
                                 ("finta", table) if db else None, None))
            res = verify_many(A.verify, jobs)
            for i, (j, (rc2, first)) in enumerate(zip(jobs, res)):
                R.count("%s: certificati verificati con dama_verify" % tag)
                if first != "VALIDO":
                    R.error("CERTIFICATO RIFIUTATO %s %s -> %s" % (tag, j[:4], first))
                if db or i % 20 == 0:
                    refl = ref_check(j[0], j[1], j[2], j[3], finta_path=table if db else None)
                    R.count("%s: certificati verificati con ref" % tag)
                    if (refl == "VALIDO") != (first == "VALIDO"):
                        R.error("verdetti diversi %s: dama_verify %s, ref %s" % (j[:4], first, refl))
    return R.finish()


if __name__ == "__main__":
    sys.exit(main())
