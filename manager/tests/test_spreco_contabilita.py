"""Accounting must reconcile actual files, sessions and killed processes; never infer zero."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune
import test_continuazione as tc
sys.path.insert(0, os.path.join(comune.RADICE, 'manager', 'bench'))
import lavoro_sprecato


class Contabilita(unittest.TestCase):
    def test_reconnected_node_does_not_keep_the_previous_stop_delay(self):
        storia = [(1., True), (3., False), (5., True), (8., False)]
        self.assertIsNone(lavoro_sprecato.perdita_attiva(storia, 2.))
        self.assertEqual(lavoro_sprecato.perdita_attiva(storia, 4.), 3.)
        self.assertIsNone(lavoro_sprecato.perdita_attiva(storia, 6.))
        self.assertEqual(lavoro_sprecato.perdita_attiva(storia, 9.), 8.)
        self.assertEqual(lavoro_sprecato.perdita_attiva([(1., True), (1., False)], 1.), 1.)

    def test_exact_partition_and_same_logical_result(self):
        with comune.Cartella('contabilita') as base:
            _, _, opts = tc.grafo(base, 2026, 60)
            opts += ['--politica', 'pn', '--finestra', '4', '--continuazione', 'si',
                     '--resoconto', 'leggero', '--catena', '0', '--opzioni-lavoratore',
                     '--tabella-crescente 4 --voci-tabella 16 --mib-tabella 1']
            results = []
            for tag, hook in [('senza', '0'), ('con', '1'), ('ferma', '1')]:
                state = os.path.join(base, tag)
                trace = state + '.tsv'
                comune.crea(state, *(opts + (['--ferma-anticipi', 'si'] if tag == 'ferma' else [])))
                rc, _, err = comune.esegui_fino_alla_fine(state,
                    extra=['--esecutore', 'servizio', '--processi', '2', '--sessioni', '20',
                           '--anticipa', 'si', '--gestione-sessioni', 'costo', '--traccia', trace],
                    env={'DAMA_GESTORE_CONTABILITA': hook})
                self.assertEqual(rc, 0, err)
                from gestore.principale import carica_stato
                results.append((comune.stato_finale(state), carica_stato(state)[0].ordine_lavori))
                if hook == '1':
                    d = lavoro_sprecato.analizza(state, trace)
                    self.assertTrue(d['contabilita_completa'], d['non_misurati'])
                    self.assertTrue(d['chiuso'])
                    self.assertGreater(d['espansioni_fisiche'], 0)
                    self.assertEqual(sum(d['categorie'].values()), d['espansioni_fisiche'])
                    self.assertEqual(sum(r['espansioni'] for r in d['esecuzioni']), d['espansioni_fisiche'])
                    self.assertGreater(d['categorie']['prova_finale'], 0)
                    if tag == 'con':
                        # A valid certificate claimed for another node must not earn the
                        # claiming job credit in the proof accounting (review's M1 case).
                        from unittest.mock import patch
                        from gestore import durevole, foglie
                        st = carica_stato(state)[0]
                        producers = set(d['provenienza_certificati'].values())
                        candidates = []
                        for sha, owner in d['provenienza_certificati'].items():
                            owner_id = next(i for i in st.ordine_lavori if i[:16] == owner)
                            cert = durevole.trova_certificato(os.path.join(state, 'certificati'), sha)
                            tipo, _, key = foglie.identita(cert)
                            for bad in st.ordine_lavori[:st.ordine_lavori.index(owner_id)]:
                                if bad in st.esiti and bad[:16] not in producers and foglie.chiave(st.lavori[bad].nodo) != key:
                                    candidates.append((bad, sha, tipo))
                        self.assertTrue(candidates, 'no adversarial claim coverage')
                        bad, sha, tipo = candidates[0]
                        old = st.esiti[bad]
                        st.esiti[bad] = tipo, sha, old[2]
                        with patch.object(lavoro_sprecato, 'carica_stato', return_value=(st, None)):
                            forged = lavoro_sprecato.analizza(state, trace)
                        self.assertNotIn(bad[:16], forged['provenienza_certificati'].values())
                        st.esiti[bad] = old
                    # Removing one physical observation must invalidate completeness.
                    with open(trace) as f:
                        lines = f.readlines()
                    omitted = next(n for n, line in enumerate(lines) if '\tespansioni_fisiche\t' in line)
                    with open(trace, 'w') as f:
                        f.writelines(lines[:omitted] + lines[omitted + 1:])
                    self.assertFalse(lavoro_sprecato.analizza(state, trace)['contabilita_completa'])
                    with open(trace, 'w') as f:
                        f.write('')
                    self.assertFalse(lavoro_sprecato.analizza(state, trace)['contabilita_completa'],
                                     'a missing execution history was declared complete')
            for r in results[1:]:
                self.assertEqual(results[0], r)


if __name__ == '__main__':
    unittest.main()
