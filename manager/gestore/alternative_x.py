"""Bounded proof preference for X's moves, using only logical state."""

from math import isqrt


BANDA = 50   # score units (a man is about 100): moves within half a man of the best form one group


def ordina(figli, G, num, punteggi, forte=False):
    """Keep PN as the main cost. Scale it by sqrt(PN/DN), clamped to [1/4, 4].

    Black-positive scores from a complete sibling set add a penalty of at
    most 2x. Missing or partial scores leave all siblings on equal footing.
    Fixed-point integer arithmetic keeps ties reproducible.

    forte (--alternative-x kingsrow): the scores come first. Moves are grouped by
    their distance from the best score in bands of BANDA; a better band always
    precedes, PN orders the moves inside a band.
    """
    scarti = {}
    if punteggi and all(c in punteggi for c in figli):
        segno = 1 if G.x == "B" else -1
        migliori = {c: segno * punteggi[c][0] for c in figli}
        migliore = max(migliori.values())
        scarti = {c: min(100, migliore - s) for c, s in migliori.items()}

    def chiave(c):
        p, d = num[c]
        rapporto = (p << 16) // max(1, d)
        fattore = isqrt(max(1 << 12, min(1 << 20, rapporto)))
        banda = scarti.get(c, 0) // BANDA if forte else 0
        return banda, p * fattore * (100 + scarti.get(c, 0)), p, d, G.nodi[c].ordine

    figli.sort(key=chiave)
