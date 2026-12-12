#!/usr/bin/env python3
"""A fake Kingsrow scorer for the tests of docs/CAMPAGNA.md 31, with the interface of campagna/strumenti/kr_punteggi.py:

    kingsrow_finto.py <positions file> <seconds> <scores tsv> [<engines>]

Score for White of a position = (sum of the White squares) - (sum of the Black squares), so the order is known to the
test.  $DAMA_KR_FINTO = "ok" (default) | "fallisce" (exit 3) | "lento" (sleeps 30 s) | "manca" (one position without a
score) | "adagio" (sleeps $DAMA_KR_ADAGIO s, default 3, then as ok).  Every call is appended to $DAMA_KR_FINTO_LOG, if set."""
import os
import sys
import time


def punti(fen):
    _, w, b = fen.split(":")
    n = lambda s: sum(int(x.lstrip("K")) for x in s[1:].split(",") if x)
    return n(w) - n(b)


def main():
    pos, sec, out = sys.argv[1:4]           # sys.argv[4]: engines (unused here)
    modo = os.environ.get("DAMA_KR_FINTO", "ok")
    if os.environ.get("DAMA_KR_FINTO_LOG"):
        with open(os.environ["DAMA_KR_FINTO_LOG"], "a") as f:
            f.write("%s %s %s %d\n" % (modo, sec, pos, len(open(pos).read().split())))
    if modo == "fallisce":
        return 3
    if modo == "lento":
        time.sleep(30)
    if modo == "adagio":                       # docs/CAMPAGNA.md 33: slow enough to see two rounds overlap
        time.sleep(float(os.environ.get("DAMA_KR_ADAGIO", "3")))
    fens = [x for x in open(pos).read().split() if x]
    with open(out, "w") as f:
        f.write("fen\tsecondi\tbianco\trelazione\tstringa\n")
        for i, x in enumerate(fens):
            if modo == "manca" and i == 0:
                f.write("%s\t%s\t-\tmanca\t-\n" % (x, sec))
                continue
            f.write("%s\t%s\t%d\t=\tfinto\n" % (x, sec, punti(x)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
