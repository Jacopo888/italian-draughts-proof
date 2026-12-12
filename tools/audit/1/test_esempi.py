"""Checks the independent generator (indip.py) against the worked examples E1-E16 of docs/REGOLE.md 8,
plus extra hand-built cases for each priority level, both colours (mirrored)."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from indip import parse_fen, to_fen, successors, captures_with_keys

# (fen, expected number of successor positions, optional expected successor fen set)
CASES = [
    ('W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12', 7, None),  # E1
    ('W:W7,K14,28:B1', 8, None),                       # E2
    ('W:W29:B10,18,19,26', 1, {'B:W6:B19'}),            # E3
    ('W:WK21,31:B10,18,27', 1, {'B:W6,K21:B'}),          # E4
    ('W:WK23,31:B19,26,27', 1, {'B:WK21,31:B19'}),       # E5
    ('W:WK23:B19,K28', 1, {'B:WK32:B19'}),               # E6
    ('W:WK30:B10,12,18,K20,K26,27', 1, {'B:WK5:B12,K20,27'}),   # E7
    ('W:WK30:B10,K12,K18,20,K26,K27', 1, {'B:WK5:BK12,20,K27'}),  # E8
    ('W:WK30:BK10,12,K18,20,26,K27', 1, {'B:WK5:B12,20,K27'}),  # E9
    ('W:WK31:B18,20,K27,K28', 2, {'B:WK13:B20,K28', 'B:WK15:B18,K27'}),  # E10
    ('W:W22:BK18', 1, {'B:W19:BK18'}),                   # E11a
    ('B:W22:BK18', 1, {'W:W:BK27'}),                     # E11b
    ('W:W10:B6,7', 1, {'B:WK3:B7'}),                     # E12
    ('W:WK27:B1,14,15,22,K23', 1, {'B:WK27:B1'}),        # E13
    ('W:WK22:B4,10,11,18,19,26', 1, {'B:WK29:B4'}),      # E14
    ('W:W30:BK26,K27', 0, set()),                        # E15a
    ('W:W29:B22,25,26', 0, set()),                       # E15b
    ('B:W14,15,23:B11', 1, {'W:W14:B27'}),               # E16
]


def mirror(fen):
    """Colour-swap + 180 degree rotation: square n -> 33-n, white<->black, stm swapped."""
    stm, p = parse_fen(fen)
    q = {}
    for n, x in p.items():
        q[33 - n] = {'w': 'b', 'W': 'B', 'b': 'w', 'B': 'W'}[x]
    return to_fen('B' if stm == 'W' else 'W', q)


def main():
    bad = 0
    for fen, n, exp in CASES:
        for f, e in ((fen, exp), (mirror(fen), None if exp is None else {mirror(x) for x in exp})):
            got = successors(parse_fen(f))
            ok = len(got) == n and (e is None or got == e)
            if not ok:
                bad += 1
                print('FAIL', f, n, e, '->', sorted(got))
                for k in captures_with_keys(parse_fen(f)):
                    print('   ', k)
    print('examples: %d failures' % bad)
    return bad


if __name__ == '__main__':
    sys.exit(1 if main() else 0)
