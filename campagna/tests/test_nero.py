#!/usr/bin/env python3
"""docs/CAMPAGNA.md 31: the Black campaign's path on the laptop.  A real draughts skeleton with goal B whose root has
WHITE (the opponent) to move, the replacement lever on every parallel attempt, Kingsrow's root order from the second
attempt of an exit (fake Kingsrow, fake parallel worker with the real serial worker inside), the real unmodified
checker on the exits and on the single certificate.  No database."""
import json
import os
import subprocess
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from test_campagna import Base, esegui, stato_di, VERIFY, SOLVER, GESTORE, RADICE_REPO  # noqa: E402
from libcampagna import certificati, config, kingsrow, scheletro as SK  # noqa: E402

FINTO_PAR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lavoratore_par_finto.py")
FINTO_KR = "%s -I -B %s" % (sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "kingsrow_finto.py"))
RADICE = "W:W30:B5,6"          # White to move: the root of the Black campaign is the opponent's node


def scheletro_nero(percorso):
    """y root (White, all moves) -> x nodes (Black, the first move) -> y nodes (White, all moves) -> exits (Black to
    move, three moves each)."""
    sk = SK.Scheletro("dama", "B", RADICE, "prova nero")
    sk.y[RADICE] = kingsrow.figli(RADICE)
    for c in sk.y[RADICE]:
        m = kingsrow.figli(c)[0]
        sk.x[c] = m
        sk.y[m] = kingsrow.figli(m)
        for e in sk.y[m]:
            sk.uscite[e] = dict(tipo="A", pezzi=3)
    SK.scrivi(percorso, sk)
    return sk


class Nero(Base):
    def prepara(self, piano, *extra):
        self.sk = scheletro_nero(self.sk0)
        self.piano = os.path.join(self.d, "piano.json")
        json.dump(piano, open(self.piano, "w"))
        self.krlog = os.path.join(self.d, "kr.log")
        esegui("crea", self.st, "--scheletro", self.sk0, "--budget1", 5, "--tabella1", 16, "--secondi1", 0,
               "--opzioni1", "--formato binario", "--stadio2", "parallelo", "--core2p", "4,4", "--tabella2p", "16,32",
               "--secondi2p", "30,60", "--archivio2p", "64,128", "--picco2p-gb", "30,31", "--memoria2p-gb", 190,
               "--opzioni2p", "--max-espansioni 1000000 --formato binario", "--ripiego", "soglia", "--soglia0", 0.02,
               "--ordine-ripiego", "soglie", "--soglie", "0.02,0.1", "--ripetizioni", "1,2", "--minuti-fermo2", 0,
               "--arresto-automatico", 1, "--rimpiazzo2p", 1, "--cancello2p", 1, "--kr-tentativo", 2, "--kr-attesa", 20, *extra)

    def env(self, kr="ok", **k):
        return dict(os.environ, DAMA_PAR_FINTO=self.piano, DAMA_PAR_VERO=SOLVER, DAMA_PAR_CODA="0", DAMA_KR_FINTO=kr,
                    DAMA_KR_FINTO_LOG=self.krlog, DAMA_GARA_KR="7", DAMA_TT_BUCKET_GATE="0", **k)  # an inherited variable must not reach the worker

    def giri(self, n=6, kr="ok", comando=FINTO_KR):
        env = self.env(kr)
        for _ in range(n):
            prima = open(os.path.join(self.st, "registro.log")).read()
            argv = ["esegui", self.st, "--fase", "12", "--risolutore", SOLVER, "--verificatore", VERIFY, "--gestore",
                    GESTORE, "--processi", 2, "--risolutore-par", FINTO_PAR, "--core-totali", 10]
            esegui(*(argv + (["--kr-comando", comando] if comando else [])), ok=(0, 1), env=env)
            esegui("soglia", self.st, "--comando-mosse", "false", "--comando-forza", "false")
            if open(os.path.join(self.st, "registro.log")).read() == prima:
                return
        self.fail("il registro non si ferma")

    def ambienti(self):
        return [json.loads(r) for r in open(self.piano + ".amb")]

    def chiudi_e_verifica(self):
        rc, out = esegui("componi", self.st, "--verificatore", VERIFY)
        self.assertIn("verifica VALIDO", out)
        st = stato_di(self.st)
        poz = certificati.Pozzo(os.path.join(self.st, "certificati"))
        sha = st.composizioni[-1][0]
        testo = open(poz.trova(sha)).read()
        self.assertIn("obiettivo B", testo)
        self.assertIn("radice %s" % RADICE, testo)
        self.assertIn("tutte %s" % RADICE, testo)             # the root is the opponent's: every reply
        dest = os.path.join(self.d, "isolata")
        certificati.esporta_chiusura(poz.chiusura(sha), dest)
        r = subprocess.run([VERIFY, "cert", "--richiesta", "NON_PERDE", "B", RADICE, "--pacchetto", dest,
                            os.path.join(dest, sha + ".txt")], stdout=subprocess.PIPE)
        self.assertEqual(r.returncode, 0)
        self.assertTrue(r.stdout.decode().startswith("VALIDO"), r.stdout.decode())

    # ------------------------------------------------------------------------------------------------

    def test_radice_avversaria_leva_e_kingsrow(self):
        """Every exit beyond stage 1; one closes at its first attempt, one at its first Kingsrow attempt, one at its
        second Kingsrow attempt (the list computed once).  Lever on every attempt; Kingsrow only from attempt 2,
        with the list ordered for Black; single certificate VALIDO from the opponent's root."""
        u21, u22, u23 = "B:W21:B5,10", "B:W22:B5,10", "B:W23:B5,10"
        self.prepara({u21: ["tempo", "chiude"], u22: ["tempo", "tempo", "chiude"], u23: ["chiude"]})
        self.assertEqual(sorted(self.sk.uscite), [u21, u22, u23])
        self.giri()
        st = stato_di(self.st)
        for u in (u21, u22, u23):
            self.assertEqual(st.stato(u), "risolta_parallelo", u)
        amb = self.ambienti()
        per = {}
        for a in amb:
            per.setdefault(a["radice"], []).append(a)
        self.assertEqual([len(per[u]) for u in (u21, u22, u23)], [2, 3, 1])
        for u in (u21, u22, u23):
            self.assertEqual(per[u][0]["env"], {"DAMA_SATURA_RIMPIAZZO": "1", "DAMA_TT_BUCKET_GATE": "1"})        # first attempt: plain + lever
            for a in per[u][1:]:
                e = a["env"]
                self.assertEqual({k: v for k, v in e.items() if k != "DAMA_GARA_ELENCO"},
                                 {"DAMA_SATURA_RIMPIAZZO": "1", "DAMA_TT_BUCKET_GATE": "1", "DAMA_GARA_DIVISA": "1", "DAMA_GARA_KR": "2",
                                  "DAMA_GARA_MORBIDE": "1", "DAMA_GARA_RIESAME": "1000000"})
                figli = kingsrow.figli(u)
                pt = lambda f: sum(int(x) for x in f.split(":")[1][1:].split(",") if x) - sum(
                    int(x) for x in f.split(":")[2][1:].split(",") if x)
                self.assertEqual(a["lista"], sorted(figli, key=lambda f: (pt(f), figli.index(f))))   # best for Black first
        # Kingsrow asked once per hard exit (u22 had two Kingsrow attempts), never for the easy one
        chiamate = open(self.krlog).read().splitlines()
        self.assertEqual(len(chiamate), 2, chiamate)
        log = open(os.path.join(self.st, "lanci.log")).read()
        self.assertIn("kingsrow %s tentativo 2: preparazione riuscita in" % u22, log)
        self.assertIn("radice: 3 posizioni in", log)
        self.assertIn("kingsrow %s tentativo 3: radice gia' calcolata; 2 linee su 3 mosse" % u22, log)
        self.assertNotIn("kingsrow %s" % u23, log)
        lista = os.path.join(self.st, "kingsrow", kingsrow.nome(u21) + ".lista")
        self.assertTrue(os.path.exists(lista))
        for n in os.listdir(os.path.join(self.st, "parallelo")):
            self.assertTrue(os.path.exists(os.path.join(self.st, "parallelo", n, "ambiente.txt")))
        self.assertFalse(os.path.exists(os.path.join(self.st, "ARRESTO.txt")))
        self.chiudi_e_verifica()

    def test_kingsrow_che_fallisce_non_ferma(self):
        """Kingsrow fails, is too slow, or leaves a child without a score: the plain worker (lever on), one line
        in lanci.log, nothing stops; the campaign closes."""
        u21, u22 = "B:W21:B5,10", "B:W22:B5,10"
        durata = {}
        for modo, attesa, testo in (("fallisce", 20, "Kingsrow codice 3"), ("lento", 2, "Kingsrow oltre 2s"),
                                    ("manca", 20, "Kingsrow: 1 posizioni su 3 senza punteggio")):
            with self.subTest(modo=modo):
                for f in os.listdir(self.d):
                    if f not in ("grafo.txt", "candidati.txt", "s0.txt"):
                        p = os.path.join(self.d, f)
                        subprocess.run(["rm", "-rf", p])
                self.prepara({u21: ["tempo", "chiude"], u22: ["tempo", "chiude"]}, "--kr-attesa", attesa)
                t0 = time.time()
                self.giri(kr=modo)
                durata[modo] = time.time() - t0
                st = stato_di(self.st)
                for u in self.sk.uscite:
                    self.assertTrue(st.prova(u), u)
                for a in self.ambienti():
                    self.assertEqual(a["env"], {"DAMA_SATURA_RIMPIAZZO": "1", "DAMA_TT_BUCKET_GATE": "1"})
                log = open(os.path.join(self.st, "lanci.log")).read()
                for u in (u21, u22):
                    self.assertIn("kingsrow %s tentativo 2: RIPIEGO sul lavoratore semplice: %s" % (u, testo), log)
                self.assertFalse(os.path.exists(os.path.join(self.st, "ARRESTO.txt")))
                if modo == "lento":
                    # killed at kr_attesa (2 s per exit), not after the scorer's 30 s each
                    self.assertLess(durata["lento"], durata["fallisce"] + 20, durata)
                    r = subprocess.run(["pgrep", "-f", "kingsrow_finto"], stdout=subprocess.PIPE)
                    self.assertEqual(r.stdout, b"")                          # nothing of the scorer left
                self.chiudi_e_verifica()

    def test_due_livelli(self):
        """kr_livelli 2: round 1 scores the root's children, round 2 the children of the candidate X nodes under the
        first two root moves; one node per root move, the opponent's reply worst for Black (the placement of
        tools/gara/livello2.py); DAMA_GARA_LIVELLO2 given to the worker; both rounds cached: a second Kingsrow attempt
        calls Kingsrow no more."""
        u21 = "B:W21:B5,10"
        self.prepara({u21: ["tempo", "tempo", "chiude"]}, "--kr-livelli", 2, "--kr-linee", "2,2")
        self.giri()
        self.assertTrue(stato_di(self.st).prova(u21))
        pt = lambda f: sum(int(x.lstrip("K")) for x in f.split(":")[1][1:].split(",") if x) - sum(
            int(x.lstrip("K")) for x in f.split(":")[2][1:].split(",") if x)
        figli = kingsrow.figli(u21)
        lista = sorted(figli, key=lambda f: (pt(f), figli.index(f)))        # Black: lowest White score first
        atteso = []
        pos2 = []
        for m in lista[:2]:
            cand = kingsrow.candidati_livello2(m, "B")
            pos2 += [c for _, kids in cand for c in kids if c not in pos2]
            if cand:
                nodo, kids = min(cand, key=lambda x: max(-pt(c) for c in x[1]))
                atteso.append(["node %s %s" % (nodo, m)] + sorted(kids, key=lambda c: (pt(c), kids.index(c))))
        self.assertTrue(atteso)
        chiamate = [r.split() for r in open(self.krlog).read().splitlines()]
        self.assertEqual([int(c[3]) for c in chiamate], [len(figli), len(pos2)])       # two rounds, then cached
        amb = [x for x in self.ambienti() if x["radice"] == u21]
        self.assertEqual(len(amb), 3)
        for a in amb[1:]:
            self.assertEqual(a["lista"], lista)
            l2 = a["env"]["DAMA_GARA_LIVELLO2"]
            righe = [r for r in open(l2).read().splitlines() if r and not r.startswith("#")]
            self.assertEqual(righe, [r for blocco in atteso for r in blocco])
        log = open(os.path.join(self.st, "lanci.log")).read()
        self.assertIn("secondo livello: %d nodi di X" % len(atteso), log)
        self.assertIn("radice gia' calcolata; secondo livello gia' calcolato", log)
        self.chiudi_e_verifica()

    def test_fermata_durante_kingsrow_e_ripresa(self):
        """docs/CAMPAGNA.md 32: SIGTERM to the guide's process group while Kingsrow scores (a slow scorer): the scorer's
        whole group is killed at once, nothing is launched for that attempt, no ARRESTO; the restart (same command)
        computes the list again and the exit closes; VALIDO."""
        import signal
        u21 = "B:W21:B5,10"
        self.prepara({u21: ["tempo", "chiude"]}, "--kr-attesa", 120)
        esegui("esegui", self.st, "--fase", "12", "--risolutore", SOLVER, "--verificatore", VERIFY, "--gestore", GESTORE,
               "--processi", 2, "--risolutore-par", FINTO_PAR, "--core-totali", 10, "--kr-comando", FINTO_KR,
               ok=(0, 1), env=self.env())                   # stage 1 and the first (plain) attempt, not closed
        self.assertEqual(len(stato_di(self.st).parallelo[u21]), 1)
        argv = [sys.executable, "-I", "-B", os.path.join(RADICE_REPO, "campagna", "campagna.py"), "esegui", self.st,
                "--fase", "12", "--risolutore", SOLVER, "--verificatore", VERIFY, "--gestore", GESTORE, "--processi", "2",
                "--risolutore-par", FINTO_PAR, "--core-totali", "10", "--kr-comando", FINTO_KR]
        pr = subprocess.Popen(argv, env=self.env("lento"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              start_new_session=True)
        pos = os.path.join(self.st, "kingsrow", kingsrow.nome(u21) + ".radice.posizioni")
        t0 = time.time()
        while not os.path.exists(pos) and time.time() - t0 < 60:
            time.sleep(0.2)
        self.assertTrue(os.path.exists(pos))
        time.sleep(1)
        os.killpg(pr.pid, signal.SIGTERM)
        t1 = time.time()
        pr.wait(60)
        self.assertLess(time.time() - t1, 15)                # not the scorer's 30 s
        self.assertEqual(subprocess.run(["pgrep", "-f", "kingsrow_finto"], stdout=subprocess.PIPE).stdout, b"")
        log = open(os.path.join(self.st, "lanci.log")).read()
        self.assertIn("fermata durante la preparazione di Kingsrow", log)
        self.assertIn("nulla lanciato", log)
        self.assertNotIn("tentativo 2 %s" % u21, " ".join(r for r in log.splitlines() if "parallelo avvio" in r))
        self.assertFalse(os.path.exists(os.path.join(self.st, "ARRESTO.txt")))
        self.assertFalse(os.path.exists(os.path.join(self.st, "kingsrow", kingsrow.nome(u21) + ".lista")))
        self.giri(kr="ok")                                   # the restart
        self.assertTrue(stato_di(self.st).prova(u21))
        a = [x for x in self.ambienti() if x["radice"] == u21]
        self.assertEqual(a[-1]["env"]["DAMA_GARA_KR"], "2")
        self.chiudi_e_verifica()

    def test_preparazioni_insieme(self):
        """docs/CAMPAGNA.md 33: two Kingsrow preparations run at the same time, each on its own lane, while the guide
        goes on (a slow scorer, 3 s): both start before either ends; both exits close; VALIDO."""
        u21, u22 = "B:W21:B5,10", "B:W22:B5,10"
        self.prepara({u21: ["tempo", "chiude"], u22: ["tempo", "chiude"]})
        self.giri(kr="adagio")
        st = stato_di(self.st)
        self.assertTrue(st.prova(u21) and st.prova(u22))
        righe = open(os.path.join(self.st, "lanci.log")).read().splitlines()
        avvio = [i for i, r in enumerate(righe) if "preparazione delle liste avviata" in r]
        fine = [i for i, r in enumerate(righe) if "preparazione riuscita" in r]
        self.assertEqual((len(avvio), len(fine)), (2, 2))
        self.assertLess(max(avvio), min(fine))                 # overlapping, not one after the other
        self.chiudi_e_verifica()

    def test_prove_una_volta_per_lavoro(self):
        """docs/CAMPAGNA.md 32 (audit D3): with the same PBS_JOBID a later round checks only the closures it has not
        checked yet; a new job checks them all again; the summary keeps one-core and team seconds apart."""
        self.prepara({"*": ["chiude"]})
        env = self.env(PBS_JOBID="111.<login-node>")
        argv = ["esegui", self.st, "--fase", "12", "--risolutore", SOLVER, "--verificatore", VERIFY, "--gestore",
                GESTORE, "--processi", 2, "--risolutore-par", FINTO_PAR, "--core-totali", 10, "--kr-comando", FINTO_KR]
        esegui(*argv, ok=(0, 1), env=env)
        esegui(*argv, ok=(0, 1), env=env)
        righe = [r for r in open(os.path.join(self.st, "lanci.log")) if "prove:" in r]
        n = len(self.sk.uscite)
        self.assertIn("prove: 0 chiusure controllate ora", righe[-1])
        self.assertIn("%d gia' controllate da questo lavoro" % n, righe[-1])
        prima = len(righe)
        esegui(*argv, ok=(0, 1), env=self.env(PBS_JOBID="112.<login-node>"))
        righe = [r for r in open(os.path.join(self.st, "lanci.log")) if "prove:" in r]
        self.assertIn("prove: %d chiusure controllate ora" % n, righe[prima])      # a new job checks everything
        r = open(os.path.join(self.st, "riassunto.txt")).read()
        self.assertRegex(r, r"secondi_un_core [0-9]+ secondi_squadre [0-9]+ core_ore_squadre [0-9.]+")

    def test_due_nodi(self):
        """docs/CAMPAGNA.md 35: dividi into two shard states (disjoint, covering, dealt by pieces then hash), a manual
        rebalancing (cedi / ricevi of a not-started exit), both shards run on their own, the summary line, then unisci
        with --paralleli (every imported closure re-checked) and the single composition VALIDO."""
        from libcampagna import nodi
        self.prepara({"*": ["tempo", "chiude"]})
        dest = os.path.join(self.d, "nodi")
        rc, out = esegui("dividi", self.st, "--dest", dest)
        a, b = os.path.join(dest, "B_a"), os.path.join(dest, "B_b")
        ba = [r.strip() for r in open(os.path.join(a, "bersagli.txt"))]
        bb = [r.strip() for r in open(os.path.join(b, "bersagli.txt"))]
        self.assertEqual(sorted(ba + bb), sorted(self.sk.uscite))
        self.assertFalse(set(ba) & set(bb))
        ordine = nodi.ordine_divisione(self.sk)
        self.assertEqual((ba, bb), (ordine[0::2], ordine[1::2]))
        self.assertIn("parte a di 2", open(os.path.join(a, "parte.txt")).read())
        # rebalancing: one not-started exit from a to b
        ced = os.path.join(self.d, "ceduta")
        rc, out = esegui("cedi", a, "--quante", 1, "--dest", ced)
        rc, out = esegui("ricevi", b, ced)
        ba2 = [r.strip() for r in open(os.path.join(a, "bersagli.txt"))]
        bb2 = [r.strip() for r in open(os.path.join(b, "bersagli.txt"))]
        self.assertEqual((len(ba2), len(bb2)), (len(ba) - 1, len(bb) + 1))
        self.assertEqual(sorted(ba2 + bb2), sorted(self.sk.uscite))
        esegui("dividi", a, "--dest", os.path.join(self.d, "di_nuovo"), ok=(1,))      # a shard is not divided again
        for st in (a, b):
            self.st = st
            self.giri()
            r = open(os.path.join(st, "riassunto.txt")).read()
            n = len([x for x in open(os.path.join(st, "bersagli.txt")) if x.strip()])
            self.assertIn("quadro non_iniziate 0 in_corso 0 chiuse %d aperte 0" % n, r)
            self.assertIn("parte ", r)
        # the final import into a, every closure re-checked, 4 verifiers at a time; then the single composition
        rc, out = esegui("unisci", a, os.path.join(b, "registro.log"), "--pozzo", os.path.join(b, "certificati"),
                         "--verificatore", VERIFY, "--paralleli", 4)
        self.assertIn("controlli dell'importazione: %d chiusure" % len(bb2), out)
        st = stato_di(a)
        self.assertTrue(all(st.prova(u) for u in self.sk.uscite))
        self.assertEqual(sum(1 for v in st.verifiche.values() if v[0] == "VALIDO"), len(self.sk.uscite))
        self.st = a
        self.chiudi_e_verifica()

    def test_profondita_per_taglia(self):
        """docs/CAMPAGNA.md 38: kr_livelli per attempt size.  "-,1" with kr_tentativo 1: attempt 1 (size 1) plain, attempt
        2 (size 2) root only, and the second-level round never computed.  "1,2": attempt 1 root only (one Kingsrow call,
        the root's children), attempt 2 at depth 2 (one more call: only the level-2 positions; the root list is reused)."""
        u21 = "B:W21:B5,10"
        self.prepara({u21: ["tempo", "chiude"]}, "--kr-tentativo", 1, "--kr-livelli=-,1")
        self.giri()
        self.assertTrue(stato_di(self.st).prova(u21))
        a = [x["env"] for x in self.ambienti() if x["radice"] == u21]
        self.assertEqual(a[0], {"DAMA_SATURA_RIMPIAZZO": "1", "DAMA_TT_BUCKET_GATE": "1"})
        self.assertEqual(a[1]["DAMA_GARA_KR"], "2")
        self.assertNotIn("DAMA_GARA_LIVELLO2", a[1])
        chiamate = [r.split() for r in open(self.krlog).read().splitlines()]
        self.assertEqual([int(c[3]) for c in chiamate], [len(kingsrow.figli(u21))])
        self.assertFalse([f for f in os.listdir(os.path.join(self.st, "kingsrow")) if "livello2" in f])
        self.chiudi_e_verifica()

        for f in os.listdir(self.d):
            if f not in ("grafo.txt", "candidati.txt", "s0.txt"):
                subprocess.run(["rm", "-rf", os.path.join(self.d, f)])
        self.prepara({u21: ["tempo", "chiude"]}, "--kr-tentativo", 1, "--kr-livelli", "1,2")
        self.giri()
        a = [x["env"] for x in self.ambienti() if x["radice"] == u21]
        self.assertNotIn("DAMA_GARA_LIVELLO2", a[0])
        self.assertIn("DAMA_GARA_LIVELLO2", a[1])
        chiamate = [r.split() for r in open(self.krlog).read().splitlines()]
        radice = [c for c in chiamate if c[2].endswith(".radice.posizioni")]
        secondo = [c for c in chiamate if c[2].endswith(".livello2.posizioni")]
        self.assertEqual(len(radice), len(self.sk.uscite))                      # every exit's attempt 1: root only
        self.assertEqual(len(secondo), 1)                                        # only u21's attempt 2, depth 2
        self.assertIn(kingsrow.nome(u21), secondo[0][2])
        self.assertEqual(len(chiamate), len(radice) + 1)                         # u21's root list reused
        self.chiudi_e_verifica()
        esegui("configura", self.st, "--imposta", "kr_livelli=-,1,3", ok=(1,))    # a depth the worker does not have

    def test_salta(self):
        """docs/CAMPAGNA.md 41: kr_salta per size.  Three sizes, depth 2, kr_salta 0,0,1: attempt 2 (size 2) as before
        (<id>.lista, <id>.livello2-n2); attempt 3 (size 3) skips Kingsrow's first root move: its list is <id>.lista-s1
        (Kingsrow's 2nd and 3rd moves first, the 1st at the end), its level-2 file <id>.livello2-n2-s1 has its nodes under
        those two moves, prepared in the background; one root round only, the earlier files untouched."""
        u21 = "B:W21:B5,10"
        self.prepara({u21: ["tempo", "tempo", "chiude"]}, "--core2p", "4,4,4", "--tabella2p", "16,32,32", "--secondi2p",
                     "30,60,60", "--archivio2p", "64,128,128", "--picco2p-gb", "30,31,31", "--soglie", "0.02,0.1,0.1",
                     "--ripetizioni", "1,1,1", "--kr-livelli", 2, "--kr-linee", "2,2", "--kr-salta", "0,0,1")
        self.giri()
        self.assertTrue(stato_di(self.st).prova(u21))
        pt = lambda f: sum(int(x.lstrip("K")) for x in f.split(":")[1][1:].split(",") if x) - sum(
            int(x.lstrip("K")) for x in f.split(":")[2][1:].split(",") if x)
        figli = kingsrow.figli(u21)
        self.assertEqual(len(figli), 3)
        lista = sorted(figli, key=lambda f: (pt(f), figli.index(f)))        # Black: lowest White score first
        derivata = lista[1:] + lista[:1]

        def livello2(mosse):
            atteso, pos2 = [], []
            for m in mosse:
                cand = kingsrow.candidati_livello2(m, "B")
                pos2 += [c for _, kids in cand for c in kids if c not in pos2]
                if cand:
                    nodo, kids = min(cand, key=lambda x: max(-pt(c) for c in x[1]))
                    atteso.append(["node %s %s" % (nodo, m)] + sorted(kids, key=lambda c: (pt(c), kids.index(c))))
            return [r for b in atteso for r in b], len(pos2)
        l2, n2 = livello2(lista[:2])
        l2s, n2s = livello2(derivata[:2])
        self.assertTrue(l2s and [r.split()[2] for r in l2s if r.startswith("node ")] == derivata[:2], l2s)
        chiamate = [r.split() for r in open(self.krlog).read().splitlines()]
        self.assertEqual([(os.path.basename(c[2]).split(".", 1)[1], int(c[3])) for c in chiamate],
                         [("radice.posizioni", 3), ("livello2.posizioni", n2), ("livello2-s1.posizioni", n2s)])
        base = os.path.join(self.st, "kingsrow", kingsrow.nome(u21))
        leggi = lambda p: [r for r in open(p).read().splitlines() if r and not r.startswith("#")]
        self.assertEqual(leggi(base + ".lista"), lista)                       # the earlier files as attempt 2 left them
        self.assertEqual(leggi(base + ".livello2-n2"), l2)
        amb = [x for x in self.ambienti() if x["radice"] == u21]
        self.assertEqual(len(amb), 3)
        self.assertNotIn("DAMA_GARA_ELENCO", amb[0]["env"])
        e2, e3 = amb[1]["env"], amb[2]["env"]
        self.assertEqual((e2["DAMA_GARA_ELENCO"], e2["DAMA_GARA_LIVELLO2"]), (base + ".lista", base + ".livello2-n2"))
        self.assertEqual(amb[1]["lista"], lista)
        self.assertEqual((e3["DAMA_GARA_ELENCO"], e3["DAMA_GARA_LIVELLO2"]), (base + ".lista-s1", base + ".livello2-n2-s1"))
        self.assertEqual(e3["DAMA_GARA_KR"], "2")
        self.assertEqual(amb[2]["lista"], derivata)
        self.assertEqual(leggi(e3["DAMA_GARA_LIVELLO2"]), l2s)
        log = open(os.path.join(self.st, "lanci.log")).read()
        self.assertIn("kingsrow %s tentativo 3: preparazione delle liste avviata" % u21, log)
        self.assertIn("kingsrow %s tentativo 3: radice gia' calcolata; secondo livello gia' calcolato; 2 linee su 3 mosse; "
                      "salto 1 (chiesto 1); prime %s %s; profondita' 2" % (u21, derivata[0], derivata[1]), log)
        self.assertIn("kingsrow %s tentativo 2: radice gia' calcolata; secondo livello gia' calcolato; 2 linee su 3 mosse; "
                      "prime %s %s; profondita' 2" % (u21, lista[0], lista[1]), log)
        self.chiudi_e_verifica()
        for v in ("-1", "a", "1,1", "1.5"):                                  # one integer >= 0 per size (or one for all)
            esegui("configura", self.st, "--imposta", "kr_salta=" + v, ok=(1,))
        esegui("configura", self.st, "--imposta", "kr_salta=2")
        self.assertEqual(config.leggi(self.st)["kr_salta"], "2")

    def test_salta_config_vecchia(self):
        """docs/CAMPAGNA.md 41: a CONFIG written before kr_salta (no key) runs as before; `configura` adds the key."""
        u21 = "B:W21:B5,10"
        self.prepara({u21: ["tempo", "chiude"]})
        p = os.path.join(self.st, "CONFIG.json")
        cfg = json.load(open(p))
        del cfg["kr_salta"]
        open(p, "wb").write(config.testo(cfg))
        self.giri()
        self.assertTrue(stato_di(self.st).prova(u21))
        e = [x["env"] for x in self.ambienti() if x["radice"] == u21][-1]
        self.assertTrue(e["DAMA_GARA_ELENCO"].endswith(kingsrow.nome(u21) + ".lista"))
        self.assertNotIn("salto", open(os.path.join(self.st, "lanci.log")).read())
        esegui("configura", self.st, "--imposta", "kr_salta=1,x", ok=(1,))
        rc, out = esegui("configura", self.st, "--imposta", "kr_salta=0,1")
        self.assertIn("kr_salta: (assente) -> 0,1", out)
        self.assertEqual(config.leggi(self.st)["kr_salta"], "0,1")
        self.chiudi_e_verifica()

    def test_traccia(self):
        """docs/CAMPAGNA.md 42: kr_traccia 0,1 and kr_traccia_passo 5: attempt 1 (plain, size 1) without a trace (an
        inherited DAMA_GARA_TRACCIA does not reach it); attempt 2 (Kingsrow, size 2) gets DAMA_GARA_TRACCIA inside its own
        folder (u/traccia_gara.tsv, the file is there after the collection) and DAMA_GARA_PASSO 5; lanci.log says so.
        The default CONFIG (test_radice_avversaria_leva_e_kingsrow) sets neither."""
        u21 = "B:W21:B5,10"
        self.prepara({u21: ["tempo", "chiude"]}, "--kr-traccia", "0,1", "--kr-traccia-passo", 5)
        env = self.env(DAMA_GARA_TRACCIA=os.path.join(self.d, "ereditata.tsv"), DAMA_GARA_PASSO="1")
        for _ in range(6):
            prima = open(os.path.join(self.st, "registro.log")).read()
            esegui("esegui", self.st, "--fase", "12", "--risolutore", SOLVER, "--verificatore", VERIFY, "--gestore", GESTORE,
                   "--processi", 2, "--risolutore-par", FINTO_PAR, "--core-totali", 10, "--kr-comando", FINTO_KR,
                   ok=(0, 1), env=env)
            esegui("soglia", self.st, "--comando-mosse", "false", "--comando-forza", "false")
            if open(os.path.join(self.st, "registro.log")).read() == prima:
                break
        self.assertTrue(stato_di(self.st).prova(u21))
        amb = [x["env"] for x in self.ambienti() if x["radice"] == u21]
        self.assertEqual(len(amb), 2)
        self.assertNotIn("DAMA_GARA_TRACCIA", amb[0])
        self.assertNotIn("DAMA_GARA_PASSO", amb[0])
        from libcampagna import parallelo
        cfg = config.leggi(self.st)
        d = os.path.join(self.st, "parallelo", parallelo.nome_cartella(cfg, u21, 2))
        self.assertEqual((amb[1]["DAMA_GARA_TRACCIA"], amb[1]["DAMA_GARA_PASSO"], amb[1]["DAMA_GARA_KR"]),
                         (os.path.join(d, "u", "traccia_gara.tsv"), "5", "2"))
        self.assertEqual(open(os.path.join(d, "u", "traccia_gara.tsv")).read(), "# trace of the fake worker, step 5\n")
        self.assertFalse(os.path.exists(os.path.join(self.d, "ereditata.tsv")))
        self.assertIn("profondita' 1; traccia ogni 5 s", open(os.path.join(self.st, "lanci.log")).read())
        self.chiudi_e_verifica()
        for v in ("2", "a", "0,1,1", "", "-"):                              # 0|1 per size (or one for all)
            esegui("configura", self.st, "--imposta", "kr_traccia=" + v, ok=(1,))
        for v in ("0", "-1", "0.05", "nan"):
            esegui("configura", self.st, "--imposta", "kr_traccia_passo=" + v, ok=(1,))
        esegui("configura", self.st, "--imposta", "kr_traccia=1", "--imposta", "kr_traccia_passo=10")
        cfg = config.leggi(self.st)
        self.assertEqual((cfg["kr_traccia"], cfg["kr_traccia_passo"]), ("1", 10.0))

    def test_traccia_config_vecchia(self):
        """docs/CAMPAGNA.md 42: a CONFIG written before kr_traccia (no keys) runs as before (no trace); `configura` adds
        both keys."""
        u21 = "B:W21:B5,10"
        self.prepara({u21: ["tempo", "chiude"]})
        p = os.path.join(self.st, "CONFIG.json")
        cfg = json.load(open(p))
        del cfg["kr_traccia"], cfg["kr_traccia_passo"]
        open(p, "wb").write(config.testo(cfg))
        self.giri()
        self.assertTrue(stato_di(self.st).prova(u21))
        for a in self.ambienti():
            self.assertNotIn("DAMA_GARA_TRACCIA", a["env"])
        self.assertNotIn("traccia", open(os.path.join(self.st, "lanci.log")).read())
        rc, out = esegui("configura", self.st, "--imposta", "kr_traccia=0,1")
        self.assertIn("kr_traccia: (assente) -> 0,1", out)
        self.assertIn("kr_traccia_passo: (assente) -> 10.0", out)
        self.chiudi_e_verifica()

    def test_senza_comando_e_kr_spento(self):
        """No --kr-comando: Kingsrow attempts fall back (logged); kr_tentativo 0 and rimpiazzo2p 0: nothing set."""
        u21 = "B:W21:B5,10"
        self.prepara({u21: ["tempo", "chiude"]})
        self.giri(comando=None)
        self.assertIn("RIPIEGO sul lavoratore semplice: nessun comando di Kingsrow", open(os.path.join(self.st, "lanci.log")).read())
        esegui("configura", self.st, "--imposta", "rimpiazzo2p=0", "--imposta", "kr_tentativo=0")
        cfg = config.leggi(self.st)
        self.assertEqual((cfg["rimpiazzo2p"], cfg["kr_tentativo"]), (0, 0))
        self.chiudi_e_verifica()


class Gemelli(unittest.TestCase):
    def test_gemelli(self):
        """docs/CAMPAGNA.md 34: a lane plus its hyperthread twins (cpu04-like numbering: core i of socket s = CPU 2i+s,
        its twin 56 + 2i + s), and twice the threads only when gemelli2p is 1 and the topology is known."""
        from libcampagna import affinita, parallelo
        topo = {}
        for so in (0, 1):
            for core in range(28):
                topo[2 * core + so] = (so, core)
                topo[56 + 2 * core + so] = (so, core)
        self.assertEqual(affinita.gemelli([0, 2, 4], topo), [0, 2, 4, 56, 58, 60])

        class C:
            pass
        for g, topologia, atteso in ((0, topo, "13"), (1, topo, "26"), (1, None, "13")):
            c = C()
            c.cfg = dict(config.PREDEFINITI, obiettivo="B", core2p="13", tabella2p="1024", secondi2p="60",
                         picco2p_gb="10", archivio2p="1024", gemelli2p=g)
            c.topo, c.cartella, c.st = topologia, "/tmp", None
            c.istanza_argv = lambda u: ["--fen", u]
            c.p = lambda *x: os.path.join("/tmp", *x)
            s = parallelo.Stadio.__new__(parallelo.Stadio)
            s.c, s.exe, s.indice_db, s.corsie = c, "x", None, ([] if topologia else None)
            a = s.argv_par("B:W21:B5,10", 1, 60, 1)
            self.assertEqual(a[a.index("--threads") + 1], atteso, g)


class Ambiente(unittest.TestCase):
    """kingsrow.ambiente on its own: the cases that never ask Kingsrow."""

    class Camp:
        def __init__(self, d, **k):
            self.cfg = dict(config.PREDEFINITI, obiettivo="B", istanza="dama", rimpiazzo2p=1, cancello2p=1, kr_tentativo=2)
            self.cfg.update(k)
            self.cartella = d
            self.kr_comando = FINTO_KR

    def setUp(self):
        import tempfile
        self.d = tempfile.mkdtemp(prefix="kr_")

    def test_casi(self):
        c = self.Camp(self.d)
        env, nota = kingsrow.ambiente(c, "B:W21:B5,10", 1, 13)
        self.assertEqual((env, nota), ({"DAMA_SATURA_RIMPIAZZO": "1", "DAMA_TT_BUCKET_GATE": "1"}, None))           # first attempt: never Kingsrow
        env, nota = kingsrow.ambiente(c, "W:W21:B5,10", 2, 13)
        self.assertIn("muove l'avversario", nota)
        self.assertNotIn("DAMA_GARA_KR", env)
        env, nota = kingsrow.ambiente(c, "B:W5:B1", 2, 13)
        self.assertIn("1 mossa alla radice", nota)
        self.assertNotIn("DAMA_GARA_KR", env)
        env, nota = kingsrow.ambiente(c, "B:W21:B5,10", 2, 3)
        self.assertIn("squadra di 3 core", nota)
        os.environ["DAMA_KR_FINTO"] = "ok"
        c5 = self.Camp(self.d, kr_linee="5")
        env, nota = kingsrow.ambiente(c5, "B:W21:B5,10", 2, 13)
        self.assertEqual(env["DAMA_GARA_KR"], "3")                                        # fewer moves than lines
        self.assertIn("meno mosse delle linee chieste: 5", nota)
        c0 = self.Camp(self.d, kr_tentativo=0, rimpiazzo2p=0, cancello2p=0)
        self.assertEqual(kingsrow.ambiente(c0, "B:W21:B5,10", 5, 13), ({}, None))

    def test_salto(self):
        """docs/CAMPAGNA.md 41: kr_salta 0,2 at depth 2 on a root of 3 moves.  Size 1: the plain files.  Size 2: the skip
        reduced to 1 (two lines kept), prepared in the background (da_preparare / prepara look for the skip's level-2
        file), no new root round, the size-1 files untouched.  5 lines on 3 moves: no skip at all.  Validation."""
        u = "B:W21:B5,10"
        log = os.path.join(self.d, "kr.log")
        os.environ.update(DAMA_KR_FINTO="ok", DAMA_KR_FINTO_LOG=log)
        try:
            base = os.path.join(self.d, "kingsrow", kingsrow.nome(u))
            c = self.Camp(self.d, kr_livelli="2", kr_linee="2,2", kr_salta="0,2")
            self.assertTrue(kingsrow.da_preparare(c, u, 2, 13, 1))
            env, nota = kingsrow.ambiente(c, u, 2, 13, j=1)
            self.assertEqual((env["DAMA_GARA_ELENCO"], env["DAMA_GARA_LIVELLO2"]), (base + ".lista", base + ".livello2-n2"))
            self.assertNotIn("salto", nota)
            self.assertFalse(kingsrow.da_preparare(c, u, 2, 13, 1))
            prima = {f: (open(base + f, "rb").read(), os.stat(base + f).st_mtime_ns) for f in (".lista", ".livello2-n2")}
            lista = [r for r in open(base + ".lista").read().splitlines() if r and not r.startswith("#")]
            self.assertTrue(kingsrow.da_preparare(c, u, 2, 13, 2))
            ok, perche = kingsrow.prepara(c, u, None, 2)
            self.assertTrue(ok, perche)
            self.assertIn("radice gia' calcolata", perche)
            self.assertFalse(kingsrow.da_preparare(c, u, 2, 13, 2))
            env, nota = kingsrow.ambiente(c, u, 2, 13, calcola=False, j=2)
            self.assertEqual((env["DAMA_GARA_ELENCO"], env["DAMA_GARA_LIVELLO2"], env["DAMA_GARA_KR"]),
                             (base + ".lista-s1", base + ".livello2-n2-s1", "2"))
            self.assertEqual([r for r in open(env["DAMA_GARA_ELENCO"]).read().splitlines() if not r.startswith("#")],
                             lista[1:] + lista[:1])
            nodi = [r.split()[2] for r in open(env["DAMA_GARA_LIVELLO2"]) if r.startswith("node ")]
            self.assertEqual(nodi, lista[1:3])
            self.assertIn("2 linee su 3 mosse; salto 1 (chiesto 2, ridotto: 3 mosse per 2 linee); prime %s %s" % (
                lista[1], lista[2]), nota)
            self.assertEqual(prima, {f: (open(base + f, "rb").read(), os.stat(base + f).st_mtime_ns) for f in prima})
            chiamate = [os.path.basename(r.split()[2]) for r in open(log).read().splitlines()]
            self.assertEqual([x.split(".", 1)[1] for x in chiamate],
                             ["radice.posizioni", "livello2.posizioni", "livello2-s1.posizioni"])
            c5 = self.Camp(self.d, kr_linee="5", kr_salta="1")
            env, nota = kingsrow.ambiente(c5, u, 2, 13)
            self.assertEqual((env["DAMA_GARA_ELENCO"], env["DAMA_GARA_KR"]), (base + ".lista", "3"))
            self.assertIn("salto 0 (chiesto 1, ridotto: 3 mosse per 5 linee); prime %s" % " ".join(lista), nota)
        finally:
            os.environ.pop("DAMA_KR_FINTO_LOG", None)
        cfg = dict(config.PREDEFINITI, obiettivo="B")                       # core2p: two sizes
        for v in ("0", "3", "0,1", " 1 , 0 "):
            config.controlla(dict(cfg, kr_salta=v))
        old = dict(cfg)
        del old["kr_salta"]
        config.controlla(old)                                                 # a CONFIG written before the key
        for v in ("-1", "a", "1.5", "", "-", "0,1,1"):
            with self.assertRaises(ValueError, msg=v):
                config.controlla(dict(cfg, kr_salta=v))

    def test_traccia(self):
        """docs/CAMPAGNA.md 42: kr_traccia per size; the trace only for an attempt that runs with Kingsrow and is given its
        output folder; the plain worker (first attempt, Kingsrow off at that size, a fallback) never gets it."""
        u = "B:W21:B5,10"
        os.environ["DAMA_KR_FINTO"] = "ok"
        uscita = os.path.join(self.d, "parallelo", "x-t2", "u")
        c = self.Camp(self.d, kr_traccia="0,1", kr_traccia_passo=2.5)
        env, nota = kingsrow.ambiente(c, u, 2, 13, j=1, uscita=uscita)
        self.assertNotIn("DAMA_GARA_TRACCIA", env)
        self.assertNotIn("traccia", nota)
        env, nota = kingsrow.ambiente(c, u, 2, 13, j=2, uscita=uscita)
        self.assertEqual((env["DAMA_GARA_TRACCIA"], env["DAMA_GARA_PASSO"]), (os.path.join(uscita, "traccia_gara.tsv"), "2.5"))
        self.assertTrue(nota.endswith("; traccia ogni 2.5 s"), nota)
        env, nota = kingsrow.ambiente(c, u, 2, 13, j=2)                       # no folder given: no trace
        self.assertNotIn("DAMA_GARA_TRACCIA", env)
        env, _ = kingsrow.ambiente(c, u, 1, 13, j=2, uscita=uscita)           # attempt 1: never Kingsrow, never a trace
        self.assertEqual(env, {"DAMA_SATURA_RIMPIAZZO": "1", "DAMA_TT_BUCKET_GATE": "1"})
        c1 = self.Camp(self.d, kr_traccia="1", kr_livelli="-,1")
        env, _ = kingsrow.ambiente(c1, u, 2, 13, j=1, uscita=uscita)          # no Kingsrow at size 1: no trace
        self.assertNotIn("DAMA_GARA_TRACCIA", env)
        env, nota = kingsrow.ambiente(self.Camp(self.d, kr_traccia="1"), u, 2, 3, j=1, uscita=uscita)
        self.assertNotIn("DAMA_GARA_TRACCIA", env)                            # fallback (3 cores): no trace
        env, _ = kingsrow.ambiente(self.Camp(self.d), u, 2, 13, j=2, uscita=uscita)
        self.assertNotIn("DAMA_GARA_TRACCIA", env)                            # default: off
        self.assertEqual([kingsrow.traccia(c.cfg, j) for j in (1, 2, 5)], [False, True, True])
        cfg = dict(config.PREDEFINITI, obiettivo="B")                       # core2p: two sizes
        for v in ("0", "1", "0,1", " 1 , 0 "):
            config.controlla(dict(cfg, kr_traccia=v))
        old = dict(cfg)
        del old["kr_traccia"], old["kr_traccia_passo"]
        config.controlla(old)                                                 # a CONFIG written before the keys
        for v in ("2", "a", "", "-", "0,1,1", "1.0"):
            with self.assertRaises(ValueError, msg=v):
                config.controlla(dict(cfg, kr_traccia=v))
        for v in (0, 0.05, -1, float("nan")):
            with self.assertRaises(ValueError, msg=v):
                config.controlla(dict(cfg, kr_traccia_passo=v))
        config.controlla(dict(cfg, kr_traccia_passo=0.1))


if __name__ == "__main__":
    unittest.main()
