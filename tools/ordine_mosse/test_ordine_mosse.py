#!/usr/bin/env python3
"""Test of tools/ordine_mosse on a tiny hand-made run (no data from the cluster or the book).

    python -I -B tools/ordine_mosse/test_ordine_mosse.py

Root W:W22,23:B9,10, goal W (X = White to move, four moves c0..c3, the order of G).
  J0 on c0: IGNOTO (pn 5, dn 3), 100 expansions; J5 continues J0 (chain), 300 cumulative.
  J1 on c1: NON_PERDE, certificate A, 10 expansions: the proof's move.
  J2 on c2: PERDE_INDIZIO, 1 expansion.
  J3 on c3: IGNOTO (pn 2, dn 9), 50 expansions; a discarded run-ahead on c3, 40 physical.
  J6 on c0: NON_PERDE with a SMALLER hash, verified but never consumed: it must not enter the
  proof (the composition must choose c1, although c0 comes first in the order of G).
"""

import gzip
import json
import os
import shutil
import sys
import tempfile
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, QUI)
import analizza  # noqa: E402
import caratteristiche  # noqa: E402
import corsa  # noqa: E402

sys.path.insert(0, os.path.join(QUI, "..", "..", "ref"))
import fen as rf  # noqa: E402
import rules  # noqa: E402

RADICE = "W:W22,23:B9,10"
A, Z, COMP = "a" * 64, "0" * 64, "f" * 64


def ident(k):
    return str(k) * 64


def costruisci(d):
    figli = sorted(rf.to_fen(s) for s in rules.successors(rf.parse_fen(RADICE)))
    assert len(figli) == 4
    c0, c1, c2, c3 = figli
    J = {k: ident(k) for k in (0, 1, 2, 3, 5, 6)}
    lavori = [[J[0], c0, "indizi", 1000000, 1, 0, None, 256000000, None],
              [J[1], c1, "indizi", 1000000, 1, 0, None, 256000000, None],
              [J[2], c2, "indizi", 1000000, 1, 0, None, 256000000, None],
              [J[3], c3, "indizi", 1000000, 1, 0, None, 256000000, None],
              [J[5], c0, "indizi", 2000000, 2, 0, None, 256000000, J[0]],
              [J[6], c0, "indizi", 4000000, 3, 0, None, 256000000, None]]
    esiti = [[J[0], "IGNOTO", None, "e"], [J[1], "NON_PERDE", A, "e"], [J[2], "PERDE_INDIZIO", None, "e"],
             [J[3], "IGNOTO", None, "e"], [J[5], "IGNOTO", None, "e"], [J[6], "NON_PERDE", Z, "e"]]
    dati = {J[0]: [5, 3, 100, []], J[1]: [0, 1 << 63, 10, []], J[2]: [1 << 63, 0, 1, []],
            J[3]: [2, 9, 50, []], J[5]: [4, 4, 300, []], J[6]: [0, 1 << 63, 7, []]}
    stato = {"nodi": [[RADICE, None]] + [[c, RADICE] for c in figli], "lavori": lavori, "esiti": esiti,
             "fatti": [[c1, "NON_PERDE", A], [c0, "NON_PERDE", Z], [RADICE, "NON_PERDE", COMP]],
             "verifiche": {A: ["VALIDO", "-", "-"], Z: ["VALIDO", "-", "-"], COMP: ["VALIDO", "-", "-"]},
             "composizioni": {COMP: RADICE}, "ultima_seq": 3, "potati": []}
    snap = {"classi": {}, "dati_figli": dati, "riferimenti": {COMP: [A]}, "stato": stato}
    with gzip.open(os.path.join(d, "registro.log.gz"), "wt") as f:
        f.write("ISTANTANEA 1 3 1\n" + json.dumps(snap) + "\nimpronta x\n")
        f.write("1 1 AVVIO 1 1 x 0\n2 1 ONDA 0 5 0\n3 1 COMPOSIZIONE %s %s 0\n" % (COMP, RADICE))
    ev = [(0.0, "inizio", "x")]
    for k, n in ((0, c0), (1, c1), (2, c2), (3, c3)):
        ev.append((1.0, "lancio", J[k][:16], n))
    ev += [(1.5, "fine", J[2][:16]), (1.5, "espansioni_fisiche", J[2][:16], "1", "1", "0", "1", "completo"),
           (2.0, "fine", J[1][:16]), (2.0, "espansioni_fisiche", J[1][:16], "10", "10", "0", "10", "completo"),
           (3.0, "fine", J[0][:16]), (3.0, "espansioni_fisiche", J[0][:16], "100", "100", "0", "100", "completo"),
           (3.0, "lancio", J[5][:16], c0),
           (3.0, "consumo", J[0][:16], "1", "1"), (3.1, "consumo", J[1][:16], "2", "2"),
           (3.2, "consumo", J[2][:16], "3", "3"),
           (4.0, "avvio_contabilita", "r" * 16, c3, "indizi", "2000000", "2"), (4.0, "lancio", "r" * 16, c3),
           (5.0, "espansioni_fisiche", "r" * 16, "40", "40", "0", "40", "anticipo_scartato"),
           (6.0, "fine", J[3][:16]), (6.0, "espansioni_fisiche", J[3][:16], "50", "50", "0", "50", "completo"),
           (6.0, "lancio", J[6][:16], c0), (6.1, "consumo", J[3][:16], "4", "4"),
           (6.5, "fine", J[6][:16]), (6.5, "espansioni_fisiche", J[6][:16], "7", "7", "0", "7", "completo"),
           (7.0, "fine", J[5][:16]), (7.0, "espansioni_fisiche", J[5][:16], "200", "300", "100", "300", "completo"),
           (7.1, "consumo", J[5][:16], "5", "5"), (8.0, "chiusura", "")]
    with gzip.open(os.path.join(d, "traccia.tsv.gz"), "wt") as f:
        for t, e, *c in ev:
            f.write("\t".join(["%.3f" % t, e] + list(c)) + "\n")
    with open(os.path.join(d, "CONFIG"), "w") as f:
        f.write("GESTORE-CONFIG 4\nobiettivo W\nradice %s\n" % RADICE)
    return figli


class Prova(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.figli = costruisci(self.d)
        self.c = corsa.Corsa(self.d, "prova")
        self.c.ricostruisci()
        self.xs = self.c.nodi_x()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_composizione(self):
        c0, c1, c2, c3 = self.figli
        self.assertTrue(self.c.valida)
        self.assertEqual(self.c.scelta, {RADICE: c1})       # not c0: J6 was never consumed
        self.assertEqual(self.c.uscite, {c1: A})
        self.assertAlmostEqual(self.c.t_np[c1], 3.1)
        self.assertEqual(self.c.ramo[c0], ("alt", RADICE, c0))
        self.assertEqual(self.c.ramo[c1], ("prova",))

    def test_costi_e_verdetti(self):
        c0, c1, c2, c3 = self.figli
        self.assertEqual(self.c.fisiche_totali, 1 + 10 + 100 + 40 + 50 + 7 + 200)
        self.assertEqual(self.c.fisiche_senza_anticipi, self.c.fisiche_totali - 40)
        self.assertEqual(self.c.logiche_totali, 100 + 10 + 1 + 50 + 200 + 7)   # J5: 300 - 100
        (x,) = self.xs
        f = {r["nodo"]: r for r in x["figli"]}
        self.assertEqual(f[c0]["fis_tot"], 307)
        self.assertEqual(f[c0]["log_tot"], 307)
        self.assertEqual(f[c3]["fis_tot"], 90)
        self.assertEqual(f[c3]["fisn_tot"], 50)
        # before the proof's move was proved (3.1): J0 all, J5 0.1 of 4 s, J3 2.1 of 5 s, run-ahead none
        self.assertAlmostEqual(f[c0]["fis_prima"], 100 + 200 * 0.1 / 4, places=6)
        self.assertAlmostEqual(f[c3]["fis_prima"], 50 * 2.1 / 5, places=6)
        self.assertEqual(f[c0]["verdetto"], "dimostrata")   # evidence: J6's fact, verified
        self.assertEqual(f[c2]["verdetto"], "indizio")
        self.assertEqual(f[c3]["verdetto"], "aperta")
        self.assertEqual((f[c0]["sonda_pn"], f[c0]["sonda_dn"]), (5, 3))
        self.assertEqual(f[c1]["sonda_pn"], 0)
        self.assertEqual(f[c2]["sonda_pn"], corsa.INF)
        self.assertEqual((f[c3]["sonda_pn"], f[c3]["sonda_dn"]), (2, 9))
        self.assertEqual({(r["split_pn"], r["split_dn"]) for r in x["figli"]}, {(1, 1)})   # initial wave

    def test_ordini(self):
        (x,) = self.xs
        for r in x["figli"]:
            r.update(caratteristiche.caratteristiche(r["nodo"], "W"))
            self.assertEqual(r["risposte"], len(rules.successors(rf.parse_fen(r["nodo"]))))
        O = analizza.ordini()
        alt = sum(r["fis_tot"] for r in x["figli"] if not r["prova"])
        v = analizza.valuta(x, O["perfetto"], "fis_tot")
        self.assertEqual((v["rango"], v["primo"], v["risparmio"]), (1, 1.0, alt))
        v = analizza.valuta(x, O["casuale"], "fis_tot")
        self.assertEqual(v["rango"], 2.5)
        self.assertAlmostEqual(v["risparmio"], alt / 2)
        self.assertAlmostEqual(sum(v["dist"].values()), 1.0)
        # probe pn: c1 (0) first; its probe cost (10) is not an alternative's and is not subtracted
        v = analizza.valuta(x, O["solo pn (sonda)"], "fis_tot", dopo_giro=True)
        self.assertEqual(v["primo"], 1.0)
        self.assertAlmostEqual(v["risparmio"], (307 - 100) + (1 - 1) + (90 - 50))


if __name__ == "__main__":
    unittest.main()
