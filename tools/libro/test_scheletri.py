#!/usr/bin/env python3
"""Tests of tools/libro/scheletri.py on tiny hand-made book graphs.

    python3 -I -B tools/libro/test_scheletri.py
"""

import json
import os
import sys
import tempfile
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, QUI)
sys.path.insert(0, os.path.join(QUI, "..", "..", "ref"))
import scheletri as S  # noqa: E402
import libro as L  # noqa: E402
import fen as rf  # noqa: E402
import rules  # noqa: E402

INF = float("inf")


def presa_ref(f):
    m = rules.legal_moves(rf.parse_fen(f))
    return bool(m) and m[0].is_capture()


class Presa(unittest.TestCase):
    def test_contro_ref(self):
        casi = [
            L.INIZIO,
            "W:W21:B17",              # white man takes black man 21x14? (17 is up-left/right of 21)
            "W:W21:BK17",             # a man never captures a king
            "W:WK21:BK17",            # a king does
            "B:W22:B18",              # black man forward capture
            "B:W14:B18",              # black man cannot capture backwards
            "B:WK22:BK18",
            "W:W30:B26,22",           # landing square occupied
        ]
        for f in casi:
            self.assertEqual(S.deve_prendere(f), presa_ref(f), f)
        # and every successor of a few book-like positions
        for f in casi[:1]:
            _, succ, _ = L.tratti_ref(f)
            for s in succ:
                _, s2, _ = L.tratti_ref(s)
                for t in list(s2)[:5]:
                    self.assertEqual(S.deve_prendere(t), presa_ref(t), t)


# a fake book: FENs need only the right syntax (side to move, pieces); no generator is called
def finto():
    W24 = "W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12"
    righe = [
        # fen, val, ply, n_succ, children
        (W24, 0, 0, 3, [1, 2, 3]),                                     # 0  X = W to move
        ("B:W17,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12", -20, 1, 3, [4]),  # 1 best for W
        ("B:W18,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12", -5, 1, 2, [4, 5]),  # 2
        ("B:W22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11", 30, 1, 1, [6]),           # 3 captured, bad
        ("W:W17,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,13", -1, 2, 1, []),     # 4 X leaf (B exit)
        ("W:W18,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,14", 1, 2, 1, []),      # 5 X leaf
        ("W:W22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,12", 30, 2, 2, []),           # 6
    ]
    return S.Grafo.da_righe(righe)


def fuori_finto(tab):
    def f(u):
        return tab.get(u, [])
    return f


class Ammessi(unittest.TestCase):
    def test_margine_e_pavimento(self):
        g = finto()
        f = g.figli(0)
        # seen from W: child 1 = +20, child 2 = +5, child 3 = -30
        am, best = S.ammessi(g, 0, f, "W", 0, -INF)
        self.assertEqual((am, best), ([1], 1))
        am, _ = S.ammessi(g, 0, f, "W", 20, -INF)
        self.assertEqual(am, [1, 2])
        am, _ = S.ammessi(g, 0, f, "W", INF, -10)
        self.assertEqual(am, [1, 2])
        am, _ = S.ammessi(g, 0, f, "W", INF, -30)
        self.assertEqual(am, [1, 2, 3])
        am, best = S.ammessi(g, 0, f, "B", INF, 0)     # for Black: 3 = +30 is best and the only >= 0
        self.assertEqual((am, best), ([3], 3))
        am, best = S.ammessi(g, 0, f, "W", 0, 50)      # nothing reaches the floor: the best
        self.assertEqual((am, best), ([1], 1))


class Scheletro(unittest.TestCase):
    def test_base_e_uscite_distinte(self):
        g = finto()
        car = S.Caratteri(g)
        # opponent nodes 1 and 2 share one out-of-book reply (a transposition)
        fu = fuori_finto({1: [(101, 24, True), (102, 24, False)], 2: [(101, 24, True)]})
        sch = S.costruisci(g, "W", S.regola("base", g, car, "W"))
        ordine, senza, avv, scelte = sch
        self.assertEqual(scelte, {0: 1})
        self.assertEqual(avv, [1])
        self.assertEqual(senza, [4])
        us, archi = S.uscite_di(g, "W", sch, fu)
        self.assertEqual((len(us), archi), (3, 2))
        self.assertEqual(sorted(d["tipo"] for d in us.values()), ["A", "A", "B"])
        # a rule that may choose child 2 within a margin of 20
        sch2 = S.costruisci(g, "W", S.regola("dist18", g, car, "W", 20, -10))
        self.assertIn(sch2[3][0], (1, 2))

    def test_presa_x_rispetta_margine(self):
        g = finto()
        car = S.Caratteri(g)
        # child 3 is X's capture (23 pieces) but seen -30 from W: excluded by margin 40 and floor -10
        self.assertEqual(S.regola("presa_x", g, car, "W", 40, -10)(0, g.figli(0)), 1)
        self.assertEqual(S.regola("presa_x", g, car, "W", INF, -30)(0, g.figli(0)), 3)

    def test_obiettivo_nero(self):
        g = finto()
        car = S.Caratteri(g)
        fu = fuori_finto({0: [(201, 24, False)], 3: []})
        sch = S.costruisci(g, "B", S.regola("base", g, car, "B"))
        ordine, senza, avv, scelte = sch
        self.assertEqual(avv[0], 0)
        self.assertEqual(set(avv), {0, 4, 5, 6})
        self.assertEqual(scelte[1], 4)
        self.assertEqual(scelte[2], 5)
        self.assertEqual(scelte[3], 6)
        us, archi = S.uscite_di(g, "B", sch, fu)
        self.assertEqual(archi, 1)
        self.assertEqual(sum(1 for d in us.values() if d["tipo"] == "A"), 1)


class ModelloFinto(S.Modello):
    def __init__(self, celle):
        self.camp = celle
        self.dividi = True
        self.min_cella = 1


class Costo(unittest.TestCase):
    def test_dp_sceglie_il_figlio_economico(self):
        g = finto()
        # stratum 23-24 A: half unresolved (expensive); B exits at 23-24: all resolved, cheap
        mod = ModelloFinto({("W", "23-24", "A"): [(None, 0), (1e6, 0), (None, 1), (1e6, 1)],
                            ("W", "23-24", "B"): [(1e3, 0), (1e3, 1)],
                            ("W", "21-22", "B"): [(1e3, 0), (1e3, 1)]})
        fu = fuori_finto({1: [(101, 24, True), (102, 24, False)], 2: [], 3: []})
        cu = S.costo_ottimo(g, "W", fu, mod, (1e10, 1e11), -10)
        # child 1: two A exits + node 4 (B); child 2: nodes 4 and 5 (B) -> 2 is cheaper
        self.assertLess(cu[2][1], cu[1][1])
        self.assertEqual(cu[0], cu[2])
        self.assertAlmostEqual(cu[2][0], 2e3)
        self.assertLess(cu[1][0], cu[1][1])
        car = S.Caratteri(g)
        sch = S.costruisci(g, "W", S.regola("costo", g, car, "W", INF, -10, extra=(cu, 1)))
        self.assertEqual(sch[3][0], 2)
        # with floor 10 only child 1 (seen +20) is allowed
        cu0 = S.costo_ottimo(g, "W", fu, mod, (1e11,), 10)
        self.assertEqual(cu0[0], cu0[1])
        # closed floor 0: leaf 5 (seen -1) is forbidden, so child 2 is too; floor 25: nothing left
        cc = S.costo_ottimo(g, "W", fu, mod, (1e11,), 0, chiuso=True)
        self.assertEqual(cc[5], (INF,))
        self.assertEqual(cc[2], (INF,))
        self.assertEqual(cc[0], cc[1])
        self.assertLess(cc[0][0], INF)
        self.assertEqual(S.costo_ottimo(g, "W", fu, mod, (1e11,), 25, chiuso=True)[0], (INF,))

    def test_costo_uscita(self):
        mod = ModelloFinto({("W", "19-20", "A"): [(2e6, 0), (None, 0), (4e6, 1), (2e6, 1)]})
        m, p = mod.cella("W", "19-20", "A", 0)
        self.assertEqual((m, p), (1e6, 0.5))
        c = mod.costo_uscita("W", 20, "A", 0, 1e11)
        self.assertAlmostEqual(c, 1e6 + 0.5 * (1e8 + mod.Q * mod.M_GEST + (1 - mod.Q) * 1e11))
        self.assertEqual(mod.costo_uscita("W", 10, "A", 0, 1e11), 0.0)   # database


class ModelloVarianti(unittest.TestCase):
    def test_nuove_pessimista_vietate(self):
        mod = ModelloFinto({("W", "19-20", "A"): [(2e6, 0)] * 9 + [(None, 0)]})
        nuove = {("W", "19-20", "A"): [(None, 0)] * 5 + [(1e6, 0)] * 5}
        mod.nuove, mod.base_h = nuove, {"W": {11}}
        self.assertEqual(mod.cella("W", "19-20", "A", 0, h=11), (1.8e6, 0.1))     # an exit of the base
        self.assertEqual(mod.cella("W", "19-20", "A", 0, h=12), (5e5, 0.5))       # a new exit
        mod.MIN_NUOVE = 11                                                         # too few: base cell
        mod._memo = {}
        self.assertEqual(mod.cella("W", "19-20", "A", 0, h=12), (1.8e6, 0.1))
        p = ModelloFinto({("W", "19-20", "A"): [(2e6, 0)] * 9 + [(None, 0)]})
        p.pessimista = True
        m, q = p.cella("W", "19-20", "A", 0)
        self.assertGreater(q, 0.1)
        self.assertAlmostEqual(q, S.wilson(1, 10)[1])
        self.assertGreaterEqual(m, 1.8e6)
        p.vietate = frozenset({99})
        self.assertEqual(p.costo_uscita("W", 20, "A", 0, 1e11, h=99), INF)
        # the DP avoids a forbidden exit when it can
        g = finto()
        mod2 = ModelloFinto({("W", "23-24", "A"): [(1e3, 0), (1e3, 1)], ("W", "23-24", "B"): [(1e3, 0), (1e3, 1)],
                             ("W", "21-22", "B"): [(1e3, 0), (1e3, 1)]})
        fu = fuori_finto({1: [(101, 24, True)]})
        car = S.Caratteri(g)
        cu = S.costo_ottimo(g, "W", fu, mod2, (1e11,), -10)
        self.assertEqual(S.costruisci(g, "W", S.regola("costo", g, car, "W", INF, -10, extra=(cu, 0)))[3][0], 1)
        mod2.vietate = frozenset({101})
        cu = S.costo_ottimo(g, "W", fu, mod2, (1e11,), -10)
        self.assertEqual(S.costruisci(g, "W", S.regola("costo", g, car, "W", INF, -10, extra=(cu, 0)))[3][0], 2)


class SuccessoriVeri(unittest.TestCase):
    def test_inizio_con_due_figlie_nel_libro(self):
        _, succ, _ = L.tratti_ref(L.INIZIO)
        figlie = sorted(succ)[:2]
        righe = [(L.INIZIO, 0, 0, len(succ), [1, 2])] + [(f, 0, 1, 7, []) for f in figlie]
        g = S.Grafo.da_righe(righe)
        fu = S.Fuori(g)
        r = fu(0)
        self.assertEqual(len(r), len(succ) - 2)
        self.assertEqual({h for h, _, _ in r}, {S.impronta(s) for s in sorted(succ)[2:]})
        self.assertTrue(all(p == 24 for _, p, _ in r))


if __name__ == "__main__":
    unittest.main()
