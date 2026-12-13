#!/usr/bin/env python3
"""Random positions without captures for either side, with moves (seeded).

Usage: python3 -I posizioni.py <dama_verify> <number> <white_pieces> <black_pieces> [seed] [probability of a king]
Prints one canonical FEN per line; the side to move alternates; about one
piece in four is a king (default).
"""
import random
import subprocess
import sys

V, N, NW, NB = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
rng = random.Random(int(sys.argv[5]) if len(sys.argv) > 5 else 7)
PK = float(sys.argv[6]) if len(sys.argv) > 6 else 0.25


def piece(sq, white):
    king = rng.random() < PK
    if not king and ((white and sq <= 4) or (not white and sq >= 29)):
        king = True
    return ("K" if king else "") + str(sq)


out = []
while len(out) < N:
    sq = rng.sample(range(1, 33), NW + NB)
    side = "W" if len(out) % 2 == 0 else "B"
    fen = "%s:W%s:B%s" % (side, ",".join(piece(s, True) for s in sorted(sq[:NW])),
                          ",".join(piece(s, False) for s in sorted(sq[NW:])))
    r = subprocess.run([V, "batch"], input="maschere %s\n" % fen, capture_output=True, text=True, check=True).stdout
    lines = r.splitlines()
    if len(lines) < 3 or lines[0] != "presa_al_tratto 0" or lines[1] != "presa_avversaria 0" or lines[2] == "mosse_semplici 0":
        continue
    out.append(fen)
print("\n".join(out))
