"""Reference checker for proof certificates in the TEXT format of
docs/CERTIFICATI.md (sections 2, 3, 4, 5.3, 5.4, 7).  Written to be read next
to the specification, not to be fast.

Entry point: verifica(istanza, richiesta, principale, pacchetto) -> Esito.

    istanza    -- IstanzaAstratta(grafo) or IstanzaDama(regole, tabella)
    richiesta  -- (tipo, obiettivo, radice) of the request (7.3 --richiesta)
    principale -- bytes of the main certificate
    pacchetto  -- list of bytes of the other files of the package

The result reports the FIRST violation in the order of checks of 7.1.
Interpretations of points the specification leaves open are marked "SCELTA".
"""

import hashlib
import os
import re

from grafo import SintassiError, is_id, normalizza, righe, righe_con_errori
from oracolo import non_perde, perde

HERE = os.path.dirname(os.path.abspath(__file__))
REGOLE_PATH = os.path.join(os.path.dirname(HERE), "docs", "REGOLE.md")

HEX64 = re.compile(r"[0-9a-f]{64}")
RANK = re.compile(r"0|[1-9][0-9]*")
INDEX = re.compile(r"[1-9][0-9]*")
MAX_RANK = 4294967295


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def impronta_testo(data):
    """Content fingerprint of a text file (5.1): SHA-256 after CR LF -> LF."""
    return sha256_hex(normalizza(data))


def impronta_regole(path=REGOLE_PATH):
    with open(path, "rb") as f:
        return impronta_testo(f.read())


class UsoErrato(Exception):
    """A usage error (exit code 2, no verdict line): CERTIFICATI 9.4 (g)."""


class Errore(Exception):
    def __init__(self, codice, nodo="-", dettaglio="", cert=None):
        Exception.__init__(self, codice)
        self.codice = codice
        self.nodo = nodo
        self.dettaglio = dettaglio
        self.cert = cert


class Esito:
    def __init__(self, valido, codice=None, cert=None, nodo=None, dettaglio="",
                 premesse=(), avvisi=()):
        self.valido = valido
        self.codice = codice
        self.cert = cert
        self.nodo = nodo
        self.dettaglio = dettaglio
        self.premesse = sorted(set(premesse))
        self.avvisi = list(avvisi)

    def riga(self):
        """First output line, without the free detail (7.3)."""
        if self.valido:
            return "VALIDO"
        return "NON_VALIDO %s %s %s" % (self.codice, self.cert, self.nodo)

    def righe(self):
        if self.valido:
            return ["VALIDO"] + self.premesse + ["AVVISO " + a for a in self.avvisi]
        line = self.riga()
        if self.dettaglio:
            line += " " + " ".join(self.dettaglio.split())
        return [line]

    def __repr__(self):
        return "Esito(%s)" % self.riga()


# ---------------------------------------------------------------------------
# Instances (1.1, 1.3)
# ---------------------------------------------------------------------------

class IstanzaAstratta:
    """Abstract instance given by a graph (5.2).  The 'grafo' database is
    always loaded (SCELTA: the graph is the database, even without 'db' lines)."""

    nome = "astratta"
    regole = None

    def __init__(self, grafo):
        self.g = grafo
        self.db = ("grafo", None)

    def valido(self, k):
        return k in self.g.tratto

    def tratto(self, k):
        return self.g.tratto[k]

    def succ(self, k):
        return list(self.g.succ[k])

    def foglia(self, k):
        d = self.g.db.get(k)
        if d is None:
            return ("NON_FOGLIA", "nessuna riga db")
        if d == "fuori":
            return ("NON_FOGLIA", "db fuori")
        return ("FOGLIA", d[0], d[1])


class TabellaFinta:
    """Fake table of 5.4 / 3.5."""

    def __init__(self, data):
        from fen import FenError, parse_fen, to_fen
        self.impronta = impronta_testo(data)
        try:
            lines = righe(data)
        except SintassiError as e:
            raise ValueError("tabella finta: %s" % e)
        if not lines or lines[0][1] != ["TABELLA-FINTA", "1"]:
            raise ValueError("tabella finta: first line must be 'TABELLA-FINTA 1'")
        if len(lines) < 2 or len(lines[1][1]) != 2 or lines[1][1][0] != "copertura" \
                or not RANK.fullmatch(lines[1][1][1]) or len(lines[1][1][1]) > 9:
            raise ValueError("tabella finta: second line must be 'copertura <n>'")
        self.copertura = int(lines[1][1][1])
        self.voci = {}
        ended = False
        for number, sym in lines[2:]:
            if ended:
                raise ValueError("tabella finta: text after 'fine' (line %d)" % number)
            if sym == ["fine"]:
                ended = True
                continue
            if len(sym) not in (2, 3) or sym[1] not in ("V", "P", "S", "?") \
                    or (len(sym) == 3 and sym[2] != "cert"):
                raise ValueError("tabella finta: bad line %d" % number)
            try:
                canon = to_fen(parse_fen(sym[0]))
            except FenError:
                raise ValueError("tabella finta: bad FEN on line %d" % number)
            if canon != sym[0]:
                raise ValueError("tabella finta: non canonical FEN on line %d" % number)
            if sym[0] in self.voci:
                raise ValueError("tabella finta: position listed twice (line %d)" % number)
            self.voci[sym[0]] = (sym[1], len(sym) == 3)
        if not ended:
            raise ValueError("tabella finta: missing 'fine'")

    def identita(self):
        return ("finta", self.impronta)

    def copre(self, pezzi_w, pezzi_b, tratto):
        return pezzi_w <= self.copertura and pezzi_b <= self.copertura

    def valore(self, fen):
        v = self.voci.get(fen)
        if v is None or v[0] == "?":
            return "SCONOSCIUTO"
        return v[0]

    def sconfitta_certificata(self, fen):
        v = self.voci.get(fen)
        return bool(v and v[1])


def chiave_binaria(position):
    """13-byte key of 5.5.2 as a comparable tuple (side, white, black, kings)."""
    w = b = k = 0
    for rc, (colour, is_king) in position.pieces():
        from coords import rc_to_square
        bit = 1 << (rc_to_square(rc) - 1)
        if colour == "W":
            w |= bit
        else:
            b |= bit
        if is_king:
            k |= bit
    return (0 if position.side == "W" else 1, w, b, k)


class IstanzaDama:
    """Draughts instance (1.3) on top of the reference rules of ref/rules.py."""

    nome = "dama"

    def __init__(self, regole, tabella=None):
        self.regole = regole
        self.tabella = tabella
        self.db = tabella.identita() if tabella is not None else None
        self._pos = {}
        self._succ = {}

    def _p(self, k):
        if k not in self._pos:
            from fen import parse_fen
            self._pos[k] = parse_fen(k)
        return self._pos[k]

    def valido(self, k):
        from fen import FenError, parse_fen, to_fen
        try:
            return to_fen(parse_fen(k)) == k
        except FenError:
            return False

    def tratto(self, k):
        return self._p(k).side

    def succ(self, k):
        if k not in self._succ:
            from fen import to_fen
            from rules import successors
            s = sorted(successors(self._p(k)), key=chiave_binaria)
            self._succ[k] = [to_fen(p) for p in s]
        return list(self._succ[k])

    def foglia(self, k):
        """3.3, steps 2..6 (step 1, succ not empty, is checked by the caller)."""
        from position import Position
        from rules import all_complete_captures
        p = self._p(k)
        if self.tabella is None:
            return ("NON_FOGLIA", "nessun database")
        if all_complete_captures(p):
            return ("NON_FOGLIA", "chi muove ha una presa")
        other = Position("B" if p.side == "W" else "W", p.board_copy())
        if all_complete_captures(other):
            return ("NON_FOGLIA", "l'altro giocatore avrebbe una presa")
        nw = sum(1 for _rc, (c, _k) in p.pieces() if c == "W")
        nb = sum(1 for _rc, (c, _k) in p.pieces() if c == "B")
        if nw == 0 or nb == 0:
            return ("NON_FOGLIA", "un giocatore senza pezzi")
        if not self.tabella.copre(nw, nb, p.side):
            return ("NON_FOGLIA", "materiale non coperto")
        v = self.tabella.valore(k)
        if v == "SCONOSCIUTO":
            return ("NON_FOGLIA", "valore sconosciuto")
        return ("FOGLIA", v, self.tabella.sconfitta_certificata(k))


# ---------------------------------------------------------------------------
# Text certificate (5.3)
# ---------------------------------------------------------------------------

class Rif:
    def __init__(self, i, modo, bersaglio, tipo, obiettivo, radice):
        self.i, self.modo, self.bersaglio = i, modo, bersaglio
        self.tipo, self.obiettivo, self.radice = tipo, obiettivo, radice
        self.imp = None   # fingerprint of the resolved certificate


class Record:
    def __init__(self, genere, nodo, testimone, rango):
        self.genere, self.nodo, self.testimone, self.rango = genere, nodo, testimone, rango


class Cert:
    def __init__(self, data):
        self.impronta = impronta_testo(data)
        self.nome = None
        self.istanza = self.tipo = self.obiettivo = self.radice = None
        self.regole = self.generatore = None
        self.database = None
        self.rif = []
        self.uscite = []      # (node, index), file order
        self.record = []      # Record, file order
        self.N = {}           # node -> Record
        self.E = {}           # node -> reference index

    def ident(self):
        return self.nome if self.nome is not None else self.impronta


TIPI = ("NON_PERDE", "PERDE")
COLORI = ("W", "B")


def leggi_certificato(data, istanza=None, solo_intestazione=False):
    """Read a text certificate.  With solo_intestazione only the header lines
    (CERTIFICATO .. database) are read.  Otherwise the whole file is read and
    the key validity is checked with `istanza.valido`.  Raise Errore (with
    .cert set) at the first violation in file order; inside one line the
    order is E_FORMATO, E_DUPLICATO, E_RECORD_MALFORMATO, E_NODO_NON_VALIDO
    (SCELTA: the order of the list in 7.1, applied inside a line)."""
    c = Cert(data)
    try:
        _leggi(c, data, istanza, solo_intestazione)
    except Errore as e:
        if e.cert is None:
            e.cert = c.ident()
        raise
    return c


def _leggi(c, data, istanza, solo_intestazione):
    def formato(msg, nodo="-"):
        raise Errore("E_FORMATO", nodo, msg)

    lines = righe_con_errori(data)
    pos = [0]

    def nxt(what):
        # SCELTA (9.4): a line with a forbidden character is E_FORMATO when it
        # is reached in file order, not before.
        if pos[0] >= len(lines):
            formato("file ends before " + what)
        n, sym, error = lines[pos[0]]
        pos[0] += 1
        if error:
            formato(error)
        return n, sym

    def peek():
        return lines[pos[0]][1] if pos[0] < len(lines) else None

    def valido(k):
        if not solo_intestazione and not istanza.valido(k):
            raise Errore("E_NODO_NON_VALIDO", k, "chiave non valida")

    # -- header --
    # SCELTA (9.4): magic, then version, then the other header lines.  A first
    # line 'CERTIFICATO <v>' with <v> all digits and not '1' is E_VERSIONE
    # whatever follows it.
    n, sym = nxt("CERTIFICATO")
    if sym[0] != "CERTIFICATO" or len(sym) < 2:
        formato("line %d: expected 'CERTIFICATO 1'" % n)
    if not re.fullmatch(r"[0-9]+", sym[1]):
        formato("line %d: bad version" % n)
    if sym[1] != "1":
        raise Errore("E_VERSIONE", "-", "versione %s" % sym[1])
    if len(sym) != 2:
        formato("line %d: expected 'CERTIFICATO 1'" % n)

    def campo(name, values=None):
        n, sym = nxt(name)
        if sym[0] != name or len(sym) != 2:
            formato("line %d: expected '%s <...>'" % (n, name))
        if values is not None and sym[1] not in values:
            formato("line %d: bad value %r for %s" % (n, sym[1], name))
        return sym[1]

    if peek() is not None and peek()[0] == "nome":
        nome = campo("nome")
        if not is_id(nome):
            # SCELTA (9.4): <etichetta> has the <id> grammar of 5.2.
            formato("bad 'nome' %r" % nome)
        c.nome = nome
    c.istanza = campo("istanza", ("astratta", "dama"))
    c.tipo = campo("tipo", TIPI)
    c.obiettivo = campo("obiettivo", COLORI)
    c.radice = campo("radice")
    valido(c.radice)
    if c.istanza == "dama":
        c.regole = campo("regole")
        if not HEX64.fullmatch(c.regole):
            formato("bad 'regole' fingerprint")
        if peek() is not None and peek()[0] == "generatore":
            c.generatore = campo("generatore")
            if not HEX64.fullmatch(c.generatore):
                formato("bad 'generatore' fingerprint")
    n, sym = nxt("database")
    if sym[0] != "database":
        formato("line %d: expected 'database'" % n)
    if sym[1:] == ["nessuno"]:
        c.database = ("nessuno", None)
    elif sym[1:] == ["grafo"] and c.istanza == "astratta":
        c.database = ("grafo", None)
    elif len(sym) == 3 and sym[1] in ("kingsrow2", "finta") and c.istanza == "dama" \
            and HEX64.fullmatch(sym[2]):
        c.database = (sym[1], sym[2])
    else:
        # SCELTA: a database kind not admitted for the instance is a syntax error.
        formato("line %d: bad 'database' line" % n)
    if solo_intestazione:
        return

    # -- references and body --
    corpo = False
    ended = False
    targets = set()
    while pos[0] < len(lines):
        n, sym = nxt("")
        head = sym[0]
        if ended:
            formato("line %d: text after 'fine'" % n)
        if head == "fine":
            if len(sym) != 1:
                formato("line %d: 'fine' takes no arguments" % n)
            ended = True
        elif head == "rif":
            if corpo:
                formato("line %d: 'rif' after the body lines" % n)
            if len(sym) != 6:
                formato("line %d: expected 'rif <i> <target> <tipo> <obiettivo> <radice>'" % n)
            _r, i, target, tipo, ob, rad = sym
            if i != str(len(c.rif) + 1):
                formato("line %d: reference indices must be 1, 2, 3, ..." % n)
            if target.startswith("sha256:") and HEX64.fullmatch(target[7:]):
                modo, bers = "sha256", target[7:]
            elif target.startswith("nome:") and is_id(target[5:]):
                modo, bers = "nome", target[5:]
            else:
                formato("line %d: bad reference target %r" % (n, target))
            if tipo not in TIPI or ob not in COLORI:
                formato("line %d: bad type or goal in reference" % n)
            if (modo, bers) in targets:
                raise Errore("E_DUPLICATO", "-", "riferimento ripetuto %s" % target)
            targets.add((modo, bers))
            valido(rad)
            c.rif.append(Rif(len(c.rif) + 1, modo, bers, tipo, ob, rad))
        elif head in ("uscita", "scelta", "tutte", "foglia"):
            corpo = True
            _record(c, head, sym[1:], valido)
        else:
            formato("line %d: unexpected line %r" % (n, head))
    if not ended:
        formato("missing 'fine'")


def _record(c, head, args, valido):
    if not args:
        raise Errore("E_RECORD_MALFORMATO", "-", "record senza nodo")
    key = args[0]
    if key in c.N or key in c.E:
        raise Errore("E_DUPLICATO", key, "chiave ripetuta")

    def malformato(msg):
        raise Errore("E_RECORD_MALFORMATO", key, msg)

    if head == "uscita":
        if len(args) != 2 or not INDEX.fullmatch(args[1]):
            malformato("expected 'uscita <nodo> <i>'")
        i = int(args[1])
        if i > len(c.rif):
            # SCELTA: an index without a reference is a malformed record.
            malformato("reference index %d does not exist" % i)
        valido(key)
        c.uscite.append((key, i))
        c.E[key] = i
        return
    base = 2 if head == "scelta" else 1
    if len(args) < base:
        malformato("missing witness")
    rest = args[base:]
    if rest and (len(rest) != 2 or rest[0] != "rango"):
        malformato("unexpected fields %r" % (rest,))
    rango = None
    if c.tipo == "PERDE":
        if not rest:
            malformato("rank missing in PERDE")
        if not RANK.fullmatch(rest[1]) or int(rest[1]) > MAX_RANK:
            malformato("bad rank %r" % rest[1])
        rango = int(rest[1])
    elif rest:
        malformato("rank in NON_PERDE")
    valido(key)
    testimone = args[1] if head == "scelta" else None
    if testimone is not None:
        valido(testimone)
    r = Record(head, key, testimone, rango)
    c.record.append(r)
    c.N[key] = r


# ---------------------------------------------------------------------------
# Joint check (4.3, 7.1)
# ---------------------------------------------------------------------------

def nome_nel_pacchetto(data):
    """The 'nome' by which a package file is found (9.4 f): the second line is
    exactly 'nome <etichetta>' and the first line begins with CERTIFICATO."""
    lines = righe_con_errori(data)
    if len(lines) < 2 or lines[0][1][0] != "CERTIFICATO":
        return None
    _n, sym, error = lines[1]
    if error or len(sym) != 2 or sym[0] != "nome" or not is_id(sym[1]):
        return None
    return sym[1]


def _db_ok(dichiarato, istanza):
    if dichiarato[0] == "nessuno":
        return True
    return istanza.db is not None and tuple(dichiarato) == tuple(istanza.db)


def _compatibile(c, r):
    """4.2: may a certificate c (type, goal) refer to one of type r.tipo, goal r.obiettivo?"""
    if c.tipo == "NON_PERDE":
        return (r.tipo == "NON_PERDE" and r.obiettivo == c.obiettivo) or \
               (r.tipo == "PERDE" and r.obiettivo != c.obiettivo)
    return r.tipo == "PERDE" and r.obiettivo == c.obiettivo


def _identita_db(db):
    return db[0] if db[1] is None else "%s %s" % db


def verifica(istanza, richiesta, principale, pacchetto=()):
    try:
        premesse, avvisi = _verifica(istanza, richiesta, principale, pacchetto)
    except Errore as e:
        return Esito(False, e.codice, e.cert, e.nodo, e.dettaglio)
    return Esito(True, premesse=premesse, avvisi=avvisi)


def _verifica(istanza, richiesta, principale, pacchetto):
    tipo_r, x_r, radice_r = richiesta

    # ---- Phase 0: request and main certificate ----
    h = leggi_certificato(principale, istanza, solo_intestazione=True)
    who = h.ident()
    if h.istanza != istanza.nome:
        # SCELTA (9.4 g): a main certificate of the other instance is a usage error.
        raise UsoErrato("il certificato principale e' dell'istanza %s, la verifica dell'istanza %s"
                        % (h.istanza, istanza.nome))
    if h.tipo != tipo_r:
        raise Errore("E_TIPO_ERRATO", "-", "", who)
    if h.obiettivo != x_r:
        raise Errore("E_OBIETTIVO_ERRATO", "-", "", who)
    if h.radice != radice_r:
        raise Errore("E_RADICE_ERRATA", h.radice, "", who)
    if h.istanza == "dama" and h.regole != istanza.regole:
        raise Errore("E_REGOLE", "-", "", who)
    if not _db_ok(h.database, istanza):
        raise Errore("E_DATABASE", "-", "", who)

    # ---- Phase 1: closure ----
    files = {}
    for data in [principale] + list(pacchetto):
        files.setdefault(impronta_testo(data), data)
    # SCELTA (9.4 f, h): the 'nome' of a package file is its second line
    # 'nome <etichetta>' (first line beginning with CERTIFICATO), read without
    # reading the rest of the header: a file whose header is broken is still
    # found by name, and its header error is reported when it is resolved.
    nomi = {imp: nome_nel_pacchetto(data) for imp, data in files.items()}
    main = impronta_testo(principale)
    visita = [main]
    certs = {}
    archi = {}
    k = 0
    while k < len(visita):
        imp = visita[k]
        k += 1
        c = leggi_certificato(files[imp], istanza)
        who = c.ident()
        if c.istanza == "dama" and c.regole != istanza.regole:
            raise Errore("E_REGOLE", "-", "", who)
        if not _db_ok(c.database, istanza):
            raise Errore("E_DATABASE", "-", "", who)
        certs[imp] = c
        archi[imp] = []
        for r in c.rif:
            if r.modo == "nome":
                cand = [i for i in files if nomi[i] == r.bersaglio]
                if len(cand) > 1:
                    # SCELTA (9.4 f): two package files with the same 'nome' are
                    # reported when a reference by that name is resolved, as
                    # 'E_DUPLICATO <nome> -'.
                    raise Errore("E_DUPLICATO", "-", "nome %s ripetuto" % r.bersaglio, r.bersaglio)
            else:
                cand = [i for i in files if i == r.bersaglio]
            if not cand:
                raise Errore("E_RIF_MANCANTE", "-", "riferimento %d" % r.i, who)
            t = cand[0]
            # E_RIF_NON_VERIFICATO: only in incremental mode, not implemented here.
            # SCELTA: a referred file whose header cannot be read reports that
            # header error, attributed to the referred file, at this point.
            rh = leggi_certificato(files[t], None, solo_intestazione=True)
            if rh.istanza != c.istanza or rh.tipo != r.tipo or rh.obiettivo != r.obiettivo \
                    or rh.radice != r.radice or not _compatibile(c, r):
                raise Errore("E_RIF_INCOMPATIBILE", "-", "riferimento %d" % r.i, who)
            r.imp = t
            archi[imp].append(t)
            if t not in visita:
                visita.append(t)
    perde_set = {i for i in visita if certs[i].tipo == "PERDE"}
    for i in visita:
        if i in perde_set and _su_ciclo(i, archi, perde_set):
            raise Errore("E_CICLO_PERDE", "-", "", certs[i].ident())

    # ---- Phase 2: semantics ----
    premesse = set()
    avvisi = []
    for imp in visita:
        c = certs[imp]
        who = c.ident()
        for s, i in c.uscite:
            if s not in certs[c.rif[i - 1].imp].N:
                raise Errore("E_USCITA_NON_COPERTA", s, "", who)
        if c.radice not in c.N:
            raise Errore("E_RADICE_ASSENTE", c.radice, "", who)
        premesse |= _controlla_record(istanza, c)
        # Warnings of 4.1, format of 9.4: per certificate in visit order, the
        # unused references in index order, then the unused exits in file order.
        usati = {i for _s, i in c.uscite}
        for r in c.rif:
            if r.i not in usati:
                avvisi.append("riferimento-non-usato %s %s:%s" % (who, r.modo, r.bersaglio))
        raggiunti = set()
        for rec in c.record:
            if rec.genere == "scelta":
                raggiunti.add(rec.testimone)
            elif rec.genere == "tutte":
                raggiunti.update(istanza.succ(rec.nodo))
        for s, _i in c.uscite:
            if s not in raggiunti:
                avvisi.append("uscita-non-usata %s %s" % (who, s))
    return premesse, avvisi


def _su_ciclo(start, archi, ammessi):
    seen, stack = set(), [t for t in archi[start] if t in ammessi]
    while stack:
        q = stack.pop()
        if q == start:
            return True
        if q in seen:
            continue
        seen.add(q)
        stack.extend(t for t in archi[q] if t in ammessi)
    return False


def _controlla_record(istanza, c):
    """2.2 / 2.3 per record, sub-checks in the order of 7.1, phase 2 point 3."""
    X = c.obiettivo
    in_perde = c.tipo == "PERDE"
    who = c.ident()
    premesse = set()

    def err(codice, q, dettaglio=""):
        raise Errore(codice, q, dettaglio, who)

    def coperto(s):
        return s in c.N or s in c.E

    for rec in c.record:
        q = rec.nodo
        t = istanza.tratto(q)
        S = istanza.succ(q)
        di_scelta = (t != X) if in_perde else (t == X)
        if rec.genere == "scelta":
            if not di_scelta:
                err("E_TIPO_NODO", q)
            if not S:
                err("E_AVVERSARIO_SENZA_MOSSE" if in_perde else "E_X_SENZA_MOSSE", q)
            w = rec.testimone
            if w not in S:
                err("E_TESTIMONE_ILLEGALE", q, "testimone " + w)
            if not coperto(w):
                err("E_TESTIMONE_FUORI", q, "testimone " + w)
            if in_perde and w in c.N and not c.N[w].rango < rec.rango:
                err("E_RANGO_NON_DECRESCENTE", q, "testimone " + w)
        elif rec.genere == "tutte":
            if di_scelta:
                err("E_TIPO_NODO", q)
            for s in S:
                if not coperto(s):
                    err("E_RISPOSTA_MANCANTE", q, "successore " + s)
                if in_perde and s in c.N and not c.N[s].rango < rec.rango:
                    err("E_RANGO_NON_DECRESCENTE", q, "successore " + s)
        else:
            if c.database[0] == "nessuno":
                err("E_FOGLIA_SENZA_DATABASE", q)
            if not S:
                if in_perde and t != X:
                    err("E_AVVERSARIO_SENZA_MOSSE", q)
                if not in_perde and t == X:
                    err("E_X_SENZA_MOSSE", q)
                continue          # accepted by the rule, no premise
            f = istanza.foglia(q)
            if f[0] == "NON_FOGLIA":
                err("E_FOGLIA_FUORI_DOMINIO", q, f[1])
            v, certificata = f[1], f[2]
            ident = _identita_db(c.database)
            if in_perde:
                if not perde(t, v, X):
                    err("E_FOGLIA_FALSA", q, "valore " + v)
                if not certificata:
                    err("E_SCONFITTA_NON_CERTIFICATA", q)
                premesse.add("PREMESSA RANGHI %s" % ident)
            else:
                if not non_perde(t, v, X):
                    err("E_FOGLIA_FALSA", q, "valore " + v)
                premesse.add("PREMESSA COERENZA %s obiettivo %s" % (ident, X))
    return premesse
