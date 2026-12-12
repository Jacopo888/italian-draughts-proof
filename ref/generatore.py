"""Test generator for certificates (docs/CERTIFICATI.md 6.2, 6.3, 6.5, 8.4).

- grafo_casuale: random abstract graphs (cycles, transpositions, self-loops,
  nodes without moves for either side, 'db' lines true, false or 'fuori');
- genera: a correct NON_PERDE / PERDE certificate built from the oracle's
  certifiable sets (witnesses inside nu F_c, ranks = stage of mu H_c),
  with random variations that keep it correct;
- condizioni_locali: the local conditions of 2.2 / 2.3 written as plain set
  predicates, independently of certificati.py (8.4 point 2);
- mutazioni: certificates made wrong in a known way, with the expected
  first output line when 7.1 determines it;
- candidati_naturali, enumerazione: certificates for nodes outside the sets;
- grafo_raggiungibile: explicit graph of the positions reachable from a FEN.
"""

import random

from oracolo import altro, foglia_np, foglia_pe, npc_set, pec_set, valori_veri
from grafo import Grafo

MAX_RANK = 4294967295


# ---------------------------------------------------------------------------
# Certificates as data
# ---------------------------------------------------------------------------

class CT:
    """A text certificate as data.  record = [genere, nodo, testimone, rango]."""

    def __init__(self, nome, tipo, x, radice, database="nessuno", istanza="astratta"):
        self.nome, self.tipo, self.x, self.radice = nome, tipo, x, radice
        self.database, self.istanza = database, istanza
        self.rif = []        # [target, tipo, obiettivo, radice]
        self.uscite = []     # [nodo, indice]
        self.record = []

    def copia(self):
        c = CT(self.nome, self.tipo, self.x, self.radice, self.database, self.istanza)
        c.rif = [list(r) for r in self.rif]
        c.uscite = [list(u) for u in self.uscite]
        c.record = [list(r) for r in self.record]
        return c

    def nodi(self):
        return [r[1] for r in self.record]

    def rec(self, q):
        for r in self.record:
            if r[1] == q:
                return r
        return None

    def in_testa(self, q):
        """Move the record of q to the first position (7.1: it is checked first)."""
        r = self.rec(q)
        self.record.remove(r)
        self.record.insert(0, r)

    def testo(self):
        out = ["CERTIFICATO 1"]
        if self.nome is not None:
            out.append("nome " + self.nome)
        out += ["istanza " + self.istanza, "tipo " + self.tipo, "obiettivo " + self.x,
                "radice " + self.radice, "database " + self.database]
        for i, (t, tipo, ob, rad) in enumerate(self.rif, 1):
            out.append("rif %d %s %s %s %s" % (i, t, tipo, ob, rad))
        for q, i in self.uscite:
            out.append("uscita %s %d" % (q, i))
        for gen, q, w, k in self.record:
            line = gen + " " + q
            if w is not None:
                line += " " + w
            if k is not None:
                line += " rango %d" % k
            out.append(line)
        out.append("fine")
        return "\n".join(out) + "\n"


class Caso:
    """A generated test case: graph, main certificate, package, request,
    expected first line (None = some NON_VALIDO, code not fixed by 7.1)."""

    def __init__(self, nome, grafo, principale, pacchetto, richiesta, atteso):
        self.nome, self.grafo, self.principale = nome, grafo, principale
        self.pacchetto, self.richiesta, self.atteso = pacchetto, richiesta, atteso


# ---------------------------------------------------------------------------
# Random graphs
# ---------------------------------------------------------------------------

def grafo_casuale(rng, n=None, p_db=0.3, p_bugia=0.4):
    n = n if n is not None else rng.randint(1, 12)
    ids = ["n%d" % i for i in range(n)]
    rng.shuffle(ids)
    g = Grafo()
    for q in ids:
        r = rng.random()
        if r < 0.2:
            succ = []
        else:
            k = rng.randint(1, min(n, 4))
            succ = rng.sample(ids, k)
            if rng.random() < 0.7 and q in succ and n > 1:
                succ.remove(q)          # self-loops present but not too common
        g.aggiungi(q, rng.choice("WB"), succ)
    vv = valori_veri(g)
    for q in ids:
        if rng.random() >= p_db:
            continue
        if rng.random() < 0.15:
            g.db[q] = "fuori"
            continue
        v = vv[q][0]
        side = g.tratto[q]
        true = "P" if v == "P" else ("V" if (v == "VW") == (side == "W") else "S")
        val = rng.choice("VPS") if rng.random() < p_bugia else true
        g.db[q] = (val, rng.random() < 0.5)
    return g


def grafo_raggiungibile(fen):
    """(Grafo, id->fen, fen->id) of the positions reachable from `fen`,
    successors in the order of the binary key (CERTIFICATI 1.3)."""
    from certificati import IstanzaDama
    ist = IstanzaDama(None)
    ids = {fen: "n0"}
    order = [fen]
    i = 0
    while i < len(order):
        for s in ist.succ(order[i]):
            if s not in ids:
                ids[s] = "n%d" % len(order)
                order.append(s)
        i += 1
    g = Grafo()
    for f in order:
        g.aggiungi(ids[f], ist.tratto(f), [ids[s] for s in ist.succ(f)])
    return g, {v: k for k, v in ids.items()}, ids


# ---------------------------------------------------------------------------
# Correct certificates (6.2, 6.3)
# ---------------------------------------------------------------------------

def genera(g, tipo, x, radice, rng=None, modo="espandi", tutti=False, nome="c"):
    """A correct certificate for (tipo, x, radice), or None if the root is not
    certifiable.  modo: 'espandi' (leaves only where needed), 'foglie' (a leaf
    wherever the label allows it), 'caso' (random admissible choices; needs rng).
    tutti: one record for every node of the set, else only the nodes reachable
    from the root along the strategy."""
    perde = tipo == "PERDE"
    if perde:
        Z, stage = pec_set(g, x)
    else:
        Z, stage = npc_set(g, x), None
    if radice not in Z:
        return None
    rec = {}
    for q in Z:
        s = g.succ[q]
        mine = (g.tratto[q] != x) if perde else (g.tratto[q] == x)
        if perde:
            leaf = foglia_pe(g, q, x) or (not s and g.tratto[q] == x)
            good = [t for t in s if t in Z and stage[t] < stage[q]]
            if mine:
                opts = [("scelta", t) for t in good]
            else:
                opts = [("tutte", None)] if all(t in Z and stage[t] < stage[q] for t in s) else []
        else:
            leaf = foglia_np(g, q, x) or (not s and g.tratto[q] != x)
            if mine:
                opts = [("scelta", t) for t in s if t in Z]
            else:
                opts = [("tutte", None)] if all(t in Z for t in s) else []
        leaf_opt = [("foglia", None)] if leaf else []
        if modo == "espandi":
            choice = (opts or leaf_opt)[0]
        elif modo == "foglie":
            choice = (leaf_opt if (leaf and s) else opts or leaf_opt)[0]
        else:
            choice = rng.choice(opts + leaf_opt)
        assert choice is not None
        rec[q] = choice
    if tutti:
        nodes = [q for q in g.ordine if q in Z]
    else:
        nodes, seen = [], {radice}
        todo = [radice]
        while todo:
            q = todo.pop(0)
            nodes.append(q)
            gen, w = rec[q]
            for t in ([w] if gen == "scelta" else g.succ[q] if gen == "tutte" else []):
                if t not in seen:
                    seen.add(t)
                    todo.append(t)
    if rng is not None and modo == "caso":
        rng.shuffle(nodes)
    rank = None
    if perde:
        rank = dict(stage)
        if rng is not None and modo == "caso":
            # A random strictly increasing map of the stages keeps 2.3 true.
            top = max(stage.values())
            gaps = [rng.randint(1, 3) for _ in range(top + 1)]
            base = 0 if rng.random() < 0.7 else MAX_RANK - sum(gaps)
            m, acc = {}, base
            for k in range(top + 1):
                m[k] = acc
                acc += gaps[k]
            rank = {q: m[v] for q, v in stage.items()}
    uses_leaf = any(rec[q][0] == "foglia" for q in nodes)
    db = "grafo" if uses_leaf or (rng is not None and modo == "caso" and rng.random() < 0.3) \
        else "nessuno"
    c = CT(nome, tipo, x, radice, db)
    for q in nodes:
        gen, w = rec[q]
        c.record.append([gen, q, w, rank[q] if perde else None])
    return c


# ---------------------------------------------------------------------------
# Local conditions as set predicates (8.4 point 2), independent of certificati.py
# ---------------------------------------------------------------------------

def condizioni_locali(g, c):
    """True iff the single certificate c (no references) satisfies 2.2 / 2.3."""
    keys = [r[1] for r in c.record]
    if len(set(keys)) != len(keys) or c.rif or c.uscite:
        return False
    N = {r[1]: r for r in c.record}
    if c.radice not in N:
        return False
    perde = c.tipo == "PERDE"
    X = c.x
    for gen, q, w, k in c.record:
        if q not in g.tratto or (w is not None and w not in g.tratto):
            return False
        if (k is None) == perde:
            return False
        S = set(g.succ[q])
        mine = (g.tratto[q] == X) != perde
        if gen == "scelta":
            ok = mine and bool(S) and w in S and w in N and (not perde or N[w][3] < k)
        elif gen == "tutte":
            ok = (not mine) and all(s in N and (not perde or N[s][3] < k) for s in S)
        else:
            if c.database == "nessuno":
                ok = False
            elif not S:
                ok = (g.tratto[q] == X) == perde
            else:
                ok = foglia_pe(g, q, X) if perde else foglia_np(g, q, X)
        if not ok:
            return False
    return True


# ---------------------------------------------------------------------------
# Mutations with a known expected result
# ---------------------------------------------------------------------------

def _nv(code, cert, node):
    return "NON_VALIDO %s %s %s" % (code, cert, node)


def _req(c):
    return (c.tipo, c.x, c.radice)


def mutazioni(g, c, rng):
    """Cases derived from a correct single certificate c (records only)."""
    out = []
    perde = c.tipo == "PERDE"
    N = set(c.nodi())
    name = c.nome

    def add(label, cert, atteso, grafo=None, pac=(), req=None):
        out.append(Caso(label, grafo or g, cert, list(pac), req or _req(cert), atteso))

    # remove the root record
    m = c.copia()
    m.record = [r for r in m.record if r[1] != c.radice]
    add("togli_radice", m, _nv("E_RADICE_ASSENTE", name, c.radice))

    # duplicate a record (phase 1, the second one is reported)
    r = rng.choice(c.record)
    m = c.copia()
    m.record.append(list(r))
    add("duplica", m, _nv("E_DUPLICATO", name, r[1]))

    # rank missing in PERDE / present in NON_PERDE
    m = c.copia()
    r = rng.choice(m.record)
    r[3] = None if perde else 0
    add("rango_malformato", m, _nv("E_RECORD_MALFORMATO", name, r[1]))

    # undeclared node as witness / record
    m = c.copia()
    m.record.append(["foglia", "zz_inesistente", None, 0 if perde else None])
    add("nodo_inesistente", m, _nv("E_NODO_NON_VALIDO", name, "zz_inesistente"))

    # request with the other goal / type / root
    add("richiesta_obiettivo", c, _nv("E_OBIETTIVO_ERRATO", name, "-"),
        req=(c.tipo, altro(c.x), c.radice))
    add("richiesta_tipo", c, _nv("E_TIPO_ERRATO", name, "-"),
        req=("NON_PERDE" if perde else "PERDE", c.x, c.radice))
    others = [q for q in g.ordine if q != c.radice]
    if others:
        add("richiesta_radice", c, _nv("E_RADICE_ERRATA", name, c.radice),
            req=(c.tipo, c.x, rng.choice(others)))

    for r in c.record:
        gen, q, w, k = r
        S = g.succ[q]
        # drop an opponent reply (or a move of X in PERDE)
        if gen == "tutte":
            cand = [s for s in S if s in N and s != c.radice and s != q]
            if cand:
                s = rng.choice(cand)
                m = c.copia()
                m.record = [x for x in m.record if x[1] != s]
                m.in_testa(q)
                add("togli_risposta", m, _nv("E_RISPOSTA_MANCANTE", name, q))
            # tutte -> scelta: wrong genre
            if S:
                m = c.copia()
                m.rec(q)[0], m.rec(q)[2] = "scelta", S[0]
                m.in_testa(q)
                add("genere_scelta", m, _nv("E_TIPO_NODO", name, q))
        if gen == "scelta":
            illegal = [t for t in g.ordine if t not in S]
            if illegal:
                m = c.copia()
                m.rec(q)[2] = rng.choice(illegal)
                m.in_testa(q)
                add("testimone_illegale", m, _nv("E_TESTIMONE_ILLEGALE", name, q))
            outside = [t for t in S if t not in N]
            if outside:
                m = c.copia()
                m.rec(q)[2] = rng.choice(outside)
                m.in_testa(q)
                add("testimone_fuori", m, _nv("E_TESTIMONE_FUORI", name, q))
            m = c.copia()
            m.rec(q)[0], m.rec(q)[2] = "tutte", None
            m.in_testa(q)
            add("genere_tutte", m, _nv("E_TIPO_NODO", name, q))
            if perde:
                m = c.copia()
                m.rec(q)[3] = c.rec(w)[3]
                m.in_testa(q)
                add("rango_rotto", m, _nv("E_RANGO_NON_DECRESCENTE", name, q))
        if gen == "tutte" and perde:
            inN = [s for s in S if s in N]
            if inN:
                m = c.copia()
                m.rec(q)[3] = c.rec(inN[0])[3]
                m.in_testa(q)
                add("rango_rotto", m, _nv("E_RANGO_NON_DECRESCENTE", name, q))
        if gen in ("scelta", "tutte"):
            # replace an expanded node by a leaf: expected from the 'db' line
            m = c.copia()
            m.rec(q)[0], m.rec(q)[2] = "foglia", None
            m.in_testa(q)
            exp = _atteso_foglia(g, m, q)
            if exp is not None:
                add("foglia_al_posto", m, exp)
            m2 = m.copia()
            m2.database = "nessuno"
            add("foglia_senza_db", m2, _nv("E_FOGLIA_SENZA_DATABASE", name, q))
        if gen == "foglia" and S:
            # relabel the leaf in the graph
            for new, code in (("fuori", "E_FOGLIA_FUORI_DOMINIO"),
                              ("falsa", "E_FOGLIA_FALSA"),
                              ("nocert", "E_SCONFITTA_NON_CERTIFICATA")):
                if new == "nocert" and not perde:
                    continue
                g2 = g.copia()
                v, cert = g.db[q]
                if new == "fuori":
                    g2.db[q] = "fuori" if rng.random() < 0.5 else None
                    if g2.db[q] is None:
                        del g2.db[q]
                elif new == "falsa":
                    bad = [z for z in "VPS" if not _sostiene(g.tratto[q], z, c.x, perde)]
                    g2.db[q] = (rng.choice(bad), cert)
                else:
                    g2.db[q] = (v, False)
                m = c.copia()
                m.in_testa(q)
                add("rietichetta_" + new, m, _nv(code, name, q), grafo=g2)

    # flip the goal in the header and the request: first non-leaf record has the wrong genre
    nonleaf = [r[1] for r in c.record if r[0] != "foglia"]
    if nonleaf:
        m = c.copia()
        m.x = altro(c.x)
        m.in_testa(nonleaf[0])
        add("inverti_obiettivo", m, _nv("E_TIPO_NODO", name, nonleaf[0]))

    # a record on a node without moves of the wrong player
    for q in g.ordine:
        if q in N or g.succ[q]:
            continue
        if not perde and g.tratto[q] == c.x:
            m = c.copia()
            m.record.insert(0, ["scelta", q, rng.choice(g.ordine), None])
            add("x_senza_mosse", m, _nv("E_X_SENZA_MOSSE", name, q))
        if perde and g.tratto[q] != c.x:
            m = c.copia()
            m.record.insert(0, ["scelta", q, rng.choice(g.ordine), 0])
            add("avversario_senza_mosse", m, _nv("E_AVVERSARIO_SENZA_MOSSE", name, q))
        break

    out.extend(_composizioni(g, c, rng))
    return out


def premesse_attese(caso):
    """PREMESSA lines of a VALID abstract case (3.4): one per kind of leaf
    consulted in the database; leaves accepted by the no-move rule give none."""
    out = set()
    by_name = {c.nome: c for c in caso.pacchetto}
    closure, todo = [], [caso.principale]
    while todo:                    # only certificates reachable through references
        c = todo.pop()
        if any(c is d for d in closure):
            continue
        closure.append(c)
        todo.extend(by_name[t[5:]] for t, _a, _b, _r in c.rif
                    if t.startswith("nome:") and t[5:] in by_name)
    for c in closure:
        for gen, q, _w, _k in c.record:
            if gen == "foglia" and caso.grafo.succ[q]:
                if c.tipo == "PERDE":
                    out.add("PREMESSA RANGHI grafo")
                else:
                    out.add("PREMESSA COERENZA grafo obiettivo %s" % c.x)
    return sorted(out)


def _sostiene(tratto, v, x, perde):
    from oracolo import non_perde, perde as perde_
    return perde_(tratto, v, x) if perde else non_perde(tratto, v, x)


def _atteso_foglia(g, c, q):
    """Expected result of a 'foglia' record on q placed first, or None if accepted."""
    S = g.succ[q]
    perde = c.tipo == "PERDE"
    if c.database == "nessuno":
        return _nv("E_FOGLIA_SENZA_DATABASE", c.nome, q)
    if not S:
        if perde and g.tratto[q] != c.x:
            return _nv("E_AVVERSARIO_SENZA_MOSSE", c.nome, q)
        if not perde and g.tratto[q] == c.x:
            return _nv("E_X_SENZA_MOSSE", c.nome, q)
        return None
    d = g.db.get(q)
    if d is None or d == "fuori":
        return _nv("E_FOGLIA_FUORI_DOMINIO", c.nome, q)
    if not _sostiene(g.tratto[q], d[0], c.x, perde):
        return _nv("E_FOGLIA_FALSA", c.nome, q)
    if perde and not d[1]:
        return _nv("E_SCONFITTA_NON_CERTIFICATA", c.nome, q)
    return None


# ---------------------------------------------------------------------------
# Composition (4.3, 8.4 point 3)
# ---------------------------------------------------------------------------

def _riferiti(g, r):
    gen, q, w, _k = r
    return [w] if gen == "scelta" else list(g.succ[q]) if gen == "tutte" else []


def spezza(g, c, rng):
    """Split c into (c1, c2): c1 keeps the root, c2 a nonempty part B.
    NON_PERDE: B random (references may go both ways, possibly a cycle).
    PERDE: B = records with rank below a threshold, so only c1 -> c2."""
    nodes = c.nodi()
    if len(nodes) < 2:
        return None
    if c.tipo == "PERDE":
        ranks = sorted({r[3] for r in c.record if r[1] != c.radice})
        root_rank = c.rec(c.radice)[3]
        ranks = [k for k in ranks if k < root_rank]
        if not ranks:
            return None
        thr = rng.choice(ranks) + 1
        B = {r[1] for r in c.record if r[3] < thr}
    else:
        rest = [q for q in nodes if q != c.radice]
        B = set(rng.sample(rest, rng.randint(1, len(rest))))
    c1 = CT(c.nome + "a", c.tipo, c.x, c.radice, c.database)
    root2 = [q for q in nodes if q in B][0]
    c2 = CT(c.nome + "b", c.tipo, c.x, root2, c.database)
    c1.record = [list(r) for r in c.record if r[1] not in B]
    c2.record = [list(r) for r in c.record if r[1] in B]
    for (src, dst, inside) in ((c1, c2, B), (c2, c1, set(nodes) - B)):
        need = []
        for r in src.record:
            for t in _riferiti(g, r):
                if t in inside and t not in need:
                    need.append(t)
        if need:
            src.rif.append(["nome:" + dst.nome, dst.tipo, dst.x, dst.radice])
            for t in need:
                src.uscite.append([t, len(src.rif)])
    assert c.tipo == "NON_PERDE" or not c2.rif
    return c1, c2


def _composizioni(g, c, rng):
    out = []
    sp = spezza(g, c, rng)
    if sp is None:
        return out
    c1, c2 = sp
    req = _req(c1)
    out.append(Caso("spezza", g, c1, [c2], req, "VALIDO"))
    out.append(Caso("spezza_principale_b", g, c2, [c1], _req(c2), "VALIDO"))
    if c1.rif:
        out.append(Caso("spezza_rif_mancante", g, c1, [], req, _nv("E_RIF_MANCANTE", c1.nome, "-")))
        m = c1.copia()
        m.rif[0][1] = "PERDE" if c.tipo == "NON_PERDE" else "NON_PERDE"
        out.append(Caso("spezza_rif_tipo", g, m, [c2], req,
                        _nv("E_RIF_INCOMPATIBILE", c1.nome, "-")))
        others = [q for q in g.ordine if q != c2.radice]
        if others:
            m = c1.copia()
            m.rif[0][3] = rng.choice(others)
            out.append(Caso("spezza_rif_radice", g, m, [c2], req,
                            _nv("E_RIF_INCOMPATIBILE", c1.nome, "-")))
        # an exit with the key of a record
        m = c1.copia()
        q = m.record[-1][1]
        m.uscite.append([q, 1])
        out.append(Caso("uscita_e_record", g, m, [c2], req, _nv("E_DUPLICATO", c1.nome, q)))
        if c.tipo == "PERDE":
            m2 = c2.copia()
            m2.rif.append(["nome:" + c1.nome, c1.tipo, c1.x, c1.radice])
            m2.uscite.append([c1.radice, 1])
            out.append(Caso("ciclo_perde", g, c1, [m2], req, _nv("E_CICLO_PERDE", c1.nome, "-")))
        else:
            # cycle (or chain) without closure: the record behind c1's first exit is gone
            s = c1.uscite[0][0]
            m2 = c2.copia()
            m2.record = [r for r in m2.record if r[1] != s]
            out.append(Caso("ciclo_senza_chiusura", g, c1, [m2], req,
                            _nv("E_USCITA_NON_COPERTA", c1.nome, s)))
    return out


def lemma_avversario(g, c, nome="lemma"):
    """NON_PERDE c for G_X: replace the records of nodes in PEc_Y by exits to
    one PERDE certificate for G_Y holding all of PEc_Y (4.2, D8).  Return
    (main, lemma) or None if nothing can be replaced."""
    if c.tipo != "NON_PERDE":
        return None
    y = altro(c.x)
    Z, _ = pec_set(g, y)
    repl = [q for q in c.nodi() if q in Z and q != c.radice]
    if not repl:
        return None
    lem = genera(g, "PERDE", y, repl[0], tutti=True, nome=nome)
    m = c.copia()
    m.nome = c.nome + "l"
    m.record = [r for r in m.record if r[1] not in repl]
    m.rif.append(["nome:" + nome, "PERDE", y, repl[0]])
    for q in repl:
        m.uscite.append([q, 1])
    return m, lem


# ---------------------------------------------------------------------------
# Candidates for nodes outside the certifiable sets
# ---------------------------------------------------------------------------

def candidati_naturali(g, tipo, x, radice):
    """Plausible certificates for a root that is NOT certifiable."""
    perde = tipo == "PERDE"
    out = []
    Zc = pec_set(g, x)[0] if perde else npc_set(g, x)
    # depth from the root, for rank guesses
    depth, todo = {radice: 0}, [radice]
    while todo:
        q = todo.pop(0)
        for s in g.succ[q]:
            if s not in depth:
                depth[s] = depth[q] + 1
                todo.append(s)
    big = len(g.ordine) + 1
    for variant in range(4):
        c = CT("cand%d" % variant, tipo, x, radice, "grafo")
        nodes = g.ordine if variant % 2 == 0 else [q for q in g.ordine if q in depth]
        if perde:
            if variant < 2:
                rank = {q: big - depth.get(q, big) for q in g.ordine}
            else:
                st = pec_set(g, x)[1]
                rank = {q: st.get(q, big + big - depth.get(q, big)) for q in g.ordine}
        for q in nodes:
            s = g.succ[q]
            mine = (g.tratto[q] != x) if perde else (g.tratto[q] == x)
            label = foglia_pe(g, q, x) if perde else foglia_np(g, q, x)
            any_label = isinstance(g.db.get(q), tuple) and s
            k = rank[q] if perde else None
            if variant >= 2 and any_label and (label or variant == 3):
                c.record.append(["foglia", q, None, k])
            elif mine and s:
                if perde:
                    w = min(s, key=lambda t: (rank[t], s.index(t)))
                else:
                    inside = [t for t in s if t in Zc]
                    w = inside[0] if (inside and variant >= 1) else s[0]
                c.record.append(["scelta", q, w, k])
            elif mine:
                c.record.append(["foglia", q, None, k])
            else:
                c.record.append(["tutte", q, None, k])
        out.append(c)
    return out


def enumerazione(g, tipo, x, radice, limite=20000):
    """All certificates over subsets of nodes containing the root, with the
    genre that fits the side to move or 'foglia', witnesses among the
    successors, and (PERDE) ranks given by every permutation.  Yields CT.
    Stops after `limite` certificates (returns False then via StopIteration)."""
    import itertools
    perde = tipo == "PERDE"
    others = [q for q in g.ordine if q != radice]
    count = 0
    for k in range(len(others) + 1):
        for sub in itertools.combinations(others, k):
            S = [radice] + list(sub)
            opts = []
            for q in S:
                mine = (g.tratto[q] != x) if perde else (g.tratto[q] == x)
                o = [("foglia", None)]
                if mine:
                    o += [("scelta", t) for t in g.succ[q]]
                else:
                    o.append(("tutte", None))
                opts.append(o)
            perms = list(itertools.permutations(range(len(S)))) if perde else [None]
            for choice in itertools.product(*opts):
                for p in perms:
                    c = CT("en", tipo, x, radice, "grafo")
                    for i, q in enumerate(S):
                        c.record.append([choice[i][0], q, choice[i][1], p[i] if perde else None])
                    count += 1
                    if count > limite:
                        return
                    yield c
