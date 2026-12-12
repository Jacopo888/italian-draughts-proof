#!/usr/bin/env python3
"""docs/CAMPAGNA.md 16: the owner's threshold fallback.  No database: abstract graphs, the REAL worker
and checker, the real manager for a closure, a fake manager that never closes for the thresholds,
the fake reconstructor of test_campagna (same DP, moves in candidate order = "book score").

    (WSL) campagna/tests/esegui_test.sh   runs these too
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from test_campagna import (Base, esegui, stato_di, lanci, sottogioco_buono, sottogioco_perso,  # noqa: E402
                           sottogioco_profondo, VERIFY, SOLVER, GESTORE, FINTO, RICOSTRUTTORE, RADICE_REPO, TMP)
from libcampagna import config, registro, soglia as SO, scheletro as SK  # noqa: E402
from libcampagna.progresso import TracciaRadice  # noqa: E402

T0 = 0.03      # minutes: 1.8 s


def grafo(righe_extra, mosse):
    r = ["GRAFO 1", "nodo r W -> %s" % " ".join(mosse)]
    return "\n".join(r + righe_extra + ["fine"]) + "\n"


class Soglia(Base):
    def prepara(self, mosse, figli, buoni, duri, persi=(), costi=None, giri=2, extra=()):
        g = []
        for m in mosse:
            g.append("nodo %s B -> %s" % (m, " ".join(figli[m])))
        for e in buoni:
            g += sottogioco_buono(e)
        for e in duri:
            g += sottogioco_profondo(e)
        for e in persi:
            g += sottogioco_perso(e)
        open(self.grafo, "w").write(grafo(g, mosse))
        cand = ["CANDIDATI 1", "istanza astratta", "obiettivo W", "radice r", "x r %s" % " ".join(mosse)]
        for m in mosse:
            cand.append("y %s %s" % (m, " ".join(figli[m])))
        for e in list(buoni) + list(duri) + list(persi):
            cand.append("u %s %s" % (e, (costi or {}).get(e, 1)))
        cand.append("fine")
        open(self.cand, "w").write("\n".join(cand) + "\n")
        subprocess.run([sys.executable, "-I", "-B", RICOSTRUTTORE, self.cand, "--uscita", self.sk0], check=True,
                       stdout=subprocess.DEVNULL)
        self.crea("--budget1", 20, "--ripiego", "soglia", "--ordine-ripiego", "mosse", "--soglia0", T0, "--giri", giri, "--minuti-fermo2", 0, *extra)

    def soglia(self, ok=(0,)):
        rf = "%s -I -B %s %s" % (sys.executable, RICOSTRUTTORE, self.cand)
        return esegui("soglia", self.st, "--comando-mosse", rf + " --mosse {nodo} --uscita {uscita}",
                      "--comando-forza", rf + " --scelte {scelte} --forzate {forzate} --vietate {vietate} "
                      "--dimostrate {dimostrate} --uscita {uscita}", ok=ok)

    def giro(self, gestore=FINTO, **k):
        """One campaign round under the rule: stage 1 on new exits, stage 2 up to thresholds, plan."""
        env = dict(os.environ, DAMA_FINTO="muove")
        self.esegui("--fase", "12", gestore=gestore, env=env, **k)
        return self.soglia()[1]

    def piano(self, d=None):
        """The planner's own events, without clocks: what must be identical between two runs."""
        return [tuple(t) for t in registro.Registro(d or self.st).rileggi()
                if t[0] in ("MOSSE", "PROVA", "FINE_PROVA", "SCHELETRO")]

    def test_ventaglio_mossa_successiva_e_certificato(self):
        """a1 and a2 fail at the threshold (one hard exit each), a3 closes: one certificate VALIDO
        with a3's exits only; nothing proved is run twice; the hard exits ran once, to T0."""
        self.prepara(["a1", "a2", "a3"], dict(a1=["g1", "h1"], a2=["g2", "h2"], a3=["g3", "g4"]),
                     ["g1", "g2", "g3", "g4"], ["h1", "h2"], costi=dict(h2=2, g3=5, g4=5))
        out = self.giro()
        self.assertIn("nodo r aperto per h1: 3 mosse", out)
        self.assertIn("ora mossa 2/3 al giro 0", out)
        out = self.giro()
        self.assertIn("ora mossa 3/3 al giro 0", out)
        out = self.giro()
        self.assertIn("mossa 3 riuscita al giro 0", out)
        st = stato_di(self.st)
        for u in ("h1", "h2"):
            self.assertEqual(len(st.corse2[u]), 1)
            self.assertGreaterEqual(st.corse2[u][0][2], T0 - SO.EPS)
        rc, out = self.componi()
        self.assertIn("verifica VALIDO", out)
        rc, out, ch = self.verifica_isolata()
        self.assertEqual(rc, 0, out)
        from libcampagna import certificati
        self.assertEqual({certificati.leggi_testa(p).radice for p in ch.values()}, {"r", "g3", "g4"})
        n = lanci(self.st)
        for u in ("g1", "g2", "g3", "g4"):
            self.assertEqual(n.get(u), 1, n)
        # deterministic: the same plan, event by event, in a second state from scratch
        primo = self.piano()
        self.st = os.path.join(self.d, "stato2")
        self.crea("--budget1", 20, "--ripiego", "soglia", "--ordine-ripiego", "mosse", "--soglia0", T0, "--giri", 2, "--minuti-fermo2", 0)
        for _ in range(3):
            self.giro()
        self.assertEqual(self.piano(), primo)

    def test_raddoppio_ripresa_ed_esaurimento(self):
        """One admissible move only: the rule reduces to doubling the threshold.  The hard exit
        RESUMES its parked manager state (created once, counter keeps growing, cumulative minutes
        T0 then 2 T0), then the node is exhausted and the composition says what is open."""
        park = os.path.join(self.d, "parcheggio")
        self.prepara(["a1"], dict(a1=["g1", "h1"]), ["g1"], ["h1"])
        env = dict(os.environ, DAMA_FINTO="muove")
        self.esegui("--fase", "12", "--parcheggio", park, gestore=FINTO, env=env)
        st = stato_di(self.st)
        dove = st.parcheggi["h1"][0]
        self.assertTrue(dove.split(":", 1)[1].startswith(park), dove)
        cont = os.path.join(dove.split(":", 1)[1], "stato", "contatore")
        n0 = int(open(cont).read())
        out = self.soglia()[1]
        self.assertIn("ora mossa 1/1 al giro 1, soglia %g min" % (2 * T0), out)
        self.esegui("--fase", "12", "--parcheggio", park, gestore=FINTO, env=env)
        st = stato_di(self.st)
        self.assertEqual([round(c[1], 3) for c in st.corse2["h1"]], [T0, 2 * T0])
        self.assertGreaterEqual(st.corse2["h1"][1][2], 2 * T0 - SO.EPS)
        self.assertGreater(int(open(cont).read()), n0)               # resumed, not restarted
        self.assertIn("da %.1f min" % st.corse2["h1"][0][2], open(os.path.join(self.st, "lanci.log")).read())
        out = self.soglia()[1]
        self.assertIn("nodo r ESAURITO", out)
        self.assertEqual(stato_di(self.st).prove["r"]["fine"], "ESAURITO")
        out = self.soglia()[1]                                      # nothing else is ever tried
        self.assertIn("SENZA RIMEDIO: h1", out)
        rc, out = self.componi(ok=(1,))
        self.assertIn("senza certificato accettato", out)
        rc, out = esegui("pulisci", self.st, "--parcheggio", park)
        self.assertIn("tolto lo stato del gestore di h1", out)
        self.assertNotIn("h1", stato_di(self.st).parcheggi)

    def test_ventaglio_fallisce_alla_prima_uscita(self):
        """Two hard exits in one fan: the first one exceeds the threshold, the second is never
        started in that round; a lost exit fails its fan at planning time, without the manager."""
        self.prepara(["a1", "a2", "a3"], dict(a1=["h1", "h2"], a2=["g1", "el"], a3=["g2", "g3"]),
                     ["g1", "g2", "g3"], ["h1", "h2"], persi=["el"], costi=dict(el=3, g2=9, g3=9))
        self.giro()
        st = stato_di(self.st)
        self.assertIn("h1", st.corse2)
        self.assertNotIn("h2", st.corse2)                            # never run: the fan had failed
        out = self.giro()                                            # a2: el lost in stage 1
        self.assertIn("mossa 2 fallita (el)", out)
        self.assertIn("ora mossa 3/3", out)
        st = stato_di(self.st)
        self.assertNotIn("el", st.corse2)                            # no manager time on a lost exit
        out = self.giro()
        self.assertIn("mossa 3 riuscita", out)
        self.assertIn("verifica VALIDO", self.componi()[1])

    def test_gestore_vero_chiude_nel_ventaglio(self):
        """The fan of the second move needs the REAL manager (a deep exit): its closure goes into
        the single final certificate, accepted alone by the unmodified checker."""
        self.prepara(["a1", "a2"], dict(a1=["g1", "h1"], a2=["g2", "e3"]), ["g1", "g2"], ["h1", "e3"],
                     costi=dict(e3=2))
        self.giro()                                                  # fake manager: h1 fails
        st = stato_di(self.st)
        self.assertEqual(st.prove["r"]["indice"], 1)
        # a2 at the same threshold, but with the real manager and a threshold it can meet
        cfg = config.leggi(self.st)
        cfg["soglia0"] = 5.0
        open(os.path.join(self.st, "CONFIG.json"), "w").write(__import__("json").dumps(cfg))
        self.esegui("--fase", "12", gestore=GESTORE)
        self.assertEqual(stato_di(self.st).stato("e3"), "risolta_gestore")
        out = self.soglia()[1]
        self.assertIn("mossa 2 riuscita", out)
        rc, out = self.componi()
        self.assertIn("verifica VALIDO", out)
        rc, out, ch = self.verifica_isolata()
        self.assertEqual(rc, 0, out)
        self.assertIn(stato_di(self.st).prova("e3")[1], ch)

    def test_frammenti_e_unione_della_soglia(self):
        """Stage 2 of the rule in a shard: thresholds travel in soglie.txt, a fan stays in one shard,
        CORSA2 and PARCHEGGIO come back with `unisci` (twice = once)."""
        self.prepara(["a1"], dict(a1=["g1", "h1", "h2"]), ["g1"], ["h1", "h2"])
        self.esegui("--fase", "1")
        rc, out = esegui("frammenta", self.st, "--frammenti", 2, "--fase", 2, "--dest", os.path.join(self.d, "fr"))
        f = os.path.join(self.d, "fr", "frammento_00")
        self.assertEqual(sorted(open(os.path.join(f, "soglie.txt")).read().split()), sorted(["h1", "h2", "%g" % T0, "%g" % T0]))
        self.assertFalse(os.path.exists(os.path.join(self.d, "fr", "frammento_01")))
        env = dict(os.environ, DAMA_FINTO="muove")
        esegui("esegui", f, "--fase", "2", "--risolutore", SOLVER, "--verificatore", VERIFY, "--gestore", FINTO, env=env,
               ok=(0, 1))
        for _ in range(2):
            esegui("unisci", self.st, os.path.join(f, "registro.log"))
        st = stato_di(self.st)
        self.assertEqual(len(st.corse2.get("h1", [])), 1)
        self.assertIn("h1", st.parcheggi)
        out = self.soglia()[1]
        self.assertIn("nodo r aperto per h1", out)

    def test_crea_ventaglio_per_la_misura(self):
        """`crea --ventaglio` (the fallback measurement): the whole skeleton is one fan of the rule."""
        self.prepara(["a1"], dict(a1=["h1", "h2", "g1"]), ["g1"], ["h1", "h2"])
        shutil.rmtree(self.st)
        self.crea("--budget1", 20, "--ripiego", "soglia", "--ordine-ripiego", "mosse", "--soglia0", T0, "--giri", 1, "--minuti-fermo2", 0,
                  "--ventaglio")
        st = stato_di(self.st)
        self.assertEqual((st.mosse["r"], st.prove["r"]["soglia"]), (["a1"], T0))
        env = dict(os.environ, DAMA_FINTO="muove")
        self.esegui("--fase", "12", gestore=FINTO, env=env)
        st = stato_di(self.st)
        self.assertEqual(sorted(st.corse2), ["h1"])                  # stopped at its first failure
        sk = SK.leggi(os.path.join(self.st, "scheletri", st.scheletro + ".txt"))
        self.assertEqual(SO.esito_prova(sk, st, config.leggi(self.st), "r"), ("FALLITA", "h1"))

    def test_ordine_per_assaggio(self):
        """ordine_mosse assaggio (option, off by default): after a1 fails the fans of a2 and a3 are
        tasted by stage 1 first; a3 (no exit beyond the single-job budget) goes before a2 (two)."""
        self.prepara(["a1", "a2", "a3"], dict(a1=["g1", "h1"], a2=["h2", "h3"], a3=["g2", "g3"]),
                     ["g1", "g2", "g3"], ["h1", "h2", "h3"], costi=dict(h2=2, h3=2, g2=9, g3=9),
                     extra=("--ordine-mosse", "assaggio"))
        out = self.giro()
        self.assertIn("assaggio richiesto", out)
        self.assertEqual(stato_di(self.st).prove["r"]["indice"], 0)       # waits for the tasting
        out = self.giro()                                                # stage 1 on the fans, then plan
        self.assertIn("uscite oltre il lavoro singolo per mossa 1:1 2:2 3:0", out)
        self.assertIn("ora mossa 3/3 al giro 0", out)
        out += self.giro()
        self.assertIn("mossa 3 riuscita", out)        # a3's exits were already proved by the tasting
        st = stato_di(self.st)
        self.assertNotIn("h2", st.corse2)                                 # a2 never given to the manager
        self.assertIn("verifica VALIDO", self.componi()[1])

    def test_tetto_letto_dal_gestore_finto(self):
        """docs/CAMPAGNA.md 18.3: the campaign writes the cap file next to the manager state and passes
        --tetto; a (fake) manager that reads it sees the first value and a change during the run."""
        import json
        from libcampagna import tetto as TT
        self.prepara(["a1"], dict(a1=["g1", "h1"]), ["g1"], ["h1"], extra=("--tetto", 1))
        cfg = config.leggi(self.st)
        cfg["soglia0"] = 0.3
        open(os.path.join(self.st, "CONFIG.json"), "w").write(json.dumps(cfg))
        self.esegui("--fase", "1")
        env = dict(os.environ, DAMA_FINTO="muove")
        pr = subprocess.Popen([sys.executable, "-I", "-B", os.path.join(os.path.dirname(__file__), "..", "campagna.py"),
                               "esegui", self.st, "--fase", "2", "--risolutore", SOLVER, "--verificatore", VERIFY,
                               "--gestore", FINTO], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        g = os.path.join(self.st, "gestori")
        visti = None
        for _ in range(200):
            time.sleep(0.1)
            d = [os.path.join(g, x) for x in os.listdir(g)] if os.path.isdir(g) else []
            visti = [os.path.join(x, "stato", "tetti_visti") for x in d if os.path.exists(os.path.join(x, "stato", "tetti_visti"))]
            if visti:
                break
        self.assertTrue(visti)
        cg = os.path.dirname(os.path.dirname(visti[0]))
        TT.scrivi(cg, 7, 40)
        pr.wait()
        self.assertEqual(open(visti[0]).read().split("\n")[:2], ["2 160", "7 40"])
        self.assertEqual(TT.leggi(os.path.join(cg, TT.NOME)), (7, 40.0))



class Unita(unittest.TestCase):
    def test_opzioni_del_gestore_come_nel_pilota(self):
        """37034: the campaign's stage-2 workers lacked the laboratory options of the pilot."""
        sys.path.insert(0, os.path.join(RADICE_REPO, "manager", "bench"))
        import minipilota
        pilota = open(os.path.join(RADICE_REPO, "tools", "libro", "cluster", "uscite_05_pilota_nuovo.sh")).read()
        opz = pilota.split('--opzioni-lavoratore "', 1)[1].split('"', 1)[0]
        crea = pilota.split('CREA="', 1)[1].split('"', 1)[0]
        self.assertEqual(config.LAVORATORE2, minipilota.OPZIONI_RACCOMANDATE + " " + opz)
        self.assertEqual(config.CREA2, crea)

    def test_prossima_e_raddoppio_se_avanza(self):
        st = registro.Stato([["MOSSE", "p", "3", "m0;m1;m2"], ["PROVA", "p", "0", "1", "20"],
                             ["CORSA2", "u", "20", "20.000", "1", "APERTA"]])
        cfg = dict(config.PREDEFINITI, soglia0=20.0, giri=4, raddoppio_avanza=0.0)
        self.assertEqual(SO.prossima(st, cfg, "p", "u"), (0, 2))
        cfg["raddoppio_avanza"] = 10.0
        self.assertEqual(SO.prossima(st, cfg, "p", "u"), (1, 1))      # advancing: doubled at once
        st = registro.Stato([["MOSSE", "p", "3", "m0;m1;m2"], ["PROVA", "p", "3", "2", "160"]])
        self.assertIsNone(SO.prossima(st, cfg, "p", "u"))            # 20/40/80/160 over: exhausted
        self.assertEqual([SO.soglia_giro(cfg, g) for g in range(4)], [20, 40, 80, 160])
        with self.assertRaises(ValueError):
            registro.valida(["MOSSE", "p", "2", "m0;m0"])
        with self.assertRaises(ValueError):
            registro.valida(["CORSA2", "u", "20", "-1", "0", "APERTA"])

    def test_avanza_sulla_riga_radice(self):
        d = tempfile.mkdtemp(dir=TMP if os.path.isdir(TMP) else None)
        p = os.path.join(d, "t.tsv")
        righe = ["0.0 inizio 1000"] + ["%d radice %d 5 3 2 1 0 0 1 2" % (s, pn) for s, pn in
                                         ((10, 900), (300, 800), (1100, 500))]
        open(p, "w").write("\n".join(righe) + "\n")
        t = TracciaRadice(p)
        self.assertTrue(t.avanza(5, adesso=1000 + 1200))             # 800 -> 500 in the last 5 minutes
        self.assertFalse(t.avanza(1, adesso=1000 + 1200 + 120))      # nothing new in the last minute
        shutil.rmtree(d)

    def test_decisioni_del_18_novembre(self):
        """Ladder: one small rung then 28; threshold rule: soglia0 30, raddoppio_avanza off, book order;
        shared pool: split of one job's 28 cores, oldest first (campaign side only)."""
        import importlib.util
        from libcampagna import tetto as TT
        spec = importlib.util.spec_from_file_location("scala_t", os.path.join(os.path.dirname(__file__), "..", "scala.py"))
        sc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sc)
        self.assertEqual([sc.gradino(g) for g in sc.GRADINI], [(7, 4, 15.0, 38.0), (28, 1, 100.0, 160.0)])
        d = config.PREDEFINITI
        self.assertEqual((d["soglia0"], d["raddoppio_avanza"], d["ordine_mosse"], d["tetto"]), (30.0, 0.0, "libro", 0))
        self.assertEqual(TT.ripartisci(["a", "b", "c"]), {"a": (14, 80.0), "b": (7, 40.0), "c": (7, 40.0)})
        self.assertEqual(sorted(TT.ripartisci(list("abcde"))), ["a", "b", "c", "d"])
        self.assertEqual(TT.ripartisci(["a"]), {"a": (28, 160.0)})
        # giri 0 (default): the node never stops, the threshold keeps doubling
        self.assertEqual(d["giri"], 0)
        st = registro.Stato([["MOSSE", "p", "2", "m0;m1"], ["PROVA", "p", "9", "1", "15360"]])
        cfg = dict(d)
        self.assertEqual(SO.prossima(st, cfg, "p", "u"), (10, 0))
        self.assertEqual(SO.soglia_giro(cfg, 10), 30 * 1024)
        cfg["soglia_max"] = 240.0                    # 30/60/120/240, then exhausted
        st = registro.Stato([["MOSSE", "p", "1", "m0"], ["PROVA", "p", "3", "0", "240"]])
        self.assertIsNone(SO.prossima(st, cfg, "p", "u"))
        st = registro.Stato([["MOSSE", "p", "1", "m0"], ["PROVA", "p", "2", "0", "120"]])
        self.assertEqual(SO.prossima(st, cfg, "p", "u"), (3, 0))

    def test_terminazione_conta_i_passi(self):
        """The bound of docs/CAMPAGNA.md 16.2: each step moves one record forward in (round, index)."""
        cfg = dict(config.PREDEFINITI, soglia0=20.0, giri=4)
        mosse = "m0;m1;m2"
        righe = [["MOSSE", "p", "3", mosse], ["PROVA", "p", "0", "0", "20"]]
        passi = 0
        while True:
            st = registro.Stato(righe)
            nx = SO.prossima(st, cfg, "p", "u")
            passi += 1
            if nx is None:
                break
            righe.append(["PROVA", "p", str(nx[0]), str(nx[1]), "%g" % SO.soglia_giro(cfg, nx[0])])
        self.assertEqual(passi, 4 * 3)


if __name__ == "__main__":
    unittest.main()
