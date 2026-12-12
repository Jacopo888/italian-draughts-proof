"""Read collected data only; no solver run. Usage: python3 ... DIRECTORY."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import statistics as st
import sys

p = Path(sys.argv[1])
rows = json.loads((p / 'profilo.json').read_text())
print((p / 'job.log').read_text().splitlines()[0])
for guide in ('p32', 'model'):
    rs = [r for r in rows if ('_%s_prof_' % guide) in r['tag']]
    groups = defaultdict(list)
    for r in rs: groups[r['tag'].split('_')[0][1:]].append(r)
    print('GUIDA', guide)
    for pieces, group in groups.items():
        cnt, cyc = Counter(), Counter()
        hz = 1
        for r in group:
            text = (p / (r['tag'] + '.stderr')).read_text()
            for line in text.splitlines():
                t = line.split()
                if t[:2] == ['PROFILO', 'hz']: hz = float(t[2])
                elif t[:2] == ['PROFILO', 'sezione']: cyc[t[2]] += int(t[3])
                elif t and t[0] == 'COSTO-FOGLIE':
                    cnt.update({t[i]: int(t[i+1]) for i in range(1, len(t), 2)})
            cnt['expansions'] += int(r['stats'].get('espansioni', 0))
        n, e = cnt['reads'], cnt['expansions']
        ns = lambda name: 1e9 * cyc[name] / hz / max(1, e)
        print(pieces, 'exp', e, 'reads', n, 'reads/exp', round(n/max(1,e),3), 'distinct', cnt['distinct'],
              'hit%', [round(100*cnt[k]/max(1,n),2) for k in ('hits256','hits4096','hits65536')],
              'early%', round(100*cnt['early']/max(1,n),2), 'blocks', cnt['blocks'],
              'checkpoint hit%', round(100*cnt['checkpoint_hits']/max(1,cnt['blocks']),2),
              'builds', cnt['checkpoint_builds'], 'bytes/read', round(cnt['bytes']/max(1,n),2),
              'ns/exp prepare/finish', round(ns('db_iniz_indice'),1), round(ns('db_iniz_decode'),1),
              'ns/read', round((ns('db_iniz_indice')+ns('db_iniz_decode'))*e/max(1,n),1))
        print('SEZIONI ns/esp', ' '.join('%s=%.1f' % (k, ns(k)) for k in cyc if ns(k)>15))
    for kind in ('rel',):
        for rep in (0,1):
            group = [r['stats'] for r in rows if ('_%s_%s_%d' % (guide,kind,rep)) in r['tag'] and int(r['stats'].get('espansioni',0)) >= 100000]
            print('RELEASE', guide, rep, 'n', len(group))
            for key in ('tempo_ricerca','tempo_chiusure','tempo_estrazione','tempo_figli','tempo_totale'):
                a = [int(r[key])/int(r['espansioni']) for r in group]
                print(key, 'us/exp med min max', *[round(x,4) for x in (st.median(a), min(a), max(a))])
