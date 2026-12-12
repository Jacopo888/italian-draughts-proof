#!/usr/bin/env python3
"""Random valid positions as 'succ <fen>' lines (audit 5 cross-check of the own generator against ref/).

usage: randpos.py <count> <seed>
Mix: sparse king-heavy positions (long king captures, priority rules R2-R4), dense men positions
(openings/middlegames), and positions with men next to the promotion rows.
"""
import random
import sys


def fen(stm, w, b, k):
    def lst(m):
        return ",".join(("K" if s in k else "") + str(s) for s in sorted(m))
    return f"{stm}:W{lst(w)}:B{lst(b)}"


def main():
    n, seed = int(sys.argv[1]), int(sys.argv[2])
    rnd = random.Random(seed)
    out = []
    for i in range(n):
        mode = i % 4
        sq = list(range(1, 33))
        rnd.shuffle(sq)
        if mode == 0:      # sparse, many kings
            nw, nb = rnd.randint(1, 6), rnd.randint(1, 8)
            pk = 0.6
        elif mode == 1:    # dense men
            nw, nb = rnd.randint(6, 12), rnd.randint(6, 12)
            pk = 0.05
        elif mode == 2:    # medium mixed
            nw, nb = rnd.randint(2, 9), rnd.randint(2, 9)
            pk = 0.3
        else:              # kings against many men (long captures)
            nw, nb = rnd.randint(1, 3), rnd.randint(5, 12)
            pk = 0.15
            if rnd.random() < 0.5:
                nw, nb = nb, nw
        w, b, k = set(), set(), set()
        for s in sq:
            if len(w) < nw:
                king = rnd.random() < (0.9 if mode in (0, 3) and len(w) < 2 and nw <= 3 else pk)
                if not king and s <= 4:
                    king = True
                w.add(s)
                if king:
                    k.add(s)
            elif len(b) < nb:
                king = rnd.random() < (0.9 if mode in (0, 3) and len(b) < 2 and nb <= 3 else pk)
                if not king and s >= 29:
                    king = True
                b.add(s)
                if king:
                    k.add(s)
        stm = "W" if rnd.random() < 0.5 else "B"
        out.append("succ " + fen(stm, w, b, k))
    sys.stdout.write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
