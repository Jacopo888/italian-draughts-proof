#!/usr/bin/env python3
"""Tests of the book reader (tools/libro/libro_kr.py) on tiny hand-made books.

    python3 -I -B tools/libro/test_libro.py            # fixtures only
    DAMA_LIBRO_KR=<kr_italian.odb> python3 -I -B tools/libro/test_libro.py --vero
        also a few facts of the real file (docs/worklog/BOOK_FORMAT.md 6); the file is read in place.
"""

import os
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import libro_kr as K  # noqa: E402

INIZIO = "W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12"


def fid(*caselle):
    m = 0
    for c in caselle:
        m |= 1 << (c - 1)
    return m


def parola_a(tratto_bianco, mossa, valore, mossa2=K.NESSUNA, indice_dame=None):
    a = (2 if tratto_bianco else 0) | (mossa << 2)
    if indice_dame is None:
        return a | (mossa2 << 7) | ((valore & 0xFFF) << 12)
    return a | 1 | (indice_dame << 7) | ((valore & 0xFFF) << 20)


def libro_finto(voci, maschere=(), caselle=7):
    """voci: list of (slot, A, black FID mask, white FID mask)."""
    testa = b"4.01" + struct.pack("<7I", 0, 0x4000C42B, 1, len(voci), caselle, 0, len(maschere))
    corpo = bytearray(K.EMPTY * caselle)
    for slot, a, nero, bianco in voci:
        corpo[12 * slot:12 * slot + 12] = K.codifica(struct.pack("<3I", a, K.da_fid(nero), K.da_fid(bianco)))
    tab = K.codifica(struct.pack("<%dI" % len(maschere), *[K.da_fid(m) for m in maschere]))
    f = tempfile.NamedTemporaryFile(delete=False, suffix=".odb")
    f.write(testa + tab + bytes(corpo))
    f.close()
    return f.name


class Codifica(unittest.TestCase):
    def test_nibble_meno_cinque(self):
        self.assertEqual(K.decodifica(b"\x55"), b"\x00")
        self.assertEqual(K.decodifica(b"\x04"), b"\xbf")   # 0-5 = 11, 4-5 = 15
        for b in range(256):
            self.assertEqual(K.decodifica(K.codifica(bytes([b]))), bytes([b]))

    def test_bit_casella(self):
        self.assertEqual(K.BIT_CASELLA[0], 4)
        self.assertEqual(K.BIT_CASELLA[3], 1)
        self.assertEqual(K.BIT_CASELLA[4], 8)
        self.assertEqual(K.BIT_CASELLA[31], 29)
        self.assertEqual(sorted(K.BIT_CASELLA), list(range(1, 33)))
        m = fid(1, 5, 12, 29, 32)
        self.assertEqual(K.a_fid(K.da_fid(m)), m)

    def test_parola_vera_della_posizione_iniziale(self):
        # the stored bytes of the start position: B (black, rows 0-2 full) is 44 54 55 55 and
        # C (white, rows 5-7 full) is 55 55 45 44 in kr_italian.odb
        nero, bianco = fid(*range(1, 13)), fid(*range(21, 33))
        a = parola_a(True, 1, 0)
        rec = K.codifica(struct.pack("<3I", a, K.da_fid(nero), K.da_fid(bianco)))
        self.assertEqual(rec[4:8], bytes.fromhex("44545555"))
        self.assertEqual(rec[8:12], bytes.fromhex("55554544"))
        v = K.voce_da_parole(*struct.unpack("<3I", K.decodifica(rec)), maschere=())
        self.assertEqual(v.fen(), INIZIO)
        self.assertEqual((v.valore, v.mossa, v.mossa2), (0, 1, K.NESSUNA))


class Lettura(unittest.TestCase):
    def setUp(self):
        self.voci = [
            (1, parola_a(True, 1, 0), fid(*range(1, 13)), fid(*range(21, 33))),
            (4, parola_a(False, 3, -14, mossa2=2), fid(*range(1, 13)), fid(17, *range(22, 33))),
            (5, parola_a(True, 0, 230, indice_dame=1), fid(3, 30), fid(18)),
        ]
        self.maschere = (fid(1), fid(30), fid(18, 30))
        self.f = libro_finto(self.voci, self.maschere)

    def tearDown(self):
        os.unlink(self.f)

    def test_voci(self):
        lib = K.Libro(self.f)
        v = list(lib.voci())
        self.assertEqual(len(v), 3)
        self.assertEqual(v[0].fen(), INIZIO)
        self.assertTrue(v[0].tratto_bianco)
        self.assertEqual(v[1].fen(), "B:W17,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12")
        self.assertEqual((v[1].valore, v[1].mossa, v[1].mossa2), (-14, 3, 2))
        self.assertEqual(v[2].fen(), "W:W18:B3,K30")
        self.assertEqual(v[2].valore, 230)
        self.assertEqual(v[2].pezzi(), 3)

    def test_chiavi(self):
        lib = K.Libro(self.f)
        idx = lib.indice()
        self.assertIn(K.chiave_da_fen(INIZIO), idx)
        self.assertIn(K.chiave_da_fen("W:W18:BK30,3"), idx)        # any order
        self.assertNotIn(K.chiave_da_fen("W:W18:B3,30"), idx)       # man, not king
        self.assertNotIn(K.chiave_da_fen("B:W18:BK30,3"), idx)      # other side to move

    def test_lunghezza_sbagliata(self):
        with open(self.f, "ab") as g:
            g.write(b"\x55")
        with self.assertRaises(K.ErroreLibro):
            K.Libro(self.f)

    def test_intestazione_sbagliata(self):
        with open(self.f, "r+b") as g:
            g.write(b"3.99")
        with self.assertRaises(K.ErroreLibro):
            K.Libro(self.f)

    def test_indice_dame_fuori_tabella(self):
        os.unlink(self.f)
        self.f = libro_finto([(0, parola_a(True, 0, 1, indice_dame=7), fid(3), fid(18))], self.maschere)
        with self.assertRaises(K.ErroreLibro):
            list(K.Libro(self.f).voci())


class Vero(unittest.TestCase):
    """Facts of the real file (docs/worklog/BOOK_FORMAT.md 6)."""

    def test_vero(self):
        lib = K.Libro()
        h = lib.intestazione
        self.assertEqual((h.posizioni, h.caselle, h.maschere), (1759678, 2023629, 806))
        idx = lib.indice()
        self.assertEqual(len(idx), 1759678)
        v = idx[K.chiave_da_fen(INIZIO)]
        self.assertEqual((v.valore, v.mossa), (0, 1))
        figlie = ["B:W17,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12",
                  "B:W20,21,22,23,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12"]
        for f in figlie:
            self.assertIn(K.chiave_da_fen(f), idx)


if __name__ == "__main__":
    vero = "--vero" in sys.argv
    if vero:
        sys.argv.remove("--vero")
    else:
        del Vero
    unittest.main()
