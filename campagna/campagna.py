#!/usr/bin/env python3
"""Campaign driver (docs/CAMPAGNA.md): one goal's skeleton -> exits proved -> ONE certificate.
Python 3, standard library only, Linux (WSL / cluster nodes).  Untrusted: what counts is the final
certificate accepted by the unmodified `dama_verify cert`.

    campagna.py crea <stato> --scheletro S [--grafo G] [--budget1 B] [--minuti2 M] [--insisti N] ...
    campagna.py esegui <stato> --fase 1|2|12 --risolutore S --verificatore V [--gestore "CMD"]
                [--egdb-tool E] [--db D] [--processi P] [--specchio DIR] [--max-nuovi N] [--max-bersagli N]
    campagna.py stato <stato> [--uscite]
    campagna.py componi <stato> --verificatore V [--db D] [--esporta DEST]   # + check in DEST (closure only)
    campagna.py politica <stato> [--applica]          # exits to give up (VIETATA), docs/CAMPAGNA.md 4
    campagna.py pulisci <stato>                      # manager states nobody will resume
    campagna.py ripiega <stato> --comando "TEMPLATE {vietate} {dimostrate} {difficili} {scheletro} {liberi} {uscita}"
    campagna.py soglia <stato> --comando-mosse "TEMPLATE {nodo} {scheletro} {uscita}" \
                --comando-forza "TEMPLATE {scelte} {forzate} {vietate} {dimostrate} {uscita}"
                                                     # threshold fallback, docs/CAMPAGNA.md 16
    campagna.py scheletro <stato> --nuovo S            # install a skeleton (used by ripiega)
    campagna.py configura <stato> --imposta K=V [...] [--secco]     # explicit CONFIG change (docs 28)
    campagna.py ritorna <stato> --scheletro SHA [--secco]            # back to an earlier skeleton (docs 28)
    campagna.py cambia-mossa <stato> --nodo N [--mossa M] --comando-mosse ... --comando-forza ... [--secco]
                                                     # the coordinator's explicit move change (docs 28)
    campagna.py frammenta <stato> --frammenti K --dest DIR [--fase 1|2]   # shards (one PBS job each)
    campagna.py unisci <stato> <registro.log of a shard or job> [--dove host:/path] [--pozzo DIR]
    campagna.py sotto <scheletro> <nodo> <uscita>      # sub-skeleton rooted at an internal node

Exit codes: 0 done, 1 something left open / check failed, 2 usage, 3 another driver holds the state.
"""

import argparse
import os
import time
import shlex
import shutil
import subprocess
import sys
import fcntl
import copy

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, QUI)
from libcampagna import certificati, componi as CO, config, durevole, registro  # noqa: E402
from libcampagna import scheletro as SK  # noqa: E402
from libcampagna import soglia as SO  # noqa: E402
from libcampagna.esegui import Campagna, Eseguibili, installa_segnali, prefiglio  # noqa: E402


def apri(stato, exe=None, specchio=None, scrittura=True):
    cfg = config.leggi(stato)
    try:
        c = Campagna(stato, cfg, exe, specchio, ripara=scrittura)
    except BlockingIOError as e:
        print(str(e), file=sys.stderr)
        sys.exit(3)
    return c


def installa_scheletro(c, percorso):
    sk = SK.leggi(percorso)
    SK.taglia_nodi_uscita(sk)
    p = SK.controlla(sk)
    if p:
        raise SystemExit("scheletro non coerente: %s" % "; ".join(p[:5]))
    if sk.obiettivo != c.cfg["obiettivo"] or sk.istanza != c.cfg["istanza"]:
        raise SystemExit("scheletro di un altro obiettivo o istanza")
    if c.st.scheletro and sk.radice != c.scheletro().radice:
        raise SystemExit("la radice della richiesta non puo' cambiare")
    if set(sk.uscite) & set(c.st.vietate):
        raise SystemExit("lo scheletro contiene uscite vietate")
    sha = SK.impronta(sk)
    SK.scrivi(c.p("scheletri", sha + ".txt"), sk)
    if c.st.scheletro != sha:
        c.evento("SCHELETRO", sha, c.st.gen + 1)
    return sk, sha


def cmd_crea(a):
    """Publish a complete initial state in one rename. The creation lock survives a kill."""
    dest = os.path.abspath(a.stato)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest + ".crea.lock", "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return 3
        if os.path.exists(dest):
            print("%s esiste gia'" % dest, file=sys.stderr)
            return 2
        tmp = dest + ".crea.tmp"
        shutil.rmtree(tmp, ignore_errors=True)
        b = copy.copy(a)
        b.stato = tmp
        rc = _crea_in(b)
        if rc:
            return rc
        os.rename(tmp, dest)
        durevole.fsync_cartella(os.path.dirname(dest))
        return 0


def _crea_in(a):
    if os.path.exists(os.path.join(a.stato, "CONFIG.json")):
        print("%s esiste gia'" % a.stato, file=sys.stderr)
        return 2
    os.makedirs(a.stato, exist_ok=True)
    sk = SK.leggi(a.scheletro)
    grafo = None
    if sk.istanza == "astratta":
        if not a.grafo:
            raise SystemExit("istanza astratta: serve --grafo")
        shutil.copyfile(a.grafo, os.path.join(a.stato, "grafo.txt"))
        grafo = "grafo.txt"
    over = {k: getattr(a, k) for k in config.PREDEFINITI if hasattr(a, k) and getattr(a, k) is not None}
    config.crea(a.stato, obiettivo=sk.obiettivo, istanza=sk.istanza, grafo=grafo, radice=sk.radice,
                **{k: v for k, v in over.items() if k not in ("obiettivo", "istanza", "grafo", "radice")})
    c = apri(a.stato)
    _, sha = installa_scheletro(c, a.scheletro)
    if a.bersagli:
        shutil.copyfile(a.bersagli, c.p("bersagli.txt"))
    if getattr(a, "ventaglio", False):
        # docs/CAMPAGNA.md 16.6: the whole skeleton is ONE fan of the threshold rule (a measurement
        # of a fallback move): it stops at its first exit over the threshold
        sk = c.scheletro()
        if c.cfg.get("ripiego") != "soglia" or sk.radice not in sk.x:
            raise SystemExit("--ventaglio: serve --ripiego soglia e una radice di X")
        c.evento("MOSSE", sk.radice, 1, sk.x[sk.radice])
        c.evento("PROVA", sk.radice, 0, 0, "%g" % c.cfg["soglia0"])
    print("creata %s: scheletro %s, %d uscite" % (a.stato, sha, len(c.scheletro().uscite)))
    c.riassunto()
    return 0


def eseguibili(a):
    return Eseguibili(a.risolutore, a.verificatore, a.gestore, a.egdb_tool, a.db)


def cmd_esegui(a):
    c = apri(a.stato, eseguibili(a), a.specchio)
    controlla_config(c)
    c.parcheggio = a.parcheggio and os.path.abspath(a.parcheggio)
    c.risolutore_par = a.risolutore_par and os.path.abspath(a.risolutore_par)
    c.core_totali = a.core_totali
    c.indice_db = a.indice_db
    c.con_aiuto = a.con_aiuto
    c.kr_comando = a.kr_comando        # docs/CAMPAGNA.md 31 (None: Kingsrow attempts fall back to the plain worker)
    if a.core_lavoro:
        # docs/CAMPAGNA.md 21.6: the job keeps everything inside its own physical cores, balanced over
        # the sockets; every child (stage 1, manager, checks, parallel jobs) inherits the set
        from libcampagna import affinita
        topo = affinita.topologia()
        if topo:
            c.cpus = insieme_del_lavoro(a, topo)
            c.topo = topo
            os.sched_setaffinity(0, c.cpus)
            c.nota("affinita' della guida: %s" % affinita.permessi(os.getpid()))
    installa_segnali(c)
    if "1" in a.fase:
        # docs/CAMPAGNA.md 32: CONFIG processi1 unless --processi is given
        c.fase1(a.processi if a.processi is not None else int(c.cfg.get("processi1", 24)), a.max_nuovi)
    if "2" in a.fase and not c.fermati:
        if not a.gestore:
            raise SystemExit("--fase 2 richiede --gestore")
        c.fase2(max_bersagli=a.max_bersagli)
    print(c.riassunto(), end="")
    if c.arresto:
        print("ARRESTO: %s (stato leggibile; vedere ARRESTO.txt)" % c.arresto)
        return 5
    aperte = [u for u in c.bersagli() if c.st.prova(u) is None]
    return 0 if not aperte else 1


def insieme_del_lavoro(a, topo):
    """The job's physical cores: balanced over the sockets (--salta-core for a second job), or, with
    --socket S (docs/CAMPAGNA.md 29), the cores of socket S only: guide on one socket, helper on the other."""
    from libcampagna import affinita
    if a.socket is not None:
        return affinita.insieme_socket(a.core_lavoro, topo, a.socket, a.salta_core)
    return affinita.insieme(a.core_lavoro, topo, a.salta_core)


def cmd_aiuta(a):
    """docs/CAMPAGNA.md 26: a helper job on the same node as the guide (reads CONFIG and the ledger,
    never writes them); its own cores (--core-lavoro, --salta-core) and its own admission."""
    from libcampagna.parallelo import aiuta
    c = apri(a.stato, Eseguibili(a.risolutore_par, a.risolutore_par, db=a.db), scrittura=False)
    if c.cfg.get("stadio2") != "parallelo":
        raise SystemExit("aiuta: la campagna non usa lo stadio parallelo")
    if a.core_lavoro:
        from libcampagna import affinita
        topo = affinita.topologia()
        if topo:
            c.cpus = insieme_del_lavoro(a, topo)
            c.topo = topo
            os.sched_setaffinity(0, c.cpus)
    c.aiutante = True              # docs/CAMPAGNA.md 29: tries the sockets from the last one
    c.kr_comando = a.kr_comando    # docs/CAMPAGNA.md 31
    installa_segnali(c)
    return aiuta(c, os.path.abspath(a.risolutore_par), a.core_totali, a.indice_db, a.chi, a.attesa_fine)


def cmd_stato(a):
    c = apri(a.stato, scrittura=False)
    print(c.riassunto(), end="")
    if getattr(a, "soglie", False):
        for n in sorted(c.st.prove):
            pr = c.st.prove[n]
            print("nodo %s giro %d mossa %d/%d %s soglia %g min %s%s" % (
                n, pr["giro"], pr["indice"] + 1, len(c.st.mosse[n]), c.st.mosse[n][pr["indice"]], pr["soglia"],
                pr["fine"] or "IN_PROVA", (" colpevole %s" % pr["colpevole"]) if pr["colpevole"] else ""))
        for u, (dove, b) in sorted(c.st.parcheggi.items()):
            print("parcheggio %s %s %d byte" % (u, dove, b))
    if getattr(a, "aperte", False):
        print(resoconto_soglie(c), end="")
    if a.uscite:
        for u in c.bersagli():
            s = c.st.stato(u, c.cfg["max_errori"])
            e, t = c.st.costo(u)
            p = c.st.prova(u)
            print("%s %s esp %d sec %.0f cert %s" % (u, s, e, t, p[1] if p else "-"))
    return 0


def cmd_componi(a):
    c = apri(a.stato, Eseguibili(a.verificatore, a.verificatore, db=a.db))
    sk = c.scheletro()
    try:
        sha, perc, ch = CO.scrivi_e_chiudi(sk, c.st, c.pozzo, c.p("composizioni"))
    except CO.UsciteAperte as e:
        print(str(e), file=sys.stderr)
        return 1
    dest = a.esporta or c.p("verifica_finale")
    # Never let an export erase its own inputs (or the whole state) before checking.
    dest = os.path.realpath(dest)
    protetti = list(ch.values()) + [c.p("CONFIG.json"), c.reg.percorso]
    if any(os.path.commonpath([dest, os.path.realpath(p)]) == dest for p in protetti):
        raise ValueError("la destinazione del pacchetto contiene lo stato o i certificati sorgenti")
    shutil.rmtree(dest, ignore_errors=True)
    byte = certificati.esporta_chiusura(ch, dest)
    v, prem, sec = c.verifica(sk.radice, os.path.join(dest, os.path.basename(perc)), pacchetto=dest,
                              log=c.p("verifica_finale.log"))
    if v == "INTERROTTA":
        print("controllo finale interrotto senza verdetto (vedere verifica_finale.log): si rifa'", file=sys.stderr)
        return 1
    c.evento("COMPOSIZIONE", sha, sk.radice, c.st.scheletro, v, byte)
    print("composizione %s radice %s: %d certificati, %d byte nella chiusura, verifica %s in %.1f s" % (
        sha, sk.radice, len(ch), byte, v, sec))
    for p in prem:
        print(p)
    c.riassunto()
    return 0 if v == "VALIDO" else 1


def da_abbandonare(c):
    """Policy (docs/CAMPAGNA.md 4): exits of the current skeleton that will not close.  Under the
    threshold rule (16) only lost exits and errors: an open exit may come back in a later round."""
    out = []
    soglia = c.cfg.get("ripiego", "vieta") == "soglia"
    for u in c.bersagli():
        s = c.st.stato(u, c.cfg["max_errori"])
        if soglia:
            if s in ("persa", "errore"):
                out.append((u, s))
            continue
        if s in ("persa", "ferma", "errore"):
            out.append((u, s))
        elif s == "aperta" and c.st.corse_gestore(u) >= c.cfg["insisti"]:
            out.append((u, "aperta_%d_corse" % c.st.corse_gestore(u)))
    return out


def cmd_politica(a):
    c = apri(a.stato)
    v = da_abbandonare(c)
    for u, m in v:
        print("abbandona %s %s" % (u, m))
        if a.applica and u not in c.st.vietate:
            c.evento("VIETATA", u, m)
    c.riassunto()
    return 0


def riprendibile_soglia(c, u):
    """Threshold rule (16): a parked state is kept while its exit may still be resumed: not proved,
    not lost, and not inside the fan of a record that ended (exhausted) or succeeded."""
    if c.st.prova(u) or SO.persa(c.st, u, c.cfg["max_errori"]):
        return False
    sk = c.scheletro()
    for n, pr in c.st.prove.items():
        if pr["fine"] in ("ESAURITO",) and u in SO.ventaglio(sk, n):
            return False
    return True


def cmd_pulisci(a):
    """Removes the manager states nobody will resume: exits proved, lost, given up, stopped, or
    open with no run left under the policy (an open exit with runs left keeps its state)."""
    c = apri(a.stato)
    c.parcheggio = a.parcheggio and os.path.abspath(a.parcheggio)
    per_id = {c.id2(u): u for u in c.scheletro().uscite}
    per_id.update({c.id2(u): u for u in c.st.esiti})
    liberati = 0
    base = c.parcheggio or c.p("gestori")
    soglia = c.cfg.get("ripiego", "vieta") == "soglia"
    for i in sorted(os.listdir(base)) if os.path.isdir(base) else []:
        sg = os.path.join(c.cartella_gestore(i), "stato")
        u = per_id.get(i)
        if u is None or not os.path.isdir(sg):
            continue
        s = c.st.stato(u, c.cfg["max_errori"])
        if soglia and riprendibile_soglia(c, u):
            continue
        if not soglia and (s == "da_gestore" or (s == "aperta" and c.st.corse_gestore(u) < c.cfg["insisti"]
                                                 and u not in c.st.vietate)):
            continue
        n = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(sg) for f in fs)
        shutil.rmtree(sg, ignore_errors=True)
        liberati += n
        if u in c.st.parcheggi:
            c.evento("PARCHEGGIO", u, "-", 0)
        print("tolto lo stato del gestore di %s (%s, %d byte)" % (u, s, n))
    print("liberati %d byte" % liberati)
    return 0


def cmd_scheletro(a):
    c = apri(a.stato)
    vecchio = c.scheletro()
    sk, sha = installa_scheletro(c, a.nuovo)
    differenze(c, vecchio, sk)
    c.riassunto()
    return 0


def differenze(c, vecchio, nuovo):
    vu, nu = set(vecchio.uscite), set(nuovo.uscite)
    tenute = [u for u in nu & vu]
    con_prova = [u for u in tenute if c.st.prova(u)]
    perse = [u for u in vu - nu if c.st.prova(u)]
    print("scheletro gen %d: uscite %d -> %d; tenute %d (con certificato %d), nuove %d, uscite tolte %d "
          "(certificati non piu' nella prova %d); vietate dentro %d" % (
              c.st.gen, len(vu), len(nu), len(tenute), len(con_prova), len(nu - vu), len(vu - nu), len(perse),
              len([u for u in nu if u in c.st.vietate])))
    cambi = [n for n in nuovo.x if vecchio.x.get(n) not in (None, nuovo.x[n])]
    print("nodi di X con la mossa cambiata: %d" % len(cambi))
    for n in cambi[:10]:
        print("  mossa cambiata in %s: %s -> %s" % (n, vecchio.x[n], nuovo.x[n]))


def cmd_ripiega(a):
    c = apri(a.stato)
    viet = c.p("ripiego", "vietate.%d.txt" % (c.st.gen + 1))
    dim = c.p("ripiego", "dimostrate.%d.txt" % (c.st.gen + 1))
    nuovo = c.p("ripiego", "scheletro.%d.txt" % (c.st.gen + 1))
    sk = c.scheletro()
    durevole.scrivi(viet, "".join(u + "\n" for u in sorted(c.st.vietate)).encode())
    tutte = set(c.st.esiti)
    durevole.scrivi(dim, "".join(u + "\n" for u in sorted(tutte) if c.st.prova(u)).encode())
    # exits whose single job failed and that are still being worked on: priced as hard
    dif = c.p("ripiego", "difficili.%d.txt" % (c.st.gen + 1))
    durevole.scrivi(dif, "".join(u + "\n" for u in sorted(tutte) if u not in c.st.vietate and
                                 c.st.stato(u, c.cfg["max_errori"]) in ("da_gestore", "aperta")).encode())
    if not c.st.vietate:
        print("nessuna uscita vietata: niente da ricostruire")
        return 0
    attuale = c.p("scheletri", c.st.scheletro + ".txt")
    # X nodes whose move an earlier fallback changed (from the skeleton history in the ledger)
    storia = [t[1] for t in c.reg.righe if t[0] == "SCHELETRO"]
    cambiati = set()
    for s0, s1 in zip(storia, storia[1:]):
        a0, a1 = SK.leggi(c.p("scheletri", s0 + ".txt")), SK.leggi(c.p("scheletri", s1 + ".txt"))
        cambiati |= {n for n in a1.x if a0.x.get(n) not in (None, a1.x[n])}
    lib = c.p("ripiego", "liberi.%d.txt" % (c.st.gen + 1))
    durevole.scrivi(lib, "".join(u + "\n" for u in sorted(cambiati)).encode())
    argv = [x.format(vietate=viet, dimostrate=dim, difficili=dif, scheletro=attuale, liberi=lib, uscita=nuovo)
            for x in shlex.split(a.comando)]
    if os.path.exists(nuovo):
        os.unlink(nuovo)
    try:
        r = subprocess.run(argv, timeout=a.secondi, preexec_fn=prefiglio())
    except subprocess.TimeoutExpired:
        print("ricostruzione scaduta: scheletro precedente conservato", file=sys.stderr)
        return 1
    if r.returncode != 0 or not os.path.exists(nuovo):
        print("ricostruzione fallita (codice %d): nessuno scheletro evita le uscite vietate?" % r.returncode,
              file=sys.stderr)
        return 1
    n = SK.leggi(nuovo)
    dentro = [u for u in n.uscite if u in c.st.vietate]
    if dentro:
        print("il nuovo scheletro contiene uscite vietate: %s" % dentro[:3], file=sys.stderr)
        return 1
    _, sha = installa_scheletro(c, nuovo)
    differenze(c, sk, n)
    c.riassunto()
    return 0


def _comando(modello, **campi):
    return [x.format(**campi) for x in shlex.split(modello)]


def _esegui_ricostruttore(argv, uscita, secondi):
    if os.path.exists(uscita):
        os.unlink(uscita)
    try:
        r = subprocess.run(argv, timeout=secondi, preexec_fn=prefiglio())
    except subprocess.TimeoutExpired:
        return False
    return r.returncode == 0 and os.path.exists(uscita)


def scelte_storiche(c):
    """X node -> its move in the LAST skeleton that contained it (all skeletons of the ledger): a
    fan the rule comes back to is rebuilt with the same moves below it, so its parked exits are the
    same exits and resume."""
    sc = {}
    for t in c.reg.righe:
        if t[0] == "SCHELETRO":
            sc.update(SK.leggi(c.p("scheletri", t[1] + ".txt")).x)
    return sc


def cmd_soglia(a):
    """docs/CAMPAGNA.md 16: one planning step of the threshold fallback, repeated until nothing
    changes (a move whose fan already holds a lost exit fails at once, without manager time).
    Deterministic: a function of the ledger, CONFIG and the reconstructor's (deterministic) output."""
    c = apri(a.stato)
    if c.cfg.get("ripiego", "vieta") != "soglia":
        raise SystemExit("CONFIG ripiego non e' 'soglia'")
    cfg = c.cfg
    if SO.ordine_soglie(cfg):
        # docs/CAMPAGNA.md 28: no record, no automatic move change: the thresholds of each exit are in the
        # ledger (CORSA2); here only the report (and aperte.tsv)
        print(resoconto_soglie(c), end="")
        scrivi_aperte(c)
        c.riassunto()
        return 0
    gen0 = c.st.gen
    for giro in range(10000):
        sk = c.scheletro()
        st = c.st
        cambi = []
        fans = {p: SO.ventaglio(sk, p) for p in SO.attive(st)}
        for p in SO.attive(st):
            esito, colpa = SO.esito_prova(sk, st, cfg, p, fans[p])
            pr = st.prove[p]
            if esito == "RIUSCITA":
                c.evento("FINE_PROVA", p, pr["giro"], pr["indice"], "RIUSCITA", "-")
                print("nodo %s: mossa %d riuscita al giro %d" % (p, pr["indice"] + 1, pr["giro"]))
            elif esito == "FALLITA":
                cambi.append(_avanza(c, p, colpa, a))
        nuovi, senza = SO.da_aprire(sk, st, cfg, fans)
        for p, u in sorted(nuovi.items()):
            if p in sk.x:
                elenco = c.p("ripiego", "mosse.%d.txt" % (len(st.mosse) + 1))
                os.makedirs(os.path.dirname(elenco), exist_ok=True)
                argv = _comando(a.comando_mosse, nodo=p, scheletro=c.p("scheletri", st.scheletro + ".txt"), uscita=elenco)
                if not _esegui_ricostruttore(argv, elenco, a.secondi):
                    print("elenco delle mosse fallito per %s: nessun cambiamento" % p, file=sys.stderr)
                    return 1
                m = [r.split()[0] for r in open(elenco) if r.strip() and not r.startswith("#")]
                attuale = sk.x[p]
                m = [attuale] + [x for x in m if x != attuale]
            else:
                m = [SO.UGUALE]
            c.evento("MOSSE", p, len(m), ";".join(m))
            c.evento("PROVA", p, 0, 0, "%g" % SO.soglia_giro(cfg, 0))
            print("nodo %s aperto per %s: %d mosse" % (p, u, len(m)))
            cambi.append(_avanza(c, p, u, a))
        for u, p in senza:
            print("SENZA RIMEDIO: %s (nodo %s esaurito)" % (u, p))
        if not any(cambi):
            break
        if not _ricostruisci(c, a):
            return 1
    sk = c.scheletro()
    lav = SO.da_lavorare(sk, c.st, cfg)
    nuove = [u for u in c.bersagli() if c.st.stato(u, cfg["max_errori"]) == "non_provata"]
    print("scheletro gen %d -> %d; fase 1 su %d uscite nuove; fase 2 su %d uscite (%s)" % (
        gen0, c.st.gen, len(nuove), len(lav), ", ".join("%g min" % t for t in sorted({t for _, t in lav})) or "-"))
    c.riassunto()
    return 0


def ventagli_del_nodo(c, a, p):
    """ordine_mosse assaggio (docs/CAMPAGNA.md 18.4): the fan of EVERY move of node p, each from the
    deterministic rebuild with that move forced (cached in ripiego/ventagli/<node hash>.json)."""
    import hashlib
    import json
    d = c.p("ripiego", "ventagli")
    os.makedirs(d, exist_ok=True)
    f = os.path.join(d, hashlib.sha256(p.encode()).hexdigest()[:24] + ".json")
    cache = json.load(open(f)) if os.path.exists(f) else {}
    mosse = c.st.mosse[p]
    for k, m in enumerate(mosse):
        if str(k) in cache or m == SO.UGUALE:
            continue
        fz = dict(SO.forzate(c.st))
        fz[p] = m
        sc = scelte_storiche(c)
        scelte, forz = os.path.join(d, "scelte.txt"), os.path.join(d, "forzate.txt")
        durevole.scrivi(scelte, "".join("%s %s\n" % (n, sc[n]) for n in sorted(sc)).encode())
        durevole.scrivi(forz, "".join("%s %s\n" % (n, fz[n]) for n in sorted(fz)).encode())
        viet, dim = os.path.join(d, "vietate.txt"), os.path.join(d, "dimostrate.txt")
        durevole.scrivi(viet, b"")
        durevole.scrivi(dim, "".join(u + "\n" for u in sorted(c.st.esiti) if c.st.prova(u)).encode())
        nuovo = os.path.join(d, "scheletro.txt")
        argv = _comando(a.comando_forza, scelte=scelte, forzate=forz, vietate=viet, dimostrate=dim, uscita=nuovo)
        if not _esegui_ricostruttore(argv, nuovo, a.secondi):
            raise SystemExit("ventaglio della mossa %d di %s non ricostruito" % (k + 1, p))
        cache[str(k)] = SO.ventaglio(SK.leggi(nuovo), p)
        durevole.scrivi(f, json.dumps(cache, sort_keys=True).encode())
    return {int(k): v for k, v in cache.items()}


def _duri_o_assaggio(c, a, p):
    """{index: exits beyond the single-job budget} once every fan of p is tasted; else the exits
    still to taste go to assaggio.txt (stage 1 runs them) and None is returned: the node waits."""
    if c.cfg.get("ordine_mosse", "libro") != "assaggio" or c.st.mosse[p] == [SO.UGUALE]:
        return None, False
    fans = ventagli_del_nodo(c, a, p)
    duri = {k: SO.duri_del_ventaglio(c.st, f, c.cfg["max_errori"]) for k, f in fans.items()}
    manca = sorted({u for f in fans.values() for u in f if c.st.stato(u, c.cfg["max_errori"]) == "non_provata"})
    if manca:
        vecchie = {r.split()[0] for r in open(c.p("assaggio.txt"))} if os.path.exists(c.p("assaggio.txt")) else set()
        durevole.scrivi(c.p("assaggio.txt"), "".join(u + "\n" for u in sorted(vecchie | set(manca))).encode())
        print("nodo %s: assaggio richiesto di %d uscite (fase 1), poi di nuovo `soglia`" % (p, len(manca)))
        return None, True
    print("nodo %s: uscite oltre il lavoro singolo per mossa %s" % (p, " ".join(
        "%d:%s" % (k + 1, duri[k]) for k in sorted(duri))))
    return duri, False


def _avanza(c, p, colpa, a=None):
    """The test at p failed because of exit `colpa`: next move, or doubled threshold, or exhausted."""
    pr = c.st.prove[p]
    duri = None
    if a is not None:
        duri, aspetta = _duri_o_assaggio(c, a, p)
        if aspetta:
            return False
    nx = SO.prossima(c.st, c.cfg, p, colpa, duri)
    if nx is None:
        c.evento("FINE_PROVA", p, pr["giro"], pr["indice"], "ESAURITO", colpa or "-")
        print("nodo %s ESAURITO (ultima uscita oltre la soglia: %s)" % (p, colpa))
        return False
    c.evento("FINE_PROVA", p, pr["giro"], pr["indice"], "FALLITA", colpa or "-")
    g, i = nx
    c.evento("PROVA", p, g, i, "%g" % SO.soglia_giro(c.cfg, g))
    print("nodo %s: mossa %d fallita (%s); ora mossa %d/%d al giro %d, soglia %g min" % (
        p, pr["indice"] + 1, colpa, i + 1, len(c.st.mosse[p]), g, SO.soglia_giro(c.cfg, g)))
    return True


def _ricostruisci(c, a):
    gen = c.st.gen + 1
    d = c.p("ripiego")
    os.makedirs(d, exist_ok=True)
    scelte, forz = os.path.join(d, "scelte.%d.txt" % gen), os.path.join(d, "forzate.%d.txt" % gen)
    viet, dim = os.path.join(d, "vietate.%d.txt" % gen), os.path.join(d, "dimostrate.%d.txt" % gen)
    nuovo = os.path.join(d, "scheletro.%d.txt" % gen)
    sc = scelte_storiche(c)
    fz = SO.forzate(c.st)
    durevole.scrivi(scelte, "".join("%s %s\n" % (n, sc[n]) for n in sorted(sc)).encode())
    durevole.scrivi(forz, "".join("%s %s\n" % (n, fz[n]) for n in sorted(fz)).encode())
    perse = sorted(set(c.st.vietate) | {u for u in c.st.esiti if SO.persa(c.st, u, c.cfg["max_errori"])})
    durevole.scrivi(viet, "".join(u + "\n" for u in perse).encode())
    durevole.scrivi(dim, "".join(u + "\n" for u in sorted(c.st.esiti) if c.st.prova(u)).encode())
    argv = _comando(a.comando_forza, scelte=scelte, forzate=forz, vietate=viet, dimostrate=dim, uscita=nuovo)
    if not _esegui_ricostruttore(argv, nuovo, a.secondi):
        print("ricostruzione fallita: scheletro precedente conservato", file=sys.stderr)
        return False
    n = SK.leggi(nuovo)
    sbagliate = [p for p, m in fz.items() if n.x.get(p, m) != m]
    if sbagliate:
        print("il ricostruttore non ha rispettato le mosse forzate: %s" % sbagliate[:3], file=sys.stderr)
        return False
    vecchio = c.scheletro()
    installa_scheletro(c, nuovo)
    differenze(c, vecchio, n)
    return True


# ---------------------------------------------------------------- docs/CAMPAGNA.md 28

def scrivi_aperte(c):
    if c.cfg.get("stadio2") == "parallelo":
        from libcampagna import aperte
        from libcampagna.parallelo import Stadio
        aperte.scrivi(Stadio(c, None, 1))


def storia_uscita(st, u):
    """The parallel attempts of exit u from the ledger: [(attempt, threshold, cores, seconds, esito, reason,
    expansions)], thresholds matched in order with the CORSA2 lines of the attempts that did not close."""
    es = [e for e in st.esiti.get(u, []) if e[0] == "P"]
    corse = [x[1] for x in st.corse2.get(u, [])]
    out, j = [], 0
    for (k, core, sec, _, motivo), e in zip(st.parallelo.get(u, []), es):
        t = None
        if e[1] != "NON_PERDE" and j < len(corse):
            t, j = corse[j], j + 1
        out.append((k, t, core, sec, e[1], motivo or "-", e[3]))
    return out


def resoconto_soglie(c, uscite=None, st=None):
    """Exits of the current skeleton by state under the order "soglie", and every exit not proved with a
    history (attempts, thresholds, expansions, reason)."""
    st = st or c.st
    cfg = c.cfg
    us = sorted(uscite if uscite is not None else c.bersagli())
    conta = {}
    for u in us:
        s = st.stato(u, cfg["max_errori"])
        conta[s] = conta.get(s, 0) + 1
    prove = [u for u in us if st.prova(u)]
    dovute = {}
    for _, t in SO.da_lavorare_soglie(us, st, cfg):
        dovute[t] = dovute.get(t, 0) + 1
    oltre = SO.oltre_soglia(us, st, cfg)
    primo = sum(1 for u in us if st.stato(u, cfg["max_errori"]) == "non_provata")
    r = ["uscite %d: certificate %d (%s); da fare %d (primo stadio %d; secondo stadio %s); oltre l'ultima soglia %d; "
         "da verificare %d; perse o in errore %d" % (
             len(us), len(prove), ", ".join("%s %d" % (k, v) for k, v in sorted(conta.items()) if k.startswith("risolta")),
             len(us) - len(prove) - len(oltre), primo,
             ", ".join("a %g min %d" % kv for kv in sorted(dovute.items())) or "nessuna", len(oltre),
             sum(1 for u in us if st.da_verificare(u)), sum(1 for u in us if SO.persa(st, u, cfg["max_errori"])))]
    for u in us:
        if st.prova(u) or st.stato(u, cfg["max_errori"]) == "non_provata":
            continue
        t = SO.prossima_soglia(st, cfg, u)
        h = storia_uscita(st, u)
        r.append("  %s %s; prossima soglia %s; tentativi %d%s" % (
            u, "OLTRE SOGLIA" if u in oltre else st.stato(u, cfg["max_errori"]), "%g min" % t if t else "-", len(h),
            "".join("\n      t%d soglia %s, %d core, %.0f s, %s %s, %.2f G espansioni" % (
                k, "%g" % tt if tt else "-", core, sec, es, mot, esp / 1e9) for k, tt, core, sec, es, mot, esp in h)))
    return "\n".join(r) + "\n"


def copia_piccola(stato):
    """docs/CAMPAGNA.md 28: a dry-run copy of a state: CONFIG, ledger, skeletons, CONFIG history and the
    fallback files; no certificate, no job folder.  The commands then run there for real."""
    import tempfile
    d = os.path.join(tempfile.mkdtemp(prefix="secco_"), os.path.basename(os.path.abspath(stato)))
    os.makedirs(os.path.join(d, "certificati"))
    for f in ("CONFIG.json", "registro.log", "bersagli.txt"):
        if os.path.exists(os.path.join(stato, f)):
            shutil.copyfile(os.path.join(stato, f), os.path.join(d, f))
    for sub in ("scheletri", "config_storia", "ripiego"):
        if os.path.isdir(os.path.join(stato, sub)):
            shutil.copytree(os.path.join(stato, sub), os.path.join(d, sub))
    if os.path.exists(os.path.join(stato, "grafo.txt")):
        shutil.copyfile(os.path.join(stato, "grafo.txt"), os.path.join(d, "grafo.txt"))
    return d


def _valore(k, v):
    tipo = type(config.PREDEFINITI[k])
    return tipo(float(v)) if tipo is int else tipo(v)


def cmd_configura(a):
    """docs/CAMPAGNA.md 28: an explicit, recorded change of CONFIG.  The previous file goes to
    config_storia/<its sha256>.json (the folders of parallel attempts launched under it keep their names),
    the new one replaces CONFIG.json, and the ledger gets `CONFIG <new sha> <previous sha>`.  Refused while
    a result waits for its verification or a helper holds a claim (stop guide and helper first)."""
    if a.secco:
        a.stato = copia_piccola(a.stato)
        print("prova a secco su una copia: %s" % a.stato)
    c = apri(a.stato)
    vecchio = dict(c.cfg)
    nuovo = dict(vecchio)
    for kv in a.imposta:
        k, _, v = kv.partition("=")
        k = k.replace("-", "_")
        if k not in config.PREDEFINITI or k in ("versione", "obiettivo", "istanza", "grafo", "radice"):
            raise SystemExit("chiave non modificabile: %s" % k)
        nuovo[k] = _valore(k, v)
    for k in config.PREDEFINITI:
        if k not in nuovo and k not in ("ordine_ripiego", "soglie"):
            nuovo[k] = config.PREDEFINITI[k]          # keys added after the state was created: their defaults
    if "ordine_ripiego" not in nuovo:
        nuovo["ordine_ripiego"] = "mosse"             # a state created before docs 28 keeps the old order
    try:
        config.controlla(nuovo)
    except (ValueError, KeyError) as e:
        raise SystemExit("CONFIG non valida: %s" % e)
    diff = sorted(k for k in set(nuovo) | set(vecchio) if nuovo.get(k) != vecchio.get(k))
    for k in diff:
        print("%s: %s -> %s" % (k, vecchio.get(k, "(assente)"), nuovo.get(k)))
    if not diff:
        print("nessun cambiamento")
        return 0
    attese = [u for u in c.st.esiti if c.st.da_verificare(u)]
    if attese:
        raise SystemExit("%d uscite chiuse aspettano la verifica: prima la guida le verifichi" % len(attese))
    prese = os.listdir(c.p("aiuto", "unita")) if os.path.isdir(c.p("aiuto", "unita")) else []
    if prese:
        raise SystemExit("prese dell'aiutante in aiuto/unita (%d): fermare guida e aiutante prima" % len(prese))
    f = c.p("CONFIG.json")
    sha_v = durevole.sha256_file(f)
    os.makedirs(c.p("config_storia"), exist_ok=True)
    durevole.scrivi(c.p("config_storia", sha_v + ".json"), open(f, "rb").read())
    durevole.scrivi(f, config.testo(nuovo))
    sha_n = durevole.sha256_file(f)
    c.evento("CONFIG", sha_n, sha_v)
    print("CONFIG %s -> %s (precedente in config_storia/%s.json)" % (sha_v[:16], sha_n[:16], sha_v[:16]))
    return 0


def controlla_config(c):
    """After an explicit change the file must be the one the ledger names (no change by hand)."""
    if c.st.configurazioni and durevole.sha256_file(c.p("CONFIG.json")) != c.st.configurazioni[-1][0]:
        raise SystemExit("CONFIG.json diversa da quella dell'ultima riga CONFIG del registro: cambiare la "
                         "CONFIG solo con `campagna.py configura`")


def cmd_ritorna(a):
    """docs/CAMPAGNA.md 28: back to an earlier skeleton of this state (order "soglie" only).  Every fallback
    record still open or ended is voided (`FINE_PROVA ... ANNULLATA`: its forced move no longer binds a
    rebuild), then the skeleton is installed again (`SCHELETRO <sha> <gen + 1>`).  The ledger only grows;
    certificates and job folders are not touched: every exit of that skeleton already proved counts, the
    thresholds already failed count (an exit that failed at 15 minutes goes on at 30)."""
    if a.secco:
        a.stato = copia_piccola(a.stato)
        print("prova a secco su una copia (registro, CONFIG, scheletri): %s" % a.stato)
    c = apri(a.stato)
    if not SO.ordine_soglie(c.cfg):
        raise SystemExit("ritorna: prima `campagna.py configura --imposta ordine_ripiego=soglie` (con l'ordine "
                         "vecchio il pianificatore cambierebbe di nuovo le mosse)")
    storia = [t[1] for t in c.reg.righe if t[0] == "SCHELETRO"]
    sha = a.scheletro
    if sha not in storia:
        raise SystemExit("scheletro %s mai installato in questo stato" % sha)
    sk = SK.leggi(c.p("scheletri", sha + ".txt"))
    if SK.impronta(sk) != sha or SK.controlla(sk):
        raise SystemExit("scheletro %s: impronta diversa o non coerente" % sha)
    if set(sk.uscite) & set(c.st.vietate):
        raise SystemExit("lo scheletro contiene uscite vietate")
    prima = "gen %d, scheletro %s, uscite %d, nodi del ripiego %d" % (
        c.st.gen, c.st.scheletro[:16], len(c.scheletro().uscite), len(c.st.prove))
    for p, pr in sorted(c.st.prove.items()):
        c.evento("FINE_PROVA", p, pr["giro"], pr["indice"], "ANNULLATA", "-")
    if c.st.scheletro != sha:
        c.evento("SCHELETRO", sha, c.st.gen + 1)
    print("prima: %s" % prima)
    print("dopo: gen %d, scheletro %s, nodi del ripiego annullati %d" % (c.st.gen, sha[:16], len(c.st.annullate)))
    print(resoconto_soglie(c), end="")
    c.riassunto()
    if not a.secco:
        scrivi_aperte(c)
    return 0


def cmd_cambia_mossa(a):
    """docs/CAMPAGNA.md 28: the coordinator changes the move of ONE X node (order "soglie": never automatic).
    The node gets a record (MOSSE once, PROVA with the chosen move) and the skeleton is rebuilt with every
    recorded move forced, as the old planner did; the exits of the new fan start from the first threshold.
    A failed rebuild voids the record again (nothing changed)."""
    if a.secco:
        a.stato = copia_piccola(a.stato)
        print("prova a secco su una copia: %s" % a.stato)
    c = apri(a.stato)
    if not SO.ordine_soglie(c.cfg):
        raise SystemExit("cambia-mossa: solo con ordine_ripiego soglie (con l'ordine vecchio decide il pianificatore)")
    sk = c.scheletro()
    p = a.nodo
    if p not in sk.x:
        raise SystemExit("%s non e' un nodo di X dello scheletro corrente" % p)
    attuale = sk.x[p]
    if p in c.st.mosse:
        m = c.st.mosse[p]
    else:
        elenco = c.p("ripiego", "mosse.%d.txt" % (len(c.st.mosse) + 1))
        os.makedirs(os.path.dirname(elenco), exist_ok=True)
        argv = _comando(a.comando_mosse, nodo=p, scheletro=c.p("scheletri", c.st.scheletro + ".txt"), uscita=elenco)
        if not _esegui_ricostruttore(argv, elenco, a.secondi):
            raise SystemExit("elenco delle mosse fallito per %s: nessun cambiamento" % p)
        m = [r.split()[0] for r in open(elenco) if r.strip() and not r.startswith("#")]
        m = [attuale] + [x for x in m if x != attuale]
    if attuale not in m:
        m = m + [attuale]
    if a.mossa:
        if a.mossa not in m or a.mossa == attuale:
            raise SystemExit("mossa %s non ammessa o gia' quella dello scheletro; ammesse: %s" % (a.mossa, ";".join(m)))
        i = m.index(a.mossa)
    else:
        i = m.index(attuale) + 1
        if i >= len(m):
            raise SystemExit("nessuna altra mossa ammessa dopo %s (ammesse: %s)" % (attuale, ";".join(m)))
    if p not in c.st.mosse:
        c.evento("MOSSE", p, len(m), ";".join(m))
    elif c.st.mosse[p] != m:
        raise SystemExit("elenco delle mosse del nodo cambiato rispetto al registro")
    soglie = SO.lista_soglie(c.cfg)
    c.evento("PROVA", p, 0, i, "%g" % soglie[0])
    print("nodo %s: mossa %s -> %s (%d/%d)" % (p, attuale, m[i], i + 1, len(m)))
    if not _ricostruisci(c, a):
        pr = c.st.prove[p]
        c.evento("FINE_PROVA", p, pr["giro"], pr["indice"], "ANNULLATA", "-")
        print("ricostruzione fallita: record annullato, scheletro invariato", file=sys.stderr)
        return 1
    print(resoconto_soglie(c), end="")
    c.riassunto()
    return 0


def cmd_riverifica(a):
    """docs/CAMPAGNA.md 25: certificates recorded as refused (NON_VALIDO) although the checker gave NO
    verdict (its log in diagnosi/ is empty, truncated, or an internal error: before the correction a
    killed checker was read as a refusal) are checked again IN FULL by the unmodified checker.  VALIDO:
    one more line `VERIFICA <sha> VALIDO` (the ledger only grows; the latest verdict counts), the
    certificate goes into the pool, the exit is proved again, the entry of rifiutati.txt is marked and an
    ARRESTO.txt that named only such certificates is set aside.  A real refusal stays as it is."""
    from libcampagna.esegui import verdetto
    c = apri(a.stato, Eseguibili(a.verificatore, a.verificatore, db=a.db))
    righe = [r.split() for r in open(c.p("rifiutati.txt"))] if os.path.exists(c.p("rifiutati.txt")) else []
    riammessi, veri = [], []
    for t in righe:
        if len(t) < 3 or t[2] == "perso" or c.st.verifiche.get(t[1], ("?",))[0] != "NON_VALIDO":
            continue
        u, sha, cartella = t[0], t[1], t[2]
        log = os.path.join(cartella, "verifica.log")
        prima = open(log, errors="replace").read().splitlines() if os.path.exists(log) else []
        if prima and verdetto(1, prima) == "NON_VALIDO":
            veri.append(sha)
            print("%s: rifiuto vero (%s), lasciato" % (sha[:16], prima[0][:80]))
            continue
        certs = []
        es = os.path.join(cartella, "u", "esito.txt")
        if os.path.exists(es):           # the parallel job's own esito.txt names its certificate
            for r in open(es, errors="replace"):
                t_ = r.split()
                if len(t_) >= 2 and t_[0] == "certificato" and os.path.exists(os.path.join(cartella, "u", t_[1])):
                    certs = [os.path.join(cartella, "u", t_[1])]
        certs = [x for x in certs if certificati.impronta(x) == sha]
        if not certs:
            certs = [os.path.join(r, f) for r, _, fs in os.walk(cartella) for f in fs if f.endswith((".bin", ".txt"))
                     and os.path.getsize(os.path.join(r, f)) > 0 and certificati.impronta(os.path.join(r, f)) == sha]
        if not certs:
            print("%s: certificato non trovato in %s" % (sha[:16], cartella), file=sys.stderr)
            continue
        v, prem, sec = c.verifica(u, certs[0], log=os.path.join(cartella, "riverifica.log"))
        print("%s %s: verifica completa %s in %.0f s" % (u, sha[:16], v, sec))
        if v != "VALIDO":
            continue
        c.pozzo.aggiungi(certs[0], sha)
        if sha not in c.st.certificati:
            c.evento("CERTIFICATO", sha, os.path.getsize(certs[0]), c.dove)
        c.evento("VERIFICA", sha, "VALIDO", ";".join(x.replace(" ", "_") for x in prem) or "-",
                 durevole.sha256_file(c.exe.verificatore)[:16])
        riammessi.append(sha)
    if riammessi:
        with open(c.p("rifiutati.txt"), "a") as f:
            for sha in riammessi:
                f.write("# riammesso %s: verifica interrotta, poi VALIDO alla verifica completa\n" % sha)
    arr = c.p("ARRESTO.txt")
    if os.path.exists(arr):
        testo = open(arr).read()
        if riammessi and any(s_ in testo for s_ in riammessi) and not any(s_ in testo for s_ in veri):
            os.replace(arr, arr + ".risolto." + time.strftime("%Y%m%d-%H%M%S"))
            print("ARRESTO.txt messo da parte: riguardava solo certificati riammessi")
        else:
            print("ARRESTO.txt resta: %s" % testo.strip())
    c.riassunto()
    print("riammessi %d, rifiuti veri %d" % (len(riammessi), len(veri)))
    return 0


def cmd_frammenta(a):
    c = apri(a.stato, scrittura=False)
    soglie = {}
    if a.fase == 2 and c.cfg.get("ripiego", "vieta") == "soglia":
        # docs/CAMPAGNA.md 16: thresholds from the main state; a whole fan in ONE shard (it stops at
        # its first failure); a parked exit goes to the shard of its node when --per-nodo is given
        sk = c.scheletro()
        lav = SO.da_lavorare(sk, c.st, c.cfg)
        soglie = dict(lav)
        fans = {p: SO.ventaglio(sk, p) for p in SO.attive(c.st)}
        pd = SO.padri(sk)
        gruppo = lambda u: SO.unita(sk, c.st, u, fans, pd)
        gruppi = {}
        for u, _ in lav:
            gruppi.setdefault(gruppo(u), []).append(u)
        k = max(1, a.frammenti)
        parti = [[] for _ in range(k)]
        nodi = sorted({v[0].split(":")[0] for v in c.st.parcheggi.values()})
        for j, g in enumerate(sorted(gruppi)):
            dove = [c.st.parcheggi[u][0].split(":")[0] for u in gruppi[g] if u in c.st.parcheggi]
            if a.per_nodo and dove and nodi.index(dove[0]) < k:
                parti[nodi.index(dove[0])] += gruppi[g]
            else:
                parti[j % k] += gruppi[g]
        return _scrivi_frammenti(c, a, parti, soglie)
    if a.fase == 1:
        da_fare = [u for u in c.bersagli() if c.st.stato(u, c.cfg["max_errori"]) == "non_provata"]
    else:   # stage 2: waiting for the manager, or open with runs left under the policy
        da_fare = [u for u in c.bersagli() if c.st.stato(u, c.cfg["max_errori"]) == "da_gestore" or (
            c.st.stato(u, c.cfg["max_errori"]) == "aperta" and c.st.corse_gestore(u) < c.cfg["insisti"])]
    k = max(1, a.frammenti)
    return _scrivi_frammenti(c, a, [da_fare[j::k] for j in range(k)], {})


def _scrivi_frammenti(c, a, parti, soglie):
    os.makedirs(a.dest, exist_ok=True)
    for j, parte in enumerate(parti):
        if not parte:
            continue
        d = os.path.join(a.dest, "frammento_%02d" % j)
        if os.path.exists(d):
            print("%s esiste: lasciato com'e'" % d)
            continue
        os.makedirs(os.path.join(d, "scheletri"))
        shutil.copyfile(c.p("CONFIG.json"), os.path.join(d, "CONFIG.json"))
        if c.cfg.get("grafo"):
            shutil.copyfile(c.p(c.cfg["grafo"]), os.path.join(d, c.cfg["grafo"]))
        shutil.copyfile(c.p("scheletri", c.st.scheletro + ".txt"), os.path.join(d, "scheletri", c.st.scheletro + ".txt"))
        durevole.scrivi(os.path.join(d, "bersagli.txt"), "".join(u + "\n" for u in parte).encode())
        if soglie:
            durevole.scrivi(os.path.join(d, "soglie.txt"), "".join("%s %g\n" % (u, soglie[u]) for u in parte).encode())
        r = registro.Registro(d)
        r.scrivi("SCHELETRO", c.st.scheletro, c.st.gen)
        # the shard knows what the main ledger knows about its exits (stage 1 results for stage 2)
        for t in c.reg.righe:
            if t[0] in ("ESITO", "CORSA2", "PARCHEGGIO") and t[1] in parte:
                r.scrivi(*t)
        print("%s: %d uscite" % (d, len(parte)))
    return 0


def cmd_unisci(a):
    """Imports another state's (or shard's) ledger.  Every proof imported is re-checked by the unmodified verifier on its
    closure, exported alone, before it counts.  docs/CAMPAGNA.md 35: --paralleli N runs N independent verifier processes
    at a time (one closure each, as the background checks); the ledger is still written in the other ledger's order, and
    a refusal or a check without verdict stops the import before anything after it is written."""
    import subprocess
    from libcampagna.esegui import verdetto
    c = apri(a.stato, Eseguibili(a.verificatore, a.verificatore, db=a.db) if a.verificatore else None)
    altro = registro.Registro(os.path.dirname(os.path.abspath(a.registro)))
    altro.percorso = os.path.abspath(a.registro)
    altro.rileggi()
    chiave = lambda t: tuple(t[:-1]) if t[0] in ("ESITO", "CERTIFICATO") else tuple(t)   # where: not identity
    visti = {chiave(t) for t in c.reg.righe}
    # pass 1: what to import, and the closures to check
    righe, da_controllare, scelte = [], {}, set()
    for t in altro.righe:
        if t[0] in ("CORSA2", "PARCHEGGIO"):
            righe.append(("fatto", list(t)))
            continue
        if t[0] != "ESITO":
            continue
        t = list(t)
        dove = c.dove if a.pozzo else a.dove
        if dove and t[-1] != "-":
            t[-1] = dove
        if chiave(t) in visti:
            continue
        if t[3] == "NON_PERDE":
            if c.st.prova(t[1]) or t[1] in scelte:
                continue              # already proved: one proof per exit is enough
            if not a.pozzo or not a.verificatore:
                print("prova non importata: servono --pozzo e --verificatore", file=sys.stderr)
                continue
            scelte.add(t[1])
            da_controllare[t[4]] = (t[1], certificati.Pozzo(a.pozzo).chiusura(t[4]))
        righe.append(("esito", t))
    # pass 2: the checks, N at a time
    verdetti = {}
    attesa = list(da_controllare.items())
    vivi = {}
    base = c.p("importazione")
    shutil.rmtree(base, ignore_errors=True)
    t0 = time.time()
    while attesa or vivi:
        while attesa and len(vivi) < max(1, a.paralleli):
            sha, (u, ch) = attesa.pop(0)
            dest = os.path.join(base, sha[:24])
            certificati.esporta_chiusura(ch, dest)
            argv = [c.exe.verificatore, "cert", "--richiesta", "NON_PERDE", c.cfg["obiettivo"], u] + c.db_argv() + [
                "--memoria", str(c.cfg.get("verifica_memoria_mib", 4096)), "--pacchetto", dest,
                os.path.join(dest, os.path.basename(ch[sha]))]
            log = open(dest + ".log", "wb")
            vivi[sha] = (subprocess.Popen(argv, stdout=log, stderr=subprocess.STDOUT, preexec_fn=prefiglio()), log, dest)
        for sha, (pr, log, dest) in list(vivi.items()):
            if pr.poll() is None:
                continue
            log.close()
            out = open(dest + ".log", errors="replace").read().splitlines()
            verdetti[sha] = (verdetto(pr.returncode, out), [x for x in out if x.startswith("PREMESSA")])
            del vivi[sha]
        time.sleep(0.05)
    if da_controllare:
        print("controlli dell'importazione: %d chiusure in %.0f s, %d processi alla volta" % (
            len(da_controllare), time.time() - t0, max(1, a.paralleli)))
    # pass 3: the ledger, in the other ledger's order
    n = 0
    for tipo, t in righe:
        if tipo == "fatto":
            if tuple(t) not in visti:
                c.evento(*t)
                visti.add(tuple(t))
                n += 1
            continue
        if chiave(t) in visti:
            continue
        if t[3] == "NON_PERDE":
            if t[4] not in verdetti:
                continue
            v, prem = verdetti[t[4]]
            if v == "INTERROTTA":
                raise RuntimeError("verifica dell'importazione interrotta per %s: importato fin qui, nulla dopo" % t[1])
            if v != "VALIDO":
                raise ValueError("certificato importato non valido per %s" % t[1])
            u, ch = da_controllare[t[4]]
            for s_, p_ in ch.items():
                c.pozzo.aggiungi(p_, s_)
                c.evento("CERTIFICATO", s_, os.path.getsize(p_), c.dove)
            c.evento("VERIFICA", t[4], v, ";".join(x.replace(" ", "_") for x in prem) or "-",
                     durevole.sha256_file(c.exe.verificatore)[:16])
            t[-1] = c.dove
        c.evento(*t)
        visti.add(chiave(t))
        n += 1
    shutil.rmtree(base, ignore_errors=True)
    print("righe nuove %d" % n)
    c.riassunto()
    return 0


def cmd_dividi(a):
    """docs/CAMPAGNA.md 35: two (or more) shard states with disjoint halves of the exits."""
    from libcampagna import nodi
    c = apri(a.stato, scrittura=False)
    for d, mie in nodi.dividi(c, a.dest, a.parti):
        print("%s: %d uscite" % (d, len(mie)))
    return 0


def cmd_cedi(a):
    """docs/CAMPAGNA.md 35: rebalancing, giving side (guide and helper of this state stopped)."""
    from libcampagna import nodi
    c = apri(a.stato)
    cedute = nodi.cedi(c, a.quante, a.dest)
    print("cedute %d uscite non iniziate in %s" % (len(cedute), a.dest))
    c.riassunto()
    return 0


def cmd_ricevi(a):
    """docs/CAMPAGNA.md 35: rebalancing, receiving side (guide and helper of this state stopped)."""
    from libcampagna import nodi
    c = apri(a.stato)
    nuove, n = nodi.ricevi(c, a.cartella)
    print("ricevute %d uscite, %d righe del registro importate" % (len(nuove), n))
    c.riassunto()
    return 0


def cmd_sotto(a):
    sk = SK.leggi(a.scheletro)
    s = SK.sotto(sk, a.nodo)
    SK.scrivi(a.uscita, s)
    print("sotto-scheletro %s: X %d, avversario %d, uscite %d" % (a.nodo, len(s.x), len(s.y), len(s.uscite)))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("crea")
    c.add_argument("stato")
    c.add_argument("--scheletro", required=True)
    c.add_argument("--grafo")
    c.add_argument("--bersagli")
    c.add_argument("--ventaglio", action="store_true", help="threshold rule: the skeleton is one fan (measurements)")
    for k, v in config.PREDEFINITI.items():
        if k in ("versione", "obiettivo", "istanza", "grafo", "radice"):
            continue
        c.add_argument("--" + k.replace("_", "-"), dest=k, type=type(v) if v is not None else str)
    e = sub.add_parser("esegui")
    e.add_argument("stato")
    e.add_argument("--fase", default="12")
    e.add_argument("--risolutore", required=True)
    e.add_argument("--verificatore", required=True)
    e.add_argument("--gestore")
    e.add_argument("--egdb-tool")
    e.add_argument("--db")
    e.add_argument("--processi", type=int, default=None, help="stage-1 jobs at once (default: CONFIG processi1)")
    e.add_argument("--specchio")
    e.add_argument("--max-nuovi", type=int)
    e.add_argument("--max-bersagli", type=int)
    e.add_argument("--parcheggio", help="folder of the node for manager states (docs/CAMPAGNA.md 16)")
    e.add_argument("--risolutore-par", help="dama_solver_par (stadio2 parallelo, docs/CAMPAGNA.md 21)")
    e.add_argument("--core-totali", type=int, default=int(os.environ.get("NCPUS", "28")),
                   help="cores of this job for the parallel stage (one stays for the background checks)")
    e.add_argument("--indice-db", help="shared index image of the database on this node (--indice-db of the worker)")
    e.add_argument("--core-lavoro", type=int, default=0,
                   help="physical cores of this job (0: no affinity); the guide binds itself and its children")
    e.add_argument("--socket", type=int, default=None,
                   help="docs/CAMPAGNA.md 29: the job's cores all on this socket (guide 0, helper 1)")
    e.add_argument("--salta-core", type=int, default=0,
                   help="skip the first N physical cores of each socket (a second job on the same node)")
    e.add_argument("--con-aiuto", action="store_true",
                   help="threshold rule: share the due jobs with helper jobs on this node (docs/CAMPAGNA.md 26)")
    e.add_argument("--kr-comando", help="docs/CAMPAGNA.md 31: Kingsrow scoring command, run as "
                   "<command> <positions file> <seconds> <scores tsv>")
    h = sub.add_parser("aiuta")
    h.add_argument("--kr-comando", help="docs/CAMPAGNA.md 31: as for esegui")
    h.add_argument("stato")
    h.add_argument("--risolutore-par", required=True)
    h.add_argument("--db")
    h.add_argument("--core-totali", type=int, default=int(os.environ.get("NCPUS", "28")))
    h.add_argument("--indice-db")
    h.add_argument("--core-lavoro", type=int, default=0)
    h.add_argument("--salta-core", type=int, default=0)
    h.add_argument("--socket", type=int, default=None)
    h.add_argument("--chi", help="name of the helper (default aiutante-<PBS job>)")
    h.add_argument("--attesa-fine", type=float, default=1800.0,
                   help="seconds the guide's end mark must stay before the helper ends")
    s = sub.add_parser("stato")
    s.add_argument("stato")
    s.add_argument("--uscite", action="store_true")
    s.add_argument("--soglie", action="store_true")
    s.add_argument("--aperte", action="store_true", help="order soglie: exits not proved with their attempts (docs 28)")
    k = sub.add_parser("componi")
    k.add_argument("stato")
    k.add_argument("--verificatore", required=True)
    k.add_argument("--db")
    k.add_argument("--esporta")
    p = sub.add_parser("politica")
    p.add_argument("stato")
    p.add_argument("--applica", action="store_true")
    r = sub.add_parser("ripiega")
    r.add_argument("stato")
    r.add_argument("--comando", required=True)
    r.add_argument("--secondi", type=float, default=600.0)
    q = sub.add_parser("pulisci")
    q.add_argument("stato")
    q.add_argument("--parcheggio")
    rv = sub.add_parser("riverifica")
    rv.add_argument("stato")
    rv.add_argument("--verificatore", required=True)
    rv.add_argument("--db")
    so = sub.add_parser("soglia")
    so.add_argument("stato")
    so.add_argument("--comando-mosse", required=True)
    so.add_argument("--comando-forza", required=True)
    so.add_argument("--secondi", type=float, default=600.0)
    cf = sub.add_parser("configura")
    cf.add_argument("stato")
    cf.add_argument("--imposta", action="append", required=True, metavar="CHIAVE=VALORE")
    cf.add_argument("--secco", action="store_true")
    rt = sub.add_parser("ritorna")
    rt.add_argument("stato")
    rt.add_argument("--scheletro", required=True)
    rt.add_argument("--secco", action="store_true")
    cm = sub.add_parser("cambia-mossa")
    cm.add_argument("stato")
    cm.add_argument("--nodo", required=True)
    cm.add_argument("--mossa")
    cm.add_argument("--comando-mosse", required=True)
    cm.add_argument("--comando-forza", required=True)
    cm.add_argument("--secondi", type=float, default=600.0)
    cm.add_argument("--secco", action="store_true")
    n = sub.add_parser("scheletro")
    n.add_argument("stato")
    n.add_argument("--nuovo", required=True)
    f = sub.add_parser("frammenta")
    f.add_argument("stato")
    f.add_argument("--frammenti", type=int, required=True)
    f.add_argument("--dest", required=True)
    f.add_argument("--fase", type=int, default=1, choices=(1, 2))
    f.add_argument("--per-nodo", action="store_true", help="threshold rule: shard j = j-th node holding parked states")
    u = sub.add_parser("unisci")
    u.add_argument("stato")
    u.add_argument("registro")
    u.add_argument("--dove")
    u.add_argument("--pozzo", help="the shard's certificati/ folder, when reachable: files copied into this pool")
    u.add_argument("--verificatore")
    u.add_argument("--db")
    u.add_argument("--paralleli", type=int, default=1, help="docs/CAMPAGNA.md 35: verifier processes at a time")
    dv = sub.add_parser("dividi")
    dv.add_argument("stato")
    dv.add_argument("--dest", required=True)
    dv.add_argument("--parti", type=int, default=2)
    ce = sub.add_parser("cedi")
    ce.add_argument("stato")
    ce.add_argument("--quante", type=int, required=True)
    ce.add_argument("--dest", required=True)
    rc = sub.add_parser("ricevi")
    rc.add_argument("stato")
    rc.add_argument("cartella")
    t = sub.add_parser("sotto")
    t.add_argument("scheletro")
    t.add_argument("nodo")
    t.add_argument("uscita")
    a = ap.parse_args(argv)
    return {"crea": cmd_crea, "esegui": cmd_esegui, "stato": cmd_stato, "componi": cmd_componi,
            "politica": cmd_politica, "pulisci": cmd_pulisci, "ripiega": cmd_ripiega, "scheletro": cmd_scheletro,
            "soglia": cmd_soglia, "riverifica": cmd_riverifica, "aiuta": cmd_aiuta, "configura": cmd_configura,
            "ritorna": cmd_ritorna, "cambia-mossa": cmd_cambia_mossa,
            "frammenta": cmd_frammenta, "unisci": cmd_unisci, "sotto": cmd_sotto, "dividi": cmd_dividi,
            "cedi": cmd_cedi, "ricevi": cmd_ricevi}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
