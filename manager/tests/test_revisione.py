"""Adversarial regressions found in the manager review; no database required."""

import hashlib
import contextlib
import io
import os
import sys
import tempfile
import unittest
import subprocess
import random
import importlib.util
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.environ.get("DAMA_REVISIONE_MANAGER", os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gestore.config import Config
from gestore.principale import Gestore, Stato, Lavoro
from gestore.registro import Voce
from gestore import istantanea, durevole


class RegistroMemoria:
    def __init__(self):
        self.seq = 0

    def scrivi(self, righe):
        out = []
        for tipo, campi in righe:
            self.seq += 1
            out.append(Voce(self.seq, 1, tipo, list(campi)))
        return out


class Revisione(unittest.TestCase):
    def test_last_attempt_of_non_power_chain_reports_in_full(self):
        self.g.cfg.resoconto = "leggero"
        self.g.cfg.crescita = 2
        self.g.cfg.budget_max = 256
        self.assertFalse(self.g.resoconto_pieno(Lavoro("a", "a", "indizi", 1, 1, 1, tabella=3)))
        self.assertTrue(self.g.resoconto_pieno(Lavoro("b", "a", "indizi", 2, 2, 1, tabella=3)))
        self.assertFalse(self.g.continua_nella_catena(Lavoro("b", "a", "indizi", 2, 2, 1, tabella=3)))
        # Beyond budget_max the last budget is clamped to the table, as in decidi_foglia.
        self.assertFalse(self.g.resoconto_pieno(Lavoro("c", "a", "indizi", 512, 10, 1, tabella=768)))

    def test_worker_report_mode_follows_resoconto_pieno(self):
        """docs/worklog/SINGLE_CHAIN.md: the worker's --resoconto must be the manager's decision.  With
        a chain not aligned with the growth factor (finding 14 of MANAGER_REVIEW) the last
        attempt was full for the manager but `leggero` on the worker's command line."""
        self.g.cfg.resoconto = "leggero"
        self.g.cfg.crescita = 2
        self.g.cfg.budget_max = 256
        self.g.cfg.istanza = "astratta"
        self.g.cfg.risolutore = ("0" * 64, "/solver")
        for b, pieno in ((1, False), (2, True)):
            lav = Lavoro("j%d" % b, "a", "indizi", b, b, 1, tabella=3)
            a = self.g.argv_lavoro(lav, "/out")
            self.assertEqual(self.g.resoconto_pieno(lav), pieno)
            self.assertEqual(a[a.index("--resoconto") + 1], "finale" if pieno else "leggero", b)

    def test_kill_records_identity_after_stop(self):
        import test_interruzioni as kills
        node = "b" * 64
        folder = os.path.join(self.tmp.name, node + ".g1.tmp")
        os.mkdir(folder)
        with mock.patch.object(kills, "stato_processo", return_value="T"), \
             mock.patch.object(kills, "cartella_del_processo", return_value=folder), \
             mock.patch.object(kills.os, "kill") as signal:
            self.assertEqual(kills.uccidi_da_fermo(123), (node.encode(), "certa"))
            self.assertEqual(signal.call_args.args[1], kills.signal.SIGKILL)
            signal.reset_mock()
            self.assertIsNone(kills.uccidi_da_fermo(123, {node.encode()}))
            self.assertEqual(signal.call_args.args[1], kills.signal.SIGCONT)
        # The suspended worker's stdout may point to an already packed folder.
        with mock.patch.object(kills, "stato_processo", return_value="T"), \
             mock.patch.object(kills, "cartella_del_processo", return_value=folder + "_gone"), \
             mock.patch.object(kills.os, "kill"):
            self.assertEqual(kills.uccidi_da_fermo(123), (node.encode(), "incerta"))

    def test_worklist_fixed_points_match_scans(self):
        from gestore.superiore import Superiore
        spec = importlib.util.spec_from_file_location("punti", os.path.join(
            os.path.dirname(os.path.dirname(__file__)), "bench", "gestore3_punti.py"))
        work = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(work)
        rng = random.Random(20261115)
        for _ in range(1000):
            g = Superiore(None, "W", "certo")
            n = rng.randrange(2, 45)
            st = {i: rng.choice(("INTERNO", "INTERNO", "APERTO", "FATTO_PE", "FATTO_NP",
                                "TERM_CATTIVO", "TERM_BUONO")) for i in range(n)}
            # Include transpositions, duplicates, self loops and mutually recursive SCCs.
            g.nodi = {i: SimpleNamespace(tratto=rng.choice("WB"), ordine=i,
                                        succ=[rng.randrange(n) for _ in range(rng.randrange(1, 6))])
                      for i in range(n)}
            extra = {i for i in st if st[i] == "APERTO" and rng.random() < .5}
            self.assertEqual(g.punto_fisso_np(st, extra), work.punto_fisso_np(g, st, extra))
            pe = g.punto_fisso_pe(st)
            self.assertEqual(pe, work.punto_fisso_pe(g, st))
            self.assertEqual(g.punto_fisso_indizi(st, pe, extra), work.punto_fisso_indizi(g, st, pe, extra))

    def test_run_ahead_has_no_logical_result_before_exact_adoption(self):
        from gestore.continuo import GestoreContinuo, Dati
        from gestore.esecutore import EsecutoreServizio, Fine
        g = GestoreContinuo(self.tmp.name, anticipa="si")
        g.cfg, g.st = self.g.cfg, self.g.st
        g.cfg.continuazione = "si"
        g.reg = SimpleNamespace(g=1)
        g.cfg.budget_max = 16
        g.max_sessioni = 4
        g.esec = mock.Mock(spec=EsecutoreServizio)
        g.inutile = mock.Mock(return_value=False)
        g.st.lavori["prev"] = Lavoro("prev", "a", "indizi", 4, 1, 1, tabella=16)
        g.st.esiti["prev"] = ("IGNOTO", None, None)
        g.dati["prev"] = Dati()
        g.dati["prev"].esp = 4
        lav = g.catene.successivo("prev")
        self.assertEqual((lav.budget, lav.tabella, lav.prec), (8, 16, "prev"))
        self.assertNotIn(lav.id, g.st.lavori)
        g.catene.lavori[lav.id] = lav
        h = mock.Mock(continuazione=True)
        g.anticipati[lav.id] = h
        g.esec.controlla.return_value = Fine(4, None)
        g.chiudi_cartella = mock.Mock()
        g.catene.adotta()
        self.assertFalse(g.attivi)
        g.catene.raccogli()
        self.assertNotIn(lav.id, g.st.esiti)
        self.assertFalse(g.st.fatti)
        g.chiudi_cartella.assert_called_once()
        # An interrupted speculative job does not use a logical retry.
        g.anticipati[lav.id] = h
        g.esec.controlla.return_value = Fine(None, "9")
        g.catene.raccogli()
        self.assertFalse(g.st.allarmi)
        self.assertNotIn(lav.id, g.st.esiti)
        # Only the exact content-addressed decision adopts the live computation.
        g.anticipati[lav.id] = h
        g.st.lavori[lav.id] = lav
        g.catene.adotta()
        self.assertIs(g.attivi[lav.id], h)
        self.assertNotIn(lav.id, g.catene.lavori)
        self.assertNotIn(lav.id, g.st.esiti)

    def test_benchmark_counts_snapshots_and_discarded_run_ahead(self):
        bench = os.environ.get("DAMA_REVISIONE_BENCH", os.path.join(os.path.dirname(os.path.dirname(__file__)), "bench"))
        spec = importlib.util.spec_from_file_location("analysis", os.path.join(bench, "analizza.py"))
        analysis = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(analysis)
        os.mkdir(self.g.p("registro"))
        st = Stato()
        lid = "0" * 64
        st.applica(Voce(1, 1, "LAVORO", [lid, "a", "indizi", "4", "1", "-"]))
        st.applica(Voce(2, 1, "ESITO", [lid, "IGNOTO", "-", "-"]))
        istantanea.scrivi(self.tmp.name, 2, 1, {"stato": st.a_dati()})
        trace = self.g.p("trace")
        with open(trace, "w") as f:
            f.write("0\tinizio\n0\tlancio\t%s\ta\tindizi\t4\t1\t1\n" % lid[:16])
            f.write("1\tfine\t%s\t1\t1\t0\t10\t4\tNone\t0\n" % lid[:16])
            f.write("1\tanticipo_definizione\tfuture\ta\tindizi\t8\t2\n")
            f.write("2\tanticipo_misura\tfuture\t8\t1\t2\t0\n")
        with mock.patch.object(analysis.FileLavori, "kv", return_value={"espansioni": "4"}):
            r = analysis.analizza(self.tmp.name, trace, self.g.p("missing"), {"P": 1})
        self.assertEqual(r["lavori"]["n"], 1)
        self.assertEqual(r["continuazione"]["espansioni_fatte"], 8)
        self.assertEqual(r["continuazione"]["anticipo_scartate"], 4)
        self.assertEqual(r["lavori"]["somma"]["user"], 3)
    def setUp(self):
        base = os.environ.get("DAMA_GESTORE_TMP")
        if base:
            os.makedirs(base, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(prefix="revisione_", dir=base)
        self.addCleanup(self.tmp.cleanup)
        self.g = Gestore(self.tmp.name, verifica="seriale")
        self.g.cfg = Config()
        self.g.cfg.obiettivo = "W"
        self.g.cfg.verificatore = ("checker", "checker")
        self.g.st = Stato()
        self.g.reg = RegistroMemoria()
        os.mkdir(self.g.p("certificati"))
        # Valid for a (Black with no moves); b is White with no moves, so the
        # same NON_PERDE claim about b is false. The certificate has no b record.
        cert = ("CERTIFICATO 1\nistanza astratta\ntipo NON_PERDE\nobiettivo W\n"
                "radice a\ndatabase nessuno\ntutte a\nfine\n")
        self.sha = hashlib.sha256(cert.encode()).hexdigest()
        with open(self.g.p("certificati", self.sha + ".txt"), "w") as f:
            f.write(cert)
        self.g.st.verifiche[self.sha] = ("VALIDO", "checker", "-")

    def test_cached_verdict_does_not_prove_another_root(self):
        self.g.verifica_e_fatto("a", "NON_PERDE", self.sha)
        self.g.verifica_e_fatto("b", "NON_PERDE", self.sha)
        self.assertIn(("a", "NON_PERDE", self.sha), self.g.st.fatti)
        self.assertNotIn(("b", "NON_PERDE", self.sha), self.g.st.fatti)

    def test_cached_verdict_does_not_prove_another_type(self):
        self.g.verifica_e_fatto("a", "PERDE", self.sha)
        self.assertNotIn(("a", "PERDE", self.sha), self.g.st.fatti)

    def test_queued_claims_are_checked_separately(self):
        self.g.attese[self.sha] = [("a", "NON_PERDE"), ("b", "NON_PERDE")]
        self.g.chiudi_attese(self.sha, True)
        self.assertIn(("a", "NON_PERDE", self.sha), self.g.st.fatti)
        self.assertNotIn(("b", "NON_PERDE", self.sha), self.g.st.fatti)

    def test_replay_does_not_trust_wrong_fact_binding(self):
        self.g.st.fatti.add(("b", "NON_PERDE", self.sha))
        self.assertNotIn("b", self.g.fatti_validi())

    def test_rejected_binding_blocks_lying_job(self):
        self.g.st.lavori["j"] = Lavoro("j", "b", "indizi", 1, 1, 1)
        self.g.st.esiti["j"] = ("NON_PERDE", self.sha, None)
        self.g.verifica_e_fatto("b", "NON_PERDE", self.sha)
        self.assertTrue(self.g.st.fallito("j"))

    def test_compaction_keeps_fallback_after_excluded_snapshot(self):
        os.mkdir(self.g.p("registro"))
        old = istantanea.scrivi(self.tmp.name, 5, 1, {"state": "good"})
        istantanea.scrivi(self.tmp.name, 20, 1, {"state": "excluded"})
        istantanea.scrivi(self.tmp.name, 30, 2, {"state": "good"})
        from gestore.registro import crc
        with open(self.g.p("registro", "registro.2.log"), "w") as f:
            line = "10 2 AVVIO 2 1"
            f.write(line + " " + crc(line) + "\n")
        istantanea.compatta(self.tmp.name, lambda: None)
        self.assertTrue(os.path.exists(old), "compaction deleted the last usable fallback")

    def test_preserved_mtime_does_not_hide_corruption(self):
        path = self.g.cert_path(self.sha)
        s = os.stat(path)
        firme = {self.sha: [s.st_size, s.st_mtime_ns]}
        with open(path, "r+b") as f:
            f.seek(0)
            f.write(b"BROKEN!!!!!")
        os.utime(path, ns=(s.st_atime_ns, s.st_mtime_ns))
        # Filesystems differ in timestamp precision. Force the original stat
        # signature so this exercises the shortcut on every filesystem.
        with mock.patch("gestore.principale.os.stat", return_value=s):
            self.assertFalse(self.g.file_integro(self.sha, path, firme))
        # The current three-field signature, taken from the real file: rewriting it while
        # restoring size and mtime still changes ctime, which utime cannot set back.
        with open(path, "wb") as f:
            f.write(b"CERTIFICATO 1\n")
        os.truncate(path, s.st_size)
        p = os.stat(path)
        firme = {self.sha: [p.st_size, p.st_mtime_ns, p.st_ctime_ns]}
        # an untouched file with its signature is not read again (by design: the shortcut is live)
        self.assertTrue(self.g.file_integro(self.sha, path, firme))
        import time
        time.sleep(0.05)
        with open(path, "r+b") as f:
            f.write(b"X")
        os.utime(path, ns=(p.st_atime_ns, p.st_mtime_ns))
        self.assertEqual(os.stat(path).st_size, p.st_size)
        self.assertFalse(self.g.file_integro(self.sha, path, firme))

    def test_archive_bytes_must_match_the_recorded_hash(self):
        from gestore.continuo import GestoreContinuo
        g = GestoreContinuo(self.tmp.name)
        g.cfg, g.st, g.reg = self.g.cfg, self.g.st, self.g.reg
        g.cfg.sequenza = "fissa"
        os.mkdir(g.p("archivi"))
        os.mkdir(g.p("eredita"))
        archive_sha = "a" * 64
        with open(g.p("archivi", archive_sha + ".bin"), "wb") as f:
            f.write(b"altered archive")
        text = "ARCHIVI 1\narchivio " + archive_sha + "\nfine\n"
        lista = hashlib.sha256(text.encode()).hexdigest()
        with open(g.p("eredita", lista + ".txt"), "w") as f:
            f.write(text)
        g.st.lavori["j"] = Lavoro("j", "a", "indizi", 1, 1, 1, eredita=lista)
        self.assertFalse(g.prepara("j"))

    def test_worker_cannot_use_paths_as_certificate_hashes(self):
        from gestore.continuo import leggi_figli
        bad = "../" * 21 + "x"
        self.assertEqual(len(bad), 64)
        data = leggi_figli("nodo b stato DIMOSTRATO certificato " + bad + " pn 0 dn 99\n")
        self.assertIsNone(data.figli["b"][1])

    def test_zero_length_write_fails(self):
        self.probe_bounded("write_zero")

    def probe_bounded(self, kind):
        try:
            p = subprocess.run([sys.executable, "-I", "-B", __file__, "--negative", kind, self.tmp.name],
                               capture_output=True, text=True, timeout=3)
            self.assertEqual(p.returncode, 0, p.stderr[-1000:])
        except subprocess.TimeoutExpired:
            self.fail("unbounded loop on malformed input: " + kind)

    def test_negative_lengths_do_not_loop(self):
        for kind in ("group", "payload", "pack"):
            with self.subTest(kind=kind):
                self.probe_bounded(kind)

    def test_torn_step_at_every_byte_boundary(self):
        from gestore.registro import _leggi_file, crc
        lines = ["1 1 PASSO 0 0 1", "2 1 LAVORO j a indizi 1 1 -"]
        data = "".join(s + " " + crc(s) + "\n" for s in lines).encode()
        path = self.g.p("torn.log")
        for cut in range(len(data) + 1):
            with open(path, "wb") as f:
                f.write(data[:cut])
            self.assertEqual(len(_leggi_file(path)), 2 if cut == len(data) else 0, cut)

    def test_disk_full_preserves_previous_durable_file(self):
        import errno
        target = self.g.p("durable")
        with open(target, "wb") as f:
            f.write(b"previous")
        real_write = os.write
        n = 0

        def full(fd, data):
            nonlocal n
            n += 1
            if n == 1:
                return real_write(fd, data[:3])
            raise OSError(errno.ENOSPC, "injected disk full")

        with mock.patch("gestore.durevole.os.write", side_effect=full):
            with self.assertRaises(OSError):
                durevole.scrivi_durevole(target, b"replacement")
        with open(target, "rb") as f:
            self.assertEqual(f.read(), b"previous")

    def test_abandoned_session_memory_is_counted_until_release(self):
        from gestore.continuo import GestoreContinuo
        from gestore.esecutore import EsecutoreServizio, Sessione
        e = EsecutoreServizio("unused", [], self.tmp.name)
        e.p = mock.Mock()
        e.p.poll.return_value = None
        e._scrivi = mock.Mock()
        e._leggi = mock.Mock()
        s = Sessione("s", 123, 1048576, e.p, [])
        e.sessioni["s"] = s
        e.abbandona(s)
        g = GestoreContinuo(self.tmp.name)
        g.esec = e
        self.assertEqual(g.memoria_sessioni_gb(), 1.0)
        e._risposta("chiusa s -9")
        self.assertEqual(g.memoria_sessioni_gb(), 0.0)

    def test_slow_release_is_killed_directly_and_still_counted(self):
        from gestore.esecutore import EsecutoreServizio, Sessione
        import signal as sig
        e = EsecutoreServizio("unused", [], self.tmp.name)
        e.p = mock.Mock()
        e.p.poll.return_value = None
        e._scrivi = mock.Mock()
        s = Sessione("s", 4242, 1048576, e.p, [])
        e.sessioni["s"] = s
        e.abbandona(s)
        s.inizio -= 2 * e.tempo_protocollo
        with mock.patch.object(e, "_figlio_vivo", return_value=True), \
             mock.patch("gestore.esecutore.os.kill") as kill:
            e._controlla_protocollo()
        kill.assert_called_once_with(4242, sig.SIGKILL)
        e.p.kill.assert_not_called()          # the other jobs of the server survive
        self.assertIn("s", e.in_chiusura)     # resident until observed dead
        self.assertEqual(sum(x.memoria_kib for x in e.in_chiusura.values()), 1048576)

    def test_cgroup_measurement_bounds_the_model(self):
        from gestore import memoria
        from gestore.continuo import GestoreContinuo
        root = os.path.join(self.tmp.name, "cg")
        # v2: the job's cgroup has the limit, the process sits in a leaf below it
        leaf = os.path.join(root, "pbs", "job1", "leaf")
        os.makedirs(leaf)
        for d, lim in ((leaf, "max"), (os.path.dirname(leaf), str(190 << 30)), (os.path.join(root, "pbs"), "max")):
            with open(os.path.join(d, "memory.max"), "w") as f:
                f.write(lim + "\n")
            with open(os.path.join(d, "memory.stat"), "w") as f:
                f.write("anon %d\nfile %d\nshmem %d\n" % (3 << 30, 100 << 30, 1 << 30))
        proc = os.path.join(self.tmp.name, "cgroup")
        with open(proc, "w") as f:
            f.write("0::/pbs/job1/leaf\n")
        dove = memoria.trova(root, proc)
        self.assertEqual(dove, (os.path.join(os.path.dirname(leaf), "memory.stat"), 2, 190 << 30))
        self.assertEqual(memoria.Misura(dove=dove).gb(), 4.0)        # anon + shmem, not the page cache
        # v1, no limit anywhere: no measurement (an unlimited cgroup is not this job)
        with open(proc, "w") as f:
            f.write("4:memory:/user.slice\n")
        os.makedirs(os.path.join(root, "memory", "user.slice"))
        with open(os.path.join(root, "memory", "user.slice", "memory.limit_in_bytes"), "w") as f:
            f.write("9223372036854771712\n")
        with open(os.path.join(root, "memory", "user.slice", "memory.stat"), "w") as f:
            f.write("total_rss 5\n")
        self.assertIsNone(memoria.trova(root, proc))
        self.assertEqual(memoria.non_recuperabile("rss 1\ntotal_rss 7\ntotal_shmem 3\n", 1), 10)
        # the manager takes max(model, measurement), with the continued session left out of both
        g = GestoreContinuo(self.tmp.name, memoria_gb=10)
        g.cfg, g.st, g.esec = self.g.cfg, self.g.st, None
        g.misura = memoria.Misura(dove=dove)
        self.assertEqual(g.uso_memoria(), 4.0)
        g.st.lavori["j"] = Lavoro("j", "a", "indizi", 1, 1, 1)
        g.attivi["j"] = mock.Mock(memoria_minima_kib=6 << 20)
        self.assertEqual(g.uso_memoria(), 6.0)

    def test_run_ahead_admission_cannot_stall_with_nothing_running(self):
        """--anticipa si reserves the final budget of open chains.  With nothing running, a
        kept session that nobody continues must not block a new chain for ever."""
        import collections
        from gestore.continuo import GestoreContinuo
        from gestore.esecutore import EsecutoreServizio, Sessione
        e = EsecutoreServizio("unused", [], self.tmp.name)
        e.p = mock.Mock()
        e.p.poll.return_value = None
        e._scrivi = mock.Mock()
        e._leggi = mock.Mock()
        g = GestoreContinuo(self.tmp.name, anticipa="si", memoria_gb=3.0)
        g.cfg, g.st = self.g.cfg, self.g.st
        g.cfg.continuazione, g.cfg.sequenza = "si", "fissa"
        g.esec, g.max_sessioni = e, 10
        g.misura.dove = None
        g.fuori_modello_gb = lambda: 0.0   # the stall logic, not the memory of this test process
        g.st.lavori["s"] = Lavoro("s", "a", "indizi", 1000, 1, 1, tabella=4000)
        g.sessioni["s"] = e.sessioni["r1"] = Sessione("r1", 11, 1 << 20, e.p, ["1000"])
        g.st.lavori["nuovo"] = Lavoro("nuovo", "b", "indizi", 1000, 1, 1, tabella=4000)
        g.inutile = mock.Mock(return_value=False)
        g.memoria_lavoro = mock.Mock(return_value=2.0)
        g.coda_fisica = collections.deque(["nuovo"])
        self.assertTrue(g.catene.attivo())
        self.assertFalse(g.attivi or g.anticipati)
        self.assertTrue(g.memoria_libera_per("nuovo"))
        self.assertNotIn("s", g.sessioni)          # dropped to make room: cost, not a stall

    def test_pending_release_does_not_evict_every_session(self):
        from gestore.continuo import GestoreContinuo
        from gestore.esecutore import EsecutoreServizio, Sessione
        e = EsecutoreServizio("unused", [], self.tmp.name)
        e.p = mock.Mock()
        e.p.poll.return_value = None
        e._scrivi = mock.Mock()
        e._leggi = mock.Mock()
        g = GestoreContinuo(self.tmp.name, memoria_gb=2.5)
        g.esec, g.max_sessioni = e, 10
        for i in range(3):
            s = Sessione(str(i), i + 1, 1048576, e.p, [])
            e.sessioni[s.tag] = g.sessioni[s.tag] = s
        g.inutile = mock.Mock(return_value=False)
        g.ordine_sessioni = mock.Mock(return_value=["0", "1", "2"])
        g.gestisci_sessioni()
        self.assertEqual(len(e.in_chiusura), 1)
        self.assertEqual(len(g.sessioni), 2)

    def test_continuation_counts_memory_already_resident(self):
        from gestore.continuo import GestoreContinuo
        g = GestoreContinuo(self.tmp.name)
        g.cfg, g.st = self.g.cfg, self.g.st
        g.st.lavori["j"] = Lavoro("j", "a", "indizi", 1, 1, 1)
        g.attivi["j"] = mock.Mock(memoria_minima_kib=2 << 20)
        g.esec = None
        self.assertEqual(g.uso_memoria(), 2.0)

    def test_physical_priority_does_not_mutate_decided_order(self):
        import collections
        from gestore.continuo import GestoreContinuo
        g = GestoreContinuo(self.tmp.name)
        g.st = self.g.st
        g.st.lavori["new"] = Lavoro("new", "a", "indizi", 1, 1, 1)
        g.st.lavori["cont"] = Lavoro("cont", "b", "indizi", 2, 2, 1, prec="previous")
        g.sessioni["previous"] = mock.Mock(viva=True)
        g.coda_fisica = collections.deque(["new", "cont"])
        self.assertEqual(g.prossimo_fisico(), "new")
        g.gestione_sessioni = "costo"
        self.assertEqual(g.prossimo_fisico(), "cont")
        self.assertEqual(list(g.coda_fisica), ["new", "cont"])

    def test_cost_eviction_preserves_expensive_search(self):
        from gestore.continuo import GestoreContinuo
        from gestore.esecutore import Sessione
        g = GestoreContinuo(self.tmp.name)
        g.st, g.gestione_sessioni = self.g.st, "costo"
        g.st.lavori["cheap"] = Lavoro("cheap", "a", "indizi", 10, 1, 1)
        g.st.lavori["expensive"] = Lavoro("expensive", "b", "indizi", 1000, 1, 1)
        g.sessioni["cheap"] = Sessione("c", 1, 1024, None, ["10"])
        g.sessioni["expensive"] = Sessione("e", 2, 1024, None, ["1000"])
        g.cache_ordine = (g.versione, {"a": 0, "b": 100})
        g.inutile = mock.Mock(return_value=False)
        self.assertEqual(g.ordine_sessioni(), ["cheap", "expensive"])

    def test_log_rejects_a_different_config_identity(self):
        from gestore.registro import RegistroCorrotto
        s = Stato()
        s.applica(Voce(1, 1, "AVVIO", ["1", "1", "a" * 64]))
        s = Stato.da_dati(s.a_dati())
        with self.assertRaises(RegistroCorrotto):
            s.applica(Voce(2, 2, "AVVIO", ["2", "1", "b" * 64]))

    def test_status_does_not_report_an_unchecked_root_as_solved(self):
        from gestore.principale import comando_stato
        from gestore.registro import crc
        for d in ("registro", "lavori", "composizione"):
            os.mkdir(self.g.p(d))
        self.g.cfg.risolutore = ("solver", "solver")
        self.g.cfg.radice = "b"
        durevole.scrivi_durevole(self.g.p("CONFIG"), self.g.cfg.testo())
        durevole.scrivi_durevole(self.g.p("GENERAZIONE"), "0\n")
        with open(self.g.p("LOCK"), "w"):
            pass
        line = "1 1 FATTO b NON_PERDE " + self.sha
        with open(self.g.p("registro", "registro.1.log"), "w") as f:
            f.write(line + " " + crc(line) + "\n")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            comando_stato(self.tmp.name)
        self.assertIn("radice_risolta no", out.getvalue())

    def test_export_pins_files_against_concurrent_compaction(self):
        from gestore.principale import comando_esporta
        from gestore.registro import crc
        for d in ("registro", "lavori", "composizione"):
            os.mkdir(self.g.p(d))
        for seq in (5, 10, 15):
            istantanea.scrivi(self.tmp.name, seq, 1, {"state": "fixture"})
        log = self.g.p("registro", "registro.1.log")
        line = "8 1 AVVIO 1 1"
        with open(log, "w") as f:
            f.write(line + " " + crc(line) + "\n")
        real_write = durevole.scrivi_durevole
        calls = []

        def concurrent_write(path, data, *a, **kw):
            if os.path.basename(path).startswith("istantanea."):
                calls.append(istantanea.compatta(self.tmp.name, lambda: None))
                self.assertTrue(os.path.exists(log), "export lost a source log during its copy")
            return real_write(path, data, *a, **kw)

        dest = self.g.p("export")
        with mock.patch("gestore.durevole.scrivi_durevole", side_effect=concurrent_write):
            comando_esporta(self.tmp.name, dest)
        self.assertTrue(calls)
        self.assertTrue(all(n == 0 for n in calls))
        self.assertGreater(istantanea.compatta(self.tmp.name, lambda: None), 0)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--negative":
        from gestore import pacchi
        from gestore.registro import _leggi_file, crc, RegistroCorrotto
        kind, directory = sys.argv[2:4]
        try:
            if kind == "write_zero":
                with mock.patch("gestore.durevole.os.write", return_value=0):
                    durevole.scrivi_tutto(-1, b"a")
            elif kind == "payload":
                pacchi.scomponi(b"x -5\n")
            elif kind == "group":
                line = "1 1 PASSO 0 0 -1"
                path = os.path.join(directory, "negative.log")
                with open(path, "w") as f:
                    f.write(line + " " + crc(line) + "\n")
                _leggi_file(path)
            else:
                path = os.path.join(directory, "negative.pack")
                prefix = b"PACCO 1 j -1 " + hashlib.sha256(b"").hexdigest().encode() + b"\n"
                # The parser must reject before seeking backwards or growing its index.
                with open(path, "wb") as f:
                    f.write(prefix)
                sys.exit(0 if pacchi.leggi_file_pacco(path)[0] == [] else 1)
        except (ValueError, RegistroCorrotto, OSError):
            sys.exit(0)
        sys.exit(1)
    unittest.main()
