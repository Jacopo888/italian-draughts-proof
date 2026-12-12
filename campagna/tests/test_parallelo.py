#!/usr/bin/env python3
"""docs/CAMPAGNA.md 21: the parallel second stage with a FAKE parallel worker (same files; the real
serial worker inside for the closures), the real checker and the real manager.  No database."""
import json
import os
import signal
import subprocess
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from test_campagna import (Base, esegui, stato_di, grafo_prova, sottogioco_buono, sottogioco_perso,  # noqa: E402
                           sottogioco_profondo, CANDIDATI, VERIFY, SOLVER, GESTORE, RICOSTRUTTORE, CAMPAGNA)
from libcampagna import certificati, registro  # noqa: E402

NL = chr(10)
FINTO_PAR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lavoratore_par_finto.py")


class Parallelo(Base):
    def prepara(self, piano=None, memoria=190, picco=30, core_totali=3, extra=(), due=False):
        """Skeleton r -> a1 -> {b1 -> c2 -> {e1, e4}, e3}: e3 (and e7 if `due`) beyond stage 1."""
        g = grafo_prova().replace("\n".join(sottogioco_perso("e4")), "\n".join(sottogioco_buono("e4")))
        cand = CANDIDATI
        if due:
            g = g.replace("nodo c2 B -> e1 e4", "nodo c2 B -> e1 e4 e7").replace(
                "fine\n", "\n".join(sottogioco_profondo("e7")) + "\nfine\n")
            cand = cand.replace("y c2 e1 e4", "y c2 e1 e4 e7").replace("u e6 5", "u e6 5\nu e7 1")
        open(self.grafo, "w").write(g)
        open(self.cand, "w").write(cand)
        viet = os.path.join(self.d, "v.txt")
        open(viet, "w").write("el\n")
        subprocess.run([sys.executable, "-I", "-B", RICOSTRUTTORE, self.cand, "--vietate", viet, "--uscita", self.sk0],
                       check=True, stdout=subprocess.DEVNULL)
        self.piano = os.path.join(self.d, "piano.json")
        json.dump(piano or {}, open(self.piano, "w"))
        self.crea("--budget1", 20, "--stadio2", "parallelo", "--core2p", "2,2", "--tabella2p", "16,16",
                  "--secondi2p", "30,60", "--archivio2p", "64,128", "--picco2p-gb", "%g,%g" % (picco, picco), "--memoria2p-gb", memoria,
                  "--opzioni2p", "--max-espansioni 1000000", *extra)
        self.core_totali = core_totali

    def env(self, coda=0):
        return dict(os.environ, DAMA_PAR_FINTO=self.piano, DAMA_PAR_VERO=SOLVER, DAMA_PAR_CODA=str(coda),
                    DAMA_FINTO="fermo")

    def esegui_par(self, *extra, coda=0, gestore=GESTORE, verificatore=VERIFY, ok=(0, 1)):
        return esegui("esegui", self.st, "--risolutore", SOLVER, "--verificatore", verificatore, "--gestore", gestore,
                      "--processi", 2, "--risolutore-par", FINTO_PAR, "--core-totali", self.core_totali, *extra,
                      ok=ok, env=self.env(coda))

    def log(self):
        out = []
        if os.path.exists(self.piano + ".log"):
            for r in open(self.piano + ".log"):
                t = r.split()
                out.append((t[0], t[1], float(t[-1]), t[2:-1]))
        return out

    def eventi(self, tipo):
        return [t for t in registro.Registro(self.st).rileggi() if t[0] == tipo]

    def test_chiusa_dal_parallelo_e_certificato_unico(self):
        """Two exits beyond stage 1, closed by the (fake) parallel worker one after the other: the next
        job starts at the first one's esito.txt, before its process exits; verification in background;
        ONE certificate VALIDO alone with its closure; nothing run again at a restart."""
        self.prepara(due=True)
        self.esegui_par("--fase", "12", coda=3)
        st = stato_di(self.st)
        for u in ("e3", "e7"):
            self.assertEqual(st.stato(u), "risolta_parallelo")
            self.assertEqual(st.prova(u)[0], "P")
        self.assertEqual(len(self.eventi("PARALLELO")), 2)
        lg = self.log()
        avvii = sorted(t for u, ev, t, _ in lg if ev == "avvio")
        uscite = sorted(t for u, ev, t, _ in lg if ev == "uscita")
        # one lane (2 + 2 cores > 3 - 1): the 2nd job waits for the 1st PROCESS to exit, not only for its
        # esito.txt (the process still holds its memory: hard cap, docs/CAMPAGNA.md 21.5)
        self.assertGreaterEqual(avvii[1], uscite[0])
        rc, out = self.componi()
        self.assertIn("verifica VALIDO", out)
        rc, out, ch = self.verifica_isolata()
        self.assertEqual(rc, 0, out)
        self.assertIn(st.prova("e3")[1], ch)
        self.esegui_par("--fase", "12")
        self.assertEqual(len([1 for _, ev, _, _ in self.log() if ev == "avvio"]), 2)

    def test_tetto_duro_con_piu_uscite_che_corsie(self):
        """6 exits, 2 lanes, a worker that lingers 2 s after its esito.txt: the live worker processes
        (start to exit, from the fake's own log) never exceed 2 at any instant, and 2 lanes are used."""
        g = ["GRAFO 1", "nodo r W -> a", "nodo a B -> %s" % " ".join("h%d" % i for i in range(6))]
        for i in range(6):
            g += sottogioco_profondo("h%d" % i)
        g.append("fine")
        open(self.grafo, "w").write("\n".join(g) + "\n")
        from libcampagna import scheletro as SK
        sk = SK.Scheletro("astratta", "W", "r", "sei")
        sk.x["r"] = "a"
        sk.y["a"] = ["h%d" % i for i in range(6)]
        for i in range(6):
            sk.uscite["h%d" % i] = dict(tipo="A", pezzi=None)
        SK.scrivi(self.sk0, sk)
        self.piano = os.path.join(self.d, "piano.json")
        json.dump({}, open(self.piano, "w"))
        self.crea("--budget1", 20, "--stadio2", "parallelo", "--core2p", "2,2", "--tabella2p", "16,16",
                  "--secondi2p", "30,60", "--archivio2p", "64,128", "--picco2p-gb", "30,30", "--memoria2p-gb", 190,
                  "--opzioni2p", "--max-espansioni 1000000")
        self.core_totali = 5                         # 2 + 2 <= 5 - 1: two lanes
        self.esegui_par("--fase", "12", coda=2)
        st = stato_di(self.st)
        self.assertEqual(sorted(st.stato("h%d" % i) for i in range(6)), ["risolta_parallelo"] * 6)
        eventi = []
        for u, ev, t, _ in self.log():
            if ev in ("avvio", "uscita"):
                eventi.append((t, 1 if ev == "avvio" else -1))
        vivi = picco = 0
        for t, d in sorted(eventi, key=lambda x: (x[0], x[1])):
            vivi += d
            picco = max(picco, vivi)
        self.assertEqual(picco, 2, eventi)

    def test_guardia_ferma_la_guida(self):
        """The guard stops the driver with a message when the live workers exceed the cap."""
        from libcampagna.parallelo import Stadio
        from libcampagna import config
        self.prepara()

        class Finto:
            pid = 1
            def poll(self):
                return None
        from libcampagna.esegui import Campagna, Eseguibili
        c = Campagna(self.st, config.leggi(self.st), Eseguibili(SOLVER, VERIFY), ripara=True)
        s = Stadio(c, FINTO_PAR, 5)
        s.residenti = {1: (Finto(), 2, 30), 2: (Finto(), 2, 30), 3: (Finto(), 2, 30)}
        with self.assertRaises(RuntimeError) as e:
            s.guardia()
        self.assertIn("oltre il tetto", str(e.exception))
        self.assertIn("GUARDIA", open(os.path.join(self.st, "lanci.log")).read())

    def test_corsie_per_socket(self):
        """docs/CAMPAGNA.md 21.6: physical cores only, balanced over sockets; one lane per socket."""
        from libcampagna import affinita
        topo = {}
        for s_ in (0, 1):                      # 2 sockets x 28 cores x 2 threads, Linux numbering
            for core in range(28):
                topo[s_ * 28 + core] = (s_, core)
                topo[56 + s_ * 28 + core] = (s_, core)
        ins = affinita.insieme(28, topo)
        self.assertEqual(ins, list(range(14)) + list(range(28, 42)))       # no twin thread, 14 + 14
        lanes, resto = affinita.corsie(ins, 2, 13, topo)
        self.assertEqual([{topo[c][0] for c in l} for l in lanes], [{0}, {1}])
        self.assertEqual(resto, [13, 41])
        self.assertEqual(affinita.insieme(28, topo, salta=14), list(range(14, 28)) + list(range(42, 56)))

    def test_affinita_letta_dai_processi(self):
        """On this machine: the guide binds itself to its physical cores and each parallel job to its
        lane; Cpus_allowed_list read back from the processes; no two jobs on one lane at once."""
        from libcampagna import affinita
        topo = affinita.topologia()
        if len(affinita.fisici(topo).get(0, [])) < 4:
            self.skipTest("servono 4 core fisici")
        self.prepara(due=True, core_totali=5)
        self.esegui_par("--fase", "12", "--core-lavoro", 4, coda=1)
        st = stato_di(self.st)
        self.assertEqual(st.stato("e3"), "risolta_parallelo")
        log = open(os.path.join(self.st, "lanci.log")).read()
        self.assertIn("corsie del secondo stadio", log)
        ins = affinita.insieme(4, topo)
        permessi = [r.split(" cpu ")[1].split()[0] for r in log.splitlines() if "parallelo avvio" in r]
        self.assertEqual(len(permessi), 2)
        for p_ in permessi:
            cpus = {int(x) for x in p_.split(",")} if "-" not in p_ else set(range(int(p_.split("-")[0]), int(p_.split("-")[1]) + 1))
            self.assertTrue(cpus <= set(ins), (p_, ins))
            self.assertEqual(len(cpus), 2)

    def test_arresto_automatico(self):
        """arresto_automatico 1: a refused certificate, a lost exit, a memory peak out of plan stop the
        guide by itself (exit code 5, ARRESTO.txt, state readable), with nothing relaunched."""
        import shutil
        casi = (({"e3": ["corrotto", "chiude"]}, (), "certificato rifiutato"),
                ({"e3": ["perde"]}, (), "PERDE_INDIZIO"),
                ({}, ("--picco2p-gb", "0.000001,0.000001"), "memoria fuori piano"))
        for piano, extra, motivo in casi:
            shutil.rmtree(self.st, ignore_errors=True)
            self.prepara(piano, extra=("--arresto-automatico", 1) + extra)
            if extra:
                cfg = json.load(open(os.path.join(self.st, "CONFIG.json")))
                cfg["picco2p_gb"] = "0.000001,0.000001"
                json.dump(cfg, open(os.path.join(self.st, "CONFIG.json"), "w"))
            rc, out = self.esegui_par("--fase", "12", ok=(5,))
            self.assertIn(motivo, open(os.path.join(self.st, "ARRESTO.txt")).read())
            self.assertIn("ARRESTO", out)
            self.assertEqual(len(self.eventi("PARALLELO")), 1, motivo)        # nothing relaunched
            esegui("stato", self.st, "--uscite")                              # readable
            os.remove(self.piano + ".conto")

    def test_soglia_due_corsie_insieme(self):
        """docs/CAMPAGNA.md 23 (Bianco 37211): with the threshold rule the parallel jobs ran one at a
        time.  6 exits under 6 different X parents, 2 lanes: now 2 jobs alive together, never more."""
        g = ["GRAFO 1", "nodo r W -> a", "nodo a B -> %s" % " ".join("b%d" % i for i in range(6))]
        for i in range(6):
            g += ["nodo b%d W -> c%d" % (i, i), "nodo c%d B -> h%d" % (i, i)] + sottogioco_profondo("h%d" % i)
        g.append("fine")
        open(self.grafo, "w").write(NL.join(g) + NL)
        from libcampagna import scheletro as SK
        sk = SK.Scheletro("astratta", "W", "r", "sei padri")
        sk.x["r"] = "a"
        sk.y["a"] = ["b%d" % i for i in range(6)]
        for i in range(6):
            sk.x["b%d" % i] = "c%d" % i
            sk.y["c%d" % i] = ["h%d" % i]
            sk.uscite["h%d" % i] = dict(tipo="A", pezzi=None)
        SK.scrivi(self.sk0, sk)
        self.piano = os.path.join(self.d, "piano.json")
        json.dump({}, open(self.piano, "w"))
        self.crea("--budget1", 20, "--stadio2", "parallelo", "--core2p", "2,2", "--tabella2p", "16,16",
                  "--secondi2p", "30,60", "--archivio2p", "64,128", "--picco2p-gb", "30,30", "--memoria2p-gb", 190,
                  "--opzioni2p", "--max-espansioni 1000000", "--ripiego", "soglia", "--soglia0", 1, "--soglie", "1",
                  "--minuti-fermo2", 0)
        self.core_totali = 5                         # 2 + 2 <= 5 - 1: two lanes
        self.esegui_par("--fase", "12", coda=2)
        st = stato_di(self.st)
        self.assertEqual(sorted(st.stato("h%d" % i) for i in range(6)), ["risolta_parallelo"] * 6)
        ev = sorted([(t, 1 if e == "avvio" else -1) for _, e, t, _ in self.log() if e in ("avvio", "uscita")])
        vivi = picco = 0
        for _, d in ev:
            vivi += d
            picco = max(picco, vivi)
        self.assertEqual(picco, 2, ev)

    # ------------------------------------------------------------ the helper job (docs/CAMPAGNA.md 26)

    def _sei_padri(self, piano):
        """6 exits under 6 different X parents (6 units), threshold rule; guide and helper 1 lane each."""
        g = ["GRAFO 1", "nodo r W -> a", "nodo a B -> %s" % " ".join("b%d" % i for i in range(6))]
        for i in range(6):
            g += ["nodo b%d W -> c%d" % (i, i), "nodo c%d B -> h%d" % (i, i)] + sottogioco_profondo("h%d" % i)
        g.append("fine")
        open(self.grafo, "w").write(NL.join(g) + NL)
        from libcampagna import scheletro as SK
        sk = SK.Scheletro("astratta", "W", "r", "sei padri")
        sk.x["r"] = "a"
        sk.y["a"] = ["b%d" % i for i in range(6)]
        for i in range(6):
            sk.x["b%d" % i] = "c%d" % i
            sk.y["c%d" % i] = ["h%d" % i]
            sk.uscite["h%d" % i] = dict(tipo="A", pezzi=None)
        SK.scrivi(self.sk0, sk)
        self.piano = os.path.join(self.d, "piano.json")
        json.dump(piano, open(self.piano, "w"))
        self.crea("--budget1", 20, "--stadio2", "parallelo", "--core2p", "2,2", "--tabella2p", "16,16",
                  "--secondi2p", "30,60", "--archivio2p", "64,128", "--picco2p-gb", "30,30", "--memoria2p-gb", 190,
                  "--opzioni2p", "--max-espansioni 1000000", "--ripiego", "soglia", "--soglia0", 1, "--soglie", "1",
                  "--minuti-fermo2", 0)
        self.core_totali = 3                         # 2 <= 3 - 1: one lane in each job
        esegui("esegui", self.st, "--fase", "1", "--risolutore", SOLVER, "--verificatore", VERIFY, ok=(0, 1))

    def _env_aiuto(self):
        return dict(self.env(1), DAMA_PAR_PADRE="1", DAMA_PAR_LENTO="2")

    def _aiutante(self):
        return subprocess.Popen([sys.executable, "-I", "-B", CAMPAGNA, "aiuta", self.st, "--risolutore-par", FINTO_PAR,
                                 "--core-totali", "3", "--chi", "aiutante-t", "--attesa-fine", "1"],
                                env=self._env_aiuto(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                start_new_session=True)

    def _guida(self):
        return subprocess.Popen([sys.executable, "-I", "-B", CAMPAGNA, "esegui", self.st, "--fase", "2", "--con-aiuto",
                                 "--risolutore", SOLVER, "--verificatore", VERIFY, "--gestore", GESTORE,
                                 "--risolutore-par", FINTO_PAR, "--core-totali", "3"], env=self._env_aiuto(),
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)

    def _aspetta_avvio_aiutante(self, p_aiuto):
        log = os.path.join(self.st, "aiuto", "lanci-aiutante-t.log")
        for _ in range(600):
            if os.path.exists(log) and "parallelo avvio" in open(log).read():
                return
            self.assertIsNone(p_aiuto.poll())
            time.sleep(0.1)
        self.fail("l'aiutante non ha avviato nulla")

    def _controlla_insieme(self, aiutante):
        """All 6 exits proved by the parallel stage with ONE result each (one PARALLELO, all certificates
        VALIDO, final certificate VALIDO); at most 1 live worker per job (guide, helper) at any instant;
        the helper ran at least one job; no claim left."""
        st = stato_di(self.st)
        self.assertEqual(sorted(st.stato("h%d" % i) for i in range(6)), ["risolta_parallelo"] * 6)
        par = [t[1] for t in self.eventi("PARALLELO")]
        self.assertEqual(sorted(par), ["h%d" % i for i in range(6)])
        self.assertEqual([t for t in self.eventi("VERIFICA") if t[2] != "VALIDO"], [])
        ev = {}
        for u, e, t, x in self.log():
            if e in ("avvio", "uscita"):
                ev.setdefault(x[-1], []).append((t, 1 if e == "avvio" else -1))
        for padre, l in ev.items():
            vivi = picco = 0
            for _, d in sorted(l):
                vivi += d
                picco = max(picco, vivi)
            self.assertLessEqual(picco, 1, (padre, l))
        self.assertIn("p%d" % aiutante.pid, ev)
        self.assertEqual(os.listdir(os.path.join(self.st, "aiuto", "unita")), [])
        self.assertIn("verifica VALIDO", self.componi()[1])
        return st

    def test_aiutante_sullo_stesso_nodo(self):
        """docs/CAMPAGNA.md 26: guide + helper: no exit run twice, never more than the admitted live
        workers per job, the helper's results collected by the guide (the only ledger writer), the helper
        ends at the guide's end mark."""
        self._sei_padri({"*": ["lento"]})
        h = self._aiutante()
        g = self._guida()
        self.assertIn(g.wait(180), (0, 1))
        self.assertEqual(h.wait(60), 0)
        self._controlla_insieme(h)
        avvii = [u for u, e, _, _ in self.log() if e == "avvio"]
        self.assertEqual(sorted(avvii), ["h%d" % i for i in range(6)])          # nothing run twice
        self.assertTrue(all(float(t[4]) > 0 for t in self.eventi("PARALLELO")))  # wall seconds recorded

    def test_aiutante_sigterm_e_sigkill(self):
        """The helper stopped (SIGTERM: its worker terminated, folder and claim removed) or killed (SIGKILL:
        the guide clears the dead claim and the folder): the guide runs that exit itself; nothing lost."""
        import shutil
        for segnale in (signal.SIGTERM, signal.SIGKILL):
            shutil.rmtree(self.st, ignore_errors=True)
            for f in (self.piano + ".log", self.piano + ".conto") if hasattr(self, "piano") else ():
                if os.path.exists(f):
                    os.remove(f)
            self._sei_padri({"*": ["lento"]})
            h = self._aiutante()
            g = self._guida()
            self._aspetta_avvio_aiutante(h)
            time.sleep(1)                              # the helper's worker is in the middle of its job
            os.kill(h.pid, segnale)
            h.wait(60)
            self.assertIn(g.wait(180), (0, 1))
            self._controlla_insieme(h)
            if segnale == signal.SIGKILL:                  # the dead claim was cleared by the guide
                self.assertIn("presa di un aiutante scomparso", open(os.path.join(self.st, "lanci.log")).read())
            else:
                self.assertIn("lavoro fermato", open(os.path.join(self.st, "aiuto", "lanci-aiutante-t.log")).read())

    def test_guida_sigterm_con_aiutante(self):
        """The guide stopped (SIGTERM) while the helper runs a job: the helper's job finishes and stays,
        nothing new starts (queue emptied), the restarted guide collects it without running it again."""
        self._sei_padri({"*": ["lento"]})
        h = self._aiutante()
        g = self._guida()
        self._aspetta_avvio_aiutante(h)
        os.kill(g.pid, signal.SIGTERM)
        g.wait(60)
        self.assertFalse(os.path.exists(os.path.join(self.st, "ARRESTO.txt")))
        dell_aiutante = {u for u, e, _, x in self.log() if e == "avvio" and x[-1] == "p%d" % h.pid}
        self.assertTrue(dell_aiutante)
        g = self._guida()
        self.assertIn(g.wait(180), (0, 1))
        self.assertEqual(h.wait(60), 0)
        self._controlla_insieme(h)
        avvii = [u for u, e, _, _ in self.log() if e == "avvio"]
        for u in dell_aiutante:
            self.assertEqual(avvii.count(u), 1, u)                             # collected, not run again

    def _guida_in_gruppo(self, verificatore=VERIFY):
        return subprocess.Popen([sys.executable, "-I", "-B", CAMPAGNA, "esegui", self.st, "--fase", "2",
                                 "--risolutore", SOLVER, "--verificatore", verificatore, "--gestore", GESTORE,
                                 "--risolutore-par", FINTO_PAR, "--core-totali", "3"], env=self.env(),
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)

    def test_verdetto_solo_se_il_verificatore_lo_da(self):
        """docs/CAMPAGNA.md 25: killed, usage error, internal error, empty output = no verdict."""
        from libcampagna.esegui import verdetto
        self.assertEqual(verdetto(0, ["VALIDO", "PREMESSA x"]), "VALIDO")
        self.assertEqual(verdetto(1, ["NON_VALIDO E_FOGLIA_FALSA c n"]), "NON_VALIDO")
        for codice, righe in ((-15, []), (-9, ["VALIDO"]), (0, []), (1, []), (2, []), (3, ["NON_VALIDO E_INTERNO - - x"]),
                              (1, ["INFO qualcosa"]), (0, ["NON_VALIDO E_X c n"])):
            self.assertEqual(verdetto(codice, righe), "INTERROTTA", (codice, righe))

    def test_sigterm_al_gruppo_durante_la_verifica(self):
        """qdel = SIGTERM to the whole process group while the background check runs: no NON_VALIDO,
        no ARRESTO (automatic stop ON), the exit stays to be verified; at restart the check is redone,
        the worker is not run again, the exit is proved."""
        self.prepara(extra=("--arresto-automatico", 1))
        lento = os.path.join(self.d, "verifica_lenta.sh")
        open(lento, "w").write("#!/bin/sh\nsleep 4\nexec %s \"$@\"\n" % VERIFY)
        os.chmod(lento, 0o755)
        esegui("esegui", self.st, "--fase", "1", "--risolutore", SOLVER, "--verificatore", VERIFY, ok=(0, 1))
        p = self._guida_in_gruppo(lento)
        while not stato_di(self.st).da_verificare("e3"):
            time.sleep(0.1)
        time.sleep(1)                                  # the slow checker is running
        os.killpg(p.pid, signal.SIGTERM)
        p.wait()
        st = stato_di(self.st)
        self.assertEqual([t for t in self.eventi("VERIFICA") if t[2] == "NON_VALIDO"], [])
        self.assertFalse(os.path.exists(os.path.join(self.st, "ARRESTO.txt")))
        self.assertEqual(st.stato("e3"), "da_verificare")
        self.esegui_par("--fase", "2")
        st = stato_di(self.st)
        self.assertEqual(st.stato("e3"), "risolta_parallelo")
        self.assertEqual(len([1 for _, ev, _, _ in self.log() if ev == "avvio"]), 1)
        self.assertIn("verifica VALIDO", self.componi()[1])

    def test_sigterm_al_gruppo_durante_il_lavoro_parallelo(self):
        """qdel during a parallel job: the worker killed by the same signal is not an outcome (no ESITO P,
        no ERRORE, no ARRESTO); at restart the job runs again from zero and closes."""
        self.prepara({"e3": ["tempo", "chiude"]}, extra=("--arresto-automatico", 1))
        esegui("esegui", self.st, "--fase", "1", "--risolutore", SOLVER, "--verificatore", VERIFY, ok=(0, 1))
        p = self._guida_in_gruppo()
        while not any(ev == "avvio" for _, ev, _, _ in self.log()):
            time.sleep(0.1)
        time.sleep(1)
        os.killpg(p.pid, signal.SIGTERM)
        p.wait()
        self.assertEqual([t for t in self.eventi("ESITO") if t[2] == "P"], [])
        self.assertEqual(self.eventi("PARALLELO"), [])
        self.assertFalse(os.path.exists(os.path.join(self.st, "ARRESTO.txt")))
        self.esegui_par("--fase", "2")
        st = stato_di(self.st)
        self.assertEqual(st.stato("e3"), "risolta_parallelo")
        self.assertEqual(st.tentativi_par("e3"), 0)

    def test_riverifica_dopo_un_rifiuto_senza_verdetto(self):
        """The state left by 37211: a NON_VALIDO written although the checker gave no verdict (empty log in
        diagnosi/), ARRESTO.txt about that certificate.  `riverifica` checks it again in full: VALIDO is
        appended, the exit is proved, ARRESTO.txt set aside; a real refusal stays untouched."""
        self.prepara({"e3": ["chiude"]}, extra=("--arresto-automatico", 1))
        rifiuta = os.path.join(self.d, "rifiuta_una_volta.sh")
        segno = os.path.join(self.d, "rifiutato")
        open(rifiuta, "w").write("#!/bin/sh\nif [ ! -f %s ]; then touch %s; echo 'NON_VALIDO E_FINTO - -'; exit 1; fi\n"
                                 "exec %s \"$@\"\n" % (segno, segno, VERIFY))
        os.chmod(rifiuta, 0o755)
        esegui("esegui", self.st, "--fase", "1", "--risolutore", SOLVER, "--verificatore", VERIFY, ok=(0, 1))
        rc, out = self.esegui_par("--fase", "2", verificatore=rifiuta, ok=(5,))
        sha = [t for t in self.eventi("VERIFICA") if t[2] == "NON_VALIDO"][0][1]
        cartella = open(os.path.join(self.st, "rifiutati.txt")).read().split()[2]
        rc, out = esegui("riverifica", self.st, "--verificatore", VERIFY)       # a REAL refusal: untouched
        self.assertIn("rifiuto vero", out)
        self.assertIsNone(stato_di(self.st).prova("e3"))
        open(os.path.join(cartella, "verifica.log"), "w").close()                # as a checker killed by qdel
        rc, out = esegui("riverifica", self.st, "--verificatore", VERIFY)
        self.assertIn("riammessi 1", out)
        st = stato_di(self.st)
        self.assertEqual(st.verifiche[sha][0], "VALIDO")
        self.assertEqual(st.stato("e3"), "risolta_parallelo")
        self.assertFalse(os.path.exists(os.path.join(self.st, "ARRESTO.txt")))
        self.assertTrue([f for f in os.listdir(self.st) if f.startswith("ARRESTO.txt.risolto")])
        rc, out = esegui("riverifica", self.st, "--verificatore", VERIFY)       # idempotent
        self.assertIn("riammessi 0", out)
        self.esegui_par("--fase", "12")                                         # starts: no relaunch of e3
        self.assertEqual(len([1 for _, ev, _, _ in self.log() if ev == "avvio"]), 1)
        self.assertIn("verifica VALIDO", self.componi()[1])

    def test_rifiutato_riapre_e_riprova(self):
        """A certificate refused by the checker reopens the exit (files kept, listed in rifiutati.txt);
        the next attempt closes it."""
        self.prepara({"e3": ["corrotto", "chiude"]})
        self.esegui_par("--fase", "12")
        st = stato_di(self.st)
        verdetti = [t[2] for t in self.eventi("VERIFICA") if t[1] in {e[2] for e in st.esiti["e3"]}]
        self.assertEqual(verdetti, ["NON_VALIDO", "VALIDO"])
        self.assertEqual(st.stato("e3"), "risolta_parallelo")
        rif = open(os.path.join(self.st, "rifiutati.txt")).read()
        self.assertIn("e3", rif)
        self.assertTrue(os.path.isdir(rif.split()[2]))
        self.assertIn("verifica VALIDO", self.componi()[1])

    def test_al_gestore(self):
        """Not closed by the two attempts -> the manager (real) closes it; archivio_pieno is just "not
        closed" (next attempt); PERDE_INDIZIO goes to the manager after ONE attempt (a hint, not a loss)."""
        for piano, tentativi in (({"e3": ["ignoto", "ignoto"]}, 2), ({"e3": ["archivio", "archivio"]}, 2),
                                 ({"e3": ["perde"]}, 1)):
            import shutil
            shutil.rmtree(self.st, ignore_errors=True)
            self.prepara(piano)
            self.esegui_par("--fase", "12")
            st = stato_di(self.st)
            self.assertEqual(st.tentativi_par("e3"), tentativi, piano)
            self.assertEqual(st.stato("e3"), "risolta_gestore", piano)
            self.assertIn("verifica VALIDO", self.componi()[1])
            os.remove(self.piano + ".conto")

    def test_ripresa_della_verifica(self):
        """Driver killed while the background check runs: closed but no verdict; at restart the check is
        done again, the worker is NOT run again."""
        self.prepara()
        lento = os.path.join(self.d, "verifica_lenta.sh")
        open(lento, "w").write("#!/bin/sh\nsleep 2\nexec %s \"$@\"\n" % VERIFY)
        os.chmod(lento, 0o755)
        esegui("esegui", self.st, "--fase", "1", "--risolutore", SOLVER, "--verificatore", VERIFY, ok=(0, 1))
        p = subprocess.Popen([sys.executable, "-I", "-B", CAMPAGNA, "esegui", self.st, "--fase", "2",
                              "--risolutore", SOLVER, "--verificatore", lento, "--gestore", GESTORE,
                              "--risolutore-par", FINTO_PAR, "--core-totali", "3"], env=self.env(),
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        while True:
            time.sleep(0.1)
            st = stato_di(self.st)
            if st.da_verificare("e3"):
                break
        p.send_signal(signal.SIGKILL)
        p.wait()
        st = stato_di(self.st)
        self.assertEqual(st.stato("e3"), "da_verificare")
        self.assertIsNone(st.prova("e3"))
        self.esegui_par("--fase", "2")
        st = stato_di(self.st)
        self.assertEqual(st.stato("e3"), "risolta_parallelo")
        self.assertEqual(len([1 for _, ev, _, _ in self.log() if ev == "avvio"]), 1)

    def test_lavoro_ucciso_si_rifa(self):
        """Driver killed while a parallel job runs (no complete esito.txt): at restart the folder is deleted
        and the job runs again from the start (one ESITO P in the end)."""
        self.prepara({"e3": ["tempo", "chiude"]})
        esegui("esegui", self.st, "--fase", "1", "--risolutore", SOLVER, "--verificatore", VERIFY, ok=(0, 1))
        p = subprocess.Popen([sys.executable, "-I", "-B", CAMPAGNA, "esegui", self.st, "--fase", "2",
                              "--risolutore", SOLVER, "--verificatore", VERIFY, "--gestore", GESTORE,
                              "--risolutore-par", FINTO_PAR, "--core-totali", "3"], env=self.env(),
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        while not any(ev == "avvio" for _, ev, _, _ in self.log()):
            time.sleep(0.1)
        p.send_signal(signal.SIGKILL)
        p.wait()
        self.assertEqual(self.eventi("PARALLELO"), [])
        self.esegui_par("--fase", "2")
        st = stato_di(self.st)
        self.assertEqual(st.stato("e3"), "risolta_parallelo")
        self.assertEqual(len(self.eventi("PARALLELO")), 1)
        self.assertEqual(len([1 for _, ev, _, _ in self.log() if ev == "avvio"]), 2)

    def test_ammissione_per_memoria(self):
        """Two jobs together only if their peaks (database pages counted once) fit the job's memory."""
        for memoria, insieme in ((45, True), (35, False)):
            import shutil
            shutil.rmtree(self.st, ignore_errors=True)
            if os.path.exists(self.piano + ".log") if hasattr(self, "piano") else False:
                os.remove(self.piano + ".log")
            self.prepara(due=True, memoria=memoria, picco=30, core_totali=6)
            self.esegui_par("--fase", "12", coda=2)
            lg = self.log()
            a = sorted(t for _, ev, t, _ in lg if ev == "avvio")
            e = sorted(t for _, ev, t, _ in lg if ev == "esito")
            self.assertEqual(a[1] < e[0], insieme, (memoria, lg))
            os.remove(self.piano + ".conto")

    def test_soglia_come_tetto_di_tempo(self):
        """Threshold rule with the parallel stage: the threshold is the job's time cap (--max-secondi),
        an IGNOTO at the cap is a run over the threshold (CORSA2), from zero (no state kept)."""
        self.prepara({"e3": ["tempo"]}, extra=("--ripiego", "soglia", "--soglia0", 0.03, "--soglie", "0.03", "--minuti-fermo2", 0))
        self.esegui_par("--fase", "12")
        st = stato_di(self.st)
        self.assertEqual([(c[1], c[4]) for c in st.corse2["e3"]], [(0.03, "APERTA")])
        self.assertEqual(st.ultimo_par("e3")[1], "tempo")
        avvio = [x for u, ev, _, x in self.log() if ev == "avvio"]
        self.assertEqual(avvio, [["2", "1"]])                      # 0.03 min -> --max-secondi 1


if __name__ == "__main__":
    unittest.main()
