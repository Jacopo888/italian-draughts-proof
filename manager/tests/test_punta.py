"""The two manager options of docs/worklog/ENGINE_DIAGNOSIS.md.

1. `crea --perdite indizio`: a run stops with outcome PERDE_INDIZIO as soon as the hints
   (database labels of loss that no certificate backs, jobs ended PERDE_INDIZIO) say that
   the root cannot be proved NON_PERDE, instead of working in mode `certo` towards a PERDE
   certificate.  On random abstract graphs whose database lines are TRUE (as the labels of
   a consistent database are; loss labels mostly not certified), mode `indizi`, with the
   policy of DAMA_GESTORE_CREA:
     - a root that X does not lose (oracle) ends NON_PERDE, with the SAME decided jobs and
       the SAME root certificate as the run with `--perdite certifica` (sequenza fissa and
       waves): the option changes nothing while the root can be proved;
     - a root that X loses ends PERDE (certificate) or PERDE_INDIZIO, never NON_PERDE, never
       IGNOTO; PERDE_INDIZIO only for a root that the oracle says is lost;
     - with the option no job ever runs in mode `certo`, and there is no alarm;
     - the same decided jobs and outcome with one process; a second `esegui` on the
       finished folder decides nothing more and reports the same outcome;
     - every final certificate is VALIDO elsewhere.
   With DAMA_EGDB_FULL (cluster): the mini-pilot target l2, which the database says is lost
   for White: PERDE_INDIZIO, no job in mode `certo`.

2. `crea --resoconto leggero` (policy pn, --continuazione si): the jobs that a later job of
   their chain can continue report only their numbers.  Checked here, on graphs whose nodes
   need several attempts: every job with budget below its table budget was asked for
   `--resoconto leggero` and has no children certificate; every other job of a chain for
   `--resoconto finale`; the outcome is the oracle's; the run with one process per job and
   the run with sessions decide the same jobs and close the root with the same certificate.
   (tests/test_continuazione.py runs all its scenarios with light reports when
   DAMA_GESTORE_CREA contains `--resoconto leggero`.)

3. `crea --eredita si` (policy pn): an unsolved job that reports in full also writes what it
   proved (archivio.bin: NON_PERDE archive records, hint positions); the manager keeps it as
   archivi/<sha>.bin (ARCHIVIO line) and the next chain of the node and, after a split, the
   jobs of its children load it (LAVORO field 9: the list file eredita/<sha>.txt).  Checked
   on graphs whose nodes need several chains and splits, and on a real position: archives
   are written and loaded (the jobs' configurazione.txt names the files of their list);
   the outcome is the oracle's; one process per job, sessions, one process: the same
   decided jobs and the same root certificate, VALIDO elsewhere (it contains records that
   came from loaded archives); a second `esegui` decides nothing more; a manager that dies
   right after launching the first job that loads an archive, restarted with the archives
   removed, raises ALLARME archivi_mancanti for exactly the jobs that cannot start (ESITO
   ERRORE) and never closes the root wrongly.
   (tests/test_continuazione.py and the kill/restart suites run with inheritance when
   DAMA_GESTORE_CREA contains `--eredita si`.)

4. `crea --dividi utile` (policy pn): a node unsolved at budget-max is split only if its last
   attempt left at least two open children; otherwise it gets longer attempts, in chains
   that continue one another.  Checked on the same scenarios: attempts beyond budget-max
   exist and every split node had at least two open children in its last attempt (or was
   split by the initial depth); the outcome is the oracle's; one process per job,
   sessions, one process: the same decided jobs and the same root certificate.
"""

import os
import random
import signal
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune  # noqa: E402
from comune import (Cartella, Rapporto, crea, esegui_fino_alla_fine, leggi_file_lavoro, scala,  # noqa: E402
                    stato_finale, verifica_altrove)

import generatore  # noqa: E402
import oracolo  # noqa: E402
from gestore.principale import carica_stato  # noqa: E402

R = Rapporto("punta")
LIBERA = "libera" in comune.CREA
CONFIG = [(0, 1000, 1), (1, 1, 1), (2, 1, 2), (3, 1, 1), (1, 1000, 2), (2, 3, 2)]   # (D, B0, R)


def grafo_vero(rng, n):
    """A random graph whose database lines are true; three loss labels in four not certified."""
    g = generatore.grafo_casuale(rng, n, p_db=0.7, p_bugia=0.0)
    for q, v in list(g.db.items()):
        if v != "fuori" and rng.random() < 0.9:
            g.db[q] = (v[0], False)
    return g


def lavori(stato):
    st, _ = carica_stato(stato)
    return st, [(st.lavori[i].nodo, st.lavori[i].modo, st.lavori[i].budget, st.lavori[i].tentativo)
                for i in st.ordine_lavori]


def caso_perdite(base, percorso, g, q, x, conf, tag):
    D, B0, Rt = conf
    NP, PE = oracolo.np_set(g, x), oracolo.pe_set(g, x)[0]
    opz = ["--obiettivo", x, "--grafo", percorso, "--radice", q, "--profondita", D, "--budget", B0,
           "--tentativi", Rt, "--modo", "indizi", "--processi", 2]
    nuovo = os.path.join(base, "nuovo")
    crea(nuovo, *(opz + ["--perdite", "indizio"]))
    rc, out, err = esegui_fino_alla_fine(nuovo)
    e, sha = stato_finale(nuovo)
    R.conta("esecuzioni con --perdite indizio")
    if not R.controlla(rc in (0, 4), "%s: codice %d: %s" % (tag, rc, err.strip()[-400:])):
        return
    R.conta("esito %s" % e)
    st, lav = lavori(nuovo)
    R.controlla(not any(m == "certo" for _, m, _, _ in lav), "%s: lavori in modo certo con --perdite indizio" % tag)
    R.controlla(not st.allarmi, "%s: allarmi %s" % (tag, st.allarmi[:2]))
    if q in NP:
        R.controlla(e == "NON_PERDE", "%s: radice che X non perde, esito %s" % (tag, e))
    else:
        R.controlla(q in PE and e in ("PERDE", "PERDE_INDIZIO"), "%s: radice persa, esito %s" % (tag, e))
        if e == "PERDE_INDIZIO":
            R.conta("radici perse chiuse come PERDE_INDIZIO senza lavori in modo certo")
    if e in ("NON_PERDE", "PERDE"):
        prima = verifica_altrove(nuovo, e, sha, os.path.join(base, "altrove"))
        R.controlla(prima == "VALIDO", "%s: certificato finale altrove: %s" % (tag, prima))
        R.conta("certificati finali VALIDO altrove")
    # a second esegui on the finished folder: nothing more is decided, the same outcome
    rc2, _, err2 = esegui_fino_alla_fine(nuovo)
    R.controlla(rc2 == rc and stato_finale(nuovo) == (e, sha) and lavori(nuovo)[1] == lav,
                "%s: una seconda esecuzione cambia l'esito o decide altri lavori (%d): %s" % (tag, rc2, err2[-200:]))
    if LIBERA:
        return   # consumed on arrival: the jobs may differ from one run to the next
    # one process: the same decided jobs, the same outcome
    uno = os.path.join(base, "uno")
    crea(uno, *(opz + ["--perdite", "indizio"]))
    esegui_fino_alla_fine(uno, extra=("--processi", "1"))
    R.controlla(stato_finale(uno) == (e, sha) and lavori(uno)[1] == lav, "%s: con un processo altri lavori o altro esito" % tag)
    # --perdite certifica: while the root can be proved, the very same run
    vecchio = os.path.join(base, "vecchio")
    crea(vecchio, *opz)
    rcv, _, errv = esegui_fino_alla_fine(vecchio)
    ev, shav = stato_finale(vecchio)
    if e == "NON_PERDE":
        R.controlla((ev, shav) == (e, sha) and lavori(vecchio)[1] == lav,
                    "%s: NON_PERDE con altri lavori o altro certificato rispetto a --perdite certifica" % tag)
        R.conta("NON_PERDE: stessi lavori e stesso certificato con e senza l'opzione")
    elif e == "PERDE_INDIZIO":
        R.controlla(rcv in (0, 4, 6) and ev != "NON_PERDE", "%s: --perdite certifica ha chiuso NON_PERDE (%s)" % (tag, ev))
        n_certo = sum(1 for _, m, _, _ in lavori(vecchio)[1] if m == "certo")
        if n_certo:
            R.conta("PERDE_INDIZIO: lavori in modo certo evitati", n_certo)


def perdite_grafi(base):
    rng = random.Random(1114)
    for i in range(scala(90)):
        g = grafo_vero(rng, rng.randint(3, 25))
        percorso = os.path.join(base, "vero_%d.txt" % i)
        with open(percorso, "w") as f:
            f.write(g.testo())
        q = rng.choice(g.ordine)
        x = rng.choice("WB")
        conf = CONFIG[i % len(CONFIG)]
        with Cartella("p") as b:
            caso_perdite(b, percorso, g, q, x, conf, "vero_%d/%s/%s/%s" % (i, q, x, conf))
    R.controlla(R.conti.get("radici perse chiuse come PERDE_INDIZIO senza lavori in modo certo", 0) > 0 or scala(90) < 20,
                "nessuna radice chiusa come PERDE_INDIZIO: il test non prova l'opzione")


def perdite_trasferite(base):
    """A provable root with a correct propagated hint in a split parent's report."""
    if comune.CREA or comune.ESEGUI:
        return
    p = os.path.join(base, "perdite_trasferite.grafo")
    with open(p, "w") as f:
        f.write("GRAFO 1\nnodo r W -> bad good\nnodo bad B -> lost\n"
                "nodo lost W -> z\nnodo z B -> dead\nnodo dead W ->\n"
                "nodo good B -> g1\nnodo g1 W -> g2\nnodo g2 B -> g3\n"
                "nodo g3 W -> g4\nnodo g4 B ->\ndb lost S\nfine\n")
    runs = []
    for perdite in ("certifica", "indizio"):
        stato = os.path.join(base, "trasferite_" + perdite)
        crea(stato, "--grafo", p, "--radice", "r", "--obiettivo", "W", "--politica", "pn",
             "--finestra", "4", "--profondita", "0", "--budget", "2", "--budget-max", "2",
             "--perdite", perdite)
        rc, _, err = esegui_fino_alla_fine(stato, extra=("--processi", "1"))
        R.controlla(rc == 0 and stato_finale(stato)[0] == "NON_PERDE", "indizio trasferito: " + err[-300:])
        runs.append((lavori(stato)[1], stato_finale(stato)))
    R.controlla(runs[0] == runs[1], "indizio trasferito: decisioni diverse su una radice dimostrabile: %s" % runs)
    R.conta("indizio trasferito: stessi lavori su una radice dimostrabile")


def resoconti_diversi(base):
    """Light and full reports are different CONFIGs, with different decisions.

    Full reporting closes this graph at the first budget's final closure;
    light reporting leaves it open until the next attempt. Neither may lie.
    """
    if comune.CREA or comune.ESEGUI:
        return
    p = os.path.join(os.path.dirname(__file__), "fixtures", "gestore3_resoconto.grafo")
    runs = []
    for resoconto in ("completo", "leggero"):
        stato = os.path.join(base, "resoconto_" + resoconto)
        crea(stato, "--grafo", p, "--radice", "n7", "--obiettivo", "W", "--politica", "pn", "--modo", "certo",
             "--finestra", "4", "--profondita", "0", "--budget", "8", "--budget-max", "32",
             "--continuazione", "si", "--catena", "4", "--resoconto", resoconto,
             "--opzioni-lavoratore", "--voci-tabella 64 --guardia 1 --espansioni-forzate 4")
        rc, _, err = esegui_fino_alla_fine(stato, extra=("--processi", "1", "--esecutore", "processo"))
        e, sha = stato_finale(stato)
        R.controlla(rc == 0 and e == "NON_PERDE", "resoconto %s: %s" % (resoconto, err[-300:]))
        R.controlla(verifica_altrove(stato, e, sha, os.path.join(base, "altrove")) == "VALIDO",
                    "resoconto %s: certificato" % resoconto)
        runs.append(lavori(stato)[1])
    R.controlla(len(runs[0]) == 1 and len(runs[1]) > 1, "resoconti: attesa la differenza dichiarata: %s" % runs)
    R.conta("resoconto leggero e completo: controesempio alle decisioni identiche")


def perdite_reale(base):
    db = os.environ.get("DAMA_EGDB_FULL")
    if not db or not comune.EGDB_TOOL:
        return
    stato = os.path.join(base, "l2")
    opz = ["--obiettivo", "W", "--fen", "W:W19,25,26,30,31,32:B3,4,7,8,9,10,24", "--db", "kingsrow2", db,
           "--egdb-tool", comune.EGDB_TOOL, "--budget", 100000, "--tentativi", 2, "--profondita", 2, "--processi", 2,
           "--opzioni-lavoratore", "--mib-tabella-max 1024 --lab-mobilita entrambi --lab-valutazione quiete "
           "--lab-val-a 32 --lab-val-b 4 --epsilon 1/4", "--perdite", "indizio"]
    crea(stato, *opz)
    rc, out, err = esegui_fino_alla_fine(stato)
    e, _ = stato_finale(stato)
    st, lav = lavori(stato)
    R.controlla(rc == 4 and e == "PERDE_INDIZIO", "l2: codice %d esito %s: %s" % (rc, e, err[-300:]))
    R.controlla(not any(m == "certo" for _, m, _, _ in lav), "l2: lavori in modo certo")
    R.conta("l2 (database 2-10): PERDE_INDIZIO, lavori decisi", len(lav))


def leggero_grafi(base):
    if comune.CREA or comune.ESEGUI:
        return   # this part sets policy and executor itself: once, in the default mode
    rng = random.Random(77)
    fatti = 0
    for seme in (2026, 7, 31, 5, 99)[:scala(5)]:
        g = generatore.grafo_casuale(random.Random(seme), 30, p_db=0.0)
        percorso = os.path.join(base, "leggero_%d.txt" % seme)
        with open(percorso, "w") as f:
            f.write(g.testo())

        def raggiunti(k):
            vis, coda = {k}, [k]
            while coda:
                for s in g.succ[coda.pop()]:
                    if s not in vis:
                        vis.add(s)
                        coda.append(s)
            return len(vis)
        q = max(g.ordine, key=raggiunti)   # a root with a long upper graph: chains of attempts
        atteso = "NON_PERDE" if q in oracolo.np_set(g, "W") else "PERDE"
        opz = ["--grafo", percorso, "--radice", q, "--obiettivo", "W", "--profondita", "1", "--budget", "1",
               "--budget-max", "16", "--politica", "pn", "--finestra", "4", "--continuazione", "si",
               "--catena", "4", "--resoconto", "leggero"]
        vecchie_crea, vecchie_esegui = comune.CREA, comune.ESEGUI
        comune.CREA, comune.ESEGUI = [], []     # this part sets policy and executor itself
        try:
            esiti = {}
            for nome, extra in (("processo", ["--esecutore", "processo", "--processi", "2", "--pacchi", "no"]),
                                ("sessioni", ["--esecutore", "servizio", "--processi", "2", "--sessioni", "50"])):
                stato = os.path.join(base, "leggero_%d_%s" % (seme, nome))
                crea(stato, *opz)
                rc, out, err = esegui_fino_alla_fine(stato, extra=extra)
                e, sha = stato_finale(stato)
                R.controlla(rc in (0, 4) and e == atteso, "leggero %d %s: codice %d esito %s, oracolo %s: %s" % (
                    seme, nome, rc, e, atteso, err[-300:]))
                st, lav = lavori(stato)
                esiti[nome] = (e, sha, lav)
                if e in ("NON_PERDE", "PERDE"):
                    prima = verifica_altrove(stato, e, sha, os.path.join(base, "altrove"))
                    R.controlla(prima == "VALIDO", "leggero %d %s: certificato finale altrove: %s" % (seme, nome, prima))
                if nome != "processo":
                    continue
                for id_ in st.ordine_lavori:
                    l = st.lavori[id_]
                    if id_ not in st.esiti or not l.tabella:
                        continue
                    cfg = leggi_file_lavoro(stato, id_, "configurazione.txt") or ""
                    figli = leggi_file_lavoro(stato, id_, "figli.txt") or ""
                    riga = [r for r in cfg.splitlines() if r.startswith("resoconto ")]
                    vuole = "resoconto leggero" if l.budget < l.tabella else "resoconto finale"
                    R.controlla(riga == [vuole], "leggero %d: lavoro %s budget %d tabella %d con %s" % (
                        seme, id_[:12], l.budget, l.tabella, riga))
                    if l.budget < l.tabella and st.esiti[id_][0] == "IGNOTO":
                        con_cert = [r for r in figli.splitlines() if r.startswith("nodo ") and " certificato - " not in r]
                        R.controlla(not con_cert and not os.path.isdir(os.path.join(stato, "lavori", id_, "figli")),
                                    "leggero %d: un tentativo leggero ha certificati dei figli" % seme)
                        R.conta("tentativi leggeri (solo numeri) nel gestore")
                        fatti += 1
                    elif l.budget >= l.tabella:
                        R.conta("ultimi lavori di una catena con resoconto finale")
            R.controlla(esiti["processo"] == esiti["sessioni"],
                        "leggero %d: lavori o certificato diversi fra un processo per lavoro e le sessioni" % seme)
            R.conta("stessi lavori e stesso certificato con e senza sessioni (resoconto leggero)")
        finally:
            comune.CREA, comune.ESEGUI = vecchie_crea, vecchie_esegui
    R.controlla(fatti > 0, "nessun tentativo leggero: il test non prova l'opzione")


def eredita(base):
    if comune.CREA or comune.ESEGUI:
        return   # this part sets policy and executor itself: once, in the default mode
    scenari = []
    for seme in (2026, 7, 31, 5)[:scala(4)]:
        g = generatore.grafo_casuale(random.Random(seme), 30, p_db=0.0)
        percorso = os.path.join(base, "eredita_%d.txt" % seme)
        with open(percorso, "w") as f:
            f.write(g.testo())

        def raggiunti(k, g=g):
            vis, coda = {k}, [k]
            while coda:
                for s in g.succ[coda.pop()]:
                    if s not in vis:
                        vis.add(s)
                        coda.append(s)
            return len(vis)
        q = max(g.ordine, key=raggiunti)
        atteso = "NON_PERDE" if q in oracolo.np_set(g, "W") else "PERDE"
        # chains 1, 2 | 4, 8 | 16 then splits: new chains and children that inherit
        scenari.append(("grafo%d" % seme, atteso, ["--grafo", percorso, "--radice", q, "--obiettivo", "W", "--profondita", "0",
                                                   "--budget", "1", "--budget-max", "16", "--catena", "2"]))
    scenari.append(("reale", None, ["--fen", "B:W22,K14:B5,9", "--obiettivo", "W", "--modo", "certo", "--profondita", "1",
                                    "--budget", "32", "--budget-max", "256", "--catena", "2"]))
    pn = ["--politica", "pn", "--finestra", "4", "--continuazione", "si", "--resoconto", "leggero", "--eredita", "si"]
    caricati = 0
    for nome, atteso, opz in scenari:
        esiti = {}
        for tag, extra in (("processo", ["--esecutore", "processo", "--processi", "2", "--pacchi", "no"]),
                           ("sessioni", ["--esecutore", "servizio", "--processi", "2", "--sessioni", "50"]),
                           ("uno", ["--esecutore", "servizio", "--processi", "1", "--sessioni", "50"])):
            stato = os.path.join(base, "er_%s_%s" % (nome, tag))
            crea(stato, *(opz + pn))
            rc, out, err = esegui_fino_alla_fine(stato, extra=extra)
            e, sha = stato_finale(stato)
            R.controlla(rc in (0, 4) and e in ("NON_PERDE", "PERDE") and (atteso is None or e == atteso),
                        "eredita %s %s: codice %d esito %s (oracolo %s): %s" % (nome, tag, rc, e, atteso, err[-300:]))
            st, lav = lavori(stato)
            esiti[tag] = (e, sha, lav)
            R.controlla(not st.allarmi, "eredita %s %s: allarmi %s" % (nome, tag, st.allarmi[:2]))
            if e in ("NON_PERDE", "PERDE"):
                prima = verifica_altrove(stato, e, sha, os.path.join(base, "altrove"))
                R.controlla(prima == "VALIDO", "eredita %s %s: certificato finale altrove: %s" % (nome, tag, prima))
            if tag != "processo":
                continue
            R.conta("eredita %s: archivi scritti" % nome, len(st.archivi))
            for id_ in st.ordine_lavori:
                l = st.lavori[id_]
                if not l.eredita or id_ not in st.esiti:
                    continue
                lista = [r.split()[1] for r in open(os.path.join(stato, "eredita", l.eredita + ".txt")).read().splitlines()
                         if r.startswith("archivio ")]
                cfg = leggi_file_lavoro(stato, id_, "configurazione.txt") or ""
                riga = [r for r in cfg.splitlines() if r.startswith("archivio_leggi ")]
                R.controlla(bool(lista) and riga == ["archivio_leggi " + " ".join(s + ".bin" for s in lista)],
                            "eredita %s: il lavoro %s non ha caricato gli archivi della sua lista: %s" % (nome, id_[:12], riga))
                R.controlla(all(s in st.archivi.values() for s in lista), "eredita %s: lista con archivi sconosciuti" % nome)
                caricati += 1
                R.conta("eredita %s: lavori che hanno caricato archivi" % nome)
            rc2, _, _ = esegui_fino_alla_fine(stato, extra=extra)
            R.controlla(rc2 == rc and stato_finale(stato) == (e, sha) and lavori(stato)[1] == lav,
                        "eredita %s: una seconda esecuzione cambia l'esito o decide altri lavori" % nome)
        R.controlla(esiti["processo"] == esiti["sessioni"] == esiti["uno"],
                    "eredita %s: lavori o certificato diversi fra processo, sessioni e un processo" % nome)
        R.conta("eredita: stessi lavori e stesso certificato con processo, sessioni, un processo")
    R.controlla(caricati > 0, "nessun lavoro ha caricato un archivio: il test non prova l'opzione")
    # Archives removed under a stopped manager.  The manager kills itself right after launching
    # the first job that loads an archive (crash point `lavoro`, one process: the launches
    # follow the decided order); the archives are then removed and the run restarted: that
    # job cannot start, ALLARME archivi_mancanti, ESITO ERRORE, and nothing wrong is closed.
    nome, atteso, opz = scenari[-1]
    st, _ = lavori(os.path.join(base, "er_%s_processo" % nome))
    primo = next((k for k, i in enumerate(st.ordine_lavori) if st.lavori[i].eredita), None)
    if primo is None:
        R.errore("eredita mancanti: nessun lavoro con archivi nello scenario %s" % nome)
        return
    stato = os.path.join(base, "er_mancanti")
    crea(stato, *(opz + pn))
    esec = ["--esecutore", "processo", "--processi", "1", "--pacchi", "no"]
    rc, out, err = esegui_fino_alla_fine(stato, extra=esec, env={"DAMA_GESTORE_UCCIDI": "lavoro:%d" % (primo + 1)})
    R.controlla(rc == -signal.SIGKILL, "eredita mancanti: il gestore non si e' ucciso al lancio %d (codice %d)" % (primo + 1, rc))
    time.sleep(0.2)
    tolti = 0
    for f in os.listdir(os.path.join(stato, "archivi")):
        os.unlink(os.path.join(stato, "archivi", f))
        tolti += 1
    rc, out, err = esegui_fino_alla_fine(stato, extra=["--esecutore", "processo", "--processi", "2", "--pacchi", "no"])
    st, lav = lavori(stato)
    e, sha = stato_finale(stato)
    allarmi = [a.split() for a in st.allarmi if a.startswith("archivi_mancanti ")]
    senza = [i for i in st.ordine_lavori if st.lavori[i].eredita and st.esiti.get(i, ("?",))[0] == "ERRORE"]
    R.controlla(rc in (0, 4), "eredita mancanti: codice %d: %s" % (rc, err[-300:]))
    R.controlla(tolti > 0 and allarmi and sorted(a[1] for a in allarmi) == sorted(senza),
                "eredita mancanti: %d archivi tolti, allarmi %s, lavori con ESITO ERRORE %d" % (tolti, allarmi[:2], len(senza)))
    R.controlla(len(st.allarmi) == len(allarmi), "eredita mancanti: altri allarmi %s" % st.allarmi[:3])
    R.controlla(atteso is None or e != ("PERDE" if atteso == "NON_PERDE" else "NON_PERDE"),
                "eredita mancanti: esito sbagliato %s" % e)
    if e in ("NON_PERDE", "PERDE"):
        prima = verifica_altrove(stato, e, sha, os.path.join(base, "altrove"))
        R.controlla(prima == "VALIDO", "eredita mancanti: certificato finale altrove: %s" % prima)
    R.conta("eredita: archivi tolti a gestore fermo, allarmi archivi_mancanti", len(allarmi))


def dividi_utile(base):
    if comune.CREA or comune.ESEGUI:
        return   # this part sets policy and executor itself: once, in the default mode
    from gestore.continuo import leggi_figli
    scenari = []
    for seme in (2026, 7, 31, 5, 11, 13)[:scala(6)]:
        g = generatore.grafo_casuale(random.Random(seme), 40, p_db=0.0)
        percorso = os.path.join(base, "dividi_%d.txt" % seme)
        with open(percorso, "w") as f:
            f.write(g.testo())

        def raggiunti(k, g=g):
            vis, coda = {k}, [k]
            while coda:
                for s in g.succ[coda.pop()]:
                    if s not in vis:
                        vis.add(s)
                        coda.append(s)
            return len(vis)
        q = max(g.ordine, key=raggiunti)
        atteso = "NON_PERDE" if q in oracolo.np_set(g, "W") else "PERDE"
        scenari.append(("grafo%d" % seme, atteso, ["--grafo", percorso, "--radice", q, "--obiettivo", "W", "--profondita", "0",
                                                   "--budget", "1", "--budget-max", "2", "--catena", "2"]))
    scenari.append(("reale", None, ["--fen", "B:W22,K14:B5,9", "--obiettivo", "W", "--modo", "certo", "--profondita", "1",
                                    "--budget", "32", "--budget-max", "64", "--catena", "2"]))
    pn = ["--politica", "pn", "--finestra", "4", "--continuazione", "si", "--resoconto", "leggero", "--eredita", "si",
          "--dividi", "utile"]
    oltre = 0
    for nome, atteso, opz in scenari:
        tetto = int(opz[opz.index("--budget-max") + 1])
        esiti = {}
        for tag, extra in (("processo", ["--esecutore", "processo", "--processi", "2", "--pacchi", "no"]),
                           ("sessioni", ["--esecutore", "servizio", "--processi", "2", "--sessioni", "50"]),
                           ("uno", ["--esecutore", "servizio", "--processi", "1", "--sessioni", "50"])):
            stato = os.path.join(base, "du_%s_%s" % (nome, tag))
            crea(stato, *(opz + pn))
            rc, out, err = esegui_fino_alla_fine(stato, extra=extra)
            e, sha = stato_finale(stato)
            R.controlla(rc in (0, 4) and e in ("NON_PERDE", "PERDE") and (atteso is None or e == atteso),
                        "dividi %s %s: codice %d esito %s (oracolo %s): %s" % (nome, tag, rc, e, atteso, err[-300:]))
            st, lav = lavori(stato)
            esiti[tag] = (e, sha, lav)
            R.controlla(not st.allarmi, "dividi %s %s: allarmi %s" % (nome, tag, st.allarmi[:2]))
            if e in ("NON_PERDE", "PERDE"):
                prima = verifica_altrove(stato, e, sha, os.path.join(base, "altrove"))
                R.controlla(prima == "VALIDO", "dividi %s %s: certificato finale altrove: %s" % (nome, tag, prima))
            if tag != "processo":
                continue
            oltre += sum(1 for _, _, b, _ in lav if b > tetto)
            R.conta("dividi %s: lavori oltre budget-max" % nome, sum(1 for _, _, b, _ in lav if b > tetto))
            # every node split after its jobs had at least two open children in its last attempt
            divisi = {g_ for _, g_ in st.nodi if g_ is not None}
            for n in sorted(divisi):
                ultimi = [st.lavori[i] for i in st.ordine_lavori if st.lavori[i].nodo == n and i in st.esiti]
                if not ultimi:
                    continue   # split by the initial depth
                testo = leggi_file_lavoro(stato, ultimi[-1].id, "figli.txt") or ""
                d = leggi_figli(testo)
                aperti = sum(1 for v in d.figli.values() if v[0] in ("APERTO", "NON_VISITATO"))
                R.controlla(aperti >= 2 or st.esiti[ultimi[-1].id][0] != "IGNOTO" or d.esp < ultimi[-1].budget,
                            "dividi %s: nodo %s diviso con %d figli aperti nell'ultimo tentativo" % (nome, n, aperti))
                R.conta("dividi: nodi divisi con almeno due figli aperti")
        R.controlla(esiti["processo"] == esiti["sessioni"] == esiti["uno"],
                    "dividi %s: lavori o certificato diversi fra processo, sessioni e un processo" % nome)
        R.conta("dividi: stessi lavori e stesso certificato con processo, sessioni, un processo")
    R.controlla(oltre > 0, "nessun lavoro oltre budget-max: il test non prova l'opzione")


def config_versione_4(base):
    """CONFIG version 4: every valid combination of the new options is written and read back
    to the same text; versions 1-3 are written exactly when every new option is at its
    default; invalid combinations and altered files are refused."""
    import itertools
    from gestore.config import Config, ErroreConfig
    f = os.path.join(base, "CONFIG.prova")
    n = 0
    for perdite, resoconto, eredita, dividi, pol, cont in itertools.product(
            ("certifica", "indizio"), ("completo", "leggero"), ("no", "si"), ("sempre", "utile"),
            ("onde", "pn"), ("no", "si")):
        c = Config()
        c.radice, c.verificatore, c.risolutore = "r", ("a" * 64, "/v"), ("b" * 64, "/s")
        c.politica, c.continuazione = pol, cont
        c.perdite, c.resoconto, c.eredita, c.dividi = perdite, resoconto, eredita, dividi
        if pol == "pn":
            c.finestra, c.budget_max = 4, 100
        valida = not (pol == "onde" and (cont == "si" or eredita == "si" or dividi == "utile")) \
            and not (resoconto == "leggero" and cont != "si")
        with open(f, "w", newline="\n") as fh:
            fh.write(c.testo())
        try:
            d = Config.leggi(f)
            letta = (d.perdite, d.resoconto, d.eredita, d.dividi, d.politica, d.continuazione) == \
                (perdite, resoconto, eredita, dividi, pol, cont) and d.testo() == c.testo()
        except ErroreConfig:
            letta = False
        R.controlla(letta == valida, "CONFIG %s: letta %s, valida %s" % (
            (perdite, resoconto, eredita, dividi, pol, cont), letta, valida))
        nuova = (perdite, resoconto, eredita, dividi) != ("certifica", "completo", "no", "sempre")
        R.controlla(c.testo().startswith("GESTORE-CONFIG 4\n") == nuova, "CONFIG: versione sbagliata per %s" % (
            (perdite, resoconto, eredita, dividi),))
        n += valida
    R.conta("CONFIG versione 4: combinazioni valide scritte e rilette uguali", n)
    testo = open(f).read()
    with open(f, "w", newline="\n") as fh:
        fh.write(testo.replace("dividi", "divide"))
    try:
        Config.leggi(f)
        R.errore("CONFIG alterato accettato")
    except ErroreConfig:
        R.conta("CONFIG alterato rifiutato")
    os.unlink(f)


def main():
    with Cartella("punta") as base:
        perdite_trasferite(base)
        resoconti_diversi(base)
        config_versione_4(base)
        perdite_grafi(base)
        perdite_reale(base)
        leggero_grafi(base)
        eredita(base)
        dividi_utile(base)
    return R.fine()


if __name__ == "__main__":
    sys.exit(main())
