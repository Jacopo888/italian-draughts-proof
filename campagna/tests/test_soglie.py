#!/usr/bin/env python3
"""docs/CAMPAGNA.md 28: the order "soglie" of the threshold fallback (decision of 19 November), the return to
an earlier skeleton, the explicit CONFIG change and move change, the data kept for the attempts that do not
close.  Fake parallel worker (the real serial worker inside for the closures), real checker.  No database."""
import json
import os
import signal
import subprocess
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from test_campagna import Base, esegui, stato_di, sottogioco_profondo, VERIFY, SOLVER, GESTORE, CAMPAGNA, RICOSTRUTTORE  # noqa: E402
from libcampagna import config, registro, scheletro as SK, soglia as SO  # noqa: E402

NL = chr(10)
FINTO_PAR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lavoratore_par_finto.py")
S = "0.02,0.04,0.06"                 # 1.2 s, 2.4 s, 3.6 s of --max-secondi (1, 2, 3)


class Soglie(Base):
    def prepara(self, piano, padri=None, extra=(), ordine="soglie"):
        """X node b (two moves: c, d) under r -> a; the exits h0 h1 h2 are SIBLINGS under c; k0 under d.
        `padri`: one X parent per exit instead (b0 b1 b2)."""
        g = ["GRAFO 1", "nodo r W -> a", "nodo a B -> b", "nodo b W -> c d", "nodo c B -> h0 h1 h2", "nodo d B -> k0"]
        for e in ("h0", "h1", "h2", "k0"):
            g += sottogioco_profondo(e)
        g.append("fine")
        open(self.grafo, "w").write(NL.join(g) + NL)
        self.sk1 = os.path.join(self.d, "s1.txt")
        for f, m in ((self.sk0, "c"), (self.sk1, "d")):
            sk = SK.Scheletro("astratta", "W", "r", "prova")
            sk.x["r"] = "a"
            sk.y["a"] = ["b"]
            sk.x["b"] = m
            sk.y[m] = ["h0", "h1", "h2"] if m == "c" else ["k0"]
            for u in sk.y[m]:
                sk.uscite[u] = dict(tipo="A", pezzi=None)
            SK.scrivi(f, sk)
        self.piano = os.path.join(self.d, "piano.json")
        json.dump(piano, open(self.piano, "w"))
        o = ("--ordine-ripiego", ordine, "--soglie", S) if ordine == "soglie" else ("--ordine-ripiego", "mosse")
        self.crea("--budget1", 20, "--stadio2", "parallelo", "--core2p", "2,2,2", "--tabella2p", "16,32,48",
                  "--secondi2p", "30,60,90", "--archivio2p", "64,128,192", "--picco2p-gb", "30,31,32",
                  "--memoria2p-gb", 190, "--opzioni2p", "--max-espansioni 1000000", "--ripiego", "soglia",
                  "--soglia0", 0.02, "--minuti-fermo2", 0, *o, *extra)

    def env(self, **k):
        return dict(os.environ, DAMA_PAR_FINTO=self.piano, DAMA_PAR_VERO=SOLVER, DAMA_PAR_CODA="0",
                    **{a: str(b) for a, b in k.items()})

    def esegui_par(self, *extra, ok=(0, 1), **k):
        return esegui("esegui", self.st, "--fase", "12", "--risolutore", SOLVER, "--verificatore", VERIFY,
                      "--gestore", GESTORE, "--processi", 2, "--risolutore-par", FINTO_PAR, "--core-totali", 5,
                      *extra, ok=ok, env=self.env(**k))

    def soglia(self):
        rf = "%s -I -B %s %s" % (sys.executable, RICOSTRUTTORE, self.cand)
        return esegui("soglia", self.st, "--comando-mosse", rf + " --mosse {nodo} --uscita {uscita}",
                      "--comando-forza", rf + " --scelte {scelte} --forzate {forzate} --vietate {vietate} "
                      "--dimostrate {dimostrate} --uscita {uscita}")

    def giri(self, n=5, **k):
        """Campaign rounds as campagna_bianco.sh: esegui, then the planner, until the ledger stops changing."""
        for _ in range(n):
            prima = len(registro.Registro(self.st).rileggi())
            self.esegui_par(**k)
            self.soglia()
            if len(registro.Registro(self.st).rileggi()) == prima:
                return
        self.fail("il registro non si ferma")

    def avvii(self):
        out = []
        for r in open(self.piano + ".log"):
            t = r.split()
            if t[1] == "avvio":
                out.append((t[0], int(t[3])))           # exit, --max-secondi
        return out

    # ------------------------------------------------------------------------------------------------

    def test_soglie_crescenti_sorelle_non_bloccate(self):
        """h0 fails at the 1st threshold and closes at the 2nd; h1 fails at all three and stays open beyond
        the last; h2 closes at once.  Siblings are not blocked, no record, no move change, the skeleton stays
        gen 1; the size of each attempt is its threshold's; aperte.tsv and the compressed parallel.tsv stay."""
        self.prepara({"h0": ["tempo", "chiude"], "h1": ["tempo", "tempo", "tempo"], "h2": ["chiude"]})
        self.giri()
        st = stato_di(self.st)
        self.assertEqual(st.gen, 1)
        self.assertEqual((st.mosse, st.prove), ({}, {}))
        self.assertEqual(st.stato("h0"), "risolta_parallelo")
        self.assertEqual(st.stato("h2"), "risolta_parallelo")
        self.assertFalse(st.prova("h1"))
        self.assertEqual([c[1] for c in st.corse2["h0"]], [0.02])
        self.assertEqual([c[1] for c in st.corse2["h1"]], [0.02, 0.04, 0.06])
        cfg = json.load(open(os.path.join(self.st, "CONFIG.json")))
        self.assertEqual(SO.oltre_soglia(["h0", "h1", "h2"], st, cfg), ["h1"])
        # thresholds as time caps, cheapest first: every exit at 1 s before any at 2 s
        av = self.avvii()
        self.assertEqual(sorted(av[:3]), [("h0", 1), ("h1", 1), ("h2", 1)])
        self.assertEqual(sorted(av[3:5]), [("h0", 2), ("h1", 2)])
        self.assertEqual(av[5:], [("h1", 3)])
        # sizes: i-th threshold -> i-th size (taglia.txt and the lanci.log line)
        log = open(os.path.join(self.st, "lanci.log")).read()
        for u, sec, j in (("h0", 1, 1), ("h0", 2, 2), ("h1", 3, 3)):
            self.assertTrue(any((" %s " % u) in r and ("tetto %ds" % sec) in r and r.endswith("taglia %d" % j)
                                for r in log.splitlines() if "parallelo avvio" in r), (u, sec, j))
        tag = [open(os.path.join(self.st, "parallelo", n, "taglia.txt")).read().split()
               for n in os.listdir(os.path.join(self.st, "parallelo"))]
        self.assertEqual(sorted(t[5] for t in tag), sorted(["16", "16", "16", "32", "32", "48"]))
        # aperte.tsv: the 4 attempts that did not close, with their threshold and reason
        rows = [r.rstrip(NL).split("\t") for r in open(os.path.join(self.st, "aperte.tsv"))][1:]
        self.assertEqual(sorted((r[0], r[1], r[4]) for r in rows),
                         [("h0", "chiusa", "0.02"), ("h1", "oltre_soglia", "0.02"), ("h1", "oltre_soglia", "0.04"),
                          ("h1", "oltre_soglia", "0.06")])
        self.assertTrue(all(r[10] == "IGNOTO" and r[11] == "tempo" for r in rows), rows)
        # every collected folder kept, parallel.tsv compressed (none left raw); the package hash names it
        base = os.path.join(self.st, "parallelo")
        for n in os.listdir(base):
            fs = os.listdir(os.path.join(base, n, "u"))
            self.assertNotIn("parallel.tsv", fs, n)
            self.assertTrue({"parallel.tsv.zst", "parallel.tsv.gz"} & set(fs), (n, fs))
            self.assertIn("u/parallel.tsv ", open(os.path.join(base, n, "pacchetto.txt")).read())
            self.assertIn("statistiche.txt", fs)
        # the report: h1 open beyond the last threshold; no composition while it is open
        rc, out = esegui("stato", self.st, "--aperte")
        self.assertIn("h1 OLTRE SOGLIA", out)
        self.assertIn("oltre_soglia 1", open(os.path.join(self.st, "riassunto.txt")).read())
        self.componi(ok=(1,))

    def test_ventaglio_vuoto_non_riuscito(self):
        """docs/CAMPAGNA.md 28 (gen 2 of the White campaign): a record whose node left the skeleton has an
        EMPTY fan; the old order took it as a success.  Now nothing is decided there."""
        st = registro.Stato([["MOSSE", "p", "2", "m0;m1"], ["PROVA", "p", "0", "1", "15"]])
        cfg = dict(config.PREDEFINITI, ordine_ripiego="mosse")
        self.assertEqual(SO.esito_prova(None, st, cfg, "p", fan=[]), (None, None))

    def test_ritorno_allo_scheletro_di_gen1(self):
        """Old order first (as the White campaign): h0 fails at the 1st threshold, the record at b changes the
        move to d (gen 2), k0 closes there.  Then CONFIG changed explicitly to the order soglie and `ritorna`
        to gen 1: dry run leaves the ledger untouched; the real one voids the record, reinstalls gen 1 as
        gen 3; h1 h2 stay proved, h0 goes on at the 2nd threshold with the 2nd size and closes; k0's
        certificate stays in the pool unused; the single certificate is VALIDO."""
        self.prepara({"h0": ["tempo", "chiude"], "h1": ["chiude"], "h2": ["chiude"], "k0": ["chiude"]}, ordine="mosse")
        open(self.cand, "w").write(NL.join(["CANDIDATI 1", "istanza astratta", "obiettivo W", "radice r", "x r a",
                                            "y a b", "x b c d", "y c h0 h1 h2", "y d k0", "u h0 1", "u h1 1", "u h2 1",
                                            "u k0 5", "fine"]) + NL)
        self.esegui_par()
        self.soglia()                                          # old order: b gets d (gen 2)
        st = stato_di(self.st)
        self.assertEqual((st.gen, SK.leggi(os.path.join(self.st, "scheletri", st.scheletro + ".txt")).x["b"]), (2, "d"))
        self.esegui_par()
        st = stato_di(self.st)
        self.assertEqual(st.stato("k0"), "risolta_parallelo")
        gen1 = [t[1] for t in registro.Registro(self.st).rileggi() if t[0] == "SCHELETRO"][0]
        # explicit CONFIG change, recorded; a CONFIG changed by hand afterwards is refused by esegui
        rc, out = esegui("configura", self.st, "--imposta", "ordine_ripiego=soglie", "--imposta", "soglie=" + S,
                         "--imposta", "tabella2p=16,33,48")
        self.assertIn("ordine_ripiego: mosse -> soglie", out)
        st = stato_di(self.st)
        self.assertEqual(len(st.configurazioni), 1)
        self.assertTrue(os.path.exists(os.path.join(self.st, "config_storia", st.configurazioni[0][1] + ".json")))
        # dry run on a copy: the ledger of the state does not change
        prima = open(os.path.join(self.st, "registro.log")).read()
        rc, out = esegui("ritorna", self.st, "--scheletro", gen1, "--secco")
        self.assertEqual(open(os.path.join(self.st, "registro.log")).read(), prima)
        # under the old order h1 and h2 never ran (their unit, b, failed with h0)
        self.assertIn("uscite 3: certificate 0", out)
        self.assertIn("a 0.02 min 2, a 0.04 min 1", out)
        rc, out2 = esegui("ritorna", self.st, "--scheletro", gen1)
        st = stato_di(self.st)
        self.assertEqual((st.gen, st.scheletro, st.prove, st.annullate), (3, gen1, {}, ["b"]))
        self.assertEqual(SO.forzate(st), {})
        cfg = json.load(open(os.path.join(self.st, "CONFIG.json")))
        self.assertEqual(SO.da_lavorare_soglie(["h0", "h1", "h2"], st, cfg), [("h1", 0.02), ("h2", 0.02), ("h0", 0.04)])
        self.giri()
        st = stato_di(self.st)
        for u in ("h0", "h1", "h2", "k0"):
            self.assertEqual(st.stato(u), "risolta_parallelo", u)
        self.assertEqual([c[1] for c in st.corse2["h0"]], [0.02])
        self.assertEqual(self.avvii().count(("h0", 2)), 1)
        d = [n for n in os.listdir(os.path.join(self.st, "parallelo")) if n.endswith("-t2")]
        self.assertEqual(len(d), 1)
        self.assertEqual(open(os.path.join(self.st, "parallelo", d[0], "taglia.txt")).read().split()[5], "33")
        rc, out = self.componi()
        self.assertIn("verifica VALIDO", out)
        rc, out, ch = self.verifica_isolata()
        self.assertEqual(rc, 0, out)
        self.assertNotIn(st.prova("k0")[1], ch)                 # k0 proved, kept in the pool, not used
        self.assertTrue(os.path.exists(os.path.join(self.st, "certificati")))
        # CONFIG changed by hand: esegui refuses
        cfg["soglie"] = "0.02,0.04"
        json.dump(cfg, open(os.path.join(self.st, "CONFIG.json"), "w"))
        rc, out = self.esegui_par(ok=(1, 2))
        self.assertIn("configura", out)

    def test_cambia_mossa_esplicito(self):
        """Order soglie: no automatic move change even when an exit stays open beyond the last threshold;
        `cambia-mossa` (the coordinator) changes the move of b to d; k0 starts from the 1st threshold."""
        self.prepara({"h0": ["tempo"], "k0": ["chiude"]})
        open(self.cand, "w").write(NL.join(["CANDIDATI 1", "istanza astratta", "obiettivo W", "radice r", "x r a",
                                            "y a b", "x b c d", "y c h0 h1 h2", "y d k0", "u h0 1", "u h1 1", "u h2 1",
                                            "u k0 5", "fine"]) + NL)
        self.giri()
        st = stato_di(self.st)
        self.assertEqual((st.gen, st.mosse), (1, {}))
        rf = "%s -I -B %s %s" % (sys.executable, RICOSTRUTTORE, self.cand)
        args = ("--nodo", "b", "--comando-mosse", rf + " --mosse {nodo} --uscita {uscita}",
                "--comando-forza", rf + " --scelte {scelte} --forzate {forzate} --vietate {vietate} "
                "--dimostrate {dimostrate} --uscita {uscita}")
        prima = open(os.path.join(self.st, "registro.log")).read()
        esegui("cambia-mossa", self.st, *args, "--secco")
        self.assertEqual(open(os.path.join(self.st, "registro.log")).read(), prima)
        rc, out = esegui("cambia-mossa", self.st, *args)
        self.assertIn("mossa c -> d", out)
        st = stato_di(self.st)
        self.assertEqual(st.gen, 2)
        self.giri()
        st = stato_di(self.st)
        self.assertEqual(st.stato("k0"), "risolta_parallelo")
        self.assertEqual([x for x in self.avvii() if x[0] == "k0"], [("k0", 1)])
        self.assertIn("verifica VALIDO", self.componi()[1])

    def test_ripresa_dopo_sigterm(self):
        """SIGTERM to the guide's process group (the qdel) during the 2nd-threshold job of h0: no outcome
        recorded for it, no ARRESTO; at the restart the job runs again FROM ZERO at the same (2nd) threshold
        with the 2nd size, then closes; h0 has one CORSA2 (the 1st threshold) and two PARALLELO lines."""
        self.prepara({"h0": ["tempo", "lento"], "h1": ["chiude"], "h2": ["chiude"]},
                     extra=("--arresto-automatico", 1))
        self.esegui_par()
        self.soglia()
        g = subprocess.Popen([sys.executable, "-I", "-B", CAMPAGNA, "esegui", self.st, "--fase", "12",
                              "--risolutore", SOLVER, "--verificatore", VERIFY, "--gestore", GESTORE,
                              "--processi", "2", "--risolutore-par", FINTO_PAR, "--core-totali", "5"],
                             env=self.env(DAMA_PAR_LENTO=30), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
        for _ in range(300):
            if ("h0", 2) in self.avvii():
                break
            time.sleep(0.1)
        time.sleep(1)
        os.killpg(g.pid, signal.SIGTERM)
        g.wait(60)
        st = stato_di(self.st)
        self.assertEqual(len(st.parallelo["h0"]), 1)
        self.assertFalse(os.path.exists(os.path.join(self.st, "ARRESTO.txt")))
        self.giri(DAMA_PAR_LENTO=1)
        st = stato_di(self.st)
        self.assertEqual(st.stato("h0"), "risolta_parallelo")
        self.assertEqual([c[1] for c in st.corse2["h0"]], [0.02])
        self.assertEqual([x[0] for x in st.parallelo["h0"]], [1, 2])
        self.assertEqual([x for x in self.avvii() if x[0] == "h0"], [("h0", 1), ("h0", 2), ("h0", 2)])
        self.assertIn("verifica VALIDO", self.componi()[1])



TOPO_NODO = {}
for _s in (0, 1):                     # a cpu03-like node: 2 sockets x 28 cores x 2 threads, sockets alternated
    for _c in range(28):
        TOPO_NODO[2 * _c + _s] = (_s, _c)
        TOPO_NODO[56 + 2 * _c + _s] = (_s, _c)


class CampFinta:
    def __init__(self, cpus, cfg, aiutante=False):
        import tempfile
        self.cpus, self.topo, self.cfg, self.aiutante = cpus, TOPO_NODO, cfg, aiutante
        self.cartella = tempfile.mkdtemp(prefix="disp_")
        self.note = []

    def nota(self, t):
        self.note.append(t)


def cpu_set(p):
    out = set()
    for x in p.split(","):
        a, _, b = x.partition("-")
        out |= set(range(int(a), int(b or a) + 1))
    return out


class Disposizione(Soglie):
    """docs/CAMPAGNA.md 29: where the teams of the parallel stage run."""

    def cfg(self, core2p):
        n = len(core2p.split(","))
        return dict(config.PREDEFINITI, obiettivo="W", core2p=core2p, tabella2p=",".join(["16"] * n),
                    secondi2p=",".join(["30"] * n), picco2p_gb=",".join(["30"] * n), archivio2p=",".join(["64"] * n))

    def stadio(self, cpus, core2p, aiutante=False):
        from libcampagna.parallelo import Stadio
        return Stadio(CampFinta(cpus, self.cfg(core2p), aiutante), "finto", 28)

    def test_guida_e_aiutante_su_socket_diversi(self):
        """--socket: guide on socket 0, helper on socket 1, every lane of every size inside its socket, the two
        jobs' cores disjoint; a 26-core team takes its whole socket minus the 2 reserve cores."""
        from libcampagna import affinita
        g = affinita.insieme_socket(28, TOPO_NODO, 0)
        h = affinita.insieme_socket(28, TOPO_NODO, 1)
        self.assertFalse(set(g) & set(h))
        sg, sh = self.stadio(g, "13,26,26"), self.stadio(h, "13,26,26", aiutante=True)
        for s, sock in ((sg, 0), (sh, 1)):
            self.assertEqual(sorted(c for c, _ in s.corsie), [13, 13, 26])
            for c, l in s.corsie:
                self.assertEqual({TOPO_NODO[x][0] for x in l}, {sock})
                self.assertEqual(len(l), c)
            self.assertEqual(len(s.riserva), 2)
            big = [l for c, l in s.corsie if c == 26][0]
            self.assertFalse(set(big) & set(s.riserva))
        tutte_g = set().union(*[set(l) for _, l in sg.corsie]) | set(sg.riserva)
        tutte_h = set().union(*[set(l) for _, l in sh.corsie]) | set(sh.riserva)
        self.assertFalse(tutte_g & tutte_h)

    def test_una_ricerca_per_lavoro_mai_sullo_stesso_socket(self):
        """The defect of 20 November (old layout, each job on half of both sockets): with ONE search alive per job
        guide and helper both took lane 0, socket 0.  Now the helper tries the last socket first."""
        from libcampagna import affinita
        g = affinita.insieme(28, TOPO_NODO)
        h = affinita.insieme(28, TOPO_NODO, salta=14)
        sg, sh = self.stadio(g, "13,13,13"), self.stadio(h, "13,13,13", aiutante=True)
        ig, ih = sg.corsia_libera(13), sh.corsia_libera(13)
        sock = lambda s, i: {TOPO_NODO[x][0] for x in s.corsie[i][1]}
        self.assertEqual((sock(sg, ig), sock(sh, ih)), ({0}, {1}))

    def test_fase_mista_mai_due_squadre_sullo_stesso_core(self):
        """Sizes 13 and 26 on one socket: a 26-core team starts only when no 13-core team is alive; two 13-core
        teams share nothing; random starts and ends never give a core twice nor touch the reserve."""
        import random
        from libcampagna import affinita
        s = self.stadio(affinita.insieme_socket(28, TOPO_NODO, 0), "13,26")
        i1 = s.corsia_libera(13)
        s.cpu_vivi[1] = i1
        self.assertIs(s.corsia_libera(26), False)
        i2 = s.corsia_libera(13)
        self.assertNotEqual(i1, i2)
        s.cpu_vivi[2] = i2
        self.assertIs(s.corsia_libera(13), False)
        del s.cpu_vivi[1], s.cpu_vivi[2]
        s.cpu_vivi[3] = s.corsia_libera(26)
        self.assertIs(s.corsia_libera(13), False)
        rnd = random.Random(7)
        s.cpu_vivi.clear()
        for passo in range(2000):
            if s.cpu_vivi and rnd.random() < 0.5:
                del s.cpu_vivi[rnd.choice(sorted(s.cpu_vivi))]
            else:
                i = s.corsia_libera(rnd.choice((13, 26)))
                if i is not False:
                    s.cpu_vivi[1000 + passo] = i
            usati = [x for i in s.cpu_vivi.values() for x in s.corsie[i][1]]
            self.assertEqual(len(usati), len(set(usati)))
            self.assertFalse(set(usati) & set(s.riserva))

    def test_fase_mista_sui_processi(self):
        """On this machine (--core-lavoro 4 --socket 0: two lanes of 1 core and one of 2, 2 reserve cores): two
        1-core jobs at the 1st threshold and the 2-core job of an exit at the 2nd threshold, in the same pass;
        from the Cpus_allowed_list read back from each process: no two live workers share a core, the 2-core job
        has its 2 cores, everything closes, single certificate VALIDO."""
        import re
        from libcampagna import affinita
        topo = affinita.topologia()
        if not topo or len(affinita.fisici(topo).get(0, [])) < 4:
            self.skipTest("servono 4 core fisici sul socket 0")
        self.prepara({"h0": ["tempo", "chiude"], "h1": ["lento"], "h2": ["lento"]}, extra=("--core2p", "1,2,2"))
        self.esegui_par("--max-bersagli", 1, "--core-lavoro", 4, "--socket", 0)        # only h0: fails at 1 s
        self.esegui_par("--core-lavoro", 4, "--socket", 0, DAMA_PAR_LENTO=3)
        self.giri(DAMA_PAR_LENTO=1)
        st = stato_di(self.st)
        self.assertEqual(sorted(st.stato(u) for u in ("h0", "h1", "h2")), ["risolta_parallelo"] * 3)
        inizio, fine, cpu = {}, {}, {}
        for r in open(os.path.join(self.st, "lanci.log")):
            m = re.search(r"parallelo avvio (\S+) .* core (\d+) .* cpu (\S+) pid (\d+) t ([0-9.]+)", r)
            if m:
                pid = int(m.group(4))
                inizio[pid], cpu[pid] = float(m.group(5)), cpu_set(m.group(3))
                self.assertEqual(len(cpu[pid]), int(m.group(2)), r)
            m = re.search(r"parallelo uscito pid (\d+) t ([0-9.]+)", r)
            if m:
                fine[int(m.group(1))] = float(m.group(2))
        self.assertTrue(any(len(c) == 2 for c in cpu.values()))
        ins = set(affinita.insieme_socket(4, topo, 0))
        for p in inizio:
            self.assertTrue(cpu[p] <= ins)
            for q in inizio:
                if p < q and inizio[p] < fine.get(q, 1e18) and inizio[q] < fine.get(p, 1e18):
                    self.assertFalse(cpu[p] & cpu[q], (p, q, cpu[p], cpu[q]))
        self.assertIn("verifica VALIDO", self.componi()[1])



class Ripetizioni(Soglie):
    """docs/CAMPAGNA.md 30: attempts repeated at the same threshold, each from zero."""
    R = ("--soglie", "0.02,0.04", "--ripetizioni", "1,3")

    def test_piano_e_passo(self):
        """The plan of attempts and how far an exit is along it, from the CORSA2 lines; older failures below the
        threshold the plan expects do not move it; FERMA ends it."""
        cfg = dict(config.PREDEFINITI, ripiego="soglia", ordine_ripiego="soglie", soglie="15,30,60,15",
                   ripetizioni="1,1,1,6")
        self.assertEqual(SO.piano_tentativi(cfg), [(15.0, 1), (30.0, 2), (60.0, 3)] + [(15.0, 4)] * 6)
        corse = lambda *ts: registro.Stato([["CORSA2", "u", "%g" % t, "%g" % t, "0", "APERTA"] for t in ts])
        self.assertEqual(SO.passo(corse(15, 30, 60), cfg, "u"), 3)
        self.assertEqual((SO.prossima_soglia(corse(15, 30, 60), cfg, "u"), SO.taglia_dovuta(corse(15, 30, 60), cfg, "u")),
                         (15.0, 4))
        self.assertEqual(SO.passo(corse(15, 15, 30, 60), cfg, "u"), 3)          # an older 2nd failure at 15
        self.assertEqual(SO.passo(corse(15, 30, 60, 15, 15), cfg, "u"), 5)
        st = corse(15, 30, 60, *[15] * 5)
        self.assertEqual(SO.prossima_soglia(st, cfg, "u"), 15.0)               # the 6th repetition is still due
        self.assertEqual(SO.oltre_soglia(["u"], st, cfg), [])
        st = corse(15, 30, 60, *[15] * 6)
        self.assertIsNone(SO.prossima_soglia(st, cfg, "u"))
        cfg2 = dict(cfg, ripetizioni="")                                        # no ripetizioni: one each
        self.assertEqual(SO.piano_tentativi(cfg2), [(15.0, 1), (30.0, 2), (60.0, 3), (15.0, 4)])
        with self.assertRaises(ValueError):
            config.controlla(dict(cfg, obiettivo="W", ripetizioni="1,1,6"))

    def test_tetto_di_espansioni(self):
        """espansioni2p: the size with a cap gets --max-espansioni <cap> once and --resoconto finale (never leggero:
        its light report would merge the compact archive); a size without a cap keeps opzioni2p as they are."""
        from libcampagna.parallelo import Stadio
        cfg = dict(config.PREDEFINITI, obiettivo="W", istanza="astratta", grafo="g.txt", core2p="13,26",
                   tabella2p="49152,98304", secondi2p="900,900", picco2p_gb="105,190", archivio2p="20480,32768",
                   espansioni2p="0,8000000000", ripiego="soglia", ordine_ripiego="soglie", soglie="15,15",
                   ripetizioni="1,6")

        class C:
            pass
        c = C()
        c.cfg, c.cartella, c.cpus = cfg, self.d, None
        c.p = lambda *x: os.path.join(self.d, *x)
        c.istanza_argv = lambda u: ["--grafo", "g.txt", "--radice", u]
        s = Stadio(c, "par", 28)
        a1, a2 = s.argv_par("u", 1, 900, 1), s.argv_par("u", 2, 900, 2)
        self.assertEqual(a1.count("--max-espansioni"), 1)
        self.assertEqual(a1[a1.index("--resoconto") + 1], "leggero")
        self.assertEqual(a2.count("--max-espansioni"), 1)
        self.assertEqual(a2[a2.index("--max-espansioni") + 1], "8000000000")
        self.assertEqual((a2.count("--resoconto"), a2[a2.index("--resoconto") + 1]), (1, "finale"))
        self.assertEqual((a2[a2.index("--threads") + 1], a2[a2.index("--mib-tabella") + 1],
                          a2[a2.index("--mib-archivio") + 1]), ("26", "98304", "32768"))

    def test_ripetizioni_alla_stessa_soglia(self):
        """Thresholds 1 s then 2 s repeated 3 times: h0 fails at 1 s and at the first two 2-s attempts, closes at
        the third; h1 fails all four and only then is beyond threshold; h2 closes at once.  Every attempt from zero
        with the size of its threshold, recorded (CORSA2, PARALLELO, aperte.tsv) and kept."""
        self.prepara({"h0": ["tempo", "tempo", "tempo", "chiude"], "h1": ["tempo"], "h2": ["chiude"]}, extra=self.R)
        self.giri(8)
        st = stato_di(self.st)
        self.assertEqual(st.stato("h0"), "risolta_parallelo")
        self.assertEqual([c[1] for c in st.corse2["h0"]], [0.02, 0.04, 0.04])
        self.assertEqual([c[1] for c in st.corse2["h1"]], [0.02, 0.04, 0.04, 0.04])
        self.assertEqual([x[0] for x in st.parallelo["h1"]], [1, 2, 3, 4])
        cfg = json.load(open(os.path.join(self.st, "CONFIG.json")))
        self.assertEqual(SO.oltre_soglia(["h0", "h1", "h2"], st, cfg), ["h1"])
        self.assertEqual([x for x in self.avvii() if x[0] == "h1"], [("h1", 1), ("h1", 2), ("h1", 2), ("h1", 2)])
        log = open(os.path.join(self.st, "lanci.log")).read().splitlines()
        self.assertEqual(sorted(r.split()[-1] for r in log if "parallelo avvio" in r and " h1 " in r), ["1", "2", "2", "2"])
        rows = [r.rstrip(NL).split("\t") for r in open(os.path.join(self.st, "aperte.tsv"))][1:]
        self.assertEqual(sorted((r[0], r[3], r[4]) for r in rows if r[0] == "h1"),
                         [("h1", "1", "0.02"), ("h1", "2", "0.04"), ("h1", "3", "0.04"), ("h1", "4", "0.04")])
        self.assertEqual(len(os.listdir(os.path.join(self.st, "parallelo"))), 1 + 4 + 4)
        rc, out = esegui("stato", self.st, "--aperte")
        self.assertIn("h1 OLTRE SOGLIA", out)

    def test_ripetizione_interrotta_non_conta(self):
        """SIGTERM to the guide's process group during the 1st repetition of the 2-s threshold: no CORSA2, no
        ARRESTO; at the restart the same repetition runs again from zero (not the next one) and closes."""
        self.prepara({"h0": ["tempo", "lento", "chiude"], "h1": ["chiude"], "h2": ["chiude"]},
                     extra=self.R + ("--arresto-automatico", 1))
        self.esegui_par()
        self.soglia()
        g = subprocess.Popen([sys.executable, "-I", "-B", CAMPAGNA, "esegui", self.st, "--fase", "12",
                              "--risolutore", SOLVER, "--verificatore", VERIFY, "--gestore", GESTORE,
                              "--processi", "2", "--risolutore-par", FINTO_PAR, "--core-totali", "5"],
                             env=self.env(DAMA_PAR_LENTO=30), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
        for _ in range(300):
            if ("h0", 2) in self.avvii():
                break
            time.sleep(0.1)
        time.sleep(1)
        os.killpg(g.pid, signal.SIGTERM)
        g.wait(60)
        st = stato_di(self.st)
        cfg = json.load(open(os.path.join(self.st, "CONFIG.json")))
        self.assertEqual(([c[1] for c in st.corse2["h0"]], SO.passo(st, cfg, "h0")), ([0.02], 1))
        self.assertFalse(os.path.exists(os.path.join(self.st, "ARRESTO.txt")))
        self.giri()
        st = stato_di(self.st)
        self.assertEqual(st.stato("h0"), "risolta_parallelo")
        self.assertEqual([c[1] for c in st.corse2["h0"]], [0.02])
        self.assertEqual([x for x in self.avvii() if x[0] == "h0"], [("h0", 1), ("h0", 2), ("h0", 2)])
        self.assertIn("verifica VALIDO", self.componi()[1])


for _c in (Disposizione, Ripetizioni):
    for _n in [n for n in vars(Soglie) if n.startswith("test_")]:
        setattr(_c, _n, None)                # these classes reuse the helpers of Soglie, not its tests


if __name__ == "__main__":
    unittest.main()
