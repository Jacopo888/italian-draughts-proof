"""Candidate roots for the mini-pilot (docs/worklog/CHAIN_PROFILE.md, section 1).

Plays seeded games from the initial position with a plausible policy and keeps
quiet positions with 11-13 pieces and balanced material.

Policy (untrusted, only to choose test positions): three plies of material
look-ahead. For each move m of the side to move, the opponent answers with the
reply that is best for it, then we answer with our best move; the value of m is
the material balance after those three plies (man 1, king 2.5) plus a small
bonus for advanced men. The move
is chosen uniformly among the moves within 0.25 of the best value, with a
seeded random generator. Captures are compulsory anyway (the trusted generator
`dama_verify batch` gives only legal successors).

Kept: total pieces in [--min, --max], no capture for either side (side to move
and, with the side flipped, the other side), |material difference| <= 1 man,
kings differing by <= 1, each side with >= 1 man, one position per (game, piece count).

    python3 -I -B genera_posizioni.py --verify <dama_verify> --partite 60 --seme 1 > candidati.txt

Output: one line per position: `<id> <FEN> <pezzi> <seme partita> <semimossa>`.
"""

import argparse
import random
import subprocess
import sys

INIZIALE = "W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12"


class Generatore:
    def __init__(self, verify):
        self.p = subprocess.Popen([verify, "batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  text=True, bufsize=1)
        self.cache = {}

    def succ(self, fen):
        if fen in self.cache:
            return self.cache[fen]
        self.p.stdin.write("succ %s\n" % fen)
        self.p.stdin.flush()
        out = []
        while True:
            r = self.p.stdout.readline()
            if not r:
                raise RuntimeError("dama_verify batch terminato")
            r = r.strip()
            if r == ".":
                break
            if r.startswith("ERRORE"):
                raise RuntimeError("%s (%s)" % (r, fen))
            out.append(r)
        if len(self.cache) < 200000:
            self.cache[fen] = out
        return out

    def chiudi(self):
        self.p.stdin.close()
        self.p.wait()


def pezzi(fen):
    """(white men, white kings, black men, black kings, squares of white men, of black men)."""
    _, w, b = fen.split(":")
    out = []
    for parte in (w[1:], b[1:]):
        uomini, dame = [], 0
        for v in filter(None, parte.split(",")):
            if v.startswith("K"):
                dame += 1
            else:
                uomini.append(int(v))
        out.append((uomini, dame))
    return out


def materiale(fen, lato):
    (wu, wd), (bu, bd) = pezzi(fen)
    # white men advance towards square 1 (row 1-4), black men towards 29-32
    vw = len(wu) + 2.5 * wd + 0.02 * sum((32 - s) // 4 for s in wu)
    vb = len(bu) + 2.5 * bd + 0.02 * sum((s - 1) // 4 for s in bu)
    return vw - vb if lato == "W" else vb - vw


def totale(fen):
    (wu, wd), (bu, bd) = pezzi(fen)
    return len(wu) + wd + len(bu) + bd


def ha_presa(gen, fen):
    n = totale(fen)
    return any(totale(s) < n for s in gen.succ(fen))


def quieta(gen, fen):
    if ha_presa(gen, fen):
        return False
    altro = ("B" if fen[0] == "W" else "W") + fen[1:]
    return not ha_presa(gen, altro)


def valore3(gen, m, lato):
    """Material after the opponent's best reply and our best answer to it (3 plies)."""
    risposte = gen.succ(m)
    if not risposte:
        return 100.0
    peggiore = None
    for r in risposte:
        nostre = gen.succ(r)
        v = -100.0 if not nostre else max(materiale(q, lato) for q in nostre)
        if peggiore is None or v < peggiore:
            peggiore = v
    return peggiore


def scegli(gen, rng, fen):
    lato = fen[0]
    mosse = gen.succ(fen)
    valori = [valore3(gen, m, lato) for m in mosse]
    best = max(valori)
    buone = [m for m, v in zip(mosse, valori) if v >= best - 0.25]
    return rng.choice(buone)


def partita(gen, seme, lo, hi, max_semimosse=200):
    rng = random.Random(seme)
    fen = INIZIALE
    visti = set()
    out = []
    for ply in range(max_semimosse):
        if not gen.succ(fen):
            break
        fen = scegli(gen, rng, fen)
        n = totale(fen)
        if n < lo:
            break
        if n > hi or n in visti:
            continue
        (wu, wd), (bu, bd) = pezzi(fen)
        if not wu or not bu or abs((len(wu) + wd) - (len(bu) + bd)) > 1 or abs(wd - bd) > 1:
            continue
        if not gen.succ(fen) or not quieta(gen, fen):
            continue
        visti.add(n)
        out.append((fen, n, ply + 1))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", required=True)
    ap.add_argument("--partite", type=int, default=60)
    ap.add_argument("--seme", type=int, default=1)
    ap.add_argument("--min", type=int, default=11)
    ap.add_argument("--max", type=int, default=13)
    a = ap.parse_args()
    gen = Generatore(a.verify)
    visti = set()
    k = 0
    print("# genera_posizioni.py --partite %d --seme %d --min %d --max %d" % (a.partite, a.seme, a.min, a.max))
    for i in range(a.partite):
        s = a.seme * 100000 + i
        for fen, n, ply in partita(gen, s, a.min, a.max):
            if fen in visti:
                continue
            visti.add(fen)
            k += 1
            print("p%03d %s %d %d %d" % (k, fen, n, s, ply), flush=True)
    gen.chiudi()
    return 0


if __name__ == "__main__":
    sys.exit(main())
