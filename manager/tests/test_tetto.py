"""Elastic admission, independent of the fixed logical sequence."""

from io import StringIO
import os
from pathlib import Path
import random
import signal
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune
import generatore
from gestore import tetto
from gestore.continuo import GestoreContinuo
from gestore.principale import carica_stato


PN = ["--politica", "pn", "--finestra", "8", "--continuazione", "si", "--consumo", "stima"]


def scrivi(file, p, m):
    tmp = file.with_name("temporaneo_tetto")
    tmp.write_text(f"TETTO 1\nprocessi {p}\nmemoria_gb {m}\n", encoding="ascii")
    os.replace(tmp, file)


class Tetto(unittest.TestCase):
    def setUp(self):
        for k in ("CREA", "ESEGUI"):
            self.addCleanup(setattr, comune, k, getattr(comune, k))
            setattr(comune, k, [])

    def test_formato(self):
        with comune.Cartella("tetto_formato") as d:
            p = Path(d, "tetto.txt")
            self.assertIsNone(tetto.leggi(p))
            for cpu, mem in ((0, 5), (29, 120), (7, "nan"), (7, "inf"), (7, 0), (7, 161)):
                scrivi(p, cpu, mem)
                self.assertIsNone(tetto.leggi(p))
            p.write_bytes(b"TETTO 1\n\xff")
            self.assertIsNone(tetto.leggi(p))
            scrivi(p, 7, 41.5)
            self.assertEqual(tetto.leggi(p), (7, 41.5))

    def test_sessioni_e_riserva_dopo_riduzione(self):
        g = GestoreContinuo.__new__(GestoreContinuo)
        g.tetto = object()
        g.memoria_gb = 4
        g.uso_memoria = Mock(return_value=20)
        g.max_sessioni = 10
        g.inutile = Mock(return_value=False)
        g.abbandona = Mock()
        g.traccia_sessioni = Mock()
        g.sessioni = {"a": SimpleNamespace(viva=True), "b": SimpleNamespace(viva=True)}
        g.prova_abbandoni = 0
        g.gestisci_sessioni()
        g.abbandona.assert_not_called()
        g.memoria_dopo = Mock(return_value=20)
        self.assertTrue(g.memoria_libera_per("continuato"))
        # with open chains and a job in flight the paused sessions keep their reservation
        g.st = SimpleNamespace(lavori={"nuovo": None})
        g.attivi, g.anticipati = {"x": None}, {}
        g.catene = SimpleNamespace(attivo=lambda: True, lavoro=lambda i: SimpleNamespace(prec=None))
        g.memoria_dopo.return_value = 20.5
        g.testa = lambda: "testa"
        self.assertFalse(g.memoria_libera_per("nuovo"))
        self.assertEqual(len(g.sessioni), 2)

    def _bloccato(self, in_volo=False, catene=False, testa="altro"):
        """Paused sessions fill a lowered memory lease; "nuovo" is a new decided job."""
        g = GestoreContinuo.__new__(GestoreContinuo)
        g.testa = lambda: testa
        g.tetto = object()
        g.memoria_gb = 4
        g.attivi = {"x": None} if in_volo else {}
        g.anticipati, g.in_verifica, g.da_verificare = {}, {}, []
        g.esec = SimpleNamespace(in_chiusura={})
        g.st = SimpleNamespace(lavori={"nuovo": None})
        g.sessioni = {k: SimpleNamespace(viva=True) for k in "abc"}
        g.catene = SimpleNamespace(attivo=lambda: catene, lavoro=lambda i: SimpleNamespace(prec=None))
        g.uso_memoria = lambda salvo=None, prevista=False: 2.0 * len(g.sessioni) + len(g.attivi)
        g.memoria_dopo = lambda i, uso: uso + 3
        g.ordine_sessioni = lambda: sorted(g.sessioni)
        g.abbandona = lambda i, perche: g.sessioni.pop(i)
        return g

    def test_niente_in_volo_non_blocca_per_sempre(self):
        # Without a lease, a manager with nothing in flight always admits its next job.
        # A lease too small for the paused sessions must not stop the run for ever.
        g = self._bloccato()
        self.assertTrue(g.memoria_libera_per("nuovo"))
        self.assertEqual(g.sessioni, {})
        # run-ahead stays within the lease
        g = self._bloccato()
        self.assertFalse(g.memoria_libera_per("anticipo"))
        self.assertEqual(len(g.sessioni), 3)
        # with open chains and work in flight, sessions are kept: what ends makes room
        g = self._bloccato(in_volo=True, catene=True)
        self.assertFalse(g.memoria_libera_per("nuovo"))
        self.assertEqual(len(g.sessioni), 3)
        # without chains a decided job makes room as it does without a lease
        g = self._bloccato(in_volo=True)
        self.assertTrue(g.memoria_libera_per("nuovo"))
        self.assertEqual(len(g.sessioni), 0)

    def test_testa_libera_sessioni_anche_con_catene(self):
        # 37084: the head (a new chain) waited 85 s while run-ahead continued paused
        # sessions. Open chains give way to the head, not to other decided jobs.
        g = self._bloccato(in_volo=True, catene=True, testa="nuovo")
        self.assertTrue(g.memoria_libera_per("nuovo"))
        self.assertEqual(len(g.sessioni), 0)

    def test_niente_anticipo_mentre_la_testa_aspetta_memoria(self):
        g = self._bloccato(in_volo=True, catene=True, testa="nuovo")
        g.uso_memoria = lambda salvo=None, prevista=False: 10.0     # held by work in flight
        g.processi = 3
        g.occupati = lambda: len(g.attivi) + len(g.anticipati)
        g.coda_fisica = ["nuovo"]
        g.st.esiti = {}
        g.p = lambda *a: "/nonexistent/" + "/".join(a)
        g.prossimo_fisico = lambda: "nuovo"
        anticipi = []
        g.aggiorna_tetto = g.raccogli_fisici = lambda: None
        g.catene = SimpleNamespace(adotta=lambda: None, annulla_inutili=lambda: None,
                                   avvia=lambda: anticipi.append(1), attivo=lambda: True,
                                   lavoro=lambda i: SimpleNamespace(prec=None))
        g.tetto = SimpleNamespace(pubblica=lambda f: None)
        g.gestione_sessioni = "fifo"
        g.esec.attendi = lambda t: None
        g.passo_fisico()
        self.assertEqual(anticipi, [])          # the head waits: no run-ahead takes the room
        g.testa = lambda: "altro"
        g.passo_fisico()
        self.assertEqual(anticipi, [1])

    def test_verifica_con_niente_in_volo(self):
        g = self._bloccato()
        g.memoria_gb = 1
        g.da_verificare = ["sha"]
        g.processi = 1
        g.occupati = lambda: len(g.attivi) + len(g.in_verifica)
        lanciate = []
        g.lancia_verifica = lambda sha: (lanciate.append(sha), g.in_verifica.__setitem__(sha, None))
        g.aggiorna_tetto = g.raccogli_fisici = g.avvia_decisi = lambda: None
        g.catene = SimpleNamespace(adotta=lambda: None, annulla_inutili=lambda: None, avvia=lambda: None,
                                   attivo=lambda: False)
        g.tetto = SimpleNamespace(pubblica=lambda f: None)
        g.gestione_sessioni = "fifo"
        g.esec.attendi = lambda t: None
        g.passo_fisico()
        self.assertEqual(lanciate, ["sha"])

    def test_memoria_del_singolo_gestore(self):
        g = GestoreContinuo.__new__(GestoreContinuo)
        g.tetto = object()
        g.memoria_gb = 40
        g.attivi, g.anticipati, g.in_verifica, g.sessioni = {}, {}, {}, {}
        g.esec = SimpleNamespace()
        g.catene = SimpleNamespace(attivo=lambda: False)
        g.memoria_sessioni_gb = Mock(return_value=6)
        g.fuori_modello_gb = Mock(return_value=2)
        g.misura = SimpleNamespace(gb=Mock(return_value=107))
        self.assertEqual(g.uso_memoria(), 8)
        g.misura.gb.assert_not_called()

    def test_domanda_esclude_anticipi(self):
        g = GestoreContinuo.__new__(GestoreContinuo)
        g.attivi = {"a": None}
        g.anticipati = {"b": None, "c": None}
        g.in_verifica = {}
        g.da_verificare = [object()]
        g.st = SimpleNamespace(esiti={"d": None})
        g.coda_fisica = ["a", "b", "d", "e"]
        with comune.Cartella("tetto_domanda") as d:
            g.p = lambda *parts: str(Path(d, *parts))
            g.uso_memoria = Mock(return_value=7)
            self.assertEqual(g.domanda_tetto(), (3, 3, 7, 7.4))

    def test_driver_attende_conferma_e_svuotamento(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench"))
        import gestore7_elastico as driver

        with comune.Cartella("tetto_driver") as d:
            base = Path(d)
            a = driver.Corsa("a", base / "a", SimpleNamespace(pid=11), 0, (16, 92))
            b = driver.Corsa("b", base / "b", SimpleNamespace(pid=12), 0, (12, 68))
            for c in (a, b):
                c.cartella.mkdir()
                scrivi(c.limite, *c.concessi)
            letture = {
                a.limite: tetto.Domanda(11, 1, 16, 92, 16, 0, 90, 90),
                b.limite: tetto.Domanda(12, 1, 12, 68, 12, 28, 60, 64),
            }
            with patch.object(tetto, "leggi_domanda", side_effect=letture.get):
                def aggiorna():
                    driver.ripartisci([a, b], StringIO(), time.monotonic())
                    self.assertLessEqual(sum(c.trattenuti()[0] for c in (a, b)), 28)
                    self.assertLessEqual(sum(c.trattenuti()[1] for c in (a, b)), 160)

                aggiorna()
                self.assertEqual(a.concessi, (2, 11))
                self.assertEqual(b.concessi, (12, 68))
                letture[a.limite] = tetto.Domanda(11, 2, 2, 11, 5, 0, 40, 40)
                aggiorna()
                self.assertEqual(b.concessi, (23, 120))
                letture[b.limite] = tetto.Domanda(12, 2, 12, 68, 12, 4, 60, 64)
                aggiorna()
                self.assertEqual(b.concessi, (23, 120))  # the previous write is still pending

    def test_driver_avanzo_al_piu_vecchio(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench"))
        import gestore7_elastico as driver

        with comune.Cartella("tetto_avanzo") as d:
            base = Path(d)
            a = driver.Corsa("a", base / "a", SimpleNamespace(pid=11), 0, (7, 38))
            b = driver.Corsa("b", base / "b", SimpleNamespace(pid=12), 0, (7, 38))
            for c in (a, b):
                c.cartella.mkdir()
                scrivi(c.limite, *c.concessi)
            letture = {a.limite: tetto.Domanda(11, 1, 7, 38, 7, 3, 20, 20),
                       b.limite: tetto.Domanda(12, 1, 7, 38, 7, 5, 20, 20)}
            with patch.object(tetto, "leggi_domanda", side_effect=letture.get):
                driver.ripartisci([a, b], StringIO(), time.monotonic(), "vecchio")
            # b drops to its decided demand, a (the oldest) gets the rest; the two cores b
            # still holds go to a only after b has acknowledged and drained them
            self.assertEqual((a.concessi[0], b.concessi[0]), (21, 5))
            letture[b.limite] = tetto.Domanda(12, 2, 5, 28, 5, 5, 20, 20)
            with patch.object(tetto, "leggi_domanda", side_effect=letture.get):
                driver.ripartisci([a, b], StringIO(), time.monotonic(), "vecchio")
            self.assertEqual((a.concessi[0], b.concessi[0]), (21, 5))  # a's write still pending
            letture[a.limite] = tetto.Domanda(11, 2, 21, 122, 7, 3, 20, 20)
            with patch.object(tetto, "leggi_domanda", side_effect=letture.get):
                driver.ripartisci([a, b], StringIO(), time.monotonic(), "vecchio")
            self.assertEqual((a.concessi[0], b.concessi[0]), (23, 5))

    def test_testa_decisa_precede_anticipo(self):
        g = GestoreContinuo.__new__(GestoreContinuo)
        g.tetto = Mock()
        g.testa = Mock(return_value="testa")
        g.coda_fisica = ["prima", "testa"]
        g.st = SimpleNamespace(esiti={})
        g.attivi = {}
        self.assertEqual(g.prossimo_fisico(), "testa")
        g.gestione_sessioni = "costo"
        g.aggiorna_tetto = Mock()
        g.raccogli_fisici = Mock()
        g.da_verificare = []
        g.esec = Mock()
        eventi = []
        g.catene = SimpleNamespace(adotta=lambda: None, annulla_inutili=lambda: None,
                                   avvia=lambda: eventi.append("anticipo"))
        g.avvia_decisi = lambda: eventi.append("decisi")
        g.passo_fisico()
        self.assertEqual(eventi, ["decisi", "anticipo"])
        g.tetto = None
        eventi.clear()
        g.passo_fisico()
        self.assertEqual(eventi, ["anticipo", "decisi"])

    def test_corsa_con_alzata_riduzione_e_ripresa(self):
        with comune.Cartella("tetto_corsa") as d:
            base = Path(d)
            grafo = generatore.grafo_casuale(random.Random(31), 70, p_db=0)

            def raggiunti(q):
                visitati, coda = {q}, [q]
                while coda:
                    for figlio in grafo.succ[coda.pop()]:
                        if figlio not in visitati:
                            visitati.add(figlio)
                            coda.append(figlio)
                return len(visitati)

            radice = max(grafo.ordine, key=raggiunti)
            f = base / "grafo.txt"
            f.write_text(grafo.testo(), encoding="ascii")
            opts = ["--grafo", str(f), "--radice", radice, "--obiettivo", "W", "--profondita", "1",
                    "--budget", "1", "--budget-max", "2", *PN]
            solver, sospendi = base / "worker", base / "sospendi"
            # In process mode keep each admitted search alive until the test releases it.
            solver.write_text("#!/usr/bin/env python3\n"
                              "import os, sys, time\n"
                              f"if sys.argv[1] == 'risolvi':\n"
                              f"    while os.path.exists({str(sospendi)!r}):\n"
                              "        time.sleep(0.02)\n"
                              f"os.execv({comune.SOLVER!r}, [{comune.SOLVER!r}, *sys.argv[1:]])\n",
                              encoding="ascii")
            solver.chmod(0o755)
            stato, rif, limite, pausa = (base / n for n in ("stato", "rif", "tetto.txt", "pausa"))
            for s in (stato, rif):
                comune.crea(str(s), *opts, risolutore=str(solver))
            rc, _, err = comune.esegui_fino_alla_fine(stato, extra=("--tetto", str(limite)), timeout=15)
            self.assertEqual(rc, 2, err)
            sospendi.touch()
            scrivi(limite, 1, 0.01)
            proc = comune.avvia(str(stato), extra=("--tetto", str(limite)),
                                env={"DAMA_GESTORE_PAUSA": "esito:5", "DAMA_GESTORE_PAUSA_FILE": str(pausa)})

            def attendi(predicato):
                fino = time.monotonic() + 20
                while time.monotonic() < fino and proc.poll() is None:
                    d = tetto.leggi_domanda(limite)
                    if d is not None and d.pid == proc.pid and predicato(d):
                        return d
                    time.sleep(0.03)
                self.fail("riscontro del tetto non ricevuto")

            try:
                # A lease below one job: the head still starts (nothing else in flight),
                # the next decided job waits for memory.
                bloccata = attendi(lambda x: x.memoria_gb == 0.01 and x.domanda >= 3 and x.occupati == 1)
                self.assertGreater(bloccata.prossima_gb, bloccata.memoria_gb)
                scrivi(limite, 1, 20)
                prima = attendi(lambda x: x.processi == 1 and x.occupati == 1 and x.domanda >= 3)
                scrivi(limite, 3, 30)
                salita = attendi(lambda x: x.processi == 3 and x.memoria_gb == 30 and x.occupati == 3)
                self.assertGreater(salita.istante_ns, prima.istante_ns)
                limite.unlink()
                mancante = attendi(lambda x: x.istante_ns > salita.istante_ns)
                self.assertEqual((mancante.processi, mancante.occupati), (3, 3))
                scrivi(limite, 28, "nan")
                malformato = attendi(lambda x: x.istante_ns > mancante.istante_ns)
                self.assertEqual((malformato.processi, malformato.memoria_gb), (3, 30))
                scrivi(limite, 1, 12)
                calo = attendi(lambda x: x.processi == 1 and x.memoria_gb == 12)
                self.assertEqual(calo.occupati, 3)
                sospendi.unlink()
                attendi(lambda _: pausa.exists())
            finally:
                if proc.poll() is None:
                    proc.send_signal(signal.SIGKILL)
                proc.communicate(timeout=15)
            self.assertEqual(proc.returncode, -signal.SIGKILL)
            rc, _, err = comune.esegui_fino_alla_fine(
                stato, timeout=60, extra=("--tetto", str(limite), "--esecutore", "servizio",
                                          "--sessioni", "20", "--anticipa", "si"))
            self.assertEqual(rc, 0, err)
            rc, _, err = comune.esegui_fino_alla_fine(rif, timeout=60, extra=("--processi", "2"))
            self.assertEqual(rc, 0, err)
            self.assertEqual(carica_stato(stato)[0].ordine_lavori, carica_stato(rif)[0].ordine_lavori)
            esito, sha = comune.stato_finale(stato)
            self.assertEqual((esito, sha), comune.stato_finale(rif))
            self.assertEqual(comune.verifica_altrove(str(stato), esito, sha, base / "chiusura"), "VALIDO")


if __name__ == "__main__":
    unittest.main()
