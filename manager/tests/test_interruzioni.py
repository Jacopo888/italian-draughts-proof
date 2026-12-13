"""Kill/restart tests (SOLVER 11.5, first point; M3, M4, M6).

Scenarios (each first run once without interruptions = reference):
  grafo  a random abstract graph, tiny budgets: many waves, splits, a composition
  reale  a real position without database, budgets that make the root job fail,
         so that the manager splits, retries with doubled budgets and composes;
         jobs last long enough to be killed while running

Tests per scenario:
  casuale   SIGKILL of the manager after a random delay, restart, 100 times
            (DAMA_GESTORE_UCCIDI_N), then run to the end
  punti     the manager kills itself at a chosen crash point (prove.py):
            torn log line, certificate .tmp not renamed, job folder in place
            without ESITO (result of an earlier generation, M4), between VERIFICA
            and FATTO, right after a worker launch, composition written but not
            verified; random point and occurrence, until the run ends
  lavori    random SIGKILL of running workers (each job at most once).  A kill is sent to
            a process only after a SIGSTOP has been seen to stop it (it was alive and not
            ending: it then dies of the signal), and it is "certain" when the job's folder
            had no esito.txt at that moment (the job's result was not written: a paused
            session, whose attempt is complete, is not an interrupted job).  Exact check:
            every certain kill whose job the manager then finished has its ALLARME
            lavoro_interrotto, and there is no alarm without a kill.
After every interrupted run: final outcome and final certificate hash equal to
the reference, final certificate VALIDO in a folder with only certificati/, no
worker left running after a manager kill (PDEATHSIG), exit codes only 0/4 or
the kill itself.
"""

import os
import random
import signal
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from comune import (ESEGUI, PN, RADICE, Cartella, Rapporto, avvia, crea, esegui_fino_alla_fine,  # noqa: E402
                    processi_lavoro, scala, stato_finale, verifica_altrove)

import generatore  # noqa: E402

R = Rapporto("interruzioni")
N_UCCISIONI = int(os.environ.get("DAMA_GESTORE_UCCIDI_N", "100"))
PUNTI = ["riga", "certificato", "esito", "verifica", "lavoro", "composizione"]
if PN:
    # docs/worklog/MANAGER_FOR_THE_PILOT.md: a job folder half packed; snapshot written, not renamed;
    # during log compaction; POTATURA lines written, files not yet removed (final pruning)
    PUNTI += ["pacco"]
    if "--istantanea" in ESEGUI:
        PUNTI += ["istantanea", "compatta"]
    if "--compatta" in ESEGUI:
        PUNTI += ["potatura"]


def grafo_scenario(base):
    rng = random.Random(2026)
    while True:
        g = generatore.grafo_casuale(rng, 22, p_db=0.0)
        p = os.path.join(base, "grafo.txt")
        with open(p, "w") as f:
            f.write(g.testo())
        # a root with a long enough upper graph: pick the node with most reachable nodes
        def raggiunti(q):
            vis, coda = {q}, [q]
            while coda:
                for s in g.succ[coda.pop()]:
                    if s not in vis:
                        vis.add(s)
                        coda.append(s)
            return len(vis)
        q = max(g.ordine, key=raggiunti)
        if raggiunti(q) >= 12:
            return ["--grafo", p, "--radice", q, "--obiettivo", "W", "--profondita", "1", "--budget", "1",
                    "--tentativi", "2"]


def reale_scenario(base):
    # b06 of solver/tests/benchmark_posizioni.txt: 3178 expansions in one job;
    # here budgets of 64..128 expansions per job force splits and retries.
    return ["--fen", "B:W22,K14:B5,9", "--obiettivo", "W", "--modo", "certo", "--profondita", "1",
            "--budget", "64", "--tentativi", "2"]


SCENARI = {"grafo": grafo_scenario, "reale": reale_scenario}


def processi_orfani(stato):
    return [pid for pid, _ in processi_lavoro(stato)]


def attendi_orfani(stato):
    for _ in range(100):
        o = processi_orfani(stato)
        if not o:
            return []
        time.sleep(0.05)
    return processi_orfani(stato)


def controlla_finale(stato, rif, tag, base):
    rc, out, err = esegui_fino_alla_fine(stato)
    e, sha = stato_finale(stato)
    R.controlla(rc in (0, 4), "%s: codice finale %d: %s" % (tag, rc, err.strip()[-400:]))
    R.controlla((e, sha) == rif, "%s: risultato %s, riferimento %s" % (tag, (e, sha), rif))
    if e in ("NON_PERDE", "PERDE"):
        prima = verifica_altrove(stato, e, sha, os.path.join(base, "altrove"))
        R.controlla(prima == "VALIDO", "%s: certificato finale altrove: %s" % (tag, prima))
    rc, out, err = esegui_fino_alla_fine(stato)  # idempotent restart of a finished run
    R.controlla(rc in (0, 4) and stato_finale(stato) == rif, "%s: ripartenza dopo la fine" % tag)


def uccisioni_casuali(base, opzioni, rif, rng, tag, tmax):
    stato = os.path.join(base, tag + "_s_casuale")
    crea(stato, *opzioni)
    n = 0
    finito = False
    while n < N_UCCISIONI:
        p = avvia(stato)
        attesa = rng.uniform(0.0, tmax)
        try:
            p.wait(timeout=attesa)
            err = p.stderr.read()
            R.controlla(p.returncode in (0, 4), "%s: codice %d: %s" % (tag, p.returncode, err.strip()[-400:]))
            finito = True
            break
        except subprocess.TimeoutExpired:
            p.send_signal(signal.SIGKILL)
            p.wait()
            p.stderr.close()
            n += 1
            orfani = attendi_orfani(stato)
            R.controlla(not orfani, "%s: lavoratori rimasti dopo l'uccisione: %s" % (tag, orfani))
    R.conta("%s: uccisioni casuali" % tag, n)
    R.conta("%s: finito prima delle %d uccisioni" % (tag, N_UCCISIONI), 1 if finito else 0)
    controlla_finale(stato, rif, tag + "/casuale", base)


def conta_eventi(stato):
    """How often each crash point is reached in an uninterrupted run (from its log)."""
    from gestore.principale import carica_stato
    # from the replayed state (a snapshot plus the log after it, when snapshots are on)
    st, _ = carica_stato(stato)
    n = {"ESITO": len(st.esiti), "LAVORO": len(st.ordine_lavori), "VERIFICA": len(st.verifiche)}
    nodi = len(st.nodi)
    voci = range(st.ultima_seq)
    return {"riga": max(1, len(voci) - n["LAVORO"] - nodi), "certificato": max(1, n["VERIFICA"]),
            "esito": max(1, n["ESITO"]), "verifica": max(1, n["VERIFICA"]),
            "lavoro": max(1, n["LAVORO"]), "composizione": 1, "pacco": max(1, n["ESITO"]),
            "istantanea": max(1, len(voci) // 50), "compatta": max(1, len(voci) // 50), "potatura": 1}


def punti_di_crash(base, opzioni, rif, rng, tag, eventi):
    stato = os.path.join(base, tag + "_s_punti")
    crea(stato, *opzioni)
    colpiti = {}
    massimo = dict(eventi)
    for i in range(N_UCCISIONI):
        # every point armed at an early occurrence (the first one reached kills):
        # each run advances a little, so many runs are killed before the end
        armati = {p: rng.randint(1, max(3, massimo[p] // 20)) for p in PUNTI
                  if p == "riga" or rng.random() < (0.3 if p == "composizione" else 0.5)}
        punto = ",".join("%s:%d" % kv for kv in sorted(armati.items()))
        rc, out, err = esegui_fino_alla_fine(stato, env={"DAMA_GESTORE_UCCIDI": punto})
        if rc == -signal.SIGKILL:
            fired = [r.split()[-1] for r in err.splitlines() if r.startswith("PROVA uccisione al punto")]
            k = fired[-1] if fired else "?"
            colpiti[k] = colpiti.get(k, 0) + 1
            orfani = attendi_orfani(stato)
            R.controlla(not orfani, "%s: lavoratori rimasti: %s" % (tag, orfani))
            continue
        R.controlla(rc in (0, 4), "%s: codice %d con %s: %s" % (tag, rc, punto, err.strip()[-400:]))
        break
    R.conta("%s: esecuzioni con punti armati" % tag, i + 1)
    for k, v in sorted(colpiti.items()):
        R.conta("%s: interruzioni al punto %s" % (tag, k), v)
    controlla_finale(stato, rif, tag + "/punti", base)


def disco_pieno(base, opzioni, rif, rng, tag, eventi):
    """The device fills up in the middle of a durable write (prove.py `disco_pieno`): half of
    the bytes reach the file, the write fails with ENOSPC.  The manager must stop (not go on
    with a torn record in the middle of a log or pack), leave no worker behind, and the next
    run on a device with room must reach the reference result."""
    stato = os.path.join(base, tag + "_s_disco")
    crea(stato, *opzioni)
    fermate = 0
    massimo = max(3, eventi["riga"] // 4)
    for _ in range(N_UCCISIONI):
        rc, out, err = esegui_fino_alla_fine(stato, env={"DAMA_GESTORE_UCCIDI":
                                                         "disco_pieno:%d" % rng.randint(1, massimo)})
        if rc in (0, 4):
            break
        R.controlla("ENOSPC" in err or "disco pieno" in err or "No space" in err,
                    "%s: disco pieno, uscita %d senza l'errore atteso: %s" % (tag, rc, err.strip()[-400:]))
        R.controlla(rc > 0, "%s: disco pieno, codice %d" % (tag, rc))
        fermate += 1
        orfani = attendi_orfani(stato)
        R.controlla(not orfani, "%s: lavoratori rimasti dopo il disco pieno: %s" % (tag, orfani))
    R.conta("%s: fermate per disco pieno" % tag, fermate)
    controlla_finale(stato, rif, tag + "/disco", base)


def stato_processo(pid):
    """The state letter of /proc/<pid>/stat (R, S, T, Z, ...), None if the process is gone."""
    try:
        with open("/proc/%d/stat" % pid) as f:
            return f.read().rsplit(")", 1)[1].split()[0]
    except (OSError, IndexError):
        return None


def cartella_del_processo(pid):
    """The job folder a worker process writes into: --uscita of a `risolvi` process, the
    folder of the stdout file of a child of the fork server.  None if it cannot be read."""
    try:
        cmd = open("/proc/%d/cmdline" % pid, "rb").read().split(b"\0")
        if b"--uscita" in cmd:
            return os.fsdecode(cmd[cmd.index(b"--uscita") + 1])
        return os.path.dirname(os.readlink("/proc/%d/fd/1" % pid))
    except (OSError, IndexError):
        return None


def uccidi_da_fermo(pid, gia_uccisi=()):
    """SIGSTOP, and SIGKILL only once the process is seen stopped.  A plain SIGKILL may reach
    a process that has already finished its job and is ending (a zombie accepts it without
    any effect): whether the manager sees an interruption would then depend on the timing.
    A stopped process was alive and not ending, cannot go on, and dies of the SIGKILL: its
    end is a signal, whatever it had written. Read the actual job AFTER stopping: a
    paused session may have been continued since process discovery. Returns (job, kind):
      "certa"    killed in an existing temporary folder without esito.txt,
                 so if the manager collects this job it must record the interruption;
      "incerta"  killed, but esito.txt was there (a job at its very end, or a paused session,
                 whose attempt is complete: losing it is not an interruption);
      None       not killed: the process was already ending or gone."""
    try:
        os.kill(pid, signal.SIGSTOP)
    except ProcessLookupError:
        return None
    fermo = False
    scadenza = time.monotonic() + 5.0
    while time.monotonic() < scadenza:
        s = stato_processo(pid)
        if s in ("T", "t"):
            fermo = True
            break
        if s in (None, "Z", "X"):
            return None            # it was ending: the stop never took effect
        time.sleep(0.0005)
    try:
        if not fermo:
            os.kill(pid, signal.SIGCONT)     # never leave a process stopped
            return None
        d = cartella_del_processo(pid)
        nome = os.path.basename(d or "")
        lavoro = nome.split(".")[0].encode()
        from gestore.durevole import sha_valida
        if not sha_valida(os.fsdecode(lavoro)) or lavoro in gia_uccisi:
            os.kill(pid, signal.SIGCONT)
            return None
        # A completed folder may already have been packed and deleted. Its missing
        # esito.txt then says nothing about whether this attempt finished.
        scritto = not (nome.endswith(".tmp") and os.path.isdir(d)) or os.path.exists(os.path.join(d, "esito.txt"))
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        return None
    return lavoro, "incerta" if scritto else "certa"


def uccisioni_lavoratori(base, opzioni, rif, rng, tag):
    stato = os.path.join(base, tag + "_s_lavori")
    crea(stato, *opzioni)
    tr = stato + ".traccia"
    p = avvia(stato, extra=("--traccia", tr))
    uccisi, certi = set(), set()
    while p.poll() is None:
        for pid, lavoro in processi_lavoro(stato):
            if lavoro is None or lavoro in uccisi or rng.random() < 0.5:
                continue
            colpo = uccidi_da_fermo(pid, uccisi)
            if colpo is not None:
                lavoro, come = colpo
                uccisi.add(lavoro)
                if come == "certa":
                    certi.add(os.fsdecode(lavoro))
        time.sleep(rng.uniform(0.0, 0.05))
    err = p.stderr.read()
    p.stderr.close()
    R.controlla(p.returncode in (0, 4), "%s: codice %d: %s" % (tag, p.returncode, err.strip()[-400:]))
    R.conta("%s: lavoratori uccisi" % tag, len(uccisi))
    R.conta("%s: di cui con il lavoro certamente non finito" % tag, len(certi))
    from gestore.principale import carica_stato
    st = carica_stato(stato)[0]
    allarmi = [a.split() for a in st.allarmi if a.startswith("lavoro_interrotto ")]
    n_al = len(allarmi)
    interrotti = {a[1] for a in allarmi if len(a) > 1}
    R.conta("%s: ALLARME lavoro_interrotto" % tag, n_al)
    # no interruption without a kill (each job is killed at most once)
    R.controlla(n_al <= len(uccisi), "%s: interruzioni registrate %d, uccisi %d" % (tag, n_al, len(uccisi)))
    # ... and the identity of each interrupted job is a killed one, except where the identity
    # read after the stop may be stale: a process in an already completed folder ("incerta") can
    # be a paused session the manager has just told to continue as a new job, whose output has
    # not been redirected yet (lavoro 36741).  Each such kill may account for one other job.
    senza = interrotti - {os.fsdecode(i) for i in uccisi}
    incerte = len(uccisi) - len(certi)
    R.controlla(len(senza) <= incerte,
                "%s: interruzioni senza uccisione %s, uccisioni di identita' incerta %d" % (tag, sorted(senza), incerte))
    # Every job killed for certain is either recorded as interrupted, or the manager never
    # collected it: no ESITO (the run ended first), or ESITO ANNULLATO (sequenza libera: the
    # manager itself was cancelling it).  This holds whatever the timing.
    # A run ahead of its decision (--anticipa si) that is killed before a LAVORO adopts it is
    # not the logical job: the manager discards it, and the job, once decided, runs again from
    # the start (unkilled: each job is killed at most once).  The trace names these runs.
    speculativi = set()
    try:
        for r in open(tr):
            t = r.rstrip("\n").split("\t")
            if len(t) >= 11 and t[1] == "fine" and t[-1] == "anticipo" and t[7] == "None":
                speculativi.add(t[2])
    except OSError:
        pass
    R.conta("%s: uccisioni di esecuzioni anticipate non adottate" % tag,
            len({l for l in certi if l[:16] in speculativi}))
    for lavoro in sorted(certi):
        if lavoro[:16] in speculativi:
            continue
        e = st.esiti.get(lavoro)
        R.controlla(lavoro in interrotti or e is None or e[0] == "ANNULLATO",
                    "%s: lavoro %s ucciso da fermo senza esito.txt, ESITO %s senza ALLARME lavoro_interrotto"
                    % (tag, lavoro[:12], e[0] if e else "-"))
    R.conta("%s: uccisioni certe registrate come interruzioni" % tag, len(certi & interrotti))
    controlla_finale(stato, rif, tag + "/lavori", base)


def main():
    rng = random.Random(int(os.environ.get("DAMA_GESTORE_SEME", "5")))
    scelti = os.environ.get("DAMA_GESTORE_SCENARI", "grafo,reale").split(",")
    with Cartella("interruzioni") as base:
        for nome in scelti:
            opzioni = SCENARI[nome](base)
            ref = os.path.join(base, "riferimento_" + nome)
            crea(ref, *opzioni)
            t0 = time.monotonic()
            rc, out, err = esegui_fino_alla_fine(ref)
            durata = time.monotonic() - t0
            rif = stato_finale(ref)
            if not R.controlla(rc in (0, 4) and rif[0] is not None, "%s: riferimento: %d %s" % (nome, rc, err)):
                continue
            comp = os.listdir(os.path.join(ref, "composizione"))
            R.conta("%s: riferimento %s, composizione %s, %.1f s" % (nome, rif[0], "si" if comp else "no", durata))
            R.controlla(bool(comp), "%s: lo scenario non arriva a una composizione" % nome)
            # a second uninterrupted run gives the same certificate (determinism)
            ref2 = os.path.join(base, "riferimento2_" + nome)
            crea(ref2, *opzioni)
            esegui_fino_alla_fine(ref2, extra=("--processi", "1"))
            R.controlla(stato_finale(ref2) == rif, "%s: due esecuzioni (P=2, P=1) diverse" % nome)
            uccisioni_casuali(base, opzioni, rif, rng, nome, max(0.5, min(2.0, durata / 3)))
            punti_di_crash(base, opzioni, rif, rng, nome, conta_eventi(ref))
            disco_pieno(base, opzioni, rif, rng, nome, conta_eventi(ref))
            uccisioni_lavoratori(base, opzioni, rif, rng, nome)
    return R.fine()


if __name__ == "__main__":
    sys.exit(main())
