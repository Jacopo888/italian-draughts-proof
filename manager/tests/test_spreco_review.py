"""Adversarial reproducers of docs/worklog/WASTED_WORK.md; no database required."""
import hashlib
import os
import subprocess
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune
sys.path.insert(0, os.environ.get('DAMA_SPRECO_MANAGER', os.path.join(comune.RADICE, 'manager')))
from gestore import libro_guida
from gestore.config import Config, Libro, ErroreConfig, TABELLA_UNICA
from gestore.continuo import GestoreContinuo
from gestore.principale import Gestore, Fermata, Lavoro


class RevisioneSpreco(unittest.TestCase):
    def setUp(self):
        os.makedirs(comune.TMP, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=comune.TMP)
        self.addCleanup(self.tmp.cleanup)
        self.d = self.tmp.name

    def hints(self, text):
        p = os.path.join(self.d, 'libro.txt')
        with open(p, 'w') as f:
            f.write(text)
        return p

    def test_manager_rejects_worker_invalid_hints(self):
        for line in ['pos garbage 1', 'pos W:W1:B5 1', 'pos W:W21:B21 1',
                     'pos W:W21:B5 100001', 'pos W:W21:B5 1 -1', 'fine junk']:
            with self.subTest(line=line):
                p = self.hints('SUGGERIMENTI 1\n' + line + '\nfine\n' if not line.startswith('fine')
                               else 'SUGGERIMENTI 1\n' + line + '\n')
                with self.assertRaises(libro_guida.ErroreLibro):
                    libro_guida.leggi(p)

    def test_manager_bounds_hint_file_before_read(self):
        import tracemalloc
        p = self.hints('SUGGERIMENTI 1\nfine\n')
        # Sparse file; the reader must reject from fstat, without allocating its contents.
        with open(p, 'r+b') as f:
            f.truncate((256 << 20) + 1)
        tracemalloc.start()
        try:
            with self.assertRaises(libro_guida.ErroreLibro):
                libro_guida.leggi(p)
            self.assertLess(tracemalloc.get_traced_memory()[1], 8 << 20,
                            'oversized input was allocated before rejection')
        finally:
            tracemalloc.stop()

    def test_config_rejects_invalid_book_parameters(self):
        for attr, v in [('passo', 0), ('fattore', 0), ('livelli', 9), ('seme', 65),
                        ('semplifica', 10001), ('sha', 'z' * 64)]:
            with self.subTest(attr=attr):
                c = Config()
                c.politica = 'pn'
                c.libro = Libro('a' * 64)
                setattr(c.libro, attr, v)
                c.verificatore = c.risolutore = ('a' * 64, '/x')
                p = os.path.join(self.d, 'CONFIG')
                with open(p, 'w') as f:
                    f.write(c.testo())
                with self.assertRaises(ErroreConfig):
                    Config.leggi(p)

    def test_book_change_after_cached_guide_is_rejected(self):
        p = self.hints('SUGGERIMENTI 1\npos W:W21:B5 30\nfine\n')
        g = GestoreContinuo(self.d)
        g.cfg = Config()
        g.cfg.libro = Libro(libro_guida.leggi(p)[1])
        libro_guida.guida_di(g)
        with open(p, 'w') as f:
            f.write('SUGGERIMENTI 1\npos W:W21:B5 90\nfine\n')
        l = Lavoro('a' * 64, 'W:W21:B5', 'indizi', 1, 1, 1)
        g.st = SimpleNamespace(lavori={l.id: l})
        with self.assertRaises(Fermata):
            g.prepara(l.id)

    def test_create_checks_the_copied_book_content(self):
        from unittest.mock import patch
        from gestore import durevole
        from gestore.principale import main
        p = self.hints('SUGGERIMENTI 1\npos W:W21:B5 30\nfine\n')
        orig = durevole.copia_durevole

        def changed_copy(src, dst):
            if src == p:
                with open(dst, 'w') as f:
                    f.write('SUGGERIMENTI 1\npos W:W21:B5 90\nfine\n')
            else:
                orig(src, dst)
        state = os.path.join(self.d, 'state')
        with patch.object(durevole, 'copia_durevole', side_effect=changed_copy):
            rc = main(['crea', state, '--fen', 'W:W21:B5', '--obiettivo', 'W',
                       '--politica', 'pn', '--libro', p, '--risolutore', comune.SOLVER,
                       '--verificatore', comune.VERIFY])
        self.assertEqual(rc, 2)
        self.assertFalse(os.path.exists(os.path.join(state, 'CONFIG')))

    def test_book_change_during_read_is_rejected(self):
        from unittest.mock import patch
        p = self.hints('SUGGERIMENTI 1\npos W:W21:B5 30\nfine\n')
        original = libro_guida.leggi
        def changed(path):
            result = original(path)
            self.hints('SUGGERIMENTI 1\npos W:W21:B5 900\nfine\n')
            return result
        with patch.object(libro_guida, 'leggi', side_effect=changed):
            with self.assertRaises(libro_guida.ErroreLibro):
                libro_guida.Guida(p, 'W', 30, 4, 3)

    def test_create_rejects_malformed_copied_book(self):
        from unittest.mock import patch
        from gestore import durevole
        from gestore.principale import main
        p = self.hints('SUGGERIMENTI 1\npos W:W21:B5 30\nfine\n')
        orig = durevole.copia_durevole
        for n, contents in enumerate((b'SUGGERIMENTI 1\npos garbage 1\nfine\n', b'\xff')):
            def changed_copy(src, dst):
                if src == p:
                    with open(dst, 'wb') as f:
                        f.write(contents)
                else:
                    orig(src, dst)
            state = os.path.join(self.d, 'malformed%d' % n)
            with self.subTest(contents=contents), patch.object(durevole, 'copia_durevole', side_effect=changed_copy):
                rc = main(['crea', state, '--fen', 'W:W21:B5', '--obiettivo', 'W',
                           '--politica', 'pn', '--libro', p, '--risolutore', comune.SOLVER,
                           '--verificatore', comune.VERIFY])
                self.assertEqual(rc, 2)
                self.assertFalse(os.path.exists(os.path.join(state, 'CONFIG')))

    def test_export_preserves_the_book_needed_to_resume(self):
        from gestore.principale import main
        p = self.hints('SUGGERIMENTI 1\npos W:W21:B5 30\nfine\n')
        source, dest = os.path.join(self.d, 'source'), os.path.join(self.d, 'dest')
        self.assertEqual(main(['crea', source, '--fen', 'W:W21:B5', '--obiettivo', 'W',
                               '--politica', 'pn', '--libro', p, '--risolutore', comune.SOLVER,
                               '--verificatore', comune.VERIFY]), 0)
        self.assertEqual(main(['esporta', source, dest, '--pacchi']), 0)
        self.assertTrue(os.path.exists(os.path.join(dest, 'libro.txt')))
        with open(os.path.join(dest, 'libro.txt'), 'rb') as f, open(p, 'rb') as original:
            self.assertEqual(f.read(), original.read())
        c = Config.leggi(os.path.join(dest, 'CONFIG'))
        self.assertEqual(libro_guida.leggi(os.path.join(dest, 'libro.txt'))[1], c.libro.sha)

    def memory(self, opts):
        g = Gestore(self.d)
        c = g.cfg = Config()
        c.politica, c.continuazione, c.catena_unica = 'pn', 'si', 'si'
        c.resoconto, c.budget_max = 'completo', 256000000
        c.opzioni_lavoratore = opts.split()
        g.sessioni_attive = lambda: True
        return g

    def test_growing_default_cap_counts_reporter_copy(self):
        g = self.memory('--tabella-crescente 500000')
        self.assertGreaterEqual(g.memoria_lavoro(64000000, pieno=True, copia=True)
                                - g.memoria_lavoro(64000000, pieno=True), 1.0)

    def test_reservation_cannot_hide_current_reporter(self):
        g = self.memory('--tabella-crescente 500000 --mib-tabella-max 4096')
        l = Lavoro('a' * 64, 'W:W21:B5', 'indizi', 128000000, 1, 1, tabella=TABELLA_UNICA)
        self.assertGreaterEqual(g.memoria_tentativo(l, 256000000), g.memoria_tentativo(l))

    def test_single_chain_requires_a_valid_growth_threshold(self):
        for n in (-1, 1 << 64):
            g = self.memory('--tabella-crescente %d' % n)
            with self.assertRaises(ErroreConfig):
                g.cfg.controlla_catena_unica()

    def test_old_configs_and_both_features_round_trip(self):
        for version in range(1, 8):
            c = Config()
            c.verificatore = c.risolutore = ('a' * 64, '/x')
            if version >= 2:
                c.politica = 'pn'
            if version >= 3:
                c.continuazione = 'si'
            if version >= 4:
                c.dividi = 'utile'
            if version >= 5:
                c.libro = Libro('ab' * 32, seme=4, semplifica=40)
            if version >= 6:
                c.catena_unica = 'si'
                c.opzioni_lavoratore = '--tabella-crescente 4'.split()
            if version >= 7:
                c.ferma_anticipi = 'si'
            p = os.path.join(self.d, 'CONFIG')
            with open(p, 'w') as f:
                f.write(c.testo())
            self.assertEqual(c.versione(), version)
            self.assertEqual(Config.leggi(p).testo(), c.testo())

    def test_config7_without_book_or_single_chain(self):
        c = Config()
        c.politica, c.continuazione, c.ferma_anticipi = 'pn', 'si', 'si'
        c.verificatore = c.risolutore = ('a' * 64, '/x')
        p = os.path.join(self.d, 'CONFIG')
        with open(p, 'w') as f:
            f.write(c.testo())
        self.assertEqual(Config.leggi(p).testo(), c.testo())
        self.assertIn('libro -\ncatena_unica no\nferma_anticipi si\n', c.testo())

    def test_stops_only_running_unplanned_run_ahead(self):
        from unittest.mock import Mock, patch
        from gestore.anticipo_catene import AnticipoCatene
        g = SimpleNamespace(cfg=Config(), st=SimpleNamespace(lavori={'deciso': object()}),
                            anticipati={i: object() for i in ('deciso', 'aperto', 'finito')},
                            motivo_inutile=lambda *_, **__: 'stato_logico', cartella_tmp=lambda i: os.path.join(self.d, i),
                            esec=SimpleNamespace(controlla=lambda h: 1 if h is g.anticipati['finito'] else None))
        a = AnticipoCatene(g)
        a.lavori = {i: SimpleNamespace(budget=1) for i in g.anticipati}
        with patch('gestore.anticipo_catene.contabilita.ferma') as stop:
            a.annulla_inutili()
            stop.assert_not_called()
            g.cfg.ferma_anticipi = 'si'
            handle = g.anticipati['aperto']
            a.annulla_inutili()
            stop.assert_called_once_with(g, 'aperto', handle, 'anticipo_inutile')
            self.assertEqual(set(g.anticipati), {'deciso', 'finito'})

    def test_run_ahead_at_chain_end_is_still_a_useful_job(self):
        from unittest.mock import Mock, patch
        from gestore.superiore import APERTO
        g = GestoreContinuo(self.d)
        g.cfg = Config()
        g.cfg.politica, g.cfg.continuazione, g.cfg.ferma_anticipi = 'pn', 'si', 'si'
        g.cfg.budget_max = 16
        lav = Lavoro('a' * 64, 'n', 'indizi', 16, 5, 1, tabella=16)
        g.catene.lavori[lav.id] = lav
        g.anticipati[lav.id] = object()
        g.st = SimpleNamespace(lavori={}, lavori_di=lambda *_: [])
        g.G = SimpleNamespace(rilevanti=lambda *_: ['n'])
        g.cache_val = (g.versione, {}, {'n': APERTO}, set(), set())
        g.esec = SimpleNamespace(controlla=lambda _: None)
        g.cartella_tmp = lambda i: os.path.join(self.d, i)
        self.assertTrue(g.inutile(lav.id), 'its session cannot continue beyond the table')
        with patch('gestore.anticipo_catene.contabilita.ferma') as stop:
            g.catene.annulla_inutili()
            stop.assert_not_called()  # the current full-report job can still be adopted
        self.assertIn(lav.id, g.anticipati)

    def test_irrelevant_open_session_is_kept_for_a_decided_successor(self):
        from unittest.mock import Mock
        from gestore.superiore import APERTO
        g = GestoreContinuo(self.d)
        g.cfg = Config()
        g.cfg.politica, g.cfg.continuazione = 'pn', 'si'
        first = Lavoro('a' * 64, 'n', 'indizi', 1, 1, 1, tabella=16)
        g.st = SimpleNamespace(lavori={first.id: first}, lavori_di=Mock(return_value=[]))
        g.cache_val = (g.versione, {}, {'n': APERTO}, set(), set())
        g.G = SimpleNamespace(rilevanti=lambda *_: [])
        self.assertFalse(g.inutile(first.id))
        g.cfg.ferma_anticipi = 'si'
        self.assertTrue(g.inutile(first.id))
        nxt = Lavoro('b' * 64, 'n', 'indizi', 2, 2, 1, tabella=16, prec=first.id)
        g.st.lavori_di.return_value = [nxt]
        self.assertFalse(g.inutile(first.id), 'fixed sequence needs this continuation result')

    def worker(self, hints, folder, executor=None, *, sospendibile=False, sessione=None, budget=1):
        args = [comune.SOLVER, 'risolvi', '--fen', 'W:W21:B5', '--obiettivo', 'W',
                '--max-espansioni', str(budget), '--mib-tabella', '1', '--mib-archivio', '1',
                '--libro-suggerimenti', hints, '--uscita', folder]
        if executor is None:
            return subprocess.run(args, capture_output=True, timeout=10).returncode
        os.mkdir(folder)
        h = executor.avvia(args, folder, self.d, sospendibile=sospendibile, sessione=sessione)
        end = time.monotonic() + 10
        while time.monotonic() < end:
            r = executor.controlla(h)
            if r is not None:
                return r.codice
            executor.attendi(0.01)
        self.fail('worker timeout')

    def test_worker_rejects_malformed_metadata(self):
        for n, text in enumerate(['SUGGERIMENTI 1\nfine junk\n',
                                  'SUGGERIMENTI 1\npos W:W21:B5 30 -1\nfine\n']):
            p = self.hints(text)
            self.assertEqual(self.worker(p, os.path.join(self.d, 'w%d' % n)), 2)

    def test_server_book_cache_checks_ctime(self):
        from gestore.esecutore import EsecutoreServizio
        e = EsecutoreServizio(comune.SOLVER, [], self.d)
        self.addCleanup(e.chiudi)
        p = self.hints('SUGGERIMENTI 1\npos W:W21:B5 30\nfine\n')
        old = os.stat(p)
        self.assertIn(self.worker(p, os.path.join(self.d, 'a'), e, sospendibile=True), (0, 4))
        self.assertTrue(e.sessioni, 'test did not create a suspended session')
        s = next(iter(e.sessioni.values()))
        p = self.hints('SUGGERIMENTI 1\npos W:W21:B5 90\nfine\n')
        os.utime(p, ns=(old.st_atime_ns, old.st_mtime_ns))
        self.assertIn(self.worker(p, os.path.join(self.d, 'b'), e, sessione=s, budget=2), (0, 4))
        with open(os.path.join(self.d, 'b', 'configurazione.txt')) as f:
            self.assertIn(libro_guida.leggi(p)[1], f.read())

    def test_stopped_counter_is_exact_and_process_is_reaped(self):
        from gestore import contabilita, traccia
        from gestore.esecutore import EsecutoreLocale
        from unittest.mock import patch
        code = ('import ctypes,os,signal,sys; c=ctypes.c_uint64(23); '
                'open(sys.argv[1],"w").write("%d %d 17"%(os.getpid(),ctypes.addressof(c))); signal.pause()')
        e = EsecutoreLocale()
        h = e.avvia([sys.executable, '-c', code, os.path.join(self.d, 'contatore.txt')], self.d, self.d)
        self.addCleanup(e.annulla, h)
        end = time.monotonic() + 5
        while contabilita.descrittore(self.d) is None and time.monotonic() < end:
            time.sleep(0.01)
        path = os.path.join(self.d, 'trace')
        traccia.apri(path)
        try:
            with patch.dict(os.environ, {'DAMA_GESTORE_CONTABILITA': '1'}):
                g = SimpleNamespace(esec=e, cartella_tmp=lambda _: self.d)
                contabilita.ferma(g, 'a' * 64, h, 'test')
        finally:
            traccia.chiudi()
        self.assertIsNotNone(h.p.poll())
        with open(path) as f:
            self.assertIn('\tespansioni_fisiche\t' + 'a' * 16 + '\t6\t', f.read())

    def test_disabled_accounting_only_calls_the_original_cancellation(self):
        from gestore import contabilita
        from unittest.mock import Mock, patch
        g, handle = Mock(), object()
        with patch.dict(os.environ, {'DAMA_GESTORE_CONTABILITA': '0'}), \
                patch.object(contabilita, 'descrittore', side_effect=AssertionError('counter read')), \
                patch.object(contabilita, 'identita', side_effect=AssertionError('proc read')), \
                patch.object(contabilita.traccia, 'evento', side_effect=AssertionError('trace write')):
            contabilita.ferma(g, 'a' * 64, handle, 'test')
            contabilita.completa(g, 'a' * 64, object())
        g.esec.annulla.assert_called_once_with(handle)
        g.cartella_tmp.assert_not_called()

    def test_benchmark_releases_slots_of_cancelled_run_ahead(self):
        from gestore.principale import main
        sys.path.insert(0, os.path.join(comune.RADICE, 'manager', 'bench'))
        import analizza
        graph = os.path.join(self.d, 'graph.txt')
        with open(graph, 'w') as f:
            f.write('GRAFO 1\nnodo r W -> a\nnodo a B -> r\nfine\n')
        state = os.path.join(self.d, 'state')
        self.assertEqual(main(['crea', state, '--grafo', graph, '--radice', 'r', '--obiettivo', 'W',
                               '--risolutore', comune.SOLVER, '--verificatore', comune.VERIFY]), 0)
        trace = os.path.join(self.d, 'trace')
        with open(trace, 'w') as f:
            f.write('0\tinizio\tx\n'
                    '0\tlancio\taaaaaaaaaaaaaaaa\tr\tindizi\t1\t1\t1\tanticipo\n'
                    '0\tlancio\tbbbbbbbbbbbbbbbb\tr\tindizi\t1\t1\t2\n'
                    '1\tfermata_fisica\taaaaaaaaaaaaaaaa\tanticipo_inutile\n'
                    '1\tanticipo_incompleto\taaaaaaaaaaaaaaaa\t1\n'
                    '1\tanticipo_annullato\taaaaaaaaaaaaaaaa\n'
                    '3\tfine\tbbbbbbbbbbbbbbbb\t3\t0\t0\t1\t0\tNone\t0\n'
                    '4\tchiusura\n')
        data = analizza.analizza(state, trace, os.path.join(self.d, 'no_samples'), {'P': 2})
        schedule = data['programmazione']
        self.assertEqual(schedule['slot_s'], 8)
        self.assertEqual(schedule['occupati_s'], 4)  # two slots to t=1; one to t=3
        self.assertEqual(sum(schedule['liberi_s'].values()), 4)
        self.assertEqual(schedule['anticipati_fermati'], 1)

    def test_stopped_counter_counts_reporter_copy(self):
        from gestore import contabilita, traccia
        from gestore.esecutore import EsecutoreLocale
        from unittest.mock import patch
        code = '''import ctypes,os,signal,sys
c=ctypes.c_uint64(23)
open(sys.argv[1], 'w').write('%d %d 17' % (os.getpid(), ctypes.addressof(c)))
owner=os.getpid()
p=os.fork()
if p == 0:
    ctypes.CDLL(None).prctl(1, 9, 0, 0, 0)
    if os.getppid() != owner: os._exit(99)
    c.value=31
    open(sys.argv[2]+'.tmp', 'w').write(str(os.getpid()))
    os.rename(sys.argv[2]+'.tmp', sys.argv[2])
signal.pause()
'''
        e = EsecutoreLocale()
        ready = os.path.join(self.d, 'reporter')
        h = e.avvia([sys.executable, '-c', code, os.path.join(self.d, 'contatore.txt'), ready], self.d, self.d)
        self.addCleanup(e.annulla, h)
        end = time.monotonic() + 5
        while (not os.path.exists(ready) or os.path.getsize(ready) == 0) and time.monotonic() < end:
            time.sleep(0.01)
        self.assertTrue(os.path.exists(ready))
        with open(ready) as f:
            child = int(f.read())
        path = os.path.join(self.d, 'trace')
        traccia.apri(path)
        try:
            with patch.dict(os.environ, {'DAMA_GESTORE_CONTABILITA': '1'}):
                g = SimpleNamespace(esec=e, cartella_tmp=lambda _: self.d)
                contabilita.ferma(g, 'a' * 64, h, 'test')
        finally:
            traccia.chiudi()
            try:
                os.kill(child, 9)
            except ProcessLookupError:
                pass
        with open(path) as f:
            # (23 - 17) in the parent plus (31 - 23) in its private reporter.
            self.assertIn('\tespansioni_fisiche\t' + 'a' * 16 + '\t14\t', f.read())


if __name__ == '__main__':
    unittest.main()
