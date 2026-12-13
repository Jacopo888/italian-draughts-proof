"""Reference implementations for the equivalence test of the manager's fixed points.

gestore/superiore.py used these scans until this review; they are quadratic on long
chains.  The worklists that replaced them must give the same sets and ranks
(test_revisione.test_worklist_fixed_points_match_scans).  Not used by the manager.
"""

INTERNO, APERTO, TERM_BUONO, TERM_CATTIVO, FATTO_NP, FATTO_PE = (
    "INTERNO", "APERTO", "TERM_BUONO", "TERM_CATTIVO", "FATTO_NP", "FATTO_PE")


def punto_fisso_np(g, st, buoni_extra=()):
    """Greatest fixed point; nodes in buoni_extra count as good (optimistic)."""
    extra = set(buoni_extra)
    Z = {k for k, s in st.items() if s in (TERM_BUONO, FATTO_NP, INTERNO) or k in extra}
    cambiato = True
    while cambiato:
        cambiato = False
        for k in list(Z):
            if st[k] != INTERNO:
                continue
            n = g.nodi[k]
            if n.tratto == g.x:
                ok = any(s in Z for s in n.succ)
            else:
                ok = all(s in Z for s in n.succ)
            if not ok:
                Z.discard(k)
                cambiato = True
    return Z

def punto_fisso_pe(g, st):
    """Least fixed point with height ranks: exits -1, bad terminals 0."""
    rango = {k: (0 if s == TERM_CATTIVO else -1) for k, s in st.items() if s in (TERM_CATTIVO, FATTO_PE)}
    while True:
        nuovi = {}
        for k, s in st.items():
            if s != INTERNO or k in rango:
                continue
            n = g.nodi[k]
            if n.tratto == g.x:
                if all(c in rango for c in n.succ):
                    nuovi[k] = 1 + max(rango[c] for c in n.succ)
            else:
                r = [rango[c] for c in n.succ if c in rango]
                if r:
                    nuovi[k] = 1 + min(r)
        if not nuovi:
            return rango
        rango.update(nuovi)

def punto_fisso_indizi(g, st, pe, indizi):
    """Least fixed point of "lost for X if the hints are right" (docs/worklog/ENGINE_DIAGNOSIS.md):
    the decided PERDE nodes (pe) and the open hint nodes (indizi) are bad; an expanded
    node where X moves is bad when every successor is, one where the opponent moves
    when some successor is.  Only a guide: nothing here enters a certificate."""
    cattivi = set(pe) | {k for k in indizi if st.get(k) == APERTO}
    interni = [k for k, s in st.items() if s == INTERNO and k not in cattivi]
    while True:
        nuovi = []
        for k in interni:
            if k in cattivi:
                continue
            n = g.nodi[k]
            if n.tratto == g.x:
                if all(c in cattivi for c in n.succ):
                    nuovi.append(k)
            elif any(c in cattivi for c in n.succ):
                nuovi.append(k)
        if not nuovi:
            return cattivi
        cattivi.update(nuovi)

