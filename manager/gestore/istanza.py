"""Instances seen by the manager: successors, side to move, classification.

The manager is not trusted: these answers only shape the upper graph G and
the composition certificate, which `dama_verify cert` checks in full.

- GrafoAstratto: the abstract graph of CERTIFICATE_SPEC 5.2, parsed here.
- Dama: successors from the trusted generator (`dama_verify batch`, one
  persistent process), classification from `dama_solver classifica` (the
  same function the worker uses, SOLVER 3.1 / 8.2, with the database and
  the ablation of CONFIG).  Successors are ordered by the 13-byte key
  (SOLVER 3.11, CERTIFICATE_SPEC 5.5.2).
"""

import re
import subprocess

_ID = re.compile(r"^[a-z][a-z0-9_]{0,31}$")


class ErroreIstanza(Exception):
    pass


# ---------------------------------------------------------------- classes

class Classe:
    """SENZA_MOSSE | FOGLIA v cert | NON_FOGLIA motivo."""
    __slots__ = ("genere", "valore", "cert", "motivo")

    def __init__(self, genere, valore=None, cert=False, motivo=None):
        self.genere, self.valore, self.cert, self.motivo = genere, valore, cert, motivo

    def __str__(self):
        if self.genere == "SENZA_MOSSE":
            return "SENZA_MOSSE"
        if self.genere == "FOGLIA":
            return "FOGLIA_%s_%s" % (self.valore, "cert" if self.cert else "-")
        return "NON_FOGLIA_%s" % (self.motivo or "-")


def classe_da_testo(tok):
    if tok[0] == "SENZA_MOSSE":
        return Classe("SENZA_MOSSE")
    if tok[0] == "FOGLIA" and len(tok) >= 3 and tok[1] in ("V", "P", "S"):
        return Classe("FOGLIA", tok[1], tok[2] == "cert")
    if tok[0] == "NON_FOGLIA":
        return Classe("NON_FOGLIA", motivo=tok[1] if len(tok) > 1 else "-")
    raise ErroreIstanza("classe non riconosciuta: %s" % " ".join(tok))


def classe_da_stringa(s):
    """Inverse of str(Classe) (the classification cache of a snapshot)."""
    if s == "SENZA_MOSSE":
        return Classe("SENZA_MOSSE")
    if s.startswith("FOGLIA_"):
        return Classe("FOGLIA", s[7], s.endswith("_cert"))
    if s.startswith("NON_FOGLIA_"):
        return Classe("NON_FOGLIA", motivo=s[len("NON_FOGLIA_"):])
    raise ErroreIstanza("classe non riconosciuta: %s" % s)


def non_perde(tratto, v, x):
    return (tratto == x and v in ("V", "P")) or (tratto != x and v in ("P", "S"))


def perde(tratto, v, x):
    return (tratto == x and v == "S") or (tratto != x and v == "V")


# Terminal kinds of SOLVER 3.1 for G_X in a mode.
BUONO, CATTIVO, INDIZIO = "BUONO", "CATTIVO", "INDIZIO"


def terminale(classe, tratto, x, modo):
    """BUONO / CATTIVO (certain) / INDIZIO / None (internal node)."""
    if classe.genere == "SENZA_MOSSE":
        return CATTIVO if tratto == x else BUONO
    if classe.genere == "FOGLIA":
        if non_perde(tratto, classe.valore, x):
            return BUONO
        if perde(tratto, classe.valore, x):
            if classe.cert:
                return CATTIVO
            return INDIZIO if modo == "indizi" else None
    return None


# ---------------------------------------------------------------- abstract graph

class GrafoAstratto:
    astratta = True

    def __init__(self, percorso):
        self.tratto_di, self.succ_di, self.db = {}, {}, {}
        self.ordine = []
        with open(percorso, "rb") as f:
            testo = f.read().decode("ascii", errors="replace")
        righe = [r.split("#", 1)[0].split() for r in testo.replace("\r\n", "\n").split("\n")]
        righe = [r for r in righe if r]
        if not righe or righe[0] != ["GRAFO", "1"] or righe[-1] != ["fine"]:
            raise ErroreIstanza("grafo malformato: %s" % percorso)
        for r in righe[1:-1]:
            if r[0] == "nodo" and len(r) >= 4 and r[3] == "->":
                self.tratto_di[r[1]] = r[2]
                self.succ_di[r[1]] = r[4:]
                self.ordine.append(r[1])
            elif r[0] == "db" and len(r) >= 3:
                if r[2] == "fuori":
                    self.db[r[1]] = None
                else:
                    self.db[r[1]] = (r[2], len(r) > 3 and r[3] == "cert")
            else:
                raise ErroreIstanza("riga del grafo non riconosciuta: %s" % " ".join(r))
        for n in self.ordine:
            if not _ID.match(n):
                raise ErroreIstanza("id non valido: %s" % n)
            for s in self.succ_di[n]:
                if s not in self.tratto_di:
                    raise ErroreIstanza("successore non dichiarato: %s" % s)

    def canonica(self, nodo):
        if nodo not in self.tratto_di:
            raise ErroreIstanza("nodo non dichiarato: %s" % nodo)
        return nodo

    def tratto(self, nodo):
        return self.tratto_di[nodo]

    def successori(self, nodo):
        return list(self.succ_di[nodo])

    def classifica(self, nodi):
        out = {}
        for n in nodi:
            if not self.succ_di[n]:
                out[n] = Classe("SENZA_MOSSE")
            elif self.db.get(n) is not None:
                v, c = self.db[n]
                out[n] = Classe("FOGLIA", v, c)
            else:
                out[n] = Classe("NON_FOGLIA", motivo="altro" if n not in self.db else "fuori")
        return out

    def chiudi(self):
        pass


# ---------------------------------------------------------------- dama

def chiave_fen(fen):
    """13-byte key of CERTIFICATE_SPEC 5.5.2 as a tuple (side, white, black, kings)."""
    lato, bianchi, neri = fen.split(":")
    mw = mb = mk = 0
    for parte, nome in ((bianchi, "W"), (neri, "B")):
        if parte[0] != nome:
            raise ErroreIstanza("FEN non canonico: %s" % fen)
        for voce in filter(None, parte[1:].split(",")):
            dama = voce.startswith("K")
            n = int(voce[1:] if dama else voce)
            bit = 1 << (n - 1)
            if nome == "W":
                mw |= bit
            else:
                mb |= bit
            if dama:
                mk |= bit
    return (0 if lato == "W" else 1, mw, mb, mk)


class Dama:
    astratta = False

    def __init__(self, verificatore, risolutore, db_argomenti, ablazione, servizio=None):
        self.risolutore = risolutore
        self.servizio = servizio  # esecutore.EsecutoreServizio: classification without reopening the database
        self.db_argomenti = list(db_argomenti)
        self.ablazione = ablazione
        self._batch = subprocess.Popen([verificatore, "batch"], stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, text=True, bufsize=1)
        self._cache = {}

    def canonica(self, fen):
        c = self.classifica_testo([fen])
        return c[0][0]

    def tratto(self, fen):
        return fen[0]

    def successori(self, fen):
        if fen in self._cache:
            return list(self._cache[fen])
        self._batch.stdin.write("succ %s\n" % fen)
        self._batch.stdin.flush()
        out = []
        while True:
            r = self._batch.stdout.readline()
            if not r:
                raise ErroreIstanza("dama_verify batch terminato")
            r = r.strip()
            if r == ".":
                break
            if r.startswith("ERRORE"):
                raise ErroreIstanza("dama_verify batch: %s (%s)" % (r, fen))
            out.append(r)
        out.sort(key=chiave_fen)
        self._cache[fen] = out
        return list(out)

    def classifica_testo(self, fens):
        cmd = [self.risolutore, "classifica"] + self.db_argomenti
        if self.ablazione is not None:
            cmd += ["--ablazione", str(self.ablazione)]
        testo = "".join(f + "\n" for f in fens)
        if self.servizio is not None:
            codice, out, err = self.servizio.classifica(testo)
        else:
            p = subprocess.run(cmd, input=testo, capture_output=True, text=True)
            codice, out, err = p.returncode, p.stdout, p.stderr
        if codice != 0:
            raise ErroreIstanza("dama_solver classifica: codice %d: %s" % (codice, err.strip()))
        righe = [r.split() for r in out.splitlines() if r.strip()]
        if len(righe) != len(fens) or any(r[0] == "ERRORE" for r in righe):
            raise ErroreIstanza("dama_solver classifica: risposta inattesa")
        return [(r[0], r[1:]) for r in righe]

    def classifica(self, nodi):
        nodi = list(nodi)
        if not nodi:
            return {}
        out = {}
        for f, (fc, tok) in zip(nodi, self.classifica_testo(nodi)):
            if fc != f:
                raise ErroreIstanza("FEN non canonico nel grafo: %s / %s" % (f, fc))
            out[f] = classe_da_testo(tok)
        return out

    def chiudi(self):
        try:
            self._batch.stdin.close()
            self._batch.wait(timeout=10)
        except Exception:
            self._batch.kill()
