"""Focused checks for CONFIG 9 and the scheduling of X's alternatives."""

import json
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
import oracolo
from gestore.alternative_x import ordina
from gestore.config import Config, ErroreConfig
from gestore.continuo import GestoreContinuo
from gestore.principale import carica_stato
from gestore.superiore import APERTO, INTERNO


PN = ["--politica", "pn", "--finestra", "8", "--continuazione", "si",
      "--consumo", "stima", "--dividi", "utile", "--linea", "dividi"]
FEN = "B:WK14,22:B5,9"


class AlternativeX(unittest.TestCase):
    def setUp(self):
        gestore = comune.CREA, comune.ESEGUI
        self.addCleanup(setattr, comune, "CREA", gestore[0])
        self.addCleanup(setattr, comune, "ESEGUI", gestore[1])
        comune.CREA = comune.ESEGUI = []

    def test_config_round_trip(self):
        c = Config()
        c.politica, c.consumo = "pn", "stima"
        c.radice = FEN
        c.verificatore = c.risolutore = ("0" * 64, "/bin/true")
        with comune.Cartella("alternativa_config") as d:
            p = Path(d, "CONFIG")
            c.alternative_x, c.oracolo_x = "kingsrow", None
            p.write_text(c.testo(), encoding="ascii")
            with self.assertRaises(ErroreConfig):
                Config.leggi(p)       # kingsrow needs the scores
            for modo, digest, versione in (("parallele", None, 8), ("priorita", None, 9),
                                           ("kingsrow", "b" * 64, 9), ("fronte", "a" * 64, 9)):
                c.alternative_x, c.oracolo_x = modo, digest
                p.write_text(c.testo(), encoding="ascii")
                r = Config.leggi(p)
                self.assertEqual((r.versione(), r.alternative_x, r.oracolo_x), (versione, modo, digest))
                self.assertEqual(r.testo(), c.testo())
            for param, invalido in (("consumo", "condivisa"), ("politica", "onde"),
                                    ("sequenza", "libera"), ("oracolo_x", "g" * 64),
                                    ("alternative_x", "parallele"), ("istanza", "astratta")):
                with self.subTest(param=param):
                    prima = getattr(c, param)
                    setattr(c, param, invalido)
                    p.write_text(c.testo(), encoding="ascii")
                    with self.assertRaises(ErroreConfig):
                        Config.leggi(p)
                    setattr(c, param, prima)

    def test_priorita_limitata_e_cache_parziale(self):
        g = SimpleNamespace(x="B", nodi={c: SimpleNamespace(ordine=i) for i, c in enumerate("abc")})
        figli = list("abc")
        num = {"a": (100, 20), "b": (150, 1000), "c": (4000, 1000000)}
        ordina(figli, g, num, {"a": (1000, None)})
        self.assertEqual(figli, list("bac"))
        num = {c: (100, 100) for c in figli}
        punteggi = {"a": (0, None), "b": (31, None), "c": (-45, None)}
        ordina(figli, g, num, punteggi)
        self.assertEqual(figli, list("bac"))
        g.x = "W"
        ordina(figli, g, num, punteggi)
        self.assertEqual(figli, list("cab"))

    def test_kingsrow_pesa_davvero(self):
        g = SimpleNamespace(x="B", nodi={c: SimpleNamespace(ordine=i) for i, c in enumerate("abc")})
        num = {"a": (1, 100), "b": (40, 10), "c": (2, 100)}
        punteggi = {"a": (-80, None), "b": (30, None), "c": (0, None)}   # Black-positive
        figli = list("abc")
        ordina(figli, g, num, punteggi)
        self.assertEqual(figli, list("acb"))               # weak: pn still decides
        ordina(figli, g, num, punteggi, forte=True)
        self.assertEqual(figli, list("cba"))               # band 0: c, b (pn inside); band 2: a
        ordina(figli, g, num, {"a": (-80, None)}, forte=True)
        self.assertEqual(figli, list("acb"))               # partial scores: as priorita

    def test_solo_mossa_promettente_e_fredda(self):
        g = GestoreContinuo.__new__(GestoreContinuo)
        g.cfg = SimpleNamespace(obiettivo="W", modo="indizi", budget=1, budget_max=256)
        g.G = SimpleNamespace(nodi={"r": SimpleNamespace(tratto="W"), "a": SimpleNamespace(tratto="B")})
        g.genitori = {"a": ["r"]}
        g.indizio = Mock(return_value=False)
        g.st = SimpleNamespace(lavori_di=Mock(return_value=[]))
        g.budget_iniziale = Mock(return_value=64)
        g.ist = SimpleNamespace(successori=Mock(return_value=["x", "y"]))
        righe = [("NODO", ["x", "a"]), ("NODO", ["y", "a"])]
        g.dividi = Mock(return_value=righe)
        st, num = {"r": INTERNO, "a": APERTO}, {"r": (9, 20), "a": (9, 10)}
        f = lambda: g.allarga_mossa("a", st, num, lambda _: ["a", "b"])
        self.assertEqual(f(), righe)
        g.st.lavori_di.return_value = [object()]
        self.assertIsNone(f())
        g.st.lavori_di.return_value = []
        g.ist.successori.return_value = ["x", "r"]  # only one new reply
        self.assertIsNone(f())
        self.assertEqual(g.dividi.call_count, 1)

    def test_oracolo_copiato_esportato_e_verificato(self):
        with comune.Cartella("alternativa_cache") as d:
            stato, file = Path(d, "stato"), Path(d, "cache.txt")
            file.write_text(f"SUGGERIMENTI 1\npos {FEN} 30\nfine\n", encoding="ascii")
            crea = ["--fen", FEN, "--obiettivo", "W", *PN, "--budget", "32", "--budget-max", "1024"]
            rc, _, _ = comune.gestore("crea", stato, *crea, "--oracolo-x", file, "--verificatore",
                                     comune.VERIFY, "--risolutore", comune.SOLVER)
            self.assertEqual(rc, 2)
            comune.crea(stato, *crea, "--alternative-x", "priorita", "--oracolo-x", str(file))
            copia = stato / "oracolo-x.txt"
            self.assertEqual(copia.read_bytes(), file.read_bytes())
            file.unlink()
            rc, _, err = comune.esegui_fino_alla_fine(stato, timeout=45)
            self.assertEqual(rc, 0, err)
            dest = Path(d, "export")
            rc, _, err = comune.gestore("esporta", stato, dest, "--pacchi")
            self.assertEqual(rc, 0, err)
            self.assertEqual((dest / copia.name).read_bytes(), copia.read_bytes())
            (dest / copia.name).write_text("SUGGERIMENTI 1\nfine\n", encoding="ascii")
            rc, _, err = comune.esegui_fino_alla_fine(dest, timeout=45)
            self.assertEqual(rc, 6, err)
            self.assertIn("diverso da quello di CONFIG", err)

    def test_lotto_oracolo_riprende_cache(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "ordine_mosse"))
        try:
            import kingsrow_guida as guida
            import oracolo_x
        finally:
            sys.path.pop(0)
        with comune.Cartella("alternativa_lotto") as d:
            fens, uscita = Path(d, "posizioni.txt"), Path(d, "cache.txt")
            seconda = "W:W5,22:B6,9"
            fens.write_text(FEN + "\n", encoding="ascii")
            a = SimpleNamespace(posizioni=fens, uscita=uscita, cartella=d, info=0,
                                paralleli=1, app=d, cwd=d, cpu=1, motore_finto=None)
            richieste = []

            def motore_finto(batch, base, log, cwd, n):
                with open(log, "a", encoding="utf-8") as f:
                    for r in batch:
                        richieste.append(r["fen"])
                        f.write(json.dumps(dict(r, ok=True, str="value=37")) + "\n")

            conv = {"mappatura": "normale", "segno": "muove"}
            with patch.object(guida, "_conv_validate", return_value=conv), \
                    patch.object(guida, "imposta_predefinita", return_value=[]), \
                    patch.object(guida, "esegui_parallelo", side_effect=motore_finto):
                self.assertEqual(guida.cmd_posizioni(a), 0)
                log, = Path(d).glob("posizioni-*.jsonl")
                with log.open("a", encoding="ascii") as f:
                    f.write('{"fen":')
                fens.write_text(FEN + "\n" + seconda + "\n", encoding="ascii")
                self.assertEqual(guida.cmd_posizioni(a), 0)
                self.assertEqual(guida.cmd_posizioni(a), 0)
            self.assertEqual(richieste, [FEN, seconda])
            self.assertEqual(oracolo_x.libro_guida.leggi(uscita)[0],
                             {FEN: (37, None), seconda: (-37, None)})

    def test_ripresa_e_verificatore(self):
        with comune.Cartella("alternativa_replay") as d:
            g = generatore.grafo_casuale(random.Random(31), 70, p_db=0)
            p = Path(d, "grafo.txt")
            p.write_text(g.testo(), encoding="ascii")

            def raggiunti(q):
                visti, coda = {q}, [q]
                while coda:
                    for s in g.succ[coda.pop()]:
                        if s not in visti:
                            coda.append(s)
                            visti.add(s)
                return len(visti)

            radice = max(g.ordine, key=raggiunti)
            opz = ["--grafo", str(p), "--radice", radice, "--obiettivo", "W", "--profondita", "1",
                   "--budget", "1", "--budget-max", "2", *PN]
            stati = {k: Path(d, k) for k in ("base", "fronte", "ripresa")}
            servizi = ["--esecutore", "servizio", "--processi", "3", "--sessioni", "20", "--anticipa", "si"]

            for k, stato in stati.items():
                extra = [] if k == "base" else ["--alternative-x", "fronte"]
                comune.crea(stato, *opz, *extra)
                if k == "ripresa":
                    pausa = Path(d, "pausa")
                    proc = comune.avvia(stato, env={"DAMA_GESTORE_PAUSA": "esito:5",
                                                   "DAMA_GESTORE_PAUSA_FILE": str(pausa)}, extra=servizi)
                    try:
                        fino = time.monotonic() + 15
                        while not pausa.exists() and proc.poll() is None and time.monotonic() < fino:
                            time.sleep(0.02)
                        self.assertTrue(pausa.exists(), "missing pause after five job results")
                    finally:
                        if proc.poll() is None:
                            proc.send_signal(signal.SIGKILL)
                        proc.communicate(timeout=15)
                rc, _, err = comune.esegui_fino_alla_fine(
                    stato, timeout=45, extra=servizi if k == "ripresa" else ["--processi", "1"])
                self.assertEqual(rc, 0, err)

            def lavori(k):
                return carica_stato(stati[k])[0].ordine_lavori

            self.assertTrue(lavori("fronte"))
            self.assertNotEqual(lavori("base"), lavori("fronte"))
            self.assertEqual(lavori("fronte"), lavori("ripresa"))
            esito, sha = comune.stato_finale(stati["fronte"])
            self.assertEqual((esito, sha), comune.stato_finale(stati["ripresa"]))
            self.assertEqual(esito, "NON_PERDE" if radice in oracolo.np_set(g, "W") else "PERDE")
            self.assertEqual(comune.verifica_altrove(str(stati["fronte"]), esito, sha, Path(d, "chiusura")),
                             "VALIDO")


if __name__ == "__main__":
    unittest.main()
