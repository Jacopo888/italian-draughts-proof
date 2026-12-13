"""Upper graph G, its evaluation and the composition certificate (SOLVER 11.3).

Status of a node of G for G_X (in this order):
  TERM_BUONO / TERM_CATTIVO  terminal of SOLVER 3.1 (record in a composition)
  FATTO_NP / FATTO_PE        verified fact (exit towards its certificate)
  INTERNO                    expanded: evaluated through its successors
  APERTO                     frontier without fact, or an unexpanded hint leaf

Evaluation (step 4): greatest fixed point NON_PERDE and least fixed point
PERDE with height ranks, open nodes being neither good nor bad (as the closure
of SOLVER 4.3.2).  Composition (step 5, CERTIFICATE_SPEC 4.7): one record per
upper node reached from the root through the strategy, one exit per node
solved by a fact.
"""

from collections import deque

from .istanza import BUONO, CATTIVO, INDIZIO, terminale

TERM_BUONO, TERM_CATTIVO, FATTO_NP, FATTO_PE, INTERNO, APERTO = (
    "TERM_BUONO", "TERM_CATTIVO", "FATTO_NP", "FATTO_PE", "INTERNO", "APERTO")


class Nodo:
    __slots__ = ("nodo", "tratto", "classe", "term", "interno", "succ", "genitore", "ordine")

    def __init__(self, nodo, tratto, classe, term, genitore, ordine):
        self.nodo, self.tratto, self.classe, self.term = nodo, tratto, classe, term
        self.interno = False
        self.succ = None
        self.genitore = genitore
        self.ordine = ordine


class Superiore:
    def __init__(self, ist, x, modo):
        self.ist, self.x, self.modo = ist, x, modo
        self.nodi = {}
        self.radice = None

    def __len__(self):
        return len(self.nodi)

    def aggiungi(self, nodo, genitore, classe):
        if nodo in self.nodi:
            return self.nodi[nodo]
        tr = self.ist.tratto(nodo)
        n = Nodo(nodo, tr, classe, terminale(classe, tr, self.x, self.modo), genitore, len(self.nodi))
        self.nodi[nodo] = n
        if self.radice is None:
            self.radice = nodo
        return n

    def espandibile(self, nodo):
        """A node can be expanded unless it is a good/certain-bad terminal."""
        n = self.nodi[nodo]
        return n.term not in (BUONO, CATTIVO) and not n.interno

    def segna_interno(self, nodo):
        n = self.nodi[nodo]
        n.interno = True
        n.succ = self.ist.successori(nodo)

    # ------------------------------------------------------------ statuses

    def stati(self, fatti):
        """fatti: node -> {"NON_PERDE": sha, "PERDE": sha} (already chosen)."""
        st = {}
        for k, n in self.nodi.items():
            if n.term == BUONO:
                st[k] = TERM_BUONO
            elif n.term == CATTIVO:
                st[k] = TERM_CATTIVO
            elif "NON_PERDE" in fatti.get(k, {}):
                st[k] = FATTO_NP
            elif "PERDE" in fatti.get(k, {}):
                st[k] = FATTO_PE
            elif n.interno:
                st[k] = INTERNO
            else:
                st[k] = APERTO
        return st

    # The three fixed points are worklists over the expanded nodes: linear in the size of G,
    # where the scans they replace (manager/bench/gestore3_punti.py, kept as the reference of
    # the equivalence test) were quadratic on long chains (docs/worklog/MANAGER_REVIEW.md, part 2).
    # Same sets and the same ranks (test_revisione: 1000 random graphs with transpositions,
    # duplicates, self loops and cycles).

    def _archi(self, st):
        figli, genitori = {}, {}
        for k, s in st.items():
            if s == INTERNO:
                cs = tuple(dict.fromkeys(self.nodi[k].succ))
                figli[k] = cs
                for c in cs:
                    genitori.setdefault(c, []).append(k)
        return figli, genitori

    def punto_fisso_np(self, st, buoni_extra=()):
        """Greatest fixed point; nodes in buoni_extra count as good (optimistic)."""
        extra = set(buoni_extra)
        Z = {k for k, s in st.items() if s in (TERM_BUONO, FATTO_NP, INTERNO) or k in extra}
        figli, genitori = self._archi(st)
        buoni = {k: sum(c in Z for c in cs) for k, cs in figli.items()}

        def cade(k):
            return buoni[k] == 0 if self.nodi[k].tratto == self.x else buoni[k] < len(figli[k])

        tolti = {k for k in figli if cade(k)}
        coda = deque(tolti)
        while coda:
            k = coda.popleft()
            Z.discard(k)
            for p in genitori.get(k, ()):
                if p in tolti:
                    continue
                buoni[p] -= 1
                if cade(p):
                    tolti.add(p)
                    coda.append(p)
        return Z

    def punto_fisso_pe(self, st):
        """Least fixed point with height ranks: exits -1, bad terminals 0."""
        import heapq
        rango = {k: (0 if s == TERM_CATTIVO else -1) for k, s in st.items() if s in (TERM_CATTIVO, FATTO_PE)}
        figli, genitori = self._archi(st)
        for k, cs in figli.items():
            if not cs and self.nodi[k].tratto == self.x:
                raise ValueError("max() arg is an empty sequence")   # as the scan: X without moves
        restano = {k: len(cs) for k, cs in figli.items()}
        massimo = {k: -1 for k in figli}
        coda = [(r, self.nodi[k].ordine, k) for k, r in rango.items()]
        heapq.heapify(coda)
        while coda:
            r, _, k = heapq.heappop(coda)
            for p in genitori.get(k, ()):
                if p in rango:
                    continue
                restano[p] -= 1
                massimo[p] = max(massimo[p], r)
                if self.nodi[p].tratto != self.x:
                    rango[p] = r + 1          # first ranked successor popped: the smallest rank
                elif restano[p] == 0:
                    rango[p] = massimo[p] + 1
                else:
                    continue
                heapq.heappush(coda, (rango[p], self.nodi[p].ordine, p))
        return rango

    def punto_fisso_indizi(self, st, pe, indizi):
        """Least fixed point of "lost for X if the hints are right" (docs/worklog/ENGINE_DIAGNOSIS.md):
        the decided PERDE nodes (pe) and the open hint nodes (indizi) are bad; an expanded
        node where X moves is bad when every successor is, one where the opponent moves
        when some successor is.  Only a guide: nothing here enters a certificate."""
        cattivi = set(pe) | {k for k in indizi if st.get(k) == APERTO}
        figli, genitori = self._archi(st)
        cattivi.update(k for k, cs in figli.items() if not cs and self.nodi[k].tratto == self.x)
        restano = {k: len(cs) for k, cs in figli.items()}
        coda = deque(cattivi)
        while coda:
            k = coda.popleft()
            for p in genitori.get(k, ()):
                if p in cattivi:
                    continue
                restano[p] -= 1
                if self.nodi[p].tratto != self.x or restano[p] == 0:
                    cattivi.add(p)
                    coda.append(p)
        return cattivi

    def rilevanti(self, st, np_, pe):
        """Open nodes reachable from the root through undecided nodes."""
        out, visti, coda = [], {self.radice}, deque([self.radice])
        while coda:
            k = coda.popleft()
            if k in np_ or k in pe:
                continue
            if st[k] == APERTO:
                out.append(k)
                continue
            if st[k] != INTERNO:
                continue
            for c in self.nodi[k].succ:
                if c not in visti:
                    visti.add(c)
                    coda.append(c)
        return out

    # ------------------------------------------------------------ composition

    def componi(self, tipo, st, np_, pe, fatti, intestazione):
        """Text of the composition certificate (CERTIFICATE_SPEC 5.3).

        intestazione: dict with istanza, regole (dama only), database_foglia
        (the `database` value to declare when there is a `foglia` record).
        Returns (text, list of (sha, tipo, radice) referenced).
        """
        x = self.x
        record, uscite = [], []
        visti, coda = {self.radice}, deque([self.radice])
        usa_foglia = False
        while coda:
            k = coda.popleft()
            n = self.nodi[k]
            s = st[k]
            figli = []
            if tipo == "NON_PERDE":
                if s == TERM_BUONO:
                    if n.classe.genere == "SENZA_MOSSE":
                        record.append("tutte %s" % k)
                    else:
                        record.append("foglia %s" % k)
                        usa_foglia = True
                elif s == FATTO_NP:
                    uscite.append((k, fatti[k]["NON_PERDE"], "NON_PERDE"))
                elif s == INTERNO and k in np_:
                    if n.tratto == x:
                        w = next(c for c in n.succ if c in np_)
                        record.append("scelta %s %s" % (k, w))
                        figli = [w]
                    else:
                        record.append("tutte %s" % k)
                        figli = n.succ
                else:
                    raise AssertionError("nodo fuori dal punto fisso NON_PERDE: %s" % k)
            else:
                if s == TERM_CATTIVO:
                    if n.classe.genere == "SENZA_MOSSE":
                        record.append("tutte %s rango 0" % k)
                    else:
                        record.append("foglia %s rango 0" % k)
                        usa_foglia = True
                elif s == FATTO_PE:
                    uscite.append((k, fatti[k]["PERDE"], "PERDE"))
                elif s == INTERNO and k in pe:
                    r = pe[k]
                    if n.tratto != x:
                        w = min((c for c in n.succ if c in pe), key=lambda c: pe[c])
                        record.append("scelta %s %s rango %d" % (k, w, r))
                        figli = [w]
                    else:
                        record.append("tutte %s rango %d" % (k, r))
                        figli = n.succ
                else:
                    raise AssertionError("nodo fuori dal punto fisso PERDE: %s" % k)
            for c in figli:
                if c not in visti:
                    visti.add(c)
                    coda.append(c)
        rif = sorted({(sha, t) for _, sha, t in uscite})
        indice = {sha: i + 1 for i, (sha, _) in enumerate(rif)}
        radice_di = {sha: k for k, sha, _ in uscite}
        righe = ["CERTIFICATO 1", "istanza %s" % intestazione["istanza"], "tipo %s" % tipo,
                 "obiettivo %s" % x, "radice %s" % self.radice]
        if intestazione.get("regole"):
            righe.append("regole %s" % intestazione["regole"])
        righe.append("database %s" % (intestazione["database_foglia"] if usa_foglia else "nessuno"))
        for sha, t in rif:
            righe.append("rif %d sha256:%s %s %s %s" % (indice[sha], sha, t, x, radice_di[sha]))
        for k, sha, _ in uscite:
            righe.append("uscita %s %d" % (k, indice[sha]))
        righe.extend(record)
        righe.append("fine")
        return "\n".join(righe) + "\n", [(sha, t, radice_di[sha]) for sha, t in rif]


__all__ = ["Superiore", "INDIZIO", "TERM_BUONO", "TERM_CATTIVO", "FATTO_NP", "FATTO_PE", "INTERNO", "APERTO"]
