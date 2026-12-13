"""A single chain per node with the worker's growing table (docs/worklog/SINGLE_CHAIN.md).

`crea --catena 0 --catena-unica si` with `--tabella-crescente N` among the worker options:
every attempt of a node carries the same table identity and continues the previous one,
also at budget_max and beyond (where it reports in full and stays suspendable, and the
split is decided on that full report).  A continued job gives the files of the job run
from the start, so the properties of test_continuazione must hold unchanged; they are run
here through its `scenario` (reference with one process per job and no session; sessions,
`costo`, `--anticipa`, tiny memory, 0/1 sessions, random abandons, sessions dying or
answering out of protocol, one process; random SIGKILLs of the manager and of the server's
children), with the split beyond the cap both useful-only (`--dividi utile`: nodes with
fewer than two open children go on past the cap, in the same chain) and always (`sempre`:
split at the cap, but for converging nodes).  On top:
  - some job beyond budget_max continues the job at the cap (cap -> double cap), and its
    files equal the from-scratch job's (the reference never continues anything);
  - with `sempre` some node is split after a full report at the cap;
  - CONFIG version 5 round trip, rejected combinations, the memory model of the growing
    table, the report mode and the table identity on the command line.
"""

import os
import random
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune  # noqa: E402
from comune import Cartella, Rapporto  # noqa: E402
import oracolo  # noqa: E402
import test_continuazione as tc  # noqa: E402
from gestore.config import Config, ErroreConfig, TABELLA_UNICA  # noqa: E402
from gestore.principale import Gestore, Lavoro, carica_stato  # noqa: E402

R = Rapporto("catena_unica")
tc.R = R
# Every scenario is checked. Zero live continuations are allowed only when every
# planned continuation was never launched because the root closed first, and each
# predecessor session was retained until shutdown. No errors are intercepted.
def controlla_copertura(stato, tr, vive):
    if vive:
        return
    st, _ = carica_stato(stato)
    cont = [l for l in st.lavori.values() if l.prec]
    launched = {c[0] for c in tc.eventi(tr, 'lancio')}
    sospese = {c[0]: c[-1] for c in tc.eventi(tr, 'sospeso')}
    abbandoni = {c[0]: c[1] for c in tc.eventi(tr, 'abbandono')}
    for l in cont:
        R.controlla(l.id[:16] not in launched and l.id not in st.esiti,
                    '%s: continuazione lanciata senza sessione viva: %s' % (stato, l.id[:16]))
        R.controlla(sospese.get(l.prec[:16]) == '1' and abbandoni.get(l.prec[:16]) == 'fine',
                    '%s: predecessore perso prima della chiusura: %s' % (stato, l.prec[:16]))
    R.conta('scenari con continuazioni tutte ancora in coda alla chiusura', 1)
# tiny tables: the growing table starts at 16 entries and doubles at 4, 8, 16... expansions
W = ["--opzioni-lavoratore", "--tabella-crescente 4 --voci-tabella 16 --mib-tabella 1"]
UNICA = ["--catena", "0", "--catena-unica", "si"]


def unitari():
    class U(unittest.TestCase):
        def setUp(self):
            import tempfile
            self.tmp = tempfile.TemporaryDirectory(dir=comune.TMP)
            self.addCleanup(self.tmp.cleanup)
            self.g = Gestore(self.tmp.name)
            c = self.g.cfg = Config()
            c.politica, c.continuazione, c.catena, c.catena_unica = "pn", "si", 0, "si"
            c.resoconto, c.budget, c.budget_max, c.crescita = "leggero", 1000000, 256000000, 2
            c.opzioni_lavoratore = "--mib-tabella-max 4096 --tabella-crescente 500000".split()
            c.verificatore = c.risolutore = ("0" * 64, "/x")

        def test_config(self):
            c = self.g.cfg
            c.perdite, c.dividi = "indizio", "utile"
            self.assertEqual(c.versione(), 6)
            import tempfile
            with tempfile.TemporaryDirectory() as d:
                p = os.path.join(d, "CONFIG")
                with open(p, "w") as f:
                    f.write(c.testo())
                self.assertEqual(Config.leggi(p).catena_unica, "si")
                self.assertIn("libro -\n", c.testo())          # version 6 without a book
                # both features on together (docs/worklog/SINGLE_CHAIN.md: book = version 5, single chain = 6)
                from gestore.config import Libro
                c.libro = Libro("ab" * 32)
                with open(p, "w") as f:
                    f.write(c.testo())
                r = Config.leggi(p)
                self.assertEqual((r.versione(), r.catena_unica, r.libro), (6, "si", c.libro))
                c.libro = None
                c.catena = 4
                with open(p, "w") as f:
                    f.write(c.testo())
                with self.assertRaises(ErroreConfig):
                    Config.leggi(p)
            c.catena, c.opzioni_lavoratore = 0, ["--mib-tabella-max", "4096"]
            with self.assertRaises(ErroreConfig):
                c.controlla_catena_unica()

        def test_memoria(self):
            g = self.g
            # 16 MiB at the start; doublings at 0.5, 1, 2 ... M expansions strictly below B (+E)
            self.assertAlmostEqual(g.memoria_lavoro(500000, TABELLA_UNICA) - 0.35, 16 / 1024.0)
            self.assertAlmostEqual(g.memoria_lavoro(1000000, TABELLA_UNICA) - 0.35, 32 / 1024.0)
            self.assertAlmostEqual(g.memoria_lavoro(8000000, TABELLA_UNICA) - g.memoria_lavoro(8000000, 1)
                                   + 0, 0.0)   # the table identity plays no role
            t = g.memoria_lavoro(256000000, TABELLA_UNICA, pieno=True)
            self.assertAlmostEqual(t - g.memoria_lavoro(256000000, TABELLA_UNICA, pieno=True, copia=True),
                                   -4.0 * g.COPIA_RELATORE)
            self.assertLess(t, 4.0 + 2.6)
            # extraction: a full report at exactly 2N doubles once more
            self.assertGreater(g.memoria_lavoro(1000000, TABELLA_UNICA, pieno=True),
                               g.memoria_lavoro(1000000, TABELLA_UNICA))
            # a fixed table (no --tabella-crescente) is unchanged: the chain's table budget
            g.cfg.opzioni_lavoratore = ["--mib-tabella-max", "4096"]
            self.assertAlmostEqual(g.memoria_lavoro(1000000, 4000000) - g.memoria_lavoro(1000000, 1000000),
                                   (96 - 32) / 1024.0)

        def test_fuori_modello(self):
            from unittest import mock
            from gestore import memoria
            f = memoria.FuoriModello()
            albero = {1: 1 << 20, 2: 2 << 20, 3: 1 << 20, 4: 1 << 19}   # manager, job, session, reporter
            with mock.patch.object(memoria, "albero", return_value=albero):
                self.assertAlmostEqual(f.gb({2, 3}), 1.5)
                self.assertEqual(f.misurati, {2: 2.0, 3: 1.0})
                albero[1] = 9 << 20
                self.assertAlmostEqual(f.gb({2, 3}), 1.5)   # sampled every few seconds, not each call
                f.t = -1e18
                self.assertAlmostEqual(f.gb({2, 3}), 9.5)

            def albero_con_figli(radice, gen=None):    # the reporter 4 is a child of the job 2
                if gen is not None:
                    gen.update({2: 1, 3: 1, 4: 2})
                return dict(albero)
            f.t = -1e18
            with mock.patch.object(memoria, "albero", side_effect=albero_con_figli):
                self.assertAlmostEqual(f.gb({2, 3}), 9.0)
                self.assertEqual(f.misurati, {2: 2.5, 3: 1.0})

        def test_resoconto_e_tabella(self):
            g = self.g
            for b, pieno in ((1000000, False), (128000000, False), (256000000, True), (512000000, True)):
                lav = Lavoro("x" * 64, "W:W1:B32", "indizi", b, 1, 1, tabella=TABELLA_UNICA, prec="p" * 64)
                self.assertEqual(g.resoconto_pieno(lav), pieno, b)
                self.assertTrue(g.continua_nella_catena(lav))
                g.cfg.istanza = "dama"
                g.db_argomenti = lambda: []
                a = g.argv_lavoro(lav, "/out")
                self.assertEqual(a[a.index("--resoconto") + 1], "completo" if pieno else "leggero")
                self.assertEqual(a[a.index("--espansioni-tabella") + 1], str(TABELLA_UNICA))

    s = unittest.defaultTestLoader.loadTestsFromTestCase(U)
    r = unittest.TextTestRunner(verbosity=1).run(s)
    R.controlla(r.wasSuccessful(), "prove unitarie della catena unica")
    R.conta("prove unitarie", r.testsRun)


def oltre_il_tetto(stato):
    """(jobs beyond budget_max that continue the previous attempt, nodes split after a full
    report at budget_max or beyond) of a finished state folder."""
    st, _ = carica_stato(stato)
    cfg = Config.leggi(os.path.join(stato, "CONFIG"))
    cont = sum(1 for i in st.ordine_lavori if st.lavori[i].budget > cfg.budget_max and st.lavori[i].prec)
    al_tetto = {st.lavori[i].nodo for i in st.ordine_lavori if st.lavori[i].budget >= cfg.budget_max}
    tabelle = {st.lavori[i].tabella for i in st.ordine_lavori}
    R.controlla(tabelle <= {TABELLA_UNICA}, "%s: tabelle diverse dall'identita' unica: %s" % (stato, tabelle))
    return cont, len({g for n, g in st.nodi if g in al_tetto})


def main():
    unitari()
    rng = random.Random(20261115)
    with Cartella("catena_unica") as base:
        # (dividi, budget_max): at 1 every attempt is at the cap or beyond it; at 2 the first
        # attempt reports lightly, the second (the cap) in full, the third continues it
        for dividi, tetto in (("utile", "1"), ("sempre", "1"), ("utile", "2")):
            tc.PN = ["--politica", "pn", "--continuazione", "si", "--finestra", "4", "--resoconto", "leggero",
                     "--dividi", dividi] + UNICA + tc.FERMA
            tc.PN_SENZA = ["--politica", "pn", "--finestra", "4", "--dividi", dividi]
            oltre = divisi = 0
            vive_prima = sum(v for k, v in R.conti.items() if k.endswith("continuazioni di sessioni vive"))
            catene_prima = tc.CATENE[0]
            for seme in (2026, 7, 31)[:comune.scala(3)]:
                g, q, opz = tc.grafo(base, seme, 60)
                opz[opz.index("--budget-max") + 1] = tetto
                atteso = "NON_PERDE" if q in oracolo.np_set(g, "W") else "PERDE"
                nome = "%s%s_%d" % (dividi, tetto, seme)
                tc.scenario(base, nome, opz + W, rng, atteso, controllo_copertura=controlla_copertura)
                c, d = oltre_il_tetto(os.path.join(base, nome + "_rif"))
                oltre, divisi = oltre + c, divisi + d
            vive = sum(v for k, v in R.conti.items() if k.endswith("continuazioni di sessioni vive")) - vive_prima
            if tc.CATENE[0] > catene_prima:   # (dividi sempre at cap 1: every node split, no chain at all)
                R.controlla(vive > 0, "dividi %s, tetto %s: nessuna sessione continuata in nessuno scenario" % (dividi, tetto))
            R.conta("dividi %s, tetto %s: lavori oltre il tetto che continuano il tentativo al tetto" % (dividi, tetto), oltre)
            R.conta("dividi %s, tetto %s: nodi divisi dopo un resoconto completo al tetto" % (dividi, tetto), divisi)
            if dividi == "utile":
                R.controlla(oltre > 0, "dividi utile: nessuna catena prosegue oltre il tetto (la prova non prova nulla)")
            else:
                R.controlla(divisi > 0, "dividi sempre: nessuna divisione al tetto (la prova non prova nulla)")
        R.controlla(tc.CATENE[0] > 0, "nessun lavoro continua un altro")
    return R.fine()


if __name__ == "__main__":
    sys.exit(main())
