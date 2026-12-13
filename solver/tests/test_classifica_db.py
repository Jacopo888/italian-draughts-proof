"""Equivalence of `classifica` with the checker's valid-leaf predicate (SOLVER 8.5).

8.5.2 counts per number of pieces (2, 3; 4 with DAMA_SOLVER_SCALA >= 1) against
      docs/COHERENCE_SCAN_RESULTS.md "Details" (exercises the core -> egdb_raw
      conversion: squares, colours, side to move);
8.5.1 a seeded sample of positions with 2-8 pieces against
      `dama_verify scansione dettaglio` (class, reason, value);
8.5.3 fake table T1 (R4: B:WK14:B10 must be NON_FOGLIA presa_avversaria);
8.5.4 ablation: no FOGLIA above k pieces, same class at or below k.
Needs DAMA_EGDB_DIR (otherwise exit 77 = skipped) except 8.5.3.
"""

import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Report, parse_args, run, scale  # noqa: E402

A = parse_args(lambda ap: ap.add_argument("--seme", type=int, default=3))
R = Report("classifica_database")

# docs/COHERENCE_SCAN_RESULTS.md, "Details": positions (both sides), no moves,
# capture to move, opponent capture, leaves V / P / S.
EXPECTED = {
    2: (6976, 16, 360, 210, 1318, 4048, 1024),
    3: (392064, 1014, 37996, 22388, 157916, 21004, 151746),
    4: (12418632, 30974, 1916258, 1118308, 3464698, 2690306, 3198088),
}


def classify(fens, db=None, abl=None):
    cmd = [A.solver, "classifica"] + (["--db"] + list(db) if db else []) + (["--ablazione", str(abl)] if abl is not None else [])
    import subprocess
    p = subprocess.run(cmd, input="\n".join(fens).encode(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out = {}
    for line in p.stdout.decode().splitlines():
        t = line.split(" ", 1)
        out[t[0]] = t[1]
    return out


def random_position(rng, n):
    while True:
        squares = rng.sample(range(1, 33), n)
        nw = rng.randint(1, n - 1)
        if nw > 5 or n - nw > 5:
            continue
        w, b = [], []
        for i, s in enumerate(squares):
            king = rng.random() < 0.4
            if i < nw:
                king = king or s <= 4
                w.append(("K" if king else "") + str(s))
            else:
                king = king or s >= 29
                b.append(("K" if king else "") + str(s))
        return "%s:W%s:B%s" % (rng.choice("WB"), ",".join(w), ",".join(b))


def main():
    # 8.5.3 (no real database needed)
    t1 = os.path.join(A.root, "corpus", "certificati", "tabelle", "t1.txt")
    c = classify(["B:WK14:B10", "W:WK14:B13", "B:W30:BK22,K27", "W:W30:BK26,K27"], db=("finta", t1))
    want = {"B:WK14:B10": "NON_FOGLIA presa_avversaria", "W:WK14:B13": "FOGLIA V cert",
            "B:W30:BK22,K27": "NON_FOGLIA non_coperta", "W:W30:BK26,K27": "SENZA_MOSSE"}
    for k, v in want.items():
        R.count("8.5.3 casi della tabella finta")
        if c.get(k) != v:
            R.error("8.5.3 %s: %s invece di %s" % (k, c.get(k), v))
    d = os.environ.get("DAMA_EGDB_DIR")
    if not d:
        print("SALTATO: DAMA_EGDB_DIR non impostata (8.5.1, 8.5.2, 8.5.4 non eseguiti)")
        R.finish()
        return 77
    db = ("kingsrow2", d)
    # 8.5.2
    pieces = [2, 3] + ([4] if float(os.environ.get("DAMA_SOLVER_SCALA", "1")) >= 1 else [])
    for n in pieces:
        rc, out, err = run([A.solver, "conta", "--db", "kingsrow2", d, "--pezzi", str(n)])
        t = out.split()
        got = dict(zip(t[0::2], t[1::2]))
        exp = EXPECTED[n]
        mine = (got["posizioni"], got["senza_mosse"], got["presa_al_tratto"], got["presa_avversaria"], got["foglie_V"],
                got["foglie_P"], got["foglie_S"])
        R.count("8.5.2 conteggi confrontati (%d pezzi)" % n)
        if tuple(int(v) for v in mine) != exp or any(got[k] != "0" for k in ("senza_pezzi", "non_coperte", "sconosciute")):
            R.error("8.5.2 %d pezzi: %s, attesi %s" % (n, out.strip(), exp))
        print("  8.5.2 %s" % out.strip(), flush=True)
    # 8.5.1 sample against dama_verify scansione dettaglio
    rng = random.Random(A.seme)
    per = scale(3)
    for n in range(2, 9):
        fens = [random_position(rng, n) for _ in range(per)]
        mine = classify(fens, db=db)
        for f in fens:
            rc, out, err = run([A.verify, "scansione", "dettaglio", "--db", "kingsrow2", d, f])
            line = [l for l in out.splitlines() if l.startswith("posizione ")]
            if not line:
                R.error("8.5.1 nessuna risposta per %s: %s" % (f, err.strip()))
                continue
            t = line[0].split()
            canon, cls = t[1], t[2:]
            m = mine.get(canon, "?").split()
            if cls[0] == "senza_mosse":
                same = m == ["SENZA_MOSSE"]
            elif cls[0] == "foglia":
                same = m[:2] == ["FOGLIA", cls[1]]
            else:
                same = m == ["NON_FOGLIA", cls[1]]
            R.count("8.5.1 posizioni confrontate")
            if not same:
                R.error("8.5.1 %s: risolutore %s, controllore %s" % (canon, m, cls))
    # 8.5.4 ablation
    for n in range(3, 9):
        fens = [random_position(rng, n) for _ in range(scale(200))]
        full = classify(fens, db=db)
        for k in range(1, n + 1):
            ab = classify(fens, db=db, abl=k)
            for f in full:
                R.count("8.5.4 confronti")
                if n > k and ab[f].startswith("FOGLIA"):
                    R.error("8.5.4 foglia oltre k=%d: %s" % (k, f))
                if n <= k and ab[f] != full[f]:
                    R.error("8.5.4 classe diversa con k=%d: %s %s %s" % (k, f, ab[f], full[f]))
                if n > k and full[f].startswith("FOGLIA") and ab[f] != "NON_FOGLIA ablazione":
                    R.error("8.5.4 motivo atteso 'ablazione': %s %s" % (f, ab[f]))
    return R.finish()


if __name__ == "__main__":
    sys.exit(main())
