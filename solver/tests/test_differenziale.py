"""Differential test df-pn vs the trivial solver (RISOLUTORE 10.5).

Random abstract graphs (1-30 nodes) and small real positions (2-4 pieces, no
database and the 2-piece fake table): for each node/position, both goals and
both modes,
  mode indizi: NON_PERDE <=> v1 = NON_PERDE; PERDE => v2 = PERDE; PERDE_INDIZIO => v1 = PERDE
  mode certo : NON_PERDE <=> v2 = NON_PERDE; PERDE <=> v2 = PERDE
with v1 / v2 the trivial solver in mode indizi / certo. The trivial fixed point is
itself compared with the literal recursion of 10.5 (graphs up to 12 nodes) and
with the ref oracle (graphs without db lines). Certificates go to dama_verify.
"""

import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Report, Workdir, parse_args, read_summary, run, scale, verify_many  # noqa: E402

A = parse_args(lambda ap: ap.add_argument("--seme", type=int, default=5))
import generatore  # noqa: E402
import oracolo  # noqa: E402

R = Report("differenziale")


def banale(args):
    rc, out, err = run([A.solver, "banale"] + args)
    if rc != 0:
        R.error("banale rc=%d %s" % (rc, err))
        return {}
    res = {}
    for line in out.splitlines():
        t = line.split()
        res[t[0]] = {kv.split("=")[0]: kv.split("=")[1] for kv in t[1:]}
    return res


def compare(rows, triv, tag):
    for row in rows:
        v = triv.get(row["root"])
        if v is None:
            continue
        g = row["goal"]
        v1 = v[g + "i"]
        v2 = v[g + "c"]
        e = row["esito"]
        R.count("confronti")
        if v1 == "TROPPO_GRANDE":
            R.count("saltati (grafo esplicito troppo grande)")
            continue
        if row["mode"] == "indizi":
            bad = ((e == "NON_PERDE") != (v1 == "NON_PERDE")) or (e == "PERDE" and v2 != "PERDE") or \
                  (e == "PERDE_INDIZIO" and v1 not in ("PERDE", "PERDE_INDIZIO")) or e == "IGNOTO"
        else:
            bad = ((e == "NON_PERDE") != (v2 == "NON_PERDE")) or ((e == "PERDE") != (v2 == "PERDE"))
        if bad:
            R.error("%s %s %s %s: df-pn %s, banale v1=%s v2=%s" % (tag, row["root"], g, row["mode"], e, v1, v2))


def main():
    rng = random.Random(A.seme)
    with Workdir("diff") as wd:
        jobs = []
        # abstract graphs
        for i in range(scale(600)):
            g = generatore.grafo_casuale(rng, n=rng.randint(1, 30))
            gp = os.path.join(wd, "g%d.txt" % i)
            with open(gp, "w", newline="\n") as f:
                f.write(g.testo())
            folder = os.path.join(wd, "g%d" % i)
            os.makedirs(folder)
            run([A.solver, "lotto", "--grafo", gp, "--tutti", "--uscita", folder, "--max-espansioni", "1000000",
                 "--voci-tabella", "65536"])
            rows = read_summary(os.path.join(folder, "riepilogo.txt"))
            triv = banale(["--grafo", gp, "--tutti"])
            compare(rows, triv, "grafo %s" % gp)
            # trivial fixed point vs recursion of 10.5 and vs the oracle
            if len(g.ordine) <= 12:
                rec = banale(["--grafo", gp, "--tutti", "--ricorsivo"])
                for q in g.ordine:
                    for k in ("Wi", "Wc", "Bi", "Bc"):
                        a = triv[q][k]
                        a = "PERDE" if a.startswith("PERDE") else a
                        R.count("banale: punto fisso vs ricorsione")
                        if a != rec[q][k]:
                            R.error("banale %s %s %s: punto fisso %s, ricorsione %s" % (gp, q, k, triv[q][k], rec[q][k]))
            if not g.db:
                for x in "WB":
                    NP = oracolo.np_set(g, x)
                    for q in g.ordine:
                        R.count("banale vs oracolo")
                        if (triv[q][x + "i"] == "NON_PERDE") != (q in NP):
                            R.error("banale vs oracolo %s %s %s" % (gp, q, x))
            for row in rows:
                if row["cert"] != "-":
                    jobs.append((row["esito"], row["goal"], row["root"], os.path.join(folder, row["cert"]), gp, None, None))
        # small real positions
        fens = []
        for npieces in (2, 3, 4):
            for _ in range(scale(25)):
                fens.append(random_position(rng, npieces))
        jl = os.path.join(wd, "lavori.txt")
        with open(jl, "w") as f:
            for fen in fens:
                for x in "WB":
                    for m in ("indizi", "certo"):
                        f.write("%s %s %s\n" % (fen, x, m))
        table = os.path.join(wd, "t2pezzi.txt")
        make_two_piece_table(table)
        for db in ([], ["--db", "finta", table]):
            folder = os.path.join(wd, "reali%d" % len(db))
            os.makedirs(folder)
            rc, out, err = run([A.solver, "lotto", "--lavori", jl, "--uscita", folder, "--max-espansioni", "2000000",
                                "--voci-tabella", str(1 << 20)] + db)
            rows = read_summary(os.path.join(folder, "riepilogo.txt"))
            triv = banale(db + ["--fen-file", jl, "--max-nodi", "50000"])
            compare(rows, triv, "reale" + (" finta" if db else ""))
            for row in rows:
                if row["cert"] != "-":
                    jobs.append((row["esito"], row["goal"], row["root"], os.path.join(folder, row["cert"]), None,
                                 tuple(db[1:]) if db else None, None))
        res = verify_many(A.verify, jobs)
        for j, (rc, first) in zip(jobs, res):
            R.count("certificati verificati con dama_verify")
            if first != "VALIDO":
                R.error("CERTIFICATO RIFIUTATO %s -> %s" % (j[:4], first))
    return R.finish()


def random_position(rng, n):
    while True:
        squares = rng.sample(range(1, 33), n)
        nw = rng.randint(1, n - 1)
        w, b = [], []
        for i, s in enumerate(squares):
            king = rng.random() < 0.5
            if i < nw:
                if s <= 4:
                    king = True
                w.append(("K" if king else "") + str(s))
            else:
                if s >= 29:
                    king = True
                b.append(("K" if king else "") + str(s))
        return "%s:W%s:B%s" % (rng.choice("WB"), ",".join(w), ",".join(b))


def make_two_piece_table(path):
    """Fake table with the true values of all positions with one piece per side
    (computed by the trivial solver on the explicit graph: with one piece each
    the values are exact), certified."""
    import itertools
    lines = []
    fens = []
    for s1, s2 in itertools.permutations(range(1, 33), 2):
        for kw, kb in itertools.product((False, True), repeat=2):
            if not kw and s1 <= 4:
                continue
            if not kb and s2 >= 29:
                continue
            for side in "WB":
                fens.append("%s:W%s%d:B%s%d" % (side, "K" if kw else "", s1, "K" if kb else "", s2))
    # canonical form of core: run them through 'classifica' (prints canonical FEN)
    p = os.path.join(os.path.dirname(path), "fens2.txt")
    with open(p, "w") as f:
        f.write("\n".join(fens) + "\n")
    out = run([A.solver, "banale", "--fen-file", p])[1]
    for line in out.splitlines():
        t = line.split()
        fen, d = t[0], {kv.split("=")[0]: kv.split("=")[1] for kv in t[1:]}
        side = fen[0]
        other = "B" if side == "W" else "W"
        # value for the side to move from the two goals
        if d[side + "c"] == "NON_PERDE" and d[other + "c"] == "NON_PERDE":
            v = "P"
        elif d[side + "c"] == "NON_PERDE":
            v = "V"
        else:
            v = "S"
        lines.append("%s %s cert" % (fen, v))
    with open(path, "w", newline="\n") as f:
        f.write("TABELLA-FINTA 1\ncopertura 1\n" + "\n".join(sorted(set(lines))) + "\nfine\n")


if __name__ == "__main__":
    sys.exit(main())
