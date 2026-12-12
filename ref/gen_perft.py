#!/usr/bin/env python3
"""Regenerate ref/PERFT.txt: lines '<canonical fen> <depth> <count>'.

    python3 ref/gen_perft.py [max_initial_depth]     (default 8)

(a) the initial position at depths 1..max_initial_depth;
(b) every example position of REGOLE.md section 8 (E2..E16, with E11 and E15
    split into a/b) at depths 1..5.  E1 is the initial position and is
    covered by (a).
Each line is printed (and flushed) as soon as it is computed.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fen import INITIAL_FEN, parse_fen, to_fen  # noqa: E402
from rules import perft  # noqa: E402
from test_dama_ref import EXAMPLES  # noqa: E402


def main(argv):
    max_initial = int(argv[0]) if argv else 8
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "PERFT.txt")
    jobs = [(INITIAL_FEN, d) for d in range(1, max_initial + 1)]
    for name, fen, _moves, _succ in EXAMPLES:
        if fen != INITIAL_FEN:
            jobs += [(fen, d) for d in range(1, 6)]
    with open(path, "w", encoding="ascii", newline="\n") as out:
        for fen, depth in jobs:
            canonical = to_fen(parse_fen(fen))
            line = "%s %d %d" % (canonical, depth, perft(parse_fen(fen), depth))
            out.write(line + "\n")
            out.flush()
            print(line, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
