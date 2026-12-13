"""Reader of the opening book of Kingsrow Italian (`kr_italian.odb`).

UNTRUSTED TOOL (docs/DESIGN.md 2.4): what it reads only orders the proof search,
it never enters a certificate.  The format is undocumented by its author; what is
known, how sure we are of each field and how it was checked is in
docs/worklog/BOOK_FORMAT.md.  Python 3, standard library only.  The book is read in
place and never copied.

Layout (little endian; docs/worklog/BOOK_FORMAT.md):

  header  32 bytes, plain: b"4.01", u32 0, u32 ?, u32 1, u32 positions,
          u32 slots, u32 ?, u32 masks
  masks   `masks` u32 words: the king masks (positions with kings point here)
  slots   `slots` records of 12 bytes: an open-addressing hash table, an empty
          slot is 12 bytes 0x55
  coding  every byte after the header is stored nibble by nibble as
          (nibble + 5) mod 16: decoding subtracts 5 from each nibble
  record  three u32 words (after decoding) A, B, C:
          B = black pieces, C = white pieces (men and kings), bit b = square
              4*(b//4) + 4 - b%4 (FID numbering, docs/REGOLE.md 2.1)
          A bit 0 kings present, bit 1 side to move (1 = White),
            bits 2-6 index of the book move in Kingsrow's move order,
            without kings: bits 7-11 a second move index (31 = none),
                           bits 12-23 the score, signed;
            with kings:    bits 7-16 index of the kings mask,
                           bits 20-31 the score, signed.
          The score is Kingsrow's: positive good for Black, a man = 100.
"""

import os
import struct

MAGIC = b"4.01"
HEADER = 32
RECORD = 12
EMPTY = b"\x55" * RECORD
NESSUNA = 31            # second move index: none

_BYTE = bytes((((b >> 4) - 5) & 15) << 4 | (((b & 15) - 5) & 15) for b in range(256))

LIBRO_PREDEFINITO = os.environ.get(
    "DAMA_LIBRO_KR",
    "<repo>/third_party/kingsrow_italian/estratto/app/engines/kr_italian.odb")

# Kingsrow bit -> FID square (1..32), and the 32-bit FID mask of a Kingsrow mask
BIT_CASELLA = tuple(4 * (b >> 2) + 4 - (b & 3) for b in range(32))


class ErroreLibro(Exception):
    pass


def decodifica(raw):
    """Plain bytes of coded bytes (each nibble minus 5, mod 16)."""
    return raw.translate(_BYTE)


def codifica(plain):
    """Inverse of decodifica (used by the tests to build tiny books)."""
    return bytes(((((b >> 4) + 5) & 15) << 4) | (((b & 15) + 5) & 15) for b in plain)


def a_fid(m):
    """Kingsrow bit mask -> FID mask (bit i = square i+1)."""
    out = 0
    b = 0
    while m:
        if m & 1:
            out |= 1 << (BIT_CASELLA[b] - 1)
        m >>= 1
        b += 1
    return out


def da_fid(m):
    """FID mask (bit i = square i+1) -> Kingsrow bit mask."""
    out = 0
    for b in range(32):
        if m >> (BIT_CASELLA[b] - 1) & 1:
            out |= 1 << b
    return out


def _segno(v, bit):
    return v - (1 << bit) if v >> (bit - 1) else v


class Voce:
    """One book position.  Masks are FID masks (bit i = square i+1)."""
    __slots__ = ("nero", "bianco", "dame", "tratto_bianco", "mossa", "mossa2", "valore", "a")

    def __init__(self, nero, bianco, dame, tratto_bianco, mossa, mossa2, valore, a):
        self.nero, self.bianco, self.dame = nero, bianco, dame
        self.tratto_bianco, self.mossa, self.mossa2, self.valore, self.a = tratto_bianco, mossa, mossa2, valore, a

    def fen(self):
        return fen(self.nero, self.bianco, self.dame, self.tratto_bianco)

    def pezzi(self):
        return bin(self.nero | self.bianco).count("1")

    def chiave(self):
        return chiave(self.nero, self.bianco, self.dame, self.tratto_bianco)


def fen(nero, bianco, dame, tratto_bianco):
    def lista(m):
        return ",".join(("K%d" if dame >> i & 1 else "%d") % (i + 1) for i in range(32) if m >> i & 1)
    return "%s:W%s:B%s" % ("W" if tratto_bianco else "B", lista(bianco), lista(nero))


def chiave(nero, bianco, dame, tratto_bianco):
    """Integer key of a position: 97 bits (black, white, kings, side)."""
    return (((nero << 32 | bianco) << 32 | dame) << 1) | (1 if tratto_bianco else 0)


def chiave_da_fen(f):
    """Key of a FEN in the canonical form of docs/MOVE_GENERATOR_CLI.md (also accepts any order)."""
    t, wl, bl = f.strip().split(":")
    if not (wl.startswith("W") and bl.startswith("B")) or t not in ("W", "B"):
        raise ValueError("FEN non valido: %r" % f)
    nero = bianco = dame = 0
    for lista, colore in ((wl[1:], "W"), (bl[1:], "B")):
        for s in lista.split(","):
            if not s:
                continue
            k = s[0] == "K"
            n = int(s[1:] if k else s)
            if not 1 <= n <= 32:
                raise ValueError("casella fuori da 1..32: %r" % f)
            if colore == "W":
                bianco |= 1 << (n - 1)
            else:
                nero |= 1 << (n - 1)
            if k:
                dame |= 1 << (n - 1)
    return chiave(nero, bianco, dame, t == "W")


def voce_da_parole(a, b, c, maschere):
    """A Voce from the three decoded words; maschere = decoded mask table (Kingsrow bits)."""
    nero, bianco = a_fid(b), a_fid(c)
    if a & 1:
        idx = (a >> 7) & 0x3FF
        if idx >= len(maschere):
            raise ErroreLibro("indice di maschera delle dame %d fuori tabella" % idx)
        dame = a_fid(maschere[idx])
        valore = _segno((a >> 20) & 0xFFF, 12)
        mossa2 = NESSUNA
    else:
        dame = 0
        valore = _segno((a >> 12) & 0xFFF, 12)
        mossa2 = (a >> 7) & 31
    return Voce(nero, bianco, dame, bool(a >> 1 & 1), (a >> 2) & 31, mossa2, valore, a)


class Intestazione:
    def __init__(self, raw):
        if len(raw) < HEADER or raw[:4] != MAGIC:
            raise ErroreLibro("intestazione sconosciuta: %r" % raw[:8])
        (self.zero, self.ignoto, self.uno, self.posizioni, self.caselle, self.ignoto2,
         self.maschere) = struct.unpack("<7I", raw[4:HEADER])
        self.inizio_maschere = HEADER
        self.inizio_caselle = HEADER + 4 * self.maschere
        self.lunghezza_attesa = self.inizio_caselle + RECORD * self.caselle


class Libro:
    """The whole book in memory (24 MB)."""

    def __init__(self, percorso=None):
        self.percorso = percorso or LIBRO_PREDEFINITO
        with open(self.percorso, "rb") as f:
            raw = f.read()
        self.intestazione = h = Intestazione(raw)
        if len(raw) != h.lunghezza_attesa:
            raise ErroreLibro("lunghezza %d, attesa %d" % (len(raw), h.lunghezza_attesa))
        t = decodifica(raw[h.inizio_maschere:h.inizio_caselle])
        self.maschere = struct.unpack("<%dI" % h.maschere, t)
        self._raw = raw

    def parole(self):
        """Yield (slot, A, B, C) for every occupied slot, in slot order."""
        h = self.intestazione
        raw = self._raw
        base = h.inizio_caselle
        for s in range(h.caselle):
            r = raw[base + RECORD * s: base + RECORD * (s + 1)]
            if r == EMPTY:
                continue
            a, b, c = struct.unpack("<3I", decodifica(r))
            yield s, a, b, c

    def voci(self):
        for _, a, b, c in self.parole():
            yield voce_da_parole(a, b, c, self.maschere)

    def indice(self):
        """dict key -> Voce of the whole book."""
        return {v.chiave(): v for v in self.voci()}
