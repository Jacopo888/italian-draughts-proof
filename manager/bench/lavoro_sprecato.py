#!/usr/bin/env python3
"""Disjoint physical accounting of a manager run, before compaction.

    python3 -I -B manager/bench/lavoro_sprecato.py STATE TRACE

The unit is an execution segment, not a distinct search position. A segment which
produces a certificate used by the final closure is credited to the proof. Earlier
unsolved segments stay separate, with their actual session reuse recorded. This is
an attribution of work to jobs, not a claim that all their search nodes are in the
certificate. No expansion is counted twice. Missing physical counters fail closed:
the output says contabilita_completa=false, and lists the unmeasured executions.
"""
import collections
import bisect
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from gestore import durevole, foglie, pacchi
from gestore.config import Config
from gestore.continuo import leggi_figli
from gestore.principale import carica_stato

CATEGORIE = ('prova_finale', 'ignoto_prova_superato', 'prima_divisione',
             'chiuso_da_altro_lavoro', 'alternative_x', 'anticipo_scartato', 'altro')


def perdita_attiva(storia, t):
    """Start of the current irrelevant interval at t, not a previous disconnected visit."""
    k = bisect.bisect_right(storia, t, key=lambda v: v[0]) - 1
    return storia[k][0] if k >= 0 and not storia[k][1] else None


def categoria(*, speculativo, produce, ignoto, superato, nodo_prova, diviso, alternativa):
    if speculativo:
        return 'anticipo_scartato'
    if produce:
        return 'prova_finale'
    if ignoto and superato and nodo_prova and not diviso:
        return 'ignoto_prova_superato'
    if diviso:
        return 'prima_divisione'
    if nodo_prova:
        return 'chiuso_da_altro_lavoro'
    if alternativa:
        return 'alternative_x'
    return 'altro'


def posizioni(percorso, interessano):
    """Only manager nodes occurring in the certificate; memory bounded by |G|."""
    out = set()
    with open(percorso, 'rb') as f:
        h = f.read(256)
        if h.startswith(b'CERTIFICATO'):
            f.seek(0)
            for line in f:
                t = line.split()
                if len(t) >= 2 and t[0] in (b'radice', b'uscita', b'scelta', b'tutte', b'foglia'):
                    k = foglie.chiave(t[1].decode('ascii'))
                    if k in interessano:
                        out.add(k)
        elif h.startswith(b'DAMACERT'):
            if h[16:29] in interessano:
                out.add(h[16:29])
            f.seek(0)
            _, u, m, _, off_u, off_n = foglie._intestazione(f)
            for offset, n, length in ((off_u, u, 20), (off_n, m, 32)):
                for r in foglie._sezione(f, offset, n, length):
                    if r[:13] in interessano:
                        out.add(r[:13])
    return out


def analizza(stato, trace):
    from analizza import leggi_traccia
    ev = leggi_traccia(trace)
    st, _ = carica_stato(stato)
    cfg = Config.leggi(os.path.join(stato, 'CONFIG'))
    rap = {}
    try:
        with open(os.path.join(stato, 'rapporto.txt')) as f:
            for line in f:
                k, _, v = line.rstrip().partition(' ')
                rap.setdefault(k, v)
    except FileNotFoundError:
        pass  # time-limited open runs have no final report
    closed = rap.get('esito') in ('NON_PERDE', 'PERDE')
    certdir = os.path.join(stato, 'certificati')
    chi = set()
    binding = {}
    nodi = {n for n, _ in st.nodi}
    keys = {foglie.chiave(n): n for n in nodi}
    prova = set()
    pos_per_cert = {}
    if closed:
        root = os.path.splitext(os.path.basename(rap['certificato']))[0]
        paths = foglie.chiusura(root, lambda s: durevole.trova_certificato(certdir, s))
        chi = {os.path.splitext(os.path.basename(p))[0] for p in paths}
        for p in paths:
            sha = os.path.splitext(os.path.basename(p))[0]
            binding[sha] = foglie.identita(p)
            pos_per_cert[sha] = {keys[k] for k in posizioni(p, keys)}
            prova.update(pos_per_cert[sha])
    pac = pacchi.Pacchi(stato, -1) if os.path.isdir(os.path.join(stato, 'pacchi')) else None
    dati, owners = {}, {}
    for i in st.ordine_lavori:
        p = os.path.join(stato, 'lavori', i, 'figli.txt')
        if os.path.isfile(p):
            with open(p, 'rb') as f:
                raw = f.read()
        else:
            raw = (pac.leggi(i) or {}).get('figli.txt') if pac and pac.contiene(i) else None
        d = leggi_figli(raw.decode('ascii')) if raw else None
        dati[i[:16]] = d
        claims = ([(st.esiti[i][1], st.esiti[i][0], st.lavori[i].nodo)] if i in st.esiti else [])
        if d:
            claims += [(v[1], {'DIMOSTRATO': 'NON_PERDE', 'CONFUTATO': 'PERDE'}.get(v[0]), n)
                       for n, v in d.figli.items() if v[1]]
        for sha, tipo, n in claims:
            if sha in chi and binding[sha] == (tipo, cfg.obiettivo, foglie.chiave(n)):
                owners.setdefault(sha, i[:16])
    produttori = set(owners.values())
    jobs = {i[:16]: {'id': i, 'nodo': l.nodo, 'modo': l.modo, 'budget': l.budget,
                    'tentativo': l.tentativo, 'esito': st.esiti.get(i, ('INCOMPLETO',))[0],
                    'prec': l.prec[:16] if l.prec else None, 'eredita': l.eredita}
            for i, l in st.lavori.items()}
    ordine = {i[:16]: n for n, i in enumerate(st.ordine_lavori)}
    if len(jobs) != len(st.lavori):
        raise ValueError('job prefix collision')
    for _, e, c in ev:
        if e in ('anticipo_definizione', 'avvio_contabilita') and c[0] not in jobs:
            jobs[c[0]] = {'id': c[0], 'nodo': c[1], 'modo': c[2], 'budget': int(c[3]),
                          'tentativo': int(c[4]), 'esito': 'ANTICIPO', 'prec': None, 'eredita': None}
    genitori = collections.defaultdict(set)
    for n, p in st.nodi:
        if p:
            genitori[n].add(p)
    divisi = {p for _, p in st.nodi if p}

    copre = collections.defaultdict(set)
    for sha, ns in pos_per_cert.items():
        if sha in owners:
            for n in ns:
                copre[n].add(owners[sha])

    def antenati(n):
        seen, todo = set(), list(genitori[n])
        while todo:
            p = todo.pop()
            if p not in seen:
                seen.add(p)
                todo.extend(genitori[p])
        return seen

    def alternativa(n):
        visti, todo = set(), list(genitori[n])
        while todo:
            p = todo.pop()
            if p in visti:
                continue
            visti.add(p)
            if p in prova and p.startswith(cfg.obiettivo + ':'):
                return True
            todo.extend(genitori[p])
        return False

    misure = collections.defaultdict(list)
    lanci = collections.Counter()
    avvii = collections.Counter()
    tempi_lancio, tempi_fine, consumi, prev_rel = {}, {}, {}, {}
    rilevanze = collections.defaultdict(list)
    assenti = []
    for t, e, c in ev:
        if e == 'lancio':
            lanci[c[0]] += 1
            tempi_lancio.setdefault(c[0], t)
        elif e == 'avvio_contabilita':
            avvii[c[0]] += 1
        elif e == 'espansioni_fisiche':
            v = dict(espansioni=int(c[1]), cumulativo=int(c[2]), base=int(c[3]), pausa=int(c[4]), motivo=c[5], t=t)
            if v['espansioni'] < 0:
                raise ValueError('negative physical delta')
            misure[c[0]].append(v)
            tempi_fine[c[0]] = t
        elif e == 'espansioni_assenti':
            assenti.append(c)
        elif e == 'consumo':
            consumi[c[0]] = t
        elif e == 'rilevanza':
            relevant = c[-1] == '1'
            if prev_rel.get(c[0]) != relevant:
                rilevanze[c[0]].append((t, relevant))
            prev_rel[c[0]] = relevant
    for i in lanci.keys() | avvii.keys():
        n = max(lanci[i], avvii[i])
        if len(misure[i]) != n:
            assenti.append([i, 'lanci=%d misure=%d' % (n, len(misure[i]))])
    for i in st.esiti:
        if not misure[i[:16]]:
            assenti.append([i[:16], 'ESITO senza storia fisica nella traccia'])
    if sum(e == 'inizio' for _, e, _ in ev) != 1 or not ev or ev[-1][1] != 'chiusura':
        assenti.append(['traccia', 'richiesta una sola esegui completa, con inizio e chiusura'])
    totali = {k: 0 for k in CATEGORIE}
    righe = []
    per_nodo = collections.defaultdict(list)
    for i, j in jobs.items():
        per_nodo[(j['nodo'], j['modo'])].append(i)
    for ids in per_nodo.values():
        ids.sort(key=lambda i: jobs[i]['tentativo'])
    for i, j in jobs.items():
        n = j['nodo']
        ids = per_nodo[n, j['modo']]
        later = [k for k in ids if jobs[k]['tentativo'] > j['tentativo']]
        cat = categoria(speculativo=j['esito'] == 'ANTICIPO', produce=i in produttori,
                        ignoto=j['esito'] == 'IGNOTO', superato=bool(later), nodo_prova=n in prova,
                        diviso=n in divisi, alternativa=alternativa(n))
        for v in misure[i]:
            # A killed speculative execution stays discarded even if that exact job id
            # is later decided and rerun from scratch (e.g. after invalidation/replay).
            cat_exec = 'anticipo_scartato' if v['motivo'] in ('anticipo_inutile', 'anticipo_scartato') else cat
            r = dict(j, **v, categoria=cat_exec)
            reuse = next((k for k in later if (jobs[k]['prec'] == i or jobs[k]['esito'] == 'ANTICIPO')
                          and any(m['base'] == v['pausa'] and m['base'] > 0 for m in misure[k])), None)
            r['riusate_nel_successore'] = max(0, v['pausa'] - v['base']) if reuse else 0
            r['relatore_non_riusato'] = max(0, v['cumulativo'] - v['pausa']) if v['pausa'] >= 0 else 0
            r['successore_vivo'] = reuse
            storia = rilevanze[n]
            ti = perdita_attiva(storia, v['t'])
            r['ritardo_stop_s'] = round(max(0, v['t'] - ti), 6) if ti is not None and ti <= v['t'] else None
            tc = consumi.get(i, -1)
            ti_consumo = perdita_attiva(storia, tc)
            r['fine_prima_irrilevanza'] = ti_consumo is not None and v['t'] < ti_consumo
            r['consumato_dopo_irrilevanza'] = ti_consumo is not None
            r['produttori_che_coprono_il_nodo'] = sorted(copre[n] - {i})
            r['coperto_da_antenato_g'] = any(jobs[k]['nodo'] in antenati(n) for k in copre[n] - {i})
            totali[cat_exec] += v['espansioni']
            righe.append(r)
    split = []
    for n in sorted(divisi):
        js = [i for i, j in jobs.items() if j['nodo'] == n and dati.get(i)]
        if not js:
            continue
        i = max(js, key=lambda k: ordine.get(k, -1))
        child_jobs = [j for j in jobs.values() if n in genitori[j['nodo']]]
        arch = st.archivi.get(jobs[i]['id'])
        byte = records = hints = caricano = 0
        if arch:
            path = os.path.join(stato, 'archivi', arch + '.bin')
            byte = os.path.getsize(path)
            with open(path, 'rb') as f:
                header = f.read(28)
            if header[:12] == b'ARCHPUNTA1\n\0' and len(header) == 28:
                records, hints = struct.unpack('<QQ', header[12:])
            for j in child_jobs:
                if j['eredita']:
                    with open(os.path.join(stato, 'eredita', j['eredita'] + '.txt')) as f:
                        caricano += any(line.split() == ['archivio', arch] for line in f)
        split.append({'nodo': n, 'tentativo': i, 'espansioni_cumulative': dati[i].esp,
                      'figli_con_numeri': len(dati[i].figli),
                      'espansioni_nei_semi': sum(v[4] for v in dati[i].figli.values()),
                      'lavori_figli_con_archivio': sum(bool(j['eredita']) for j in child_jobs),
                      'archivio_genitore_byte': byte, 'record_non_perde': records, 'indizi': hints,
                      'lavori_figli_che_caricano_archivio_genitore': caricano,
                      'ricevuto': 'stima e budget nel gestore; nessuno stato di ricerca nel worker'
                                  if cfg.eredita == 'no' else 'stima e budget nel gestore; archivio chiuso nel worker'})
    totale = sum(v['espansioni'] for vs in misure.values() for v in vs)
    attribuito = sum(totali.values())
    if totale != attribuito:
        raise ValueError('unassigned expansions: %d' % (totale - attribuito))
    return {'stato': os.path.basename(stato), 'esito': rap.get('esito'), 'chiuso': closed,
            'contabilita_completa': not assenti, 'non_misurati': assenti, 'espansioni_fisiche': totale,
            'categorie': totali, 'certificati_chiusura': len(chi), 'lavori_produttori': len(produttori),
            'nodi_prova': sorted(prova), 'archi_g': sorted([n, p] for n, p in st.nodi if p),
            'provenienza_certificati': owners,
            'nodi_g_nella_prova': len(prova), 'divisioni': split, 'esecuzioni': righe,
            'riusate_sessione': sum(r['riusate_nel_successore'] for r in righe),
            'relatori_non_riusati': sum(r['relatore_non_riusato'] for r in righe)}


if __name__ == '__main__':
    print(json.dumps(analizza(*sys.argv[1:]), sort_keys=True, indent=1))
