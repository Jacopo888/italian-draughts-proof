"""Abstract game graphs in the text format of docs/CERTIFICATI.md 5.2, and the
line tokenizer shared by all the text formats of CERTIFICATI.md 5 (graphs,
certificates, fake tables).

    GRAFO 1
    nodo <id> <W|B> -> <id> <id> ...
    db <id> <V|P|S> [cert]
    db <id> fuori
    fine

A graph that breaks these rules raises GrafoMalformato (E_GRAFO_MALFORMATO).
"""

import re


class SintassiError(ValueError):
    """A text file that cannot even be split into lines and symbols."""


class GrafoMalformato(ValueError):
    pass


ID_RE = re.compile(r"[a-z][a-z0-9_]{0,31}")


def is_id(text):
    """CERTIFICATI 5.2: 1 to 32 characters among a-z, 0-9, _, the first a letter."""
    return ID_RE.fullmatch(text) is not None


def righe_con_errori(data):
    """Split a text file (bytes) into [(line number, [symbols], error)],
    CERTIFICATI 5.2 and 9.4: symbols separated by one or more spaces or tabs;
    empty lines and text from '#' to the end of the line ignored (any byte is
    allowed in a comment); line ends LF or CR LF (a CR not followed by LF is
    not a line end).  Outside comments only spaces, tabs and printable ASCII
    are allowed: otherwise `error` is a message (else None), and the line is
    kept even without symbols (symbols = [""]) so that the error is seen when
    the line is reached.  Lines without symbols and without error are left out."""
    if isinstance(data, str):
        data = data.encode("utf-8")
    out = []
    pos, number, n = 0, 0, len(data)
    while pos < n:
        number += 1
        end = data.find(b"\n", pos)
        has_lf = end != -1
        if not has_lf:
            end = n
        raw = data[pos:end]
        pos = end + 1
        if has_lf and raw.endswith(b"\r"):
            raw = raw[:-1]
        cut = raw.find(b"#")
        if cut != -1:
            raw = raw[:cut]
        symbols, cur, error = [], bytearray(), None
        for b in raw:
            if b in (0x20, 0x09):
                if cur:
                    symbols.append(cur.decode("ascii"))
                    cur = bytearray()
            elif 0x21 <= b <= 0x7E:
                cur.append(b)
            elif error is None:
                error = "line %d: %s" % (number, "isolated CR" if b == 0x0D
                                          else "character not allowed (code %d)" % b)
        if cur:
            symbols.append(cur.decode("ascii"))
        if symbols or error:
            out.append((number, symbols or [""], error))
    return out


def righe(data):
    """[(line number, [symbols])] of righe_con_errori; SintassiError at the
    first line with a forbidden character (graphs and fake tables)."""
    out = []
    for number, symbols, error in righe_con_errori(data):
        if error:
            raise SintassiError(error)
        out.append((number, symbols))
    return out


def normalizza(data):
    """Bytes with every CR LF replaced by LF (CERTIFICATI 5.1)."""
    if isinstance(data, str):
        data = data.encode("utf-8")
    return data.replace(b"\r\n", b"\n")


class Grafo:
    """An explicit finite game graph.

    ordine  -- node ids in the order of the file
    tratto  -- id -> 'W' | 'B'
    succ    -- id -> list of successor ids, in the order of the 'nodo' line
    db      -- id -> 'fuori' | (value 'V'|'P'|'S', certified bool); nodes
               without a 'db' line are absent
    """

    def __init__(self):
        self.ordine = []
        self.tratto = {}
        self.succ = {}
        self.db = {}

    def aggiungi(self, nodo, tratto, succ):
        self.ordine.append(nodo)
        self.tratto[nodo] = tratto
        self.succ[nodo] = list(succ)

    def testo(self):
        out = ["GRAFO 1"]
        for q in self.ordine:
            out.append(" ".join(["nodo", q, self.tratto[q], "->"] + self.succ[q]))
        for q in self.ordine:
            if q in self.db:
                d = self.db[q]
                if d == "fuori":
                    out.append("db %s fuori" % q)
                else:
                    out.append("db %s %s%s" % (q, d[0], " cert" if d[1] else ""))
        out.append("fine")
        return "\n".join(out) + "\n"

    def copia(self):
        g = Grafo()
        for q in self.ordine:
            g.aggiungi(q, self.tratto[q], self.succ[q])
        g.db = dict(self.db)
        return g


def leggi_grafo(data):
    """Parse a graph (bytes or str).  Raise GrafoMalformato on any violation of 5.2."""
    try:
        lines = righe(data)
    except SintassiError as e:
        raise GrafoMalformato(str(e))
    if not lines or lines[0][1] != ["GRAFO", "1"]:
        raise GrafoMalformato("the first line must be 'GRAFO 1'")
    g = Grafo()
    ended = False
    db_seen = []
    for number, sym in lines[1:]:
        if ended:
            raise GrafoMalformato("line %d: text after 'fine'" % number)
        head = sym[0]
        if head == "fine":
            if len(sym) != 1:
                raise GrafoMalformato("line %d: 'fine' takes no arguments" % number)
            ended = True
        elif head == "nodo":
            if len(sym) < 4 or sym[3] != "->":
                raise GrafoMalformato("line %d: expected 'nodo <id> <W|B> -> ...'" % number)
            q, side, succ = sym[1], sym[2], sym[4:]
            if not is_id(q):
                raise GrafoMalformato("line %d: bad id %r" % (number, q))
            if side not in ("W", "B"):
                raise GrafoMalformato("line %d: bad side %r" % (number, side))
            if q in g.tratto:
                raise GrafoMalformato("line %d: node %r declared twice" % (number, q))
            for s in succ:
                if not is_id(s):
                    raise GrafoMalformato("line %d: bad id %r" % (number, s))
            if len(set(succ)) != len(succ):
                raise GrafoMalformato("line %d: repeated successor" % number)
            g.aggiungi(q, side, succ)
        elif head == "db":
            if len(sym) == 3 and sym[2] == "fuori":
                entry = "fuori"
            elif len(sym) == 3 and sym[2] in ("V", "P", "S"):
                entry = (sym[2], False)
            elif len(sym) == 4 and sym[2] in ("V", "P", "S") and sym[3] == "cert":
                entry = (sym[2], True)
            else:
                raise GrafoMalformato("line %d: bad 'db' line" % number)
            q = sym[1]
            if not is_id(q):
                raise GrafoMalformato("line %d: bad id %r" % (number, q))
            if q in g.db:
                raise GrafoMalformato("line %d: two 'db' lines for %r" % (number, q))
            g.db[q] = entry
            db_seen.append((number, q))
        else:
            raise GrafoMalformato("line %d: unknown line %r" % (number, head))
    if not ended:
        raise GrafoMalformato("missing 'fine'")
    for q in g.ordine:
        for s in g.succ[q]:
            if s not in g.tratto:
                raise GrafoMalformato("successor %r of %r is not declared" % (s, q))
    for number, q in db_seen:
        if q not in g.tratto:
            raise GrafoMalformato("line %d: 'db' for undeclared node %r" % (number, q))
    return g
