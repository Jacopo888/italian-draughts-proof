#!/usr/bin/env python3
"""Small Markdown accounting/yardstick table from one or more downloaded job folders."""
import glob
import gzip
import json
import os
import re
import statistics
import sys


def main(paths):
    complete = True
    groups = {}
    notes = []
    print('| Job / corsa | Nodo | Bersaglio | Esito | Carico | s | Esp. fisiche M | Prova M | IG superato M | Divisione M | Altro certificato M | Alternative X M | Anticipi scartati M | Altro M | Utile G/h (metrica precedente) |')
    print('|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for root in paths:
        loads = {}
        initial_load = None
        node = '?'
        log = os.path.join(root, 'job.log')
        if os.path.exists(log):
            with open(log) as f:
                for line in f:
                    match = re.search(r'^nodo (\S+)', line)
                    if match:
                        node = match[1].split('.')[0]
                    match = re.search(r'carico del nodo: ([0-9.]+)', line)
                    if match and initial_load is None:
                        initial_load = float(match[1])
                    match = re.search(r'^== (\S+) (\S+) \S+ carico ([0-9.]+)', line)
                    if match:
                        loads[match[1], match[2]] = float(match[3])
        for path in sorted(glob.glob(os.path.join(root, '**', 'riassunto.json'), recursive=True)):
            acc = os.path.join(os.path.dirname(path), 'spreco.json')
            if not os.path.exists(acc):
                continue
            with open(path) as f:
                r = json.load(f)
            with open(acc) as f:
                a = json.load(f)
            assert sum(a['categorie'].values()) == a['espansioni_fisiche']
            assert sum(v['espansioni'] for v in a['esecuzioni']) == a['espansioni_fisiche']
            complete &= a['contabilita_completa']
            m = r['meta']
            c = a['categorie']
            old = r['continuazione']
            useful = old['espansioni_fatte'] - old['espansioni_rifatte'] - old['anticipo_scartate']
            useful_h = useful / 1e9 * 3600 / m['wall']
            tag = m['etichetta']
            load = loads.get((m['nome'], tag), initial_load)
            samples = os.path.join(os.path.dirname(path), 'campioni.jsonl.gz')
            if os.path.exists(samples):
                with gzip.open(samples, 'rt') as f:
                    first = json.loads(f.readline())
                load = first.get('carico', load)  # measured at the actual manager start
            valid_time = load is not None and load <= 28
            outcome = a['esito'] if a['chiuso'] else 'APERTO'
            vals = [c[k] / 1e6 for k in ('prova_finale', 'ignoto_prova_superato', 'prima_divisione',
                                        'chiuso_da_altro_lavoro', 'alternative_x', 'anticipo_scartato', 'altro')]
            print('| %s / %s | %s | %s | %s | %s | %.2f | %.3f | %s | %.3f |' %
                  (os.path.basename(root), tag, node, m['nome'], outcome, '?' if load is None else '%.2f%s' % (load, '' if valid_time else '*'),
                   m['wall'], a['espansioni_fisiche'] / 1e6,
                   ' | '.join('%.3f' % v for v in vals), useful_h))
            groups.setdefault((node, m['nome'], tag.rstrip('0123456789'), outcome), []).append((m['wall'], a['espansioni_fisiche'], useful_h, valid_time))
            ignoti = [v for v in a['esecuzioni'] if v['categoria'] == 'ignoto_prova_superato']
            used = sum(v['riusate_nel_successore'] for v in ignoti)
            thrown = sum(v['espansioni'] for v in ignoti) - used
            label = '%s/%s/%s' % (os.path.basename(root), m['nome'], tag)
            notes.append('%s IG sulla prova: riusate %.3f M, non riusate %.3f M.' % (label, used / 1e6, thrown / 1e6))
            for reason in sorted({v['categoria'] for v in a['esecuzioni']}):
                delays = sorted(v['ritardo_stop_s'] for v in a['esecuzioni']
                                if v['categoria'] == reason and v['ritardo_stop_s'] is not None)
                if delays:
                    notes.append('%s ritardo %s: n=%d, mediana %.3f s, p95 %.3f s, max %.3f s.' %
                                 (label, reason, len(delays), statistics.median(delays), delays[(95 * len(delays) - 1) // 100], max(delays)))
            if not a['contabilita_completa']:
                notes.append('DATO INCOMPLETO: ' + str(a['non_misurati']))
    print('\nDispersione: intervallo osservato; una sola corsa non misura la dispersione.')
    print('* Carico >28: tempo escluso dalla dispersione. Carico assente: tempo non attestato.')
    for (node, name, tag, outcome), rows in sorted(groups.items()):
        ws = [r[0] for r in rows if r[3]]
        es = [r[1] / 1e6 for r in rows]
        times = 's non attestati' if not ws else 's %.2f [%.2f, %.2f], n=%d' % (statistics.median(ws), min(ws), max(ws), len(ws))
        us = [r[2] for r in rows if r[3]]
        useful = 'utile G/h non attestato' if not us else 'utile G/h %.3f [%.3f, %.3f]' % (statistics.median(us), min(us), max(us))
        print('%s %s %s %s n=%d: %s; M %.3f [%.3f, %.3f]; %s' %
              (node, name, tag, outcome, len(rows), times, statistics.median(es), min(es), max(es), useful))
    print('\n' + '\n'.join(notes))
    return 0 if complete else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
