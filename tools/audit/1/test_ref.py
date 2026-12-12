"""Differential test: the project's Python reference (ref/rules.py) against auditor 1's indip.py.
Usage: python test_ref.py <repo root> <seed> <count>
Random positions (any material up to 12 per side, many kings) and random walks from them; compares the sets of
successor FENs. Prints each disagreement and a summary."""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import indip  # noqa: E402

root = sys.argv[1]
sys.path.insert(0, os.path.join(root, 'ref'))
import fen as rfen  # noqa: E402
import rules as rrules  # noqa: E402

seed, count = int(sys.argv[2]), int(sys.argv[3])
rng = random.Random(seed)


def rand_pos():
    p = {}
    free = list(range(1, 33))
    rng.shuffle(free)
    mode = rng.randrange(3)
    if mode == 0:
        wm, bm = rng.randrange(13), rng.randrange(13)
        wk, bk = rng.randrange(13 - wm), rng.randrange(13 - bm)
    elif mode == 1:
        wk, bk, wm, bm = 1 + rng.randrange(8), 1 + rng.randrange(8), rng.randrange(5), rng.randrange(5)
    else:
        wm, bm = 6 + rng.randrange(7), 6 + rng.randrange(7)
        wk, bk = rng.randrange(13 - wm), rng.randrange(13 - bm)
    for kind, cnt in (('w', wm), ('W', wk), ('b', bm), ('B', bk)):
        for _ in range(cnt):
            for i, n in enumerate(free):
                if kind == 'w' and n <= 4:
                    continue
                if kind == 'b' and n >= 29:
                    continue
                p[n] = kind
                free.pop(i)
                break
    return (rng.choice('WB'), p)


bad = 0
npos = 0
for _ in range(count):
    pos = rand_pos()
    for ply in range(30):
        f = indip.to_fen(*pos)
        a = indip.successors(pos)
        b = {rfen.to_fen(q) for q in rrules.successors(rfen.parse_fen(f))}
        npos += 1
        if a != b:
            bad += 1
            print('DISAGREE', f, sorted(a), sorted(b))
        if not a:
            break
        pos = indip.parse_fen(rng.choice(sorted(a)))
print('SUMMARY ref-vs-indip positions=%d disagreements=%d' % (npos, bad))
sys.exit(1 if bad else 0)
