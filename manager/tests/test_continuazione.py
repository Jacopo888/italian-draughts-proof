"""Continuation of paused jobs under the pn policy (docs/worklog/JOB_CONTINUATION.md).

With `crea --continuazione si` the attempts of a node form chains (same lemmas,
same table budget); `esegui --esecutore servizio --sessioni N` keeps the jobs
that end at their budget paused, and the next job of the chain continues the
paused one instead of starting again.  A continued job gives the files of the
job run from the start, so nothing that the manager decides may change:

  for every scenario (abstract graphs whose nodes need several attempts, a real
  position), against the reference run with one process per job (no session):
    - sessions on, the same decided jobs and the same root certificate, and
      sessions really continued (trace);
    - --sessioni 0, --sessioni 1 (abandons by number), --memoria-gb tiny
      (abandons by memory), random abandons (DAMA_GESTORE_PROVA_ABBANDONI),
      sessions dying while paused or answering out of protocol
      (DAMA_SOLVER_GUASTO_SESSIONE): the same;
    - random SIGKILLs of the manager, then of the server's children (running
      jobs and paused sessions): the same root certificate, no process left;
  and with `--continuazione no` the outcome of the oracle (other jobs: other
  certificate, the same truth).  Every LAVORO with a predecessor has its
  predecessor's node, mode, lemmas and table budget and a larger budget.
"""

import os
import random
import signal
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune  # noqa: E402
from comune import (Cartella, Rapporto, avvia, crea, esegui_fino_alla_fine, stato_finale,  # noqa: E402
                    verifica_altrove)

import generatore  # noqa: E402
import oracolo  # noqa: E402
from gestore.principale import carica_stato  # noqa: E402

R = Rapporto("continuazione")
CATENE = [0]   # jobs that continue another one, over all the scenarios
ANTICIPI = [0]
# physical execution variants of the kill scenarios (suffix, extra esegui options)
FISICHE = [("", []), ("_anticipo", ["--anticipa", "si", "--gestione-sessioni", "costo"])]
# docs/worklog/ENGINE_DIAGNOSIS.md: with `--resoconto leggero` in DAMA_GESTORE_CREA every scenario below runs
# with light reports (the attempts that a later job can continue report only their numbers):
# the same properties must hold, sessions or not.
# With `--eredita si` there, every scenario runs with inherited archives as well (an unsolved
# job that reports in full writes what it proved; the next chain of the node and the jobs of
# its children load it).
LEGGERO = "leggero" in comune.CREA
EREDITA = "--eredita" in comune.CREA
DIVIDI = ["--dividi", "utile"] if "--dividi" in comune.CREA else []   # split only when useful (docs/worklog/ENGINE_DIAGNOSIS.md)
FERMA = ['--ferma-anticipi', 'si'] if '--ferma-anticipi' in comune.CREA else []
comune.CREA = []      # this file sets policy and executor itself
comune.ESEGUI = []
PN = ["--politica", "pn", "--continuazione", "si", "--finestra", "4"] + (["--resoconto", "leggero"] if LEGGERO else []) \
    + (["--eredita", "si"] if EREDITA else []) + DIVIDI + FERMA
PN_SENZA = ["--politica", "pn", "--finestra", "4"] + (["--eredita", "si"] if EREDITA else []) + DIVIDI   # no continuation
SERV = ["--esecutore", "servizio", "--processi", "2"]
SESS = SERV + ["--sessioni", "50"]


def grafo(base, seme, n):
    rng = random.Random(seme)
    g = generatore.grafo_casuale(rng, n, p_db=0.0)
    p = os.path.join(base, "grafo_%d.txt" % seme)
    with open(p, "w") as f:
        f.write(g.testo())

    def raggiunti(q):
        vis, coda = {q}, [q]
        while coda:
            for s in g.succ[coda.pop()]:
                if s not in vis:
                    vis.add(s)
                    coda.append(s)
        return len(vis)
    q = max(g.ordine, key=raggiunti)
    return g, q, ["--grafo", p, "--radice", q, "--obiettivo", "W", "--profondita", "1", "--budget", "1",
                  "--budget-max", "16"]


REALE = ["--fen", "B:W22,K14:B5,9", "--obiettivo", "W", "--modo", "certo", "--profondita", "1",
         "--budget", "32", "--budget-max", "1024"]


def esegui(stato, *extra, env=None):
    rc, out, err = esegui_fino_alla_fine(stato, env=env, extra=extra)
    return rc, err


def figli_del_servizio(stato):
    """pids of the children of the `dama_solver servizio` of this state folder."""
    servizi = []
    for pid, lav in comune.processi_lavoro(stato):
        if lav is None:
            servizi.append(pid)
    out = []
    for p in os.listdir("/proc"):
        if not p.isdigit():
            continue
        try:
            ppid = int(open("/proc/%s/stat" % p).read().rsplit(")", 1)[1].split()[1])
        except (OSError, IndexError, ValueError):
            continue
        if ppid in servizi:
            out.append(int(p))
    return out


def orfani(stato):
    fine = time.time() + 10
    while time.time() < fine:
        rimasti = comune.processi_lavoro(stato)
        if not rimasti:
            return []
        time.sleep(0.2)
    return rimasti


def controlla_catene(stato, tag):
    st, _ = carica_stato(stato)
    n = 0
    for id_ in st.ordine_lavori:
        l = st.lavori[id_]
        if l.prec is None:
            continue
        p = st.lavori.get(l.prec)
        ok = p is not None and (p.nodo, p.modo, p.lemmi, p.tabella) == (l.nodo, l.modo, l.lemmi, l.tabella) \
            and p.budget < l.budget <= l.tabella and p.tentativo < l.tentativo
        R.controlla(ok, "%s: LAVORO %s continua %s ma non e' lo stesso lavoro con piu' budget" % (tag, id_[:12], l.prec))
        n += 1
    return n


def eventi(traccia, nome):
    out = []
    try:
        for r in open(traccia):
            t = r.rstrip("\n").split("\t")
            if len(t) >= 2 and t[1] == nome:
                out.append(t[2:])
    except OSError:
        pass
    return out


def scenario(base, nome, opz, rng, atteso=None, controllo_copertura=None):
    rif_stato = os.path.join(base, nome + "_rif")
    crea(rif_stato, *(opz + PN))
    rc, err = esegui(rif_stato, "--esecutore", "processo", "--processi", "2")
    rif = stato_finale(rif_stato)
    lav_rif = carica_stato(rif_stato)[0].ordine_lavori
    R.controlla(rc in (0, 4) and rif[0] in ("NON_PERDE", "PERDE"), "%s: riferimento %d %s %s" % (nome, rc, rif, err[-300:]))
    if atteso is not None:
        R.controlla(rif[0] == atteso, "%s: esito %s, oracolo %s" % (nome, rif[0], atteso))
    prima = verifica_altrove(rif_stato, rif[0], rif[1], os.path.join(base, "altrove"))
    R.controlla(prima == "VALIDO", "%s: certificato della radice altrove: %s" % (nome, prima))
    catene = controlla_catene(rif_stato, nome)
    CATENE[0] += catene
    if nome == "reale":
        R.controlla(catene > 0, "%s: nessun lavoro continua un altro (lo scenario non prova nulla)" % nome)
    R.conta("%s: lavori che continuano un tentativo" % nome, catene)

    def uguale(stato, tag):
        fin = stato_finale(stato)
        lav = carica_stato(stato)[0].ordine_lavori
        R.controlla(fin == rif, "%s %s: certificato della radice %s, riferimento %s" % (nome, tag, fin, rif))
        R.controlla(lav == lav_rif, "%s %s: altri lavori decisi (%d contro %d)" % (nome, tag, len(lav), len(lav_rif)))
        o = orfani(stato)
        R.controlla(not o, "%s %s: processi rimasti %s" % (nome, tag, o))
        return fin == rif and lav == lav_rif

    varianti = [
        ("sessioni", SESS, None),
        ("costo", SESS + ["--gestione-sessioni", "costo"], None),
        ("anticipo", SESS + ["--gestione-sessioni", "costo", "--anticipa", "si"], None),
        ("anticipo_memoria", SESS + ["--gestione-sessioni", "costo", "--anticipa", "si", "--memoria-gb", "0.01"], None),
        ("sessioni_0", SERV + ["--sessioni", "0"], None),
        ("sessioni_1", SERV + ["--sessioni", "1"], None),
        ("memoria", SESS + ["--memoria-gb", "0.0001"], None),
        ("abbandoni", SESS, {"DAMA_GESTORE_PROVA_ABBANDONI": "0.5"}),
        ("muore_sospesa", SESS, {"DAMA_SOLVER_GUASTO_SESSIONE": "muori:50"}),
        ("fuori_protocollo", SESS, {"DAMA_SOLVER_GUASTO_SESSIONE": "spazzatura:50"}),
        ("un_processo", SESS + ["--processi", "1"], None),
    ]
    for tag, extra, env in varianti:
        stato = os.path.join(base, "%s_%s" % (nome, tag))
        crea(stato, *(opz + PN))
        tr = stato + ".traccia"
        rc, err = esegui(stato, *(list(extra) + ["--traccia", tr]), env=env)
        R.controlla(rc in (0, 4), "%s %s: codice %d %s" % (nome, tag, rc, err[-300:]))
        if uguale(stato, tag):
            R.conta("%s: stesso certificato e stessi lavori con %s" % (nome, tag))
        cont = eventi(tr, "continua")
        vive = sum(1 for c in cont if c[-1] == "1")
        abb = eventi(tr, "abbandono")
        ANTICIPI[0] += len(eventi(tr, "anticipo_completo"))
        R.conta("%s %s: continuazioni di sessioni vive" % (nome, tag), vive)
        R.conta("%s %s: sessioni abbandonate" % (nome, tag), len(abb))
        if tag in ("sessioni", "un_processo") and catene > 0:
            if controllo_copertura is None:
                R.controlla(vive > 0, "%s %s: nessuna sessione continuata" % (nome, tag))
            else:
                controllo_copertura(stato, tr, vive)
        if tag == "sessioni_0":
            R.controlla(not cont and not eventi(tr, "sospeso"), "%s: sessioni con --sessioni 0" % nome)
        if tag == "memoria":
            R.controlla(not cont or any(a[1] == "memoria" for a in abb) or vive == 0,
                        "%s memoria: sessioni continuate senza abbandoni per memoria" % nome)
    # The kill scenarios run with the default physical execution and with every experimental
    # one kept in the code: the default must stay covered when an option is added.
    for suff, fis in FISICHE:
        # random SIGKILLs of the manager with sessions on
        stato = os.path.join(base, nome + "_uccisioni" + suff)
        crea(stato, *(opz + PN))
        n = 0
        while n < comune.scala(12):
            p = avvia(stato, extra=SESS + fis)
            try:
                p.wait(timeout=rng.uniform(0.05, 1.0))
                p.stderr.close()
                break
            except subprocess.TimeoutExpired:
                p.send_signal(signal.SIGKILL)
                p.wait()
                p.stderr.close()
                n += 1
                o = orfani(stato)
                R.controlla(not o, "%s uccisioni: processi rimasti dopo l'uccisione: %s" % (nome, o))
        rc, err = esegui(stato, *SESS)
        R.controlla(rc in (0, 4), "%s uccisioni: codice %d %s" % (nome, rc, err[-300:]))
        if uguale(stato, "uccisioni" + suff):
            R.conta("%s%s: stesso certificato dopo %d uccisioni del gestore" % (nome, suff, n))
        # random SIGKILLs of the server's children (running jobs and paused sessions)
        stato = os.path.join(base, nome + "_lavoratori" + suff)
        crea(stato, *(opz + PN))
        p = avvia(stato, extra=SESS + fis)
        from test_interruzioni import uccidi_da_fermo
        uccisi = set()
        while p.poll() is None:
            for pid in figli_del_servizio(stato):
                if rng.random() < 0.3:
                    colpo = uccidi_da_fermo(pid, uccisi)
                    if colpo is not None:
                        uccisi.add(colpo[0])
            time.sleep(rng.uniform(0.01, 0.1))
        err = p.stderr.read()
        p.stderr.close()
        R.controlla(p.returncode in (0, 4), "%s lavoratori: codice %d %s" % (nome, p.returncode, err[-300:]))
        if uguale(stato, "lavoratori" + suff):
            R.conta("%s%s: stesso certificato con %d lavori del servizio uccisi una volta" % (nome, suff, len(uccisi)))
    # without continuation: other jobs, the same truth
    stato = os.path.join(base, nome + "_senza")
    crea(stato, *(opz + PN_SENZA))
    rc, err = esegui(stato, *SERV)
    fin = stato_finale(stato)
    R.controlla(rc in (0, 4) and fin[0] == rif[0], "%s senza continuazione: %s, con %s" % (nome, fin, rif))


def main():
    rng = random.Random(20261114)
    with Cartella("continuazione") as base:
        for seme in (2026, 7, 31)[:comune.scala(3)]:
            g, q, opz = grafo(base, seme, 30)
            atteso = "NON_PERDE" if q in oracolo.np_set(g, "W") else "PERDE"
            scenario(base, "grafo%d" % seme, opz, rng, atteso)
        R.controlla(CATENE[0] > 0, "grafi: nessun lavoro continua un altro (gli scenari non provano nulla)")
        scenario(base, "reale", REALE, rng)
        R.controlla(ANTICIPI[0] > 0, "nessun anticipo completato: la prova deve esercitare l'adozione differita")
        # a catena factor: chains end at 2 x their first budget, then new chains
        g, q, opz = grafo(base, 2026, 30)
        stato = os.path.join(base, "catena2")
        crea(stato, *(opz + PN + ["--catena", "2"]))
        rc, err = esegui(stato, *SESS)
        st, _ = carica_stato(stato)
        R.controlla(all(st.lavori[i].tabella <= 2 * min(l.budget for l in st.lavori.values()
                                                         if l.nodo == st.lavori[i].nodo and l.tabella == st.lavori[i].tabella)
                        for i in st.ordine_lavori), "catena 2: tabella oltre due volte il primo budget della catena")
        atteso = "NON_PERDE" if q in oracolo.np_set(g, "W") else "PERDE"
        R.controlla(rc in (0, 4) and stato_finale(stato)[0] == atteso, "catena 2: %d %s" % (rc, stato_finale(stato)))
        R.conta("catena 2: esito dell'oracolo")
    return R.fine()


if __name__ == "__main__":
    sys.exit(main())
