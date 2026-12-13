"""CONFIG of a campaign state folder (JSON, written once by `crea`).

What decides which jobs run (goal, instance, worker options, budgets, the manager's
configuration, the policy) is here; where the executables and the database are is given to
`esegui` (they differ between the laptop and the cluster nodes)."""

import json
import os

from . import durevole

# docs/CAMPAIGN.md 3: stage 1 = uscite_01_singoli.sh / scheletri_01_conferma.sh
RACCOMANDATE = ("--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 "
                "--epsilon 1/4 --mib-archivio 2048")
FASE1 = RACCOMANDATE + " --lab-pezzi 3/2 --lab-pezzi-dn 3/2 --tabella-crescente 500000"
# docs/worklog/SINGLE_CHAIN.md 5 (recommended configuration of the pilot) plus the stall remedies of the
# repaired manager (docs/worklog/MANAGER_STALL.md, CONFIG 8), as in the pilot 37061.
CREA2 = ("--politica pn --finestra 168 --continuazione si --catena 0 --resoconto leggero "
         "--perdite indizio --dividi utile --consumo stima --linea dividi")
# docs/CAMPAIGN.md 15.1: the pilot's workers (manager/bench/minipilota.py) get the recommended
# laboratory options IN FRONT of these; without them a target that closed in 2 minutes in the pilot
# stayed open for 2 hours (37034). Same string, same order as the pilot's CONFIG `opzioni_lavoratore`.
# docs/CAMPAIGN.md 21: options of the parallel worker beyond cores, table and time (as tools/par/pilot.py:
# the pilot's worker options without the growing table and the small archive; archive cap 40 GiB)
OPZIONI2P = ("--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 "
             "--lab-pezzi 3/2 --lab-pezzi-dn 3/2 --max-espansioni 100000000000000 "
             "--resoconto leggero --chiusura-finale no")
LAVORATORE2 = RACCOMANDATE + " --mib-tabella-max 4096 --tabella-crescente 500000 --lab-pezzi 3/2 --lab-pezzi-dn 3/2"
ESEGUI2 = ("--esecutore servizio --sessioni 400 --istantanea 20000 --memoria-gb 160 --anticipa si "
           "--gestione-sessioni costo")

PREDEFINITI = dict(
    versione=1,
    obiettivo=None, istanza="dama", grafo=None, radice=None,
    # stage 1
    budget1=100000000, tabella1=4096, secondi1=1800, modo1="indizi", opzioni1=FASE1,
    # docs/CAMPAIGN.md 32: stage-1 jobs at once when `esegui` gets no --processi (the launch scripts of Black give none)
    processi1=24,
    # stage 2
    b0=1000000, fattore_max=256, crea2=CREA2, lavoratore2=LAVORATORE2, esegui2=ESEGUI2,
    processi2=28, minuti2=100.0, estensioni2=1, campiona2=180.0, minuti_fermo2=30.0,
    # policy (docs/CAMPAIGN.md 4): stage-2 runs of an exit before it is given up
    insisti=1, max_errori=2,
    # fallback rule (docs/CAMPAIGN.md 16): "vieta" = forbid the exit and rebuild (section 4);
    # "soglia" = threshold per exit, other moves of the X node above only, doubling threshold.
    # soglia0: first threshold (minutes of the manager; 30 = the low edge of the 24-78 minute gap of
    # pilot 37061, docs/CAMPAIGN.md 17.4); giri: rounds (0 = no limit, decision of 18 November:
    # 30/60/120/240/480/...; N > 0 = the node is exhausted after N rounds);
    # raddoppio_avanza: 0 = off; W > 0 = an exit whose root (pn of the `radice` line) went down in
    # the last W minutes of its run gets the doubled threshold at once, before the other moves.
    ripiego="vieta", soglia0=30.0, giri=0, raddoppio_avanza=0.0,
    # docs/CAMPAIGN.md 22: highest threshold in minutes (0 = none): beyond it the node is exhausted
    # instead of doubling for ever (with giri 0 nothing else stops an exit that never closes)
    soglia_max=0.0,
    # parked manager states of open exits on the node's disk: 0 = no limit, else GB (oldest cheap ones go)
    parcheggio_gb=0.0,
    # 1 = pass `--tetto <file>` to the manager (shared core pool, docs/CAMPAIGN.md 18.3); needs a
    # manager that reads it: OFF until the manager supports it
    tetto=0,
    # threshold rule: order of the other moves of a node, "libro" (book score, the owner's rule) or
    # "assaggio" (fewest exits beyond the single-job budget after stage 1 on the fans, docs 18.4)
    ordine_mosse="libro",
    # docs/CAMPAIGN.md 21: second stage. "gestore" (default) or "parallelo": an exit beyond stage 1 goes
    # first to ONE parallel job (dama_solver_par risolvi --threads), attempts in order (core, table MiB,
    # seconds, declared peak GB including ~20 GB of database pages); then, if still open (not closed
    # after the last attempt, archive full, PERDE_INDIZIO to confirm), to the manager.
    # archivio2p: MiB of archive per attempt (the archive, not the table, sets the worst-case peak:
    # about table + 3 x archive when the archive fills, docs/CAMPAIGN.md 23); picco2p_gb = that worst case
    stadio2="gestore", opzioni2p=OPZIONI2P, core2p="14,14", tabella2p="24576,49152", secondi2p="1200,2400",
    archivio2p="24576,40960", picco2p_gb="105,185", memoria2p_gb=190.0, db_pagine_gb=20.0, verifica_memoria_mib=4096,
    # guard of the parallel stage: stop if the node's load exceeds this many times the job's cores
    carico_massimo=4.0,
    # docs/CAMPAIGN.md 21.6: automatic stop (1 for the campaign) on a refused certificate, a PERDE /
    # PERDE_INDIZIO, the guard, disk or memory out of plan; 0 = the old behaviour (retry, fallback)
    arresto_automatico=0, disco_max_gb=0.0, disco_libero_min_gb=0.0, memoria_libera_min_gb=0.0,
    picco_tolleranza=1.25,
    # 1 = keep the manager's state folder after its closure went to the pool (diagnosis only)
    tieni_stato_gestore=0,
    # docs/CAMPAIGN.md 28 (decision of 19 November): order of the threshold fallback.  "soglie" (default):
    # every exit tries the thresholds of `soglie` (minutes) in order, same X move, NO automatic move change;
    # after the last one it stays "open beyond threshold" and is reported; the move of an X node changes
    # only by an explicit `campagna.py cambia-mossa`.  The parallel attempt at the i-th threshold uses the
    # i-th size of core2p / tabella2p / archivio2p / picco2p_gb (the last one beyond).
    # "mosse" = the old order (docs 16): the other moves of the X parent at the same threshold, then doubling.
    ordine_ripiego="soglie", soglie="15,30,60",
    # docs/CAMPAIGN.md 28: u/parallel.tsv of a collected job is compressed once its process exited (always
    # for a job that did not close; 1 = also for one that closed, 0 = left as it is)
    comprimi_chiuse=1,
    # docs/CAMPAIGN.md 30: attempts at each threshold of `soglie` (aligned; empty = 1 each; soglie need not grow:
    # e.g. soglie 15,30,60,15 ripetizioni 1,1,1,6 = after 60 minutes, up to 6 more attempts of 15 minutes, each
    # from zero, with the 4th size); espansioni2p: expansion cap of each size (0 or empty = none) besides the time
    # cap; with a cap the worker runs with --resoconto finale (an exhausted expansion budget then keeps the team
    # archive compact instead of merging it for the light report)
    ripetizioni="", espansioni2p="",
    # docs/CAMPAIGN.md 31 (Black campaign, user's decision of 20 November): rimpiazzo2p 1 = every parallel attempt
    # runs with the table replacement lever (DAMA_SATURA_RIMPIAZZO=1, docs/worklog/TABLE_SATURATION.md 12).
    # kr_tentativo: first parallel attempt of an exit (counted as in the ledger: PARALLELO lines + 1) whose X root
    # move is chosen by Kingsrow instead of the worker's proof numbers (0 = never).  Such an attempt gets the
    # list of the exit's root children ordered by Kingsrow's kr_secondi score (computed once per exit, kept in
    # <state>/kingsrow/) and the worker runs with DAMA_GARA_DIVISA=1 DAMA_GARA_KR=<kr_linee> DAMA_GARA_MORBIDE=
    # <kr_morbide> DAMA_GARA_RIESAME=<kr_riesame> DAMA_GARA_ELENCO=<list> (docs/worklog/X_MOVE_RACE.md 5b).  A single
    # root move, a root with the opponent to move, a team under 4 cores, no Kingsrow command, or a Kingsrow call
    # that fails or exceeds kr_attesa seconds: the plain worker, logged; the campaign never stops for it.
    # kr_livelli (docs/CAMPAIGN.md 38): Kingsrow's depth per attempt size, aligned with core2p (one value per size, or
    # one for all; the last holds beyond): "-" or 0 = no Kingsrow at that size, 1 = root only, 2 = also the X nodes one
    # level lower (DAMA_GARA_LIVELLO2); depth 1 never computes the second-level round.
    # kr_linee: moves per level (one value per level, or one value for all; the worker's level 2 takes 2).
    # kr_salta (docs/CAMPAIGN.md 41): per attempt size as kr_livelli, Kingsrow's first root moves the attempt leaves aside
    # (moved to the end of the worker's list; reduced on a root with few moves so that the lines stay); 0 = none.
    # kr_traccia (docs/CAMPAIGN.md 42): per attempt size as kr_livelli, 1 = a Kingsrow attempt of that size writes the
    # worker's root trace (DAMA_GARA_TRACCIA) to u/traccia_gara.tsv of its folder, one line every kr_traccia_passo
    # seconds (DAMA_GARA_PASSO); 0 = no trace (the worker as before).
    # The caps are the plan of docs/CAMPAIGN.md 30: first plain attempt = soglie[0] (+ espansioni2p[0]); Kingsrow
    # attempts = the following thresholds (kr_tentativo 2: soglie "15,15" with ripetizioni "1,R" = R attempts of 15
    # minutes after the first plain one).
    # docs/CAMPAIGN.md 39: cancello2p 1 = every parallel attempt gets DAMA_TT_BUCKET_GATE=1 (bucket-local table writer
    # locks, opus/blocco-tt-rev); 0 = the worker as before
    cancello2p=0,
    rimpiazzo2p=0, kr_tentativo=0, kr_livelli="1", kr_linee="2", kr_salta="0", kr_secondi=1.0, kr_morbide=1, kr_riesame=1000000,
    kr_attesa=300.0, kr_traccia="0", kr_traccia_passo=10.0,
    # docs/CAMPAIGN.md 34: 0 = a team runs on the physical cores of its lane only (one thread per core); 1 = also on the
    # hyperthread twins of those cores, with twice the threads (--threads 2 x cores); admission still counts cores
    gemelli2p=0,
)


def lista_soglie(c):
    return [float(x) for x in str(c.get("soglie") or "").split(",") if x.strip()]


def controlla(c):
    """Consistency of a CONFIG (at creation and at every explicit change, `campagna.py configura`)."""
    if c["obiettivo"] not in ("W", "B"):
        raise ValueError("obiettivo W|B")
    if c["stadio2"] not in ("gestore", "parallelo"):
        raise ValueError("stadio2 gestore|parallelo")
    n = len(c["core2p"].split(","))
    if any(len(c[k].split(",")) != n for k in ("tabella2p", "secondi2p", "picco2p_gb", "archivio2p")):
        raise ValueError("core2p, tabella2p, secondi2p, picco2p_gb, archivio2p: stesso numero di tentativi")
    if c["ordine_mosse"] not in ("libro", "assaggio") or c["tetto"] not in (0, 1):
        raise ValueError("ordine_mosse libro|assaggio, tetto 0|1")
    if c["ripiego"] not in ("vieta", "soglia") or c["soglia0"] <= 0 or c["giri"] < 0 or c["raddoppio_avanza"] < 0:
        raise ValueError("ripiego vieta|soglia, soglia0 > 0, giri >= 0, raddoppio_avanza >= 0")
    if c["istanza"] == "astratta" and not c["grafo"]:
        raise ValueError("istanza astratta senza --grafo")
    if c.get("ordine_ripiego", "mosse") not in ("soglie", "mosse"):
        raise ValueError("ordine_ripiego soglie|mosse")
    s = lista_soglie(c)
    if c.get("ordine_ripiego", "mosse") == "soglie" and (not s or min(s) <= 0):
        raise ValueError("soglie: minuti positivi, separati da virgole")
    r = [x for x in str(c.get("ripetizioni") or "").split(",") if x.strip()]
    if r and (len(r) != len(s) or any(int(x) < 1 for x in r)):
        raise ValueError("ripetizioni: un intero >= 1 per ogni soglia")
    e = [x for x in str(c.get("espansioni2p") or "").split(",") if x.strip()]
    if e and (len(e) != n or any(int(float(x)) < 0 for x in e)):
        raise ValueError("espansioni2p: un valore (0 = nessun tetto) per ogni taglia")
    if any(c.get(k, 0) not in (0, 1) for k in ("rimpiazzo2p", "kr_morbide", "gemelli2p", "cancello2p")):
        raise ValueError("rimpiazzo2p 0|1, kr_morbide 0|1, gemelli2p 0|1, cancello2p 0|1")
    if (int(c.get("kr_tentativo", 0)) < 0 or float(c.get("kr_secondi", 1)) <= 0
            or float(c.get("kr_attesa", 300)) <= 0 or int(c.get("kr_riesame", 1)) < 1):
        raise ValueError("kr_tentativo >= 0, kr_secondi > 0, kr_attesa > 0, kr_riesame >= 1")
    livs = [x.strip() for x in str(c.get("kr_livelli", "1")).split(",") if x.strip()]
    if not livs or any(x not in ("-", "0", "1", "2") for x in livs) or len(livs) not in (1, n):
        raise ValueError("kr_livelli: -|0|1|2 per ogni taglia di core2p (o uno per tutte)")
    liv = max(0 if x in ("-", "0") else int(x) for x in livs)
    lin = [x for x in str(c.get("kr_linee", "2")).split(",") if x.strip()]
    if len(lin) not in (1, 2) or any(int(x) < 1 for x in lin):
        raise ValueError("kr_linee: un intero >= 1 per livello (o uno per tutti)")
    if liv == 2 and int(lin[-1]) != 2:
        raise ValueError("kr_linee: il secondo livello del lavoratore prende 2 mosse")
    sal = [x.strip() for x in str(c.get("kr_salta", "0")).split(",") if x.strip()]
    if not sal or any(not x.isdigit() for x in sal) or len(sal) not in (1, n):
        raise ValueError("kr_salta: un intero >= 0 per ogni taglia di core2p (o uno per tutte)")
    tr = [x.strip() for x in str(c.get("kr_traccia", "0")).split(",") if x.strip()]
    if not tr or any(x not in ("0", "1") for x in tr) or len(tr) not in (1, n):
        raise ValueError("kr_traccia: 0|1 per ogni taglia di core2p (o uno per tutte)")
    if not float(c.get("kr_traccia_passo", 10.0)) >= 0.1:
        raise ValueError("kr_traccia_passo: secondi >= 0.1")


def testo(c):
    return (json.dumps(c, indent=1, sort_keys=True) + "\n").encode()


def crea(cartella, **k):
    c = dict(PREDEFINITI)
    for kk, v in k.items():
        if kk not in c:
            raise KeyError(kk)
        if v is not None:
            c[kk] = v
    controlla(c)
    durevole.scrivi(os.path.join(cartella, "CONFIG.json"), testo(c))
    return c


def leggi(cartella):
    with open(os.path.join(cartella, "CONFIG.json")) as f:
        return json.load(f)
