"""Adversarial campaign regressions. No database; only the campaign is changed."""
import importlib.util
import os
import sys
import unittest
import hashlib
import struct
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
from test_campagna import Base, esegui, stato_di, VERIFY
from libcampagna import certificati, config, registro, scheletro as SK
from libcampagna.esegui import Campagna, Eseguibili
from libcampagna.progresso import TracciaRadice


class Review(Base):
    def test_explicit_resource_limits(self):
        self.crea()
        r = registro.Registro(self.st)
        r.rileggi()
        r.scrivi("VIETATA", "e1", "test")
        with mock.patch.object(registro, "MAX_EVENTI", 1, create=True):
            with self.assertRaises(registro.RegistroDanneggiato):
                registro.Registro(self.st).rileggi()
        with mock.patch.object(registro, "MAX_BYTE", 1, create=True):
            with self.assertRaises(registro.RegistroDanneggiato):
                registro.Registro(self.st).rileggi()
        pool = certificati.Pozzo(os.path.join(self.d, "pool"))
        leaf = os.path.join(self.d, "leaf.txt")
        open(leaf, "w").write("CERTIFICATO 1\nistanza astratta\ntipo NON_PERDE\nobiettivo W\nradice u\ndatabase nessuno\ntutte u\nfine\n")
        sha = pool.aggiungi(leaf)
        parent = os.path.join(self.d, "parent.txt")
        open(parent, "w").write("CERTIFICATO 1\nistanza astratta\ntipo NON_PERDE\nobiettivo W\nradice r\ndatabase nessuno\nrif 1 sha256:%s NON_PERDE W u\nuscita u 1\nscelta r u\nfine\n" % sha)
        root = pool.aggiungi(parent)
        with mock.patch.object(certificati, "MAX_CHIUSURA", 1, create=True):
            with self.assertRaises(ValueError):
                pool.chiusura(root)

    def test_killed_fallback_leaves_no_reconstructor(self):
        import subprocess
        import time
        import signal
        from test_campagna import CAMPAGNA
        self.crea()
        r = registro.Registro(self.st)
        r.rileggi()
        r.scrivi("VIETATA", "el", "test")
        pidfile = os.path.join(self.d, "owned-child-pid")
        script = os.path.join(self.d, "reconstructor.py")
        open(script, "w").write("import os,time\nopen(%r,'w').write(str(os.getpid()))\ntime.sleep(120)\n" % pidfile)
        cmd = "%s -I -B %s" % (sys.executable, script)
        p = subprocess.Popen([sys.executable, "-I", "-B", CAMPAGNA, "ripiega", self.st, "--comando", cmd],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        child = None
        try:
            for _ in range(500):
                if os.path.exists(pidfile) and open(pidfile).read():
                    child = int(open(pidfile).read())
                    break
                time.sleep(0.01)
            self.assertIsNotNone(child)
            p.kill()
            p.wait()
            def alive():
                try:
                    data = open("/proc/%d/stat" % child).read()
                    return data[data.rfind(")")+2:].split()[0] != "Z"
                except FileNotFoundError:
                    return False
            for _ in range(100):
                if not alive():
                    break
                time.sleep(0.01)
            self.assertFalse(alive(), "reconstructor survived the driver")
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()
            if child:
                try:
                    os.kill(child, signal.SIGKILL)
                except ProcessLookupError:
                    pass

    def test_creation_is_atomic(self):
        path = os.path.join(os.path.dirname(__file__), "..", "campagna.py")
        spec = importlib.util.spec_from_file_location("campaign_cli_review", path)
        cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        orig = config.crea
        def crash(*args, **kw):
            orig(*args, **kw)
            raise OSError("kill after CONFIG")
        argv = ["crea", self.st, "--scheletro", self.sk0, "--grafo", self.grafo]
        with mock.patch.object(config, "crea", side_effect=crash):
            with self.assertRaises(OSError):
                cli.main(argv)
        self.assertFalse(os.path.exists(os.path.join(self.st, "CONFIG.json")))
        self.assertEqual(cli.main(argv), 0)
        self.assertIsNotNone(stato_di(self.st).scheletro)

    def test_forbidden_has_priority_over_proved(self):
        import types
        fake = types.SimpleNamespace(Modello=type("Model", (), {"__init__": lambda *a: None}),
            impronta=lambda s: s, Grafo=lambda _: object(), Fuori=lambda *a: None, Caratteri=lambda _: None)
        path = os.path.join(os.path.dirname(__file__), "..", "scheletro_libro.py")
        spec = importlib.util.spec_from_file_location("book_review", path)
        mod = importlib.util.module_from_spec(spec)
        with mock.patch.dict(sys.modules, scheletri=fake, libro=types.SimpleNamespace()):
            spec.loader.exec_module(mod)
        v = os.path.join(self.d, "forbidden")
        d = os.path.join(self.d, "proved")
        open(v, "w").write("same\n")
        open(d, "w").write("same\nkept\n")
        class Stop(Exception):
            pass
        def inspect(g, fu, car, model, *args):
            self.assertNotIn("same", model.gratis)
            self.assertIn("same", model.vietate)
            self.assertIn("kept", model.gratis)
            raise Stop()
        with mock.patch.object(mod, "costruisci", side_effect=inspect):
            with self.assertRaises(Stop):
                mod.main(["--cache", "unused", "--succ", "unused", "--risultati", "unused",
                          "--popolazione", "unused", "--obiettivo", "W", "--vietate", v,
                          "--dimostrate", d, "--uscita", "unused"])

    def test_rebuild_timeout_keeps_skeleton(self):
        self.crea()
        r = registro.Registro(self.st)
        r.rileggi()
        r.scrivi("VIETATA", "el", "test")
        before = stato_di(self.st).scheletro
        rc, out = esegui("ripiega", self.st, "--comando", "/bin/sleep 2", "--secondi", "0.05", ok=None)
        self.assertEqual(rc, 1)
        self.assertIn("scaduta", out)
        self.assertEqual(stato_di(self.st).scheletro, before)

    def test_scala_resumes_independent_targets(self):
        import subprocess
        from test_campagna import SOLVER, GESTORE
        dirs = []
        for u in ("e1", "e3"):
            sk = SK.Scheletro("astratta", "W", u)
            sk.uscite[u] = {}
            path = os.path.join(self.d, u + ".sk")
            SK.scrivi(path, sk)
            dest = os.path.join(self.d, u)
            esegui("crea", dest, "--scheletro", path, "--grafo", self.grafo, "--b0", 8,
                   "--fattore-max", 4, "--processi2", 2, "--lavoratore2", "--mib-tabella 16",
                   "--crea2", "--politica pn --finestra 4 --continuazione si --resoconto leggero --dividi utile")
            dirs.append(dest)
        lista = os.path.join(self.d, "list")
        open(lista, "w").write("\n".join(dirs) + "\n")
        cmd = [sys.executable, "-I", "-B", os.path.join(os.path.dirname(__file__), "..", "scala.py"),
               "scala", lista, "--gradino", "1,2,1,1", "--out", os.path.join(self.d, "reports"),
               "--risolutore", SOLVER, "--verificatore", VERIFY, "--gestore", GESTORE]
        r = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for u, dest in zip(("e1", "e3"), dirs):
            self.assertIsNotNone(stato_di(dest).prova(u))
            cfg = config.leggi(dest)
            self.assertEqual(cfg["processi2"], 2)
        # Already solved: another rung cannot run the manager or add a second proof outcome.
        r = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(len(stato_di(dirs[0]).esiti["e1"]), 1)

    def test_checker_composition_boundary(self):
        import subprocess
        graph = "GRAFO 1\nnodo r W -> a\nnodo a B -> u v\nnodo u W -> z\nnodo v W -> z\nnodo z B ->\nfine\n"
        open(self.grafo, "w").write(graph)
        leaf = "CERTIFICATO 1\nistanza astratta\ntipo NON_PERDE\nobiettivo W\nradice u\ndatabase nessuno\nscelta u z\nscelta v z\ntutte z\nfine\n"
        sha = hashlib.sha256(leaf.encode()).hexdigest()
        pkg = os.path.join(self.d, "pkg")
        os.mkdir(pkg)
        member = os.path.join(pkg, sha + ".txt")
        open(member, "w").write(leaf)
        principal = "CERTIFICATO 1\nistanza astratta\ntipo NON_PERDE\nobiettivo W\nradice r\ndatabase nessuno\nrif 1 sha256:%s NON_PERDE W u\nuscita u 1\nuscita v 1\nscelta r a\ntutte a\nfine\n" % sha
        target = os.path.join(pkg, "main.txt")
        def check(data):
            open(target, "w").write(data)
            r = subprocess.run([VERIFY, "cert", "--richiesta", "NON_PERDE", "W", "r", "--grafo", self.grafo,
                                "--pacchetto", pkg, target], capture_output=True, text=True)
            return r.returncode, r.stdout
        self.assertEqual(check(principal)[0], 0)  # v is a checked lemma, not the member's root
        variants = [
            (principal.replace("uscita v 1\n", ""), "E_RISPOSTA_MANCANTE"),
            (principal.replace("tutte a", "scelta a u"), "E_TIPO_NODO"),
            (principal.replace("NON_PERDE W u", "NON_PERDE B u"), "E_RIF_INCOMPATIBILE"),
            (principal.replace("NON_PERDE W u", "NON_PERDE W v"), "E_RIF_INCOMPATIBILE"),
            (principal.replace("uscita v 1", "uscita z 1\nuscita v 1\nuscita v 1"), "E_DUPLICATO"),
            (principal.replace("radice r", "radice a"), "E_RADICE_ERRATA"),
            (principal.removesuffix("fine\n"), "E_FORMATO")]
        for data, code in variants:
            rc, out = check(data)
            self.assertNotEqual(rc, 0)
            self.assertIn(code, out)
        open(member, "w").write(leaf + "# changed bytes\n")
        self.assertIn("E_RIF_MANCANTE", check(principal)[1])

    def test_publication_boundaries_and_full_disk(self):
        self.crea()
        cfg = config.leggi(self.st)
        base = Campagna(self.st, cfg, Eseguibili(VERIFY, VERIFY))
        # Generate once; the worker must never be launched during recovery.
        from test_campagna import SOLVER
        base.exe.risolutore = SOLVER
        source = os.path.join(self.d, "finished")
        import subprocess
        subprocess.run(base.argv1("e1", os.path.join(source, "u")), check=True, capture_output=True)
        open(os.path.join(source, "codice"), "w").write("0\n")
        open(os.path.join(source, "secondi"), "w").write("1\n")
        for cut in range(4):  # before/after verification, pool insertion, certificate event, outcome
            dest = os.path.join(self.d, "cut%d" % cut)
            shutil = __import__("shutil")
            shutil.copytree(self.st, dest)
            c = Campagna(dest, cfg, Eseguibili(SOLVER, VERIFY))
            job = c.p("lavori", c.id1("e1"))
            shutil.copytree(source, job)
            original = c.evento
            calls = 0
            def crash(*fields):
                nonlocal calls
                if calls == cut:
                    raise OSError("synthetic kill")
                calls += 1
                original(*fields)
            with mock.patch.object(c, "evento", side_effect=crash):
                try:
                    c.raccogli1("e1", job, 1)
                except OSError:
                    pass
            # The completion marker can also be stranded immediately before directory rename.
            if cut == 0:
                os.rename(job, job + ".tmp")
            c = Campagna(dest, cfg, Eseguibili(SOLVER, VERIFY))
            with mock.patch("libcampagna.esegui.lancia", side_effect=AssertionError("worker redone")):
                c.fase1(1, max_nuovi=0)
            self.assertIsNotNone(c.st.prova("e1"))
        dest = os.path.join(self.d, "full")
        shutil.copytree(self.st, dest)
        c = Campagna(dest, cfg, Eseguibili(SOLVER, VERIFY))
        job = c.p("lavori", c.id1("e1"))
        shutil.copytree(source, job)
        with mock.patch.object(c.pozzo, "aggiungi", side_effect=OSError(28, "disk full")):
            with self.assertRaises(OSError):
                c.raccogli1("e1", job, 1)
        self.assertIsNone(c.st.prova("e1"))
        c.raccogli1("e1", job, 1)
        self.assertIsNotNone(c.st.prova("e1"))

    def test_binary_bounds_and_text_normalization(self):
        p = os.path.join(self.d, "bad.bin")
        h = bytearray(296)
        h[:8] = b"DAMACERT"
        h[11] = 1
        h[128:136] = struct.pack(">Q", 2**64 - 1)
        h[160:168] = struct.pack(">Q", 256)
        open(p, "wb").write(h)
        with self.assertRaises(ValueError):
            certificati.leggi_testa(p)
        with self.assertRaises(ValueError):
            certificati.impronta(p)
        txt = os.path.join(self.d, "crlf.txt")
        data = b"a" * ((1 << 22) - 1) + b"\r\nb\r\nc\r"
        open(txt, "wb").write(data)
        self.assertEqual(certificati.impronta(txt), hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest())
        pool = certificati.Pozzo(os.path.join(self.d, "pool"))
        with self.assertRaises(ValueError):
            pool.trova("../../CONFIG")

    def test_fallback_impossible_and_deterministic(self):
        self.crea()
        initial = stato_di(self.st).scheletro
        r = registro.Registro(self.st)
        r.rileggi()
        for u in ("el", "e4", "e5"):
            r.scrivi("VIETATA", u, "test")
        from test_campagna import RICOSTRUTTORE
        import subprocess
        only = os.path.join(self.d, "only-el")
        open(only, "w").write("el\n")
        outputs = []
        for i in range(2):
            target = os.path.join(self.d, "rebuilt%d" % i)
            subprocess.run([sys.executable, "-I", "-B", RICOSTRUTTORE, self.cand,
                            "--vietate", only, "--uscita", target], check=True, capture_output=True)
            outputs.append(open(target, "rb").read())
        self.assertEqual(*outputs)
        cmd = "%s -I -B %s %s --vietate {vietate} --uscita {uscita}" % (sys.executable, RICOSTRUTTORE, self.cand)
        rc, _ = esegui("ripiega", self.st, "--comando", cmd, ok=None)
        self.assertNotEqual(rc, 0)
        self.assertEqual(stato_di(self.st).scheletro, initial)

    def test_radice_watchdog(self):
        p = os.path.join(self.d, "trace")
        w = TracciaRadice(p)
        self.assertFalse(w.ferma(30, 99999))
        open(p, "w").write("0 inizio 1000 1 0 28 servizio\n10 fase quiete\n")
        self.assertFalse(w.ferma(30, 99999))
        with open(p, "a") as f:
            f.write("20 radice 10 inf 5 5 1 0 2 3 4\n")
        self.assertFalse(w.ferma(30, 2819))
        self.assertTrue(w.ferma(30, 2820))
        with open(p, "a") as f:
            f.write("1820 radice 9 inf 5 5 2 0 2 4 4")
        self.assertTrue(w.ferma(30, 2820))  # torn tail ignored
        with open(p, "a") as f:
            f.write("\n")
        self.assertFalse(w.ferma(30, 2820))
        with open(p, "a") as f:
            f.write("0 inizio 4000 2 0 28 servizio\n")
        self.assertFalse(w.ferma(30, 99999))  # old run never stops a resumed manager
        self.assertFalse(w.ferma(0, 99999))

    def test_lock_before_repair(self):
        self.crea()
        reg = registro.Registro(self.st)
        self.assertTrue(reg.blocca())
        with open(reg.percorso, "ab") as f:
            f.write(b"partial writer record")
        before = open(reg.percorso, "rb").read()
        esegui("politica", self.st, ok=(3,))
        self.assertEqual(open(reg.percorso, "rb").read(), before)
        os.close(reg._fd)

    def test_root_cannot_change(self):
        self.crea()
        sk = SK.leggi(self.sk0)
        sk = SK.Scheletro("astratta", "W", "e1")
        sk.uscite["e1"] = {}
        SK.scrivi(self.sk0, sk)
        rc, _ = esegui("scheletro", self.st, "--nuovo", self.sk0, ok=None)
        self.assertNotEqual(rc, 0)
        self.assertEqual(Campagna(self.st, config.leggi(self.st)).scheletro().radice, "r")

    def test_forbidden_direct_install(self):
        self.crea()
        r = registro.Registro(self.st)
        r.rileggi()
        r.scrivi("VIETATA", "el", "test")
        rc, _ = esegui("scheletro", self.st, "--nuovo", self.sk0, ok=None)
        self.assertNotEqual(rc, 0)

    def test_stale_fallback_output(self):
        self.crea()
        r = registro.Registro(self.st)
        r.rileggi()
        r.scrivi("VIETATA", "unused", "test")
        os.makedirs(os.path.join(self.st, "ripiego"))
        SK.scrivi(os.path.join(self.st, "ripiego", "scheletro.2.txt"), SK.leggi(self.sk0))
        rc, _ = esegui("ripiega", self.st, "--comando", "/bin/true", ok=None)
        self.assertNotEqual(rc, 0)

    def test_pool_hash_and_existing_bytes(self):
        p = os.path.join(self.d, "cert.txt")
        open(p, "w").write("CERTIFICATO 1\nfine\n")
        pool = certificati.Pozzo(os.path.join(self.d, "pool"))
        with self.assertRaises(ValueError):
            pool.aggiungi(p, "a" * 64)
        sha = certificati.impronta(p)
        os.makedirs(pool.cartella, exist_ok=True)
        open(os.path.join(pool.cartella, sha + ".txt"), "w").write("bad bytes")
        with self.assertRaises(ValueError):
            pool.aggiungi(p, sha)

    def test_cached_check_cannot_prove_another_exit(self):
        self.crea()
        self.esegui("--fase", "1")
        c = Campagna(self.st, config.leggi(self.st), Eseguibili(VERIFY, VERIFY))
        sha = c.st.prova("e1")[1]
        p = c.pozzo.trova(sha)
        with mock.patch.object(c, "leggi_esito", return_value=("NON_PERDE", p, 1)):
            c.raccogli1("wrong_exit", self.d, 0)
        self.assertIsNone(c.st.prova("wrong_exit"))

    def test_missing_proof_stops_without_relaunch(self):
        self.crea()
        self.esegui("--fase", "1")
        c = Campagna(self.st, config.leggi(self.st))
        os.unlink(c.pozzo.trova(c.st.prova("e1")[1]))
        rc, out = self.esegui("--fase", "1", ok=None)
        self.assertNotEqual(rc, 0)
        self.assertIn("certificato", out.lower())

    def test_untrusted_import_cannot_mark_proved(self):
        self.crea()
        other = os.path.join(self.d, "other")
        os.makedirs(other)
        r = registro.Registro(other)
        r.scrivi("VERIFICA", "a" * 64, "VALIDO", "-", "fake")
        r.scrivi("ESITO", "e1", 1, "NON_PERDE", "a" * 64, 1, 0, "node:/lost")
        esegui("unisci", self.st, r.percorso, ok=None)
        self.assertIsNone(stato_di(self.st).prova("e1"))

    def test_unknown_ledger_event_rejected(self):
        self.crea()
        r = registro.Registro(self.st)
        r.rileggi()
        # valid CRC is only an error detector, never an authorization
        body = "%d ESIT0 e1 1 NON_PERDE - 1 0 -" % len(r.righe)
        with open(r.percorso, "a") as f:
            f.write(body + " " + registro.crc(body) + "\n")
        with self.assertRaises(registro.RegistroDanneggiato):
            registro.Registro(self.st).rileggi()


if __name__ == "__main__":
    unittest.main()
