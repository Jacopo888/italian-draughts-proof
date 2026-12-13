"""Features of X's moves for the orders of docs/worklog/MOVE_ORDERING.md, with the reference
generator of ref/ (no new move generator).  Standard library only.

For the position c after X's move (opponent to move):
  presa      the opponent must capture (captures are compulsory, REGOLE 5.2)
  risposte   number of distinct positions the opponent can reach
  pezzi      pieces on the board at the end of the forced sequence
  materiale  X's material at the end of the forced sequence (men 1, kings 1.5, X minus opponent)
The forced sequence: as long as the side to move must capture, it captures; where several
captures are legal, X picks the best material for X and the opponent the worst (a small
minimax over captures only, at most PROF plies).  All legal captures of one turn take the same
number of pieces (the maximum rule), so the piece count after each turn does not depend on
the branch; it can only differ later in the sequence.
"""

import os
import sys

QUI = os.path.dirname(os.path.abspath(__file__))
REF = os.path.join(QUI, "..", "..", "ref")
if REF not in sys.path:
    sys.path.insert(0, REF)
import fen as rf  # noqa: E402
import rules  # noqa: E402

PROF = 12


def _materiale(pos, x):
    v = 0.0
    for _, (col, re_) in pos.pieces():
        m = 1.5 if re_ else 1.0
        v += m if col == x else -m
    return v


def _pezzi(pos):
    return sum(1 for _ in pos.pieces())


def _forzata(pos, x, prof, memo):
    """(materiale, pezzi) at the end of the forced capture sequence from pos."""
    k = (rf.to_fen(pos), prof)
    if k in memo:
        return memo[k]
    mosse = rules.legal_moves(pos)
    if prof == 0 or not mosse or not mosse[0].is_capture():
        r = (_materiale(pos, x), _pezzi(pos))
    else:
        figli = {rules.apply_move(pos, m) for m in mosse}
        vals = [_forzata(s, x, prof - 1, memo) for s in figli]
        r = max(vals) if pos.side == x else min(vals)
    memo[k] = r
    return r


def caratteristiche(fen, x):
    pos = rf.parse_fen(fen)
    mosse = rules.legal_moves(pos)
    figli = {rules.apply_move(pos, m) for m in mosse}
    mat, pz = _forzata(pos, x, PROF, {})
    return {"presa": bool(mosse) and mosse[0].is_capture(), "risposte": len(figli),
            "pezzi": pz, "materiale": mat}


def x_cattura(fen):
    mosse = rules.legal_moves(rf.parse_fen(fen))
    return bool(mosse) and mosse[0].is_capture()
