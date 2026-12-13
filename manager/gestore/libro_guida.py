"""Book hints as untrusted guidance of the manager (docs/worklog/BOOK_AS_GUIDE.md).  Off by default.

`crea --libro <file>` copies a hint file (tools/libro/libro.py suggerimenti) into the state
folder as libro.txt; CONFIG (version 5) names it by content.  For the goal G_X a node found in
the file has Kingsrow's score v (positive good for Black); seen from X, s = v (X = Black) or
-v (X = White); optionally also m, the fewest pieces of a book position within a few plies
below it along book moves (how fast the book line simplifies).  The hints act here only:

  stima   the estimate of an open leaf (policy pn) is scaled as the worker's initial numbers
          (solver/src/libro_guida.hpp): s >= passo: dn * fattore^k; s <= -passo:
          pn * fattore^k, k = min(livelli, |s| // passo).  Finite numbers stay finite (capped
          below INF): a leaf the book calls lost is tried later, never dropped; decided and
          exhausted nodes are untouched.
  dividi  the children of a split are listed best first for the side to move at the parent
          (the book move of X first at an X node, the likely refutation first at the other
          nodes); children not in the file count as score 0; ties keep the generator's order.
          With `semplifica D` > 0, at an X node the book children within D of the best one
          come first ordered by m (the line that simplifies fastest), then by score.
  seme    (`seme K` > 0) the initial wave goes on K more levels along book lines: below every
          leaf of the initial wave that is in the book, an X node is split and only its
          first child in the order above is followed; an opponent node is split and all its
          children that are in the book are followed.  The extra nodes are ordinary NODO
          lines of wave 0; nothing is dropped (every split adds all successors).

Everything is a function of the hint file, the parameters and the node: runs and restarts
are as deterministic as without hints.  With the hints off nothing here is called.
"""

import hashlib
import os
import re
import stat

from .politica import INF


class ErroreLibro(Exception):
    pass


MAX_BYTES = 256 << 20  # same input bound as the worker


def firma(percorso):
    s = os.stat(percorso)
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


def fen_valida(fen):
    """Canonical hint keys, with the worker's strict FEN grammar."""
    t = fen.split(':')
    if len(t) != 3 or t[0] not in ('W', 'B'):
        return False
    viste = set()
    for colore, parte in zip(('W', 'B'), t[1:]):
        if not parte.startswith(colore):
            return False
        prec = 0
        for p in parte[1:].split(',') if parte[1:] else []:
            if not re.fullmatch(r'K?[1-9][0-9]?', p):
                return False
            dama = p.startswith('K')
            n = int(p[1:] if dama else p)
            if not prec < n <= 32 or n in viste or not dama and (n <= 4 if colore == 'W' else n >= 29):
                return False
            viste.add(n)
            prec = n
    return True


def leggi(percorso):
    """(dict canonical FEN -> (score, m or None), SHA-256 of the file, CR LF normalised)."""
    # O_NONBLOCK prevents a named pipe from blocking even before fstat can reject it.
    with os.fdopen(os.open(percorso, os.O_RDONLY | os.O_NONBLOCK), 'rb') as f:
        s = os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_size > MAX_BYTES:
            raise ErroreLibro("%s: non regolare o oltre 256 MiB" % percorso)
        dati = f.read(MAX_BYTES + 1)
    if len(dati) > MAX_BYTES:
        raise ErroreLibro("%s: oltre 256 MiB" % percorso)
    dati = dati.replace(b"\r\n", b"\n")
    sha = hashlib.sha256(dati).hexdigest()
    righe = dati.decode("ascii").split("\n")
    if not righe or righe[0].strip() != "SUGGERIMENTI 1":
        raise ErroreLibro("%s: atteso 'SUGGERIMENTI 1'" % percorso)
    valori = {}
    fine = False
    for n, r in enumerate(righe[1:], 2):
        t = r.split("#", 1)[0].split()
        if not t:
            continue
        if fine:
            raise ErroreLibro("%s, riga %d: testo dopo 'fine'" % (percorso, n))
        if t[0] == "fine":
            if len(t) != 1:
                raise ErroreLibro("%s, riga %d: testo dopo 'fine'" % (percorso, n))
            fine = True
        elif t[0] == "pos":
            if len(t) not in (3, 4):
                raise ErroreLibro("%s, riga %d: atteso 'pos <FEN> <valore> [<pezzi>]'" % (percorso, n))
            try:
                v = int(t[2])
                m = int(t[3]) if len(t) == 4 else None
            except ValueError:
                raise ErroreLibro("%s, riga %d: valore non valido" % (percorso, n))
            if not fen_valida(t[1]) or not -100000 <= v <= 100000 or m is not None and not 0 <= m <= 32:
                raise ErroreLibro("%s, riga %d: posizione o valore fuori intervallo" % (percorso, n))
            if t[1] in valori:
                raise ErroreLibro("%s, riga %d: posizione ripetuta" % (percorso, n))
            valori[t[1]] = (v, m)
        elif t[0] not in ("fonte", "valore", "pezzi"):
            raise ErroreLibro("%s, riga %d: riga sconosciuta" % (percorso, n))
    if not fine:
        raise ErroreLibro("%s: manca 'fine'" % percorso)
    return valori, sha


def pezzi(fen):
    _, w, b = fen.split(":")
    return sum(1 for s in (w[1:] + "," + b[1:]).split(",") if s)


class Guida:
    def __init__(self, percorso, obiettivo, passo, fattore, livelli, sha_atteso=None, semplifica=0):
        prima = firma(percorso)
        self.valori, self.sha = leggi(percorso)
        self.firma = firma(percorso)
        if self.firma != prima:
            raise ErroreLibro("libro.txt cambiato durante la lettura")
        if sha_atteso is not None and self.sha != sha_atteso:
            raise ErroreLibro("libro.txt diverso da quello di CONFIG")
        self.x = obiettivo
        self.passo, self.fattore, self.livelli = passo, fattore, livelli
        self.semplifica = semplifica

    def punteggio(self, fen):
        """Score seen from X, or None."""
        v = self.valori.get(fen)
        if v is None:
            return None
        return v[0] if self.x == "B" else -v[0]

    def semplice(self, fen):
        v = self.valori.get(fen)
        if v is None:
            return 99
        return v[1] if v[1] is not None else pezzi(fen)

    def fattore_di(self, s):
        k = min(self.livelli, abs(s) // self.passo)
        return self.fattore ** k

    def applica(self, fen, pn, dn):
        if pn >= INF or dn >= INF or pn <= 0 or dn <= 0:
            return pn, dn
        s = self.punteggio(fen)
        if s is None:
            return pn, dn
        f = self.fattore_di(s)
        if f == 1:
            return pn, dn
        if s > 0:
            return pn, min(INF - 1, dn * f)
        return min(INF - 1, pn * f), dn

    def avvolgi(self, stima):
        """The leaf estimate of the policy, with the hints."""
        def foglia(n):
            pn, dn = stima(n)
            return self.applica(n, pn, dn)
        return foglia

    def ordina(self, genitore, figli):
        """Children of a split, best first for the side to move at `genitore` (stable)."""
        muove = genitore.split(":", 1)[0]
        segno = 1 if muove == self.x else -1
        noti = [self.punteggio(c) for c in figli if self.punteggio(c) is not None]
        soglia = None
        if segno == 1 and self.semplifica > 0 and noti:
            soglia = max(noti) - self.semplifica

        def chiave(i_c):
            i, c = i_c
            s = self.punteggio(c)
            if s is None:
                return (1, 0, 0, i)
            if soglia is not None and s >= soglia:
                return (0, self.semplice(c), -s, i)
            return (1, -(segno * s), 0, i)
        return [c for _, c in sorted(enumerate(figli), key=chiave)]

    def semina(self, ist, G, righe, foglie, livelli, max_nodi, classifica):
        """docs/worklog/BOOK_AS_GUIDE.md (seme): NODO lines along book lines below `foglie`."""
        espansi = {gen for _, (c, gen) in righe if gen != "-"}
        fronte = [n for n in foglie if n in self.valori]
        for _ in range(livelli):
            nuovi_fronte = []
            for n in fronte:
                if n in espansi or G.nodi[n].term is not None:
                    continue
                figli = ist.successori(n)
                if len(G.nodi) + len(figli) > max_nodi:
                    return
                espansi.add(n)
                nuovi = []
                for c in figli:
                    righe.append(("NODO", [c, n]))
                    if c not in G.nodi and c not in nuovi:
                        nuovi.append(c)
                cl = classifica(nuovi)
                for c in nuovi:
                    G.aggiungi(c, None, cl[c])
                nel_libro = [c for c in self.ordina(n, figli) if c in self.valori]
                if n.split(":", 1)[0] == self.x:
                    nel_libro = nel_libro[:1]
                for c in nel_libro:
                    if c not in nuovi_fronte:
                        nuovi_fronte.append(c)
            fronte = nuovi_fronte


def guida_di(gestore):
    """The Guida of a manager whose CONFIG has a libro line (cached on the object), else None."""
    c = gestore.cfg
    if getattr(c, "libro", None) is None:
        return None
    g = getattr(gestore, "_guida_libro", None)
    L = c.libro
    try:
        if g is None or g.firma != firma(gestore.p("libro.txt")):
            g = Guida(gestore.p("libro.txt"), c.obiettivo, L.passo, L.fattore, L.livelli, sha_atteso=L.sha,
                      semplifica=L.semplifica)
        gestore._guida_libro = g
    except (OSError, UnicodeDecodeError, ErroreLibro) as e:
        from .principale import ESCE_ALLARME, Fermata
        raise Fermata(ESCE_ALLARME, "libro.txt: %s" % e)
    return g


def semina_onda(gestore, G, righe, foglie):
    """Hook of onda_iniziale: the seed lines, when CONFIG has `seme` > 0."""
    g = guida_di(gestore)
    if g is None or gestore.cfg.libro.seme <= 0:
        return
    g.semina(gestore.ist, G, righe, foglie, gestore.cfg.libro.seme, gestore.cfg.max_nodi // 2,
             gestore.ist.classifica)
