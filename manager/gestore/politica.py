"""Proof and disproof numbers over the manager's upper graph G, and the choice
of the next node to work on (docs/worklog/MANAGER_FOR_THE_PILOT.md, policy).

For the goal G_X a node is an OR node when X is to move (one good successor
is enough) and an AND node otherwise.  Over the undecided part of G:

    OR:   pn = min pn(children),  dn = sum dn(children)
    AND:  pn = sum pn(children),  dn = min dn(children)

decided nodes (in the NON_PERDE / PERDE fixed points) are (0, INF) / (INF, 0);
open leaves get estimates from the evidence the manager has (the caller's
`foglia` function: the last job's own root numbers, the parent's per-child
numbers, hints, blocked nodes).  Cycles: a DFS from the root in successor
order; an edge back to a node on the current path is a repetition, a draw,
which is good for X: it counts as (1, INF) -- cheap to prove (the rest of the
cycle still has to hold, which the fixed points check), impossible to disprove
through it.  Transpositions are counted once per parent (sums may over-count,
as usual for DAGs).

Selection (most-proving node with flags, "virtual equivalence"): from the
root, at an OR node with pn < INF the children by increasing (pn, dn), else
the children by increasing (dn, pn); children that cannot matter are skipped
(decided, or (INF, INF), or pn = INF under an OR node that can still be
proved, or dn = INF under a node that can no longer be proved).  The search
backtracks: a leaf whose job is in flight is flagged and the next best one is
taken, so P workers spread over the P best leaves instead of piling on one
line.  Ties: insertion order of G (deterministic).

These numbers only order the work: they never enter a certificate.
"""

INF = 1 << 62


def sat(x):
    return INF if x >= INF else x


def numeri(G, st, np_, pe, foglia, interno="INTERNO", aperto="APERTO"):
    """dict node -> (pn, dn) for the nodes reachable from the root through undecided nodes."""
    x = G.x
    val = {}
    radice = G.radice
    # iterative post-order DFS; nodes on the current path ignore back edges
    sul_cammino = set()

    def foglia_o_decisa(n):
        if n in np_:
            return (0, INF)
        if n in pe:
            return (INF, 0)
        s = st[n]
        if s == aperto:
            return foglia(n)
        if s != interno:
            return (INF, INF)   # not reachable here (terminals are in the fixed points)
        return None

    v0 = foglia_o_decisa(radice)
    if v0 is not None:
        val[radice] = v0
        return val
    pila = [(radice, iter(G.nodi[radice].succ))]
    sul_cammino.add(radice)
    while pila:
        n, it = pila[-1]
        avanzato = False
        for c in it:
            if c in val or c in sul_cammino:
                continue
            v = foglia_o_decisa(c)
            if v is not None:
                val[c] = v
                continue
            pila.append((c, iter(G.nodi[c].succ)))
            sul_cammino.add(c)
            avanzato = True
            break
        if avanzato:
            continue
        pila.pop()
        # n is still on the path here: a self-loop is a back edge too
        figli = [(1, INF) if c in sul_cammino else val[c] for c in dict.fromkeys(G.nodi[n].succ)
                 if c in val or c in sul_cammino]
        sul_cammino.discard(n)
        if not figli:
            val[n] = (INF, INF)
            continue
        if G.nodi[n].tratto == x:
            val[n] = (min(p for p, _ in figli), sat(sum(d for _, d in figli)))
        else:
            val[n] = (sat(sum(p for p, _ in figli)), min(d for _, d in figli))
    return val



def _ordinatore(G, np_, pe, num, ordine_prova=None):
    """Children of a node of G that can matter, in priority order (docstring above)."""
    x = G.x

    def utile(padre_or, padre_pn, c):
        if c in np_ or c in pe or c not in num:
            return False
        p, d = num[c]
        if p >= INF and d >= INF:
            return False
        if padre_pn < INF:
            if padre_or and p >= INF:
                return False      # cannot help prove an OR node that can still be proved
        elif d >= INF:
            return False          # only disproof matters here
        return True

    def ordinati(n):
        nd = G.nodi[n]
        pn, _ = num.get(n, (INF, INF))
        is_or = nd.tratto == x
        figli = [c for c in dict.fromkeys(nd.succ) if utile(is_or, pn, c)]
        if is_or and pn < INF:
            if ordine_prova is None or len(figli) < 2:
                figli.sort(key=lambda c: (num[c][0], num[c][1], G.nodi[c].ordine))
            else:
                ordine_prova(figli)
        else:
            figli.sort(key=lambda c: (num[c][1], num[c][0], G.nodi[c].ordine))
        return figli
    return ordinati


def _visita(G, st, ordinati, interno, aperto):
    """The open leaves in the order of the depth-first descent from the root, with
    backtracking (a leaf is visited once)."""
    radice = G.radice
    if st[radice] == aperto:
        yield radice
        return
    visti = {radice}
    pila = [iter(ordinati(radice))]
    while pila:
        trovato = False
        for c in pila[-1]:
            if c in visti:
                continue
            visti.add(c)
            if st[c] == aperto:
                yield c
                continue
            if st[c] == interno:
                pila.append(iter(ordinati(c)))
                trovato = True
                break
        if not trovato:
            pila.pop()


def seleziona(G, st, np_, pe, num, libero, interno="INTERNO", aperto="APERTO", ordinati=None):
    """The open leaf to work on, or None.  libero(n) is False for flagged leaves
    (job in flight).  Depth-first in priority order with backtracking."""
    if G.radice in np_ or G.radice in pe:
        return None
    for c in _visita(G, st, ordinati or _ordinatore(G, np_, pe, num), interno, aperto):
        if libero(c):
            return c
    return None


def ordine_foglie(G, st, np_, pe, num, interno="INTERNO", aperto="APERTO"):
    """dict open leaf -> rank in the order seleziona would take the leaves if none were
    flagged (0 = the next one); leaves that cannot matter are absent.  Used only to
    decide which paused sessions to keep (docs/worklog/JOB_CONTINUATION.md)."""
    if G.radice in np_ or G.radice in pe:
        return {}
    return {c: i for i, c in enumerate(_visita(G, st, _ordinatore(G, np_, pe, num), interno, aperto))}
