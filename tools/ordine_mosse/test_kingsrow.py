#!/usr/bin/env python3
"""Tests of the Kingsrow tools that need no engine (no DLL is ever loaded here).

    python -I -B tools/ordine_mosse/test_kingsrow.py

The fake engine (kingsrow_guida.MotoreFinto) reads the board with a secret mapping, plays the
first legal successor and scores by material; it can hang or crash on chosen positions.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, QUI)
import kingsrow_guida as G  # noqa: E402  (tests only; the other tools never import the driver)
import kingsrow_lettura as L  # noqa: E402
import kingsrow_ospite as O  # noqa: E402

DRIVER = os.path.join(QUI, "kingsrow_guida.py")


def fake_risposta(segreta, fen, m, valore=False):
    """What the fake engine answers when we send fen under mapping m (one call, in process)."""
    board, colore = L.codifica(fen, m)
    eng = G.MotoreFinto({"mappatura": segreta})
    ret, s, dopo, mossa = eng.mossa(board, colore, 0.1, 3)
    return {"ok": True, "ritorno": ret, "str": s, "board_prima": board, "board_dopo": dopo, "mossa": mossa}


class Lettura(unittest.TestCase):
    def test_punteggio(self):
        self.assertEqual(L.leggi_punteggio("best 11-15 time 1.00s, depth 17/31/22, value=-35, nodes 1234")["valore"], -35)
        self.assertEqual(L.leggi_punteggio("eval: +120 depth 9")["valore"], 120)
        self.assertEqual(L.leggi_punteggio("depth 21 value 12 ... value 18 pv 22-18")["valore"], 18)
        r = L.leggi_punteggio("Kingsrow: database win")
        self.assertIsNone(r["valore"])
        self.assertEqual(r["parola"], "win")
        self.assertIsNone(L.leggi_punteggio("")["valore"])
        self.assertIsNone(L.leggi_punteggio(None)["valore"])
        # forms seen in the logs of valida/diagnosi
        r = L.leggi_punteggio("value>-2722,  depth 25/24.7/35,  0.5s,  1709 kN/s,  pv 28-23 24-28")
        self.assertEqual((r["valore"], r["relazione"]), (-2722, ">"))
        self.assertIsNone(L.punteggio_esatto("value<2672,  depth 18/15.3/24,  0.4s"))
        self.assertEqual(L.punteggio_esatto("value=8,  depth 5/6.7/12,  0.0s,  57 kN/s,  pv 14x23 28x19"), 8)
        r = L.leggi_punteggio("depth 6; 19-22* (0.017), 20-23* (0.017), 7-12 (0.125), ")
        self.assertEqual((r["valore"], r["relazione"]), (0, "patta_db"))
        self.assertIsNone(L.leggi_punteggio("Illegal position.")["valore"])
        self.assertIsNone(L.leggi_punteggio("No moves")["valore"])
        # the documented status line (KingsrowItalianHelp.htm)
        self.assertEqual(L.leggi_punteggio("value=-6, depth 17/19.4/33, 4.8s, 1033kN/s, pv 25-22 2-6")["valore"], -6)
        self.assertEqual(L.leggi_tutti_i_punteggi("depth 15, 2.6s, 9-13,6 4-8,2 10-14,0 9-14,-8 3-8,-8 11-16,-8  pv 9-13 21-17"),
                         {"9-13": 6, "4-8": 2, "10-14": 0, "9-14": -8, "3-8": -8, "11-16": -8})

    def test_andata_ritorno(self):
        fens = [L.INIZIO, "B:WK3,22,23:B9,K30", "W:W5,K32:B1,28"]
        for m in L.MAPPATURE:
            for f in fens:
                b, col = L.codifica(f, m)
                self.assertEqual(L.decodifica(b, m, f[0]), L.rf.to_fen(L.rf.parse_fen(f)))
                self.assertEqual(L.colore_da_codice(col, m), f[0])

    def test_specchio(self):
        for f in L.posizioni_forzate(8):
            self.assertEqual(L.specchio(L.specchio(f)), f)
            n = len(L.rules.successors(L.rf.parse_fen(f)))
            self.assertEqual(len(L.rules.successors(L.rf.parse_fen(L.specchio(f)))), n)

    def test_campioni(self):
        forz = L.posizioni_forzate(32)
        self.assertEqual(len(forz), 32)
        self.assertEqual(sum(f[0] == "W" for f in forz), 16)
        for f in forz:
            p = L.rf.parse_fen(f)
            self.assertEqual(len(L.rules.successors(p)), 1)
            self.assertTrue(L.rules.legal_moves(p)[0].is_capture())
        for f in L.posizioni_vinte(10, 2, 4, 2):
            self.assertFalse(L.rules.legal_moves(L.rf.parse_fen(f))[0].is_capture())

    def test_scoperta_mappatura(self):
        """Against a fake engine with a secret mapping: the secret mapping (and only it, or its
        equivalent: board turned round and colours swapped) answers legally 100%."""
        forz = L.posizioni_forzate(12)
        for segreta in ("t0n", "t5s", "t2n"):
            prove = [L.INIZIO] + forz + [L.specchio(f) for f in forz]
            ris = [(m, f, fake_risposta(segreta, f, m)) for m in L.MAPPATURE for f in prove]
            b = L.bilancio_mappature(ris)
            pass_ = [m for m in L.MAPPATURE if b[m]["legali"] == len(prove)]
            self.assertIn(segreta, pass_)
            self.assertLessEqual(len(pass_), 2)
            for m in L.MAPPATURE:
                if m not in pass_:
                    self.assertLess(b[m]["legali"], len(prove) // 2, m)
            coppie = [(f, fake_risposta(segreta, f, segreta), L.specchio(f),
                       fake_risposta(segreta, L.specchio(f), segreta), segreta) for f in forz]
            self.assertEqual(L.coerenza_specchio(coppie), (len(forz), len(forz)))

    def test_cbmove(self):
        """Fallback when the board comes back unchanged: the CBmove is applied."""
        f = "W:W22:B18"     # white 22 must take 18 (22x13)
        m = "t0n"
        b, _ = L.codifica(f, m)
        k = L.SIMMETRIE[0]
        fx, fy = k(*L.coords.square_to_rc(22))
        tx, ty = k(*L.coords.square_to_rc(13))
        dx, dy = k(*L.coords.square_to_rc(18))
        mossa = {"jumps": 1, "newpiece": L.CB_BIANCO | L.CB_PEDINA, "from": [fx, fy], "to": [tx, ty],
                 "del": [[dx, dy]] + [[0, 0]] * 11}
        e = L.esito_mossa(f, m, {"board_prima": b, "board_dopo": b, "mossa": mossa})
        self.assertTrue(e["legale"])
        self.assertEqual(e["fonte"], "cbmove")

    def test_segno_e_correlazioni(self):
        voci = [("W:W1:B2", 300, 1), ("B:W1:B2", 250, 1), ("W:W1:B2", -200, -1), ("B:W1:B2", -90, -1)]
        c = L.segno_convenzione(voci)
        self.assertEqual(c["muove"], (4, 4))
        self.assertLess(c["bianco"][0], 4)
        p, s, k = L.correlazioni([1, 2, 3, 4], [2, 4, 6, 8])
        self.assertAlmostEqual(p, 1.0)
        self.assertAlmostEqual(s, 1.0)
        self.assertAlmostEqual(k, 2.0)

    def test_velocita_e_campioni(self):
        self.assertEqual(L.velocita_kns("value=-8,  depth 21/18.7/36,  0.8s,  3129 kN/s,  pv 21-18"), 3129)
        self.assertIsNone(L.velocita_kns("depth 6; 19-22* (0.017)"))
        meta = L.posizioni_di_meta(20)
        self.assertEqual(len(set(meta)), 20)
        for f in meta:
            mosse = L.rules.legal_moves(L.rf.parse_fen(f))
            self.assertGreaterEqual(len(mosse), 2)
            self.assertFalse(mosse[0].is_capture())
        log = [{"tipo": "mossa", "ok": True, "fen": f, "maxtime": 1.0, "scopo": "lotto"} for f in meta]
        log += [{"tipo": "mossa", "ok": True, "fen": meta[0], "maxtime": 10.0, "scopo": "lotto"},
                {"tipo": "mossa", "ok": True, "fen": meta[1], "maxtime": 1.0, "scopo": "tutte"}]
        m, t = L.campione_riferimento(log, 1.0, 5)
        self.assertEqual(len(m), 5)
        self.assertEqual(m, L.campione_riferimento(log, 1.0, 5)[0])     # reproducible
        self.assertEqual([r["fen"] for r in t], [meta[1]])

    def test_confronto(self):
        fens = L.posizioni_forzate(6)
        coppie = []
        for i, f in enumerate(fens):
            a = dict(fake_risposta("t4n", f, "t4n"), fen=f, mappatura="t4n", str="value=%d, 2000 kN/s" % (100 + i))
            b = dict(a, str="value=%d, 1000 kN/s" % (-50 if i == 0 else 90 + i))
            coppie.append((a, b))
        c = L.confronto(coppie)
        t = c["tutte"]
        self.assertEqual((t["coppie"], t["mosse_legali"], t["stessa_mossa"]), (6, 6, 6))
        self.assertEqual((t["forti"], t["segno_concorde"]), (6, 5))
        self.assertEqual(c["velocita"]["1"]["rapporto_mediano"], 0.5)
        n = L.confronto([], [({"fen": L.INIZIO, "str": "depth 9, 9-13,6 4-8,2 10-14,0 pv"},
                              {"fen": L.INIZIO, "str": "depth 9, 9-13,5 4-8,3 10-14,-1 pv"})], "nero")["nodi"]
        self.assertEqual((n["nodi"], n["stessa_prima"]), (1, 1))
        self.assertAlmostEqual(n["spearman_mediano"], 1.0)

    def test_ripresa(self):
        req = [{"tipo": "mossa", "fen": f, "maxtime": 1.0, "profondita": None, "mappatura": "t0n"} for f in "abc"]
        log = [dict(req[0], ok=True), dict(req[1], ok=False, esito="timeout"), dict(req[2], ok=True, maxtime=10.0)]
        self.assertEqual([r["fen"] for r in L.da_fare(req, log)], ["b", "c"])


class Guida(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def run_driver(self, *args):
        return subprocess.run([sys.executable, "-I", "-B", DRIVER] + list(args), capture_output=True, text=True,
                              timeout=600)

    def test_rifiuto_senza_flag(self):
        p = self.run_driver("sonda", "--cartella", self.d)
        self.assertEqual(p.returncode, 2)
        self.assertIn("RIFIUTO", p.stdout)
        p = subprocess.run([sys.executable, "-I", "-B", DRIVER, "_figlio", "x", "y"], capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)

    def test_rifiuto_impronte(self):
        app = os.path.join(self.d, "app")
        os.makedirs(os.path.join(app, "engines"))
        for rel in G.ATTESI:
            with open(os.path.join(app, rel), "wb") as f:
                f.write(b"non sono la dll")
        p = self.run_driver(G.FLAG, "sonda", "--app", app, "--cartella", self.d)
        self.assertEqual(p.returncode, 2)
        self.assertIn("impronta diversa" if os.name == "nt" else "solo su Windows", p.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.d, "sonda.jsonl")))

    def test_contenimento_e_ripresa(self):
        """A hang and a crash of the engine are recorded and the other calls go on."""
        fens = L.posizioni_forzate(6)
        base = {"finto": {"mappatura": "t1n", "blocca_su": [fens[1]], "crash_su": [fens[3]]}, "imposta": ["get gametype"]}
        req = [{"id": i, "tipo": "mossa", "fen": f, "mappatura": "t1n", "maxtime": 0.0, "profondita": None}
               for i, f in enumerate(fens)]
        logp = os.path.join(self.d, "lotto.jsonl")
        G.esegui(req, base, logp, os.path.join(self.d, "cwd"), extra=2.0)
        log = L.leggi_log(logp)
        esiti = {r["fen"]: (r["ok"], r.get("esito")) for r in log if r.get("tipo") == "mossa"}
        self.assertEqual(esiti[fens[1]], (False, "timeout"))
        self.assertEqual(esiti[fens[3]], (False, "crash"))
        for i in (0, 2, 4, 5):
            self.assertEqual(esiti[fens[i]], (True, None))
            rec = next(r for r in log if r.get("fen") == fens[i])
            self.assertTrue(L.esito_mossa(fens[i], "t1n", rec)["legale"])
        self.assertEqual({r["fen"] for r in L.da_fare(req, log)}, {fens[1], fens[3]})

    def test_valida_su_motore_finto(self):
        conv = os.path.join(self.d, "conv.json")
        p = self.run_driver(G.FLAG, "valida", "--motore-finto", json.dumps({"mappatura": "t6s"}), "--cartella", self.d,
                            "--cwd", os.path.join(self.d, "cwd"), "--convenzioni", conv,
                            "--grafo", os.path.join(self.d, "manca.tsv"), "--forzate", "12")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        with open(conv) as f:
            c = json.load(f)
        self.assertIn("t6s", c["verdetti"]["mappatura"]["passate"])
        self.assertEqual(c["segno"], "muove")
        self.assertTrue(c["verdetti"]["segno"]["passa"])
        self.assertIn("VERDETTO 1-2 mappatura: PASSA", p.stdout)
        self.assertIn("VERDETTO 3 segno: PASSA", p.stdout)


def vivo(pid):
    """True if process pid is still running (kernel32 on Windows, /proc on Linux; a zombie is dead)."""
    if os.name != "nt":
        try:
            with open("/proc/%d/stat" % int(pid)) as f:
                return f.read().rsplit(")", 1)[1].split()[0] != "Z"
        except OSError:
            return False
    import ctypes
    k = ctypes.WinDLL("kernel32")
    h = k.OpenProcess(0x1000, False, int(pid))
    if not h:
        return False
    codice = ctypes.c_ulong()
    k.GetExitCodeProcess(h, ctypes.byref(codice))
    k.CloseHandle(h)
    return codice.value == 259


class Paralleli(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def richieste(self, n=20, tempi=(0.0, 0.001)):
        fens = L.posizioni_forzate(n)
        out = []
        for t in tempi:
            out += [{"id": len(out) + i, "tipo": "mossa", "fen": f, "mappatura": "t4n", "maxtime": t, "scopo": "lotto"}
                    for i, f in enumerate(fens)]
        return out

    def test_stessi_risultati_e_ordine(self):
        req = self.richieste()
        ris = {}
        for n in (1, 4):
            logp = os.path.join(self.d, "l%d.jsonl" % n)
            G.esegui_parallelo(req, {"finto": {"mappatura": "t4n"}}, logp, os.path.join(self.d, "cwd"), n)
            log = L.leggi_log(logp)
            mosse = [r for r in log if r.get("tipo") == "mossa"]
            self.assertTrue(all(r["ok"] for r in mosse))
            self.assertEqual(len(mosse), len(req))
            ris[n] = {(r["fen"], r["maxtime"]): r["board_dopo"] for r in mosse}
            self.assertTrue(all(r["paralleli"] == n for r in log))
            if n == 4:
                self.assertLessEqual(max(r["motori_vivi"] for r in log), 4)
                self.assertGreater(max(r["motori_vivi"] for r in log), 1)
                ultimo_breve = max(r["registrato"] for r in mosse if r["maxtime"] == 0.0)
                primo_lungo = min(r["registrato"] for r in mosse if r["maxtime"] == 0.001)
                self.assertLess(ultimo_breve, primo_lungo)       # the short pass ends first
                cpu = {tuple(r["cpu"]) for r in log if r.get("tipo") == "imposta"}
                if os.name == "nt" and (os.cpu_count() or 0) >= 8:
                    self.assertEqual(cpu, {(0,), (2,), (4,), (6,)})
                else:
                    self.assertEqual(cpu, {(c,) for c in G.cpu_per_motori(4)})
        self.assertEqual(ris[1], ris[4])

    def test_contenimento_fra_quattro(self):
        req = self.richieste(12, (0.0,))
        fens = [r["fen"] for r in req]
        base = {"finto": {"mappatura": "t4n", "blocca_su": [fens[1]], "crash_su": [fens[6]]}}
        logp = os.path.join(self.d, "l.jsonl")
        G.esegui_parallelo(req, base, logp, os.path.join(self.d, "cwd"), 4, extra=2.0)
        esiti = {r["fen"]: (r["ok"], r.get("esito")) for r in L.leggi_log(logp) if r.get("tipo") == "mossa"}
        self.assertEqual(esiti.pop(fens[1]), (False, "timeout"))
        self.assertEqual(esiti.pop(fens[6]), (False, "crash"))
        self.assertEqual(set(esiti.values()), {(True, None)})
        self.assertEqual(len(esiti), 10)

    def test_ripresa_con_altro_n_dopo_uccisione(self):
        """lotto with one engine, killed half-way: its engine children die with it (job object);
        restarted with four engines, it does only what is missing; nothing is done twice."""
        import analizza
        if not analizza.carica(analizza.ESTRATTI):
            self.skipTest("estratti assenti")
        conv = os.path.join(self.d, "conv.json")
        finto = json.dumps({"mappatura": "t4n", "dorme": True})
        comune = ["--motore-finto", finto, "--cartella", self.d, "--cwd", os.path.join(self.d, "cwd"),
                  "--convenzioni", conv]
        p = subprocess.run([sys.executable, "-I", "-B", DRIVER, G.FLAG, "valida", "--grafo",
                            os.path.join(self.d, "manca"), "--forzate", "8"] + comune, capture_output=True, text=True)
        self.assertIn("VERDETTO 3 segno: PASSA", p.stdout)
        argv = [sys.executable, "-I", "-B", DRIVER, G.FLAG, "lotto", "--tempi", "0.01,0.02"] + comune
        p = subprocess.Popen(argv + ["--paralleli", "1"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        logp = os.path.join(self.d, "lotto.jsonl")
        t0 = time.time()
        while time.time() - t0 < 60 and len([r for r in L.leggi_log(logp) if r.get("scopo") == "lotto"]) < 100:
            time.sleep(0.5)
        p.kill()
        p.wait()
        time.sleep(1.5)
        pids = [r["pid"] for r in L.leggi_log(logp) if r.get("tipo") == "imposta" and r.get("pid")]
        self.assertTrue(pids)
        self.assertFalse([x for x in pids if vivo(x)], "un figlio è sopravvissuto al padre")
        prima = len([r for r in L.leggi_log(logp) if r.get("scopo") == "lotto" and r.get("ok")])
        self.assertGreater(prima, 0)
        q = subprocess.run(argv + ["--paralleli", "4"], capture_output=True, text=True, timeout=600)
        self.assertEqual(q.returncode, 0, q.stdout + q.stderr)
        self.assertIn("mancano 0 chiamate", q.stdout)
        ok = [(r["fen"], r["maxtime"]) for r in L.leggi_log(logp) if r.get("scopo") == "lotto" and r.get("ok")]
        self.assertEqual(len(ok), len(set(ok)))                  # nothing done twice
        self.assertEqual(len(ok), 2 * 574)
        par = {r["paralleli"] for r in L.leggi_log(logp) if r.get("scopo") == "lotto" and r.get("ok")}
        self.assertEqual(par, {1, 4})


OSPITE_PY = os.path.join(QUI, "kingsrow_ospite.py")
WINE = os.path.join(QUI, "wine")


def comando_finto(**conf):
    """The --comando of a fake host (kingsrow_ospite.py finto) with this configuration."""
    return [sys.executable, "-I", "-B", OSPITE_PY, "finto", json.dumps(conf)]


def riferimento_finto(percorso, fens, tempo, segreta="t4n"):
    """A made-up PC log: the fake engine's answers on fens at budget tempo, plus two allscores nodes."""
    with open(percorso, "w") as f:
        for i, fen in enumerate(fens):
            r = dict(fake_risposta(segreta, fen, segreta), tipo="mossa", fen=fen, mappatura=segreta, maxtime=tempo,
                     scopo="lotto", id=100000 + i)
            r["str"] += ",  2108 kN/s"
            f.write(json.dumps(r) + "\n")
        for fen in fens[:2]:
            f.write(json.dumps({"tipo": "mossa", "ok": True, "fen": fen, "mappatura": segreta, "maxtime": tempo,
                                "scopo": "tutte", "str": "depth 15,  0.9s,  10-13,4  7-11,4  pv 10-13"}) + "\n")


class Protocollo(unittest.TestCase):
    """The client of the host protocol against the fake host (no DLL)."""

    def test_richiesta_mossa(self):
        b, col = L.codifica(L.INIZIO, "t4n")
        riga = O.richiesta_mossa(b, col, 1.5, 0)
        self.assertEqual(O.leggi_richiesta_mossa(riga[8:]), (col, 1.5, 0, 0, b))
        with self.assertRaises(ValueError):
            O.leggi_richiesta_mossa("1 1.0 0 0 5 5")

    def test_dialogo(self):
        for rumore in (False, True):
            m = O.MotoreOspite(comando_finto(mappatura="t4n", rumore=rumore))
            pronto = m.avvia()
            self.assertEqual(pronto["versione"], O.VERSIONE)
            self.assertTrue(m.ping()["pong"])
            self.assertEqual(m.comando("get gametype"), (1, "22"))
            for f in L.posizioni_forzate(4):
                b, col = L.codifica(f, "t4n")
                ret, s, dopo, mossa = m.mossa(b, col, 0.0, 0)
                atteso = G.MotoreFinto({"mappatura": "t4n"}).mossa(b, col, 0.0, 0)
                self.assertEqual((ret, s, dopo, mossa), atteso)
            with self.assertRaises(ValueError):
                m.comando("due\nrighe")
            self.assertEqual(m.chiudi(), 0)
            self.assertEqual(bool(m.rumore), rumore)

    def test_rifiuti_e_morti(self):
        m = O.MotoreOspite(comando_finto(rifiuta="impronta diversa per x"))
        with self.assertRaises(O.OspiteMorto) as e:
            m.avvia()
        self.assertIn("impronta diversa", e.exception.motivo)
        self.assertEqual(e.exception.codice, 2)
        m = O.MotoreOspite(comando_finto(muori_all_avvio=True))
        with self.assertRaises(O.OspiteMorto) as e:
            m.avvia()
        self.assertEqual(e.exception.codice, 5)
        m = O.MotoreOspite(comando_finto(mappatura="t4n", muori_su_comando="addio", fatale_su_comando="boom"))
        m.avvia()
        with self.assertRaises(O.OspiteMorto) as e:
            m.comando("addio")
        self.assertEqual(e.exception.codice, 7)
        m = O.MotoreOspite(comando_finto(mappatura="t4n", fatale_su_comando="boom"))
        m.avvia()
        with self.assertRaises(O.OspiteMorto) as e:
            m.comando("boom")
        self.assertEqual((e.exception.codice, e.exception.dettaglio["codice"]), (3, "0xc0000005"))
        with self.assertRaises(O.OspiteMorto):     # writing to a dead host
            m.comando("get gametype")


class GuidaOspite(unittest.TestCase):
    """The driver with --motore ospite on the fake host: the same containment, resume and parallel
    logic as the ctypes backend."""

    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def base(self, **conf):
        return {"finto": {}, "ospite": {"comando": comando_finto(**conf)}, "imposta": ["get gametype"]}

    def run_driver(self, *args, **kw):
        return subprocess.run([sys.executable, "-I", "-B", DRIVER] + list(args), capture_output=True, text=True,
                              timeout=kw.get("timeout", 600))

    def test_contenimento(self):
        """Hang, crash and fatal line of the host: recorded, the rest goes on, the host is restarted."""
        fens = L.posizioni_forzate(7)
        traccia = os.path.join(self.d, "pid.txt")
        base = self.base(mappatura="t1n", blocca_su=[fens[1]], crash_su=[fens[3]], fatale_su_comando="boom",
                         traccia=traccia)
        req = [{"id": i, "tipo": "mossa", "fen": f, "mappatura": "t1n", "maxtime": 0.0, "profondita": None}
               for i, f in enumerate(fens)]
        req.append({"id": 99, "tipo": "comando", "comando": "boom"})
        logp = os.path.join(self.d, "lotto.jsonl")
        G.esegui(req, base, logp, os.path.join(self.d, "cwd"), extra=2.0)
        log = L.leggi_log(logp)
        esiti = {r["fen"]: (r["ok"], r.get("esito")) for r in log if r.get("tipo") == "mossa"}
        self.assertEqual(esiti[fens[1]], (False, "timeout"))
        self.assertEqual(esiti[fens[3]], (False, "crash"))
        for i in (0, 2, 4, 5, 6):
            self.assertEqual(esiti[fens[i]], (True, None))
            rec = next(r for r in log if r.get("fen") == fens[i])
            self.assertTrue(L.esito_mossa(fens[i], "t1n", rec)["legale"])
        crash = next(r for r in log if r.get("fen") == fens[3])
        self.assertEqual(crash["ospite_morto"]["codice"], 3)          # MotoreFinto's os._exit(3)
        boom = next(r for r in log if r.get("tipo") == "comando")
        self.assertEqual((boom["ok"], boom["esito"]), (False, "crash"))
        self.assertEqual(boom["ospite_morto"]["dettaglio"]["codice"], "0xc0000005")
        imp = [r for r in log if r.get("tipo") == "imposta"]
        self.assertTrue(all(r["ospite"]["finto"] for r in imp))
        self.assertGreaterEqual(len(imp), 3)                           # restarted after each failure
        time.sleep(1.0)
        with open(traccia) as f:
            ospiti = [int(x) for x in f.read().split()]
        self.assertEqual(len(ospiti), len(imp))
        self.assertFalse([x for x in ospiti if vivo(x)], "un ospite è sopravvissuto")

    def test_rifiuto_dell_ospite_ferma_tutto(self):
        logp = os.path.join(self.d, "l.jsonl")
        req = [{"id": 0, "tipo": "comando", "comando": "get gametype"}]
        recs = G.esegui(req, self.base(rifiuta="impronta diversa per kr_italian64.dll"), logp, os.path.join(self.d, "c"))
        self.assertEqual(recs[-1]["tipo"], "arresto")
        self.assertIn("impronta diversa", recs[-1]["motivo"])
        recs = G.esegui(req, self.base(muori_all_avvio=True), logp, os.path.join(self.d, "c"))
        self.assertEqual(recs[-1]["tipo"], "arresto")

    def test_paralleli_stessi_risultati(self):
        fens = L.posizioni_forzate(16)
        req = []
        for t in (0.0, 0.001):
            req += [{"id": len(req) + i, "tipo": "mossa", "fen": f, "mappatura": "t4n", "maxtime": t, "scopo": "lotto"}
                    for i, f in enumerate(fens)]
        ris = {}
        for n in (1, 4):
            logp = os.path.join(self.d, "l%d.jsonl" % n)
            G.esegui_parallelo(req, self.base(mappatura="t4n"), logp, os.path.join(self.d, "cwd"), n)
            log = L.leggi_log(logp)
            mosse = [r for r in log if r.get("tipo") == "mossa"]
            self.assertTrue(all(r["ok"] for r in mosse))
            self.assertEqual(len(mosse), len(req))
            ris[n] = {(r["fen"], r["maxtime"]): r["board_dopo"] for r in mosse}
            if n == 4:
                self.assertGreater(max(r["motori_vivi"] for r in log), 1)
                self.assertLessEqual(max(r["motori_vivi"] for r in log), 4)
        self.assertEqual(ris[1], ris[4])

    def test_rifiuti_della_riga_di_comando(self):
        p = self.run_driver("sonda", "--motore", "ospite", "--comando", json.dumps(comando_finto()))
        self.assertEqual(p.returncode, 2)
        self.assertIn("RIFIUTO", p.stdout)
        p = self.run_driver(G.FLAG, "sonda", "--motore", "ospite", "--cartella", self.d)
        self.assertEqual(p.returncode, 2)
        self.assertIn("richiede --comando", p.stdout)
        p = self.run_driver(G.FLAG, "sonda", "--motore", "ospite", "--comando", "[1, 2]", "--cartella", self.d)
        self.assertEqual(p.returncode, 2)
        p = self.run_driver(G.FLAG, "sonda", "--motore-finto", "{}", "--max-pezzi", "11", "--cartella", self.d)
        self.assertEqual(p.returncode, 2)

    def test_impronte_prima_dell_ospite(self):
        """Wrong files: refused in the parent, the host is never started."""
        app = os.path.join(self.d, "app")
        os.makedirs(os.path.join(app, "engines"))
        for rel in G.ATTESI:
            with open(os.path.join(app, rel), "wb") as f:
                f.write(b"non sono la dll")
        traccia = os.path.join(self.d, "pid.txt")
        p = self.run_driver(G.FLAG, "sonda", "--motore", "ospite", "--comando", json.dumps(comando_finto(traccia=traccia)),
                            "--app", app, "--cartella", self.d, "--cwd", os.path.join(self.d, "cwd"))
        self.assertEqual(p.returncode, 2)
        self.assertIn("impronta diversa", p.stdout)
        self.assertFalse(os.path.exists(traccia))
        # and in the child too (spec without "finto"): refusal, no host
        recs = G.esegui([{"id": 0, "tipo": "comando", "comando": "x"}],
                        {"app": app, "ospite": {"comando": comando_finto(traccia=traccia)}, "imposta": []},
                        os.path.join(self.d, "l.jsonl"), os.path.join(self.d, "cwd"))
        self.assertIn("impronta diversa", recs[-1]["motivo"])
        self.assertFalse(os.path.exists(traccia))

    def test_sonda_e_valida(self):
        comune = ["--motore", "ospite", "--motore-finto", "{}", "--cartella", self.d, "--cwd", os.path.join(self.d, "cwd")]
        p = self.run_driver(G.FLAG, "sonda", "--comando", json.dumps(comando_finto(mappatura="t4n")), *comune)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("get gametype", p.stdout)
        self.assertIn("-> 1 22", p.stdout)
        conv = os.path.join(self.d, "conv.json")
        p = self.run_driver(G.FLAG, "valida", "--comando", json.dumps(comando_finto(mappatura="t4n")), *comune,
                            "--convenzioni", conv, "--grafo", os.path.join(self.d, "manca.tsv"), "--forzate", "8",
                            "--max-pezzi", "10")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("VERDETTO 0 tipo di gioco: risposta '22' -> PASSA", p.stdout)
        self.assertIn("VERDETTO 1-2 mappatura: PASSA con t4n", p.stdout)
        self.assertIn("VERDETTO 3 segno: PASSA", p.stdout)
        with open(conv) as f:
            self.assertIn("set max_dbpieces 10", json.load(f)["imposta"])

    def test_confronta_uccisione_ripresa_velocita(self):
        """valida, then confronta on one engine killed half-way: its children and hosts die with it;
        restarted on three engines it does only what is missing.  Then velocita on two levels."""
        conv = os.path.join(self.d, "conv.json")
        traccia = os.path.join(self.d, "pid.txt")
        rif = os.path.join(self.d, "lotto_pc.jsonl")
        fens = L.posizioni_di_meta(40)
        riferimento_finto(rif, fens, 0.05)
        cmd = json.dumps(comando_finto(mappatura="t4n", dorme=True, traccia=traccia))
        comune = ["--motore", "ospite", "--comando", cmd, "--motore-finto", "{}", "--cartella", self.d,
                  "--cwd", os.path.join(self.d, "cwd"), "--convenzioni", conv]
        p = self.run_driver(G.FLAG, "valida", "--grafo", os.path.join(self.d, "manca"), "--forzate", "8", *comune)
        self.assertIn("VERDETTO 3 segno: PASSA", p.stdout)
        argv = [sys.executable, "-I", "-B", DRIVER, G.FLAG, "confronta", "--riferimento", rif, "--campione", "40",
                "--tempo-confronto", "0.05", "--etichetta", "db8"] + comune
        p = subprocess.Popen(argv + ["--paralleli", "1"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        logp = os.path.join(self.d, "confronto.jsonl")
        t0 = time.time()
        while time.time() - t0 < 60 and len([r for r in L.leggi_log(logp) if r.get("scopo") == "confronto_db8"]) < 10:
            time.sleep(0.2)
        p.kill()
        p.wait()
        time.sleep(1.5)
        log = L.leggi_log(logp)
        figli = [r["pid"] for r in log if r.get("tipo") == "imposta" and r.get("pid")]
        with open(traccia) as f:
            ospiti = [int(x) for x in f.read().split()]
        self.assertTrue(figli and ospiti)
        self.assertFalse([x for x in figli + ospiti if vivo(x)], "un figlio o un ospite è sopravvissuto al padre")
        prima = len([r for r in log if r.get("scopo") == "confronto_db8" and r.get("ok")])
        self.assertGreater(prima, 0)
        self.assertLess(prima, 40)
        q = subprocess.run(argv + ["--paralleli", "3"], capture_output=True, text=True, timeout=600)
        self.assertIn("VERDETTO confronto confronto_db8", q.stdout, q.stdout + q.stderr)
        self.assertIn("mancano 0 coppie", q.stdout)
        ok = [r["fen"] for r in L.leggi_log(logp) if r.get("scopo") == "confronto_db8" and r.get("ok")]
        self.assertEqual(sorted(ok), sorted(fens))                 # each once
        with open(os.path.join(self.d, "confronto_db8.json")) as f:
            c = json.load(f)
        self.assertEqual(c["tutte"]["stessa_mossa"], c["tutte"]["mosse_legali"])
        self.assertEqual(c["tutte"]["mosse_legali"], 40)
        self.assertEqual(c["tutte"]["segno_concorde"], c["tutte"]["forti"])
        v = self.run_driver(G.FLAG, "velocita", "--riferimento", rif, "--tempo-velocita", "0.05", "--livelli", "1,2",
                            "--per-motore", "3", "--etichetta", "prova", *comune)
        self.assertEqual(v.returncode, 0, v.stdout + v.stderr)
        with open(os.path.join(self.d, "velocita_prova.json")) as f:
            livelli = json.load(f)["livelli"]
        self.assertEqual([(x["motori"], x["chiamate"]) for x in livelli], [(1, 3), (2, 6)])


def _mingw():
    """(compiler argv, path translator) for x86_64-w64-mingw32-gcc: KR_MINGW, PATH, or WSL on
    Windows; None if there is none (the C host tests are then skipped)."""
    env = os.environ.get("KR_MINGW")
    if env:
        return (json.loads(env) if env.startswith("[") else [env]), (lambda p: p)
    w = shutil.which("x86_64-w64-mingw32-gcc")
    if w:
        return [w], (lambda p: p)
    if os.name == "nt" and shutil.which("wsl"):
        try:
            ok = subprocess.run(["wsl", "-e", "x86_64-w64-mingw32-gcc", "--version"], capture_output=True,
                                timeout=60).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            ok = False
        if ok:
            def wsl(p):
                p = os.path.abspath(p)
                return "/mnt/%s%s" % (p[0].lower(), p[2:].replace("\\", "/"))
            return ["wsl", "-e", "x86_64-w64-mingw32-gcc"], wsl
    return None


class OspiteC(unittest.TestCase):
    """wine/kr_ospite.c compiled with mingw, run against FAKE DLLs (wine/prova): on Windows natively,
    on Linux under wine if present.  The real engine is never involved."""

    @classmethod
    def setUpClass(cls):
        cc = _mingw()
        if cc is None:
            raise unittest.SkipTest("manca x86_64-w64-mingw32-gcc")
        if os.name == "nt":
            cls.lancio = []
        else:
            w = shutil.which("wine64") or shutil.which("wine")
            if not w:
                raise unittest.SkipTest("manca wine")
            cls.lancio = [w]
        gcc, tr = cc
        cls.d = tempfile.mkdtemp()
        cls.app = os.path.join(cls.d, "app")
        eng = os.path.join(cls.app, "engines")
        os.makedirs(eng)

        def compila(*args):
            p = subprocess.run(gcc + [tr(a) if os.path.isabs(a) else a for a in args], capture_output=True, text=True,
                               timeout=300)
            if p.returncode:
                raise AssertionError("compilazione fallita: %s" % p.stderr)
        egdb = os.path.join(cls.app, "egdb64.dll")
        kr = os.path.join(eng, "kr_italian64.dll")
        compila("-shared", "-O2", "-o", egdb, os.path.join(WINE, "prova", "egdb_finto.c"))
        compila("-shared", "-O2", "-o", kr, os.path.join(WINE, "prova", "kr_finto.c"), egdb)
        imp = {}
        for p in (egdb, kr):
            import hashlib
            with open(p, "rb") as f:
                imp[p] = hashlib.sha256(f.read()).hexdigest()
        cls.exe = os.path.join(cls.d, "kr_ospite_prova.exe")
        cls.exe_vero = os.path.join(cls.d, "kr_ospite.exe")
        src = os.path.join(WINE, "kr_ospite.c")
        compila("-O2", "-Wall", "-Wextra", "-Werror", "-mconsole", '-DKR_ATTESO_KR="%s"' % imp[kr],
                '-DKR_ATTESO_EGDB="%s"' % imp[egdb], "-o", cls.exe, src)
        compila("-O2", "-Wall", "-Wextra", "-Werror", "-mconsole", "-o", cls.exe_vero, src)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.d, ignore_errors=True)

    def percorso(self, p):
        return p if os.name == "nt" else "Z:" + p.replace("/", "\\")

    def avvia(self, exe=None, app=None):
        m = O.MotoreOspite(self.lancio + [exe or self.exe, self.percorso(app or self.app)])
        return m

    def test_dialogo(self):
        m = self.avvia()
        pronto = m.avvia()
        self.assertTrue(pronto["cwd"].lower().endswith("engines"))
        self.assertEqual(m.comando("get gametype"), (1, "22"))
        self.assertTrue(m.comando("cwd")[1].lower().endswith("engines"))
        self.assertEqual(m.comando("strano"), (1, 'a"b\\c\nd\te\xe8f'))
        r, s = m.comando("eco " + "x" * 300)                 # the command is cut at 255 bytes
        self.assertEqual((r, len(s)), (255, 251))
        self.assertEqual(m.comando("ignoto"), (0, "?"))
        b = [[0] * 8 for _ in range(8)]
        b[0][1], b[2][3], b[7][7] = 6, 5, 10
        ret, s, dopo, mossa = m.mossa(b, 2, 1.25, 0)
        somma = 6 * 2 + 5 * 20 + 10 * 64
        self.assertEqual(ret, 3)
        self.assertEqual(s, "value=%d, maxtime=1.250, color=2, info=0, moreinfo=0, playnow=0, egdb=42" % somma)
        atteso = [r[:] for r in b]
        atteso[7][7] = 11
        self.assertEqual(dopo, atteso)
        self.assertEqual((mossa["jumps"], mossa["newpiece"], mossa["oldpiece"], mossa["from"], mossa["to"]),
                         (2, 2, 5, [1, 2], [3, 4]))
        self.assertEqual((mossa["path"][11], mossa["del"][1], mossa["delpiece"][11]), ([6, 0], [0, 5], 9))
        self.assertEqual(len(mossa["path"]) + len(mossa["del"]) + len(mossa["delpiece"]), 36)
        m._invia("GETMOVE 1 2")                              # malformed: an error line, the host stays
        self.assertFalse(m._leggi()["ok"])
        m._invia("CHE")
        self.assertFalse(m._leggi()["ok"])
        self.assertTrue(m.ping()["pong"])
        self.assertEqual(m.chiudi(), 0)

    def test_fine_ingresso(self):
        m = self.avvia()
        m.avvia()
        m.p.stdin.close()
        self.assertEqual(m.p.wait(timeout=60), 0)

    def test_eccezione_riportata(self):
        m = self.avvia()
        m.avvia()
        with self.assertRaises(O.OspiteMorto) as e:
            m.comando("crash")
        self.assertEqual(e.exception.dettaglio["codice"], "0xc0000005")
        self.assertEqual(e.exception.codice, 3)
        m = self.avvia()
        m.avvia()
        b = [[0] * 8 for _ in range(8)]
        b[0][0] = 99
        with self.assertRaises(O.OspiteMorto):
            m.mossa(b, 1, 0.1, 0)

    def test_rifiuti(self):
        m = self.avvia(exe=self.exe_vero)                    # the real hashes: the fake DLLs are refused
        with self.assertRaises(O.OspiteMorto) as e:
            m.avvia()
        self.assertIn("impronta diversa", e.exception.motivo)
        self.assertEqual(e.exception.codice, 2)
        m = self.avvia(app=os.path.join(self.d, "manca"))
        with self.assertRaises(O.OspiteMorto) as e:
            m.avvia()
        self.assertIn("manca", e.exception.motivo)

    def test_verifica_ospite(self):
        """The check script of the cluster job (wine/prova/verifica_ospite.py) passes here too."""
        p = subprocess.run([sys.executable, "-I", "-B", os.path.join(WINE, "prova", "verifica_ospite.py"), "--lancio",
                            json.dumps(self.lancio), "--exe-prova", self.exe, "--exe-vero", self.exe_vero,
                            "--app-finta", self.percorso(self.app)], capture_output=True, text=True, timeout=600)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("VERIFICA OSPITE: PASSA", p.stdout)
        self.assertEqual(p.stdout.count(" ok "), 9, p.stdout)

    def test_sonda_con_la_guida(self):
        d = tempfile.mkdtemp()
        try:
            cmd = json.dumps(self.lancio + [self.exe, self.percorso(self.app)])
            p = subprocess.run([sys.executable, "-I", "-B", DRIVER, G.FLAG, "sonda", "--motore", "ospite", "--comando",
                                cmd, "--motore-finto", "{}", "--app", self.app, "--cartella", d,
                                "--cwd", os.path.join(d, "cwd")], capture_output=True, text=True, timeout=600)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertIn("-> 1 22", p.stdout)
            self.assertIn("file nuovi in %s: nessuno" % os.path.join(self.app, "engines"), p.stdout)
        finally:
            shutil.rmtree(d, ignore_errors=True)


class Analisi(unittest.TestCase):
    def test_tabelle_su_registro_inventato(self):
        """The analysis on a made-up log over the real extracts: every table is produced, and an
        engine that scores the proof's move best gets it first everywhere."""
        import io
        import analizza
        import kingsrow_analisi
        tutte = analizza.carica(analizza.ESTRATTI)
        if not tutte:
            self.skipTest("estratti assenti")
        d = tempfile.mkdtemp()
        try:
            with open(os.path.join(d, "convenzioni.json"), "w") as f:
                json.dump({"mappatura": "t0n", "segno": "muove"}, f)
            valori = {}
            for js, _ in analizza.insiemi(tutte).values():
                for j in js:
                    for n in j["nodi_x"]:
                        for c in n["figli"]:
                            # opponent to move: -50 means +50 for X on the proof's move
                            valori[c["nodo"]] = min(valori.get(c["nodo"], 30), -50 if c["prova"] else 30)
            with open(os.path.join(d, "lotto.jsonl"), "w") as f:
                for fen, v in valori.items():
                    f.write(json.dumps({"tipo": "mossa", "ok": True, "fen": fen, "mappatura": "t0n", "scopo": "lotto",
                                        "maxtime": 1.0, "str": "depth 9 value %d" % v}) + "\n")
            out = io.StringIO()
            kingsrow_analisi.tabelle(tutte, out, cartella=d)
            t = out.getvalue()
            self.assertIn("Kingsrow 1 s", t)
            riga = next(x for x in t.splitlines() if x.startswith("| Kingsrow 1 s |"))
            self.assertEqual(riga.count("100%"), 6)   # first and saving on alternatives, three pools
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
