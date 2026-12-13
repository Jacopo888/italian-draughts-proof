"""Certificate files (docs/CERTIFICATE_SPEC.md 5): header, references, closure, the campaign's pool.

Untrusted readers: they only find files and names; the checker decides validity.
The pool is a folder `certificati/<sha256>.txt|.bin`, content addressed (as the manager's).
"""

import hashlib
import os
import struct
import re

from . import durevole

TIPI_BIN = {1: "NON_PERDE", 2: "PERDE"}
BK = 65536
MAX_CHIUSURA = 2000000


def controlla_sha(sha):
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha):
        raise ValueError("impronta di certificato non valida: %r" % sha)
    return sha


def impronta(percorso):
    """Content hash (5.1): text = SHA-256 after CR LF -> LF; binary = SHA-256 of all bytes before
    the trailer field (computed, not read from the trailer)."""
    with open(percorso, "rb") as f:
        testa = f.read(8)
    if testa == b"DAMACERT":
        n = os.path.getsize(percorso)
        if n < 296:
            raise ValueError("certificato binario troncato: %s" % percorso)
        h = hashlib.sha256()
        with open(percorso, "rb") as f:
            resto = n - 32
            while resto > 0:
                b = f.read(min(resto, 1 << 22))
                if not b:
                    break
                h.update(b)
                resto -= len(b)
            finale = f.read(32)
        if finale != h.digest():
            raise ValueError("impronta binaria diversa dai bytes: %s" % percorso)
        return h.hexdigest()
    with open(percorso, "rb") as f:
        h, coda = hashlib.sha256(), b""
        while True:
            b = f.read(1 << 22)
            if not b:
                h.update(coda)
                return h.hexdigest()
            b = coda + b
            coda = b[-1:] if b.endswith(b"\r") else b""
            h.update((b[:-1] if coda else b).replace(b"\r\n", b"\n"))


def chiave_a_fen(k):
    """13-byte position key (5.5.2) -> canonical FEN."""
    if len(k) != 13 or k[0] not in (0, 1):
        raise ValueError("chiave binaria non valida")
    lato = "W" if k[0] == 0 else "B"
    w, b, d = struct.unpack(">III", k[1:13])

    def lista(m):
        out = []
        for n in range(1, 33):
            if m >> (n - 1) & 1:
                out.append(("K%d" if d >> (n - 1) & 1 else "%d") % n)
        return ",".join(out)
    return "%s:W%s:B%s" % (lato, lista(w), lista(b))


class Testa:
    """tipo, obiettivo, radice, istanza, regole, database (tipo, impronta), riferimenti [(sha, tipo,
    obiettivo, radice)], formato."""

    def __init__(self, **k):
        self.__dict__.update(k)


def leggi_testa(percorso):
    with open(percorso, "rb") as f:
        testa = f.read(256)
    if testa[:8] == b"DAMACERT":
        return _testa_bin(percorso, testa)
    return _testa_txt(percorso)


def _testa_bin(percorso, h):
    if len(h) < 256:
        raise ValueError("binario troncato: %s" % percorso)
    tipo = TIPI_BIN.get(h[11], "?")
    ob = "W" if h[12] == 0 else "B"
    dbt = {0: "nessuno", 1: "kingsrow2", 2: "finta"}.get(h[14], "?")
    R = struct.unpack(">Q", h[128:136])[0]
    off = struct.unpack(">Q", h[160:168])[0]
    nbyte = R * 64 + ((R + BK - 1) // BK) * 32
    if off != 256 or off + nbyte > os.path.getsize(percorso) - 40 or R > 1000000:
        raise ValueError("sezione riferimenti impossibile o troppo grande: %s" % percorso)
    if h[11] not in TIPI_BIN or h[12] not in (0, 1) or h[14] not in (0, 1, 2):
        raise ValueError("intestazione binaria non valida")
    rif = []
    with open(percorso, "rb") as f:
        f.seek(off)
        letti = 0
        while letti < R:
            n = min(BK, R - letti)
            blocco = f.read(64 * n)
            if len(blocco) != 64 * n or f.read(32) != hashlib.sha256(blocco).digest():
                raise ValueError("blocco riferimenti troncato o corrotto")
            for i in range(n):
                r = blocco[64 * i:64 * i + 64]
                rif.append((r[:32].hex(), TIPI_BIN.get(r[32], "?"), "W" if r[33] == 0 else "B", chiave_a_fen(r[36:49])))
            letti += n
    return Testa(formato="bin", istanza="dama", tipo=tipo, obiettivo=ob, radice=chiave_a_fen(h[16:29]),
                 regole=h[32:64].hex(), database=(dbt, None if dbt == "nessuno" else h[96:128].hex()),
                 riferimenti=rif)


def _testa_txt(percorso):
    d = dict(formato="txt", istanza=None, tipo=None, obiettivo=None, radice=None, regole=None,
             database=("nessuno", None), riferimenti=[])
    with open(percorso, "r", encoding="utf-8") as f:
        visti = set()
        while True:
            riga = f.readline(65537)
            if not riga:
                break
            if len(riga) > 65536:
                raise ValueError("intestazione: riga troppo lunga")
            t = riga.split("#", 1)[0].split()
            if not t:
                continue
            k = t[0]
            if k in ("istanza", "tipo", "obiettivo", "radice", "regole", "database"):
                if k in visti:
                    raise ValueError("campo ripetuto nell'intestazione: %s" % k)
                visti.add(k)
            if k in ("istanza", "tipo", "obiettivo", "radice", "regole") and len(t) == 2:
                d[k] = t[1]
            elif k == "database":
                if len(t) not in (2, 3):
                    raise ValueError("database malformato")
                d["database"] = (t[1], t[2] if len(t) > 2 else None)
            elif k == "rif" and len(t) == 6:
                bers = t[2]
                d["riferimenti"].append((bers[7:] if bers.startswith("sha256:") else bers, t[3], t[4], t[5]))
                controlla_sha(d["riferimenti"][-1][0])
                if len(d["riferimenti"]) > 1000000:
                    raise ValueError("troppi riferimenti")
            elif k in ("uscita", "scelta", "tutte", "foglia", "fine"):
                break
    return Testa(**d)


class Pozzo:
    """The campaign's certificate pool: <cartella>/<sha>.<txt|bin>."""

    def __init__(self, cartella):
        self.cartella = cartella
        os.makedirs(cartella, exist_ok=True)

    def trova(self, sha):
        controlla_sha(sha)
        for e in ("bin", "txt"):
            p = os.path.join(self.cartella, "%s.%s" % (sha, e))
            if os.path.exists(p):
                return p
        return None

    def aggiungi(self, percorso, sha=None):
        """Adds a file (hard link when possible); returns its content hash."""
        attuale = impronta(percorso)
        sha = controlla_sha(sha or attuale)
        if sha != attuale:
            raise ValueError("impronta diversa dai bytes: %s" % percorso)
        with open(percorso, "rb") as f:
            ext = "bin" if f.read(8) == b"DAMACERT" else "txt"
        dest = os.path.join(self.cartella, "%s.%s" % (sha, ext))
        if os.path.exists(dest) and impronta(dest) != sha:
            raise ValueError("certificato del pozzo corrotto: %s" % dest)
        durevole.collega_o_copia(percorso, dest)
        return sha

    def chiusura(self, sha, trova=None):
        """{sha: path} of the closure of `sha` (following references); KeyError if a file is missing."""
        trova = trova or self.trova
        out, coda, pendenti = {}, [sha], {sha}
        while coda:
            s = coda.pop()
            pendenti.discard(s)
            controlla_sha(s)
            if s in out:
                continue
            p = trova(s)
            if p is None:
                raise KeyError(s)
            if impronta(p) != s:
                raise ValueError("impronta diversa dai bytes: %s" % p)
            out[s] = p
            for r in leggi_testa(p).riferimenti:
                if r[0] not in out and r[0] not in pendenti:
                    coda.append(r[0])
                    pendenti.add(r[0])
                    if len(out) + len(pendenti) > MAX_CHIUSURA:
                        raise ValueError("chiusura troppo grande")
        return out


def chiusura_in_cartella(cartella, sha):
    """Closure of `sha` inside a manager's certificati/ folder (any <sha>.<ext> naming)."""
    def trova(s):
        controlla_sha(s)
        for e in ("bin", "txt"):
            p = os.path.join(cartella, "%s.%s" % (s, e))
            if os.path.exists(p):
                return p
        return None
    return Pozzo.chiusura(Pozzo.__new__(Pozzo), sha, trova)


def esporta_chiusura(chiusura, dest):
    """A folder holding exactly the closure (hard links when possible): the package of a check."""
    os.makedirs(dest, exist_ok=True)
    for s, p in chiusura.items():
        durevole.collega_o_copia(p, os.path.join(dest, os.path.basename(p)))
    presenti = set(os.listdir(dest))
    attesi = {os.path.basename(p) for p in chiusura.values()}
    if presenti != attesi:
        raise RuntimeError("la cartella %s non contiene solo la chiusura" % dest)
    return sum(os.path.getsize(p) for p in chiusura.values())
