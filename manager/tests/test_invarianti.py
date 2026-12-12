"""Invariants M2-M6 (RISOLUTORE 11.2, 11.5 second point).

  duplicati   a finished run gets, in a new generation, a copy of every LAVORO,
              ESITO, VERIFICA and FATTO line (jobs executed twice, results of an
              earlier generation): replay ignores them (M3), the result is the same
  precedente  the manager dies after a worker ended and its folder is in place but
              before ESITO: the restart takes that earlier-generation result
              without running the job again (M4)
  alterato    a job certificate in certificati/ altered: restored from the job
              folder (ALLARME certificato_ripristinato), same result (M2);
              altered and every copy removed: ALLARME certificato_alterato, the
              composition citing it is no longer a fact, the job is run again and
              a valid root certificate is composed again (M2)
  registro    a line in the middle of the log altered: the manager stops (exit 6);
              a torn final line is discarded (covered by test_interruzioni)
  due         a second manager on the same folder exits at once (exit 5); with
              LOCK removed by hand, the second one starts, raises GENERAZIONE and
              the first stops at its next write (exit 5); the second one ends
              with the reference result (M6)
  conflitto   two opposite facts for the same node: the manager stops (exit 6, M5)
"""

import os
import random
import shutil
import signal
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from comune import (RADICE, Cartella, Rapporto, avvia, crea, esegui_fino_alla_fine, gestore,  # noqa: E402
                    leggi_file_lavoro, rimuovi_copie_nei_pacchi, stato_finale, verifica_altrove)

import generatore  # noqa: E402
from gestore import durevole  # noqa: E402
from gestore.registro import Registro, leggi_generazione, rileggi  # noqa: E402

R = Rapporto("invarianti")
REALE = ["--fen", "B:W22,K14:B5,9", "--obiettivo", "W", "--modo", "certo", "--profondita", "1",
         "--budget", "64", "--tentativi", "2"]


def scenario_grafo(base):
    rng = random.Random(2026)
    g = generatore.grafo_casuale(rng, 22, p_db=0.0)
    p = os.path.join(base, "grafo.txt")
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
    return ["--grafo", p, "--radice", q, "--obiettivo", "W", "--profondita", "1", "--budget", "1",
            "--tentativi", "2"]


def nuova_generazione(stato):
    g = leggi_generazione(stato) + 1
    durevole.scrivi_durevole(os.path.join(stato, "GENERAZIONE"), "%d\n" % g)
    voci = rileggi(stato)
    return Registro(stato, g, voci[-1].seq + 1), voci


def test_duplicati(base, opz, rif):
    stato = os.path.join(base, "dup")
    crea(stato, *opz)
    esegui_fino_alla_fine(stato)
    reg, voci = nuova_generazione(stato)
    dup = [(v.tipo, v.campi) for v in voci if v.tipo in ("ESITO", "VERIFICA", "FATTO")]
    lav = [(v.tipo, v.campi) for v in voci if v.tipo == "LAVORO"]
    reg.gruppo_onda(10 ** 6, lav)
    reg.scrivi(dup)
    reg.chiudi()
    rc, out, err = esegui_fino_alla_fine(stato)
    R.controlla(rc == 0 and stato_finale(stato) == rif, "duplicati: %d %s %s" % (rc, stato_finale(stato), err))
    n = sum(1 for v in rileggi(stato) if v.tipo != "AVVIO")
    rc, out, err = esegui_fino_alla_fine(stato)
    R.controlla(sum(1 for v in rileggi(stato) if v.tipo != "AVVIO") == n,
                "duplicati: una ripartenza dopo la fine scrive nel registro (oltre ad AVVIO)")
    R.conta("righe duplicate ignorate", len(dup) + len(lav))


def test_precedente(base, opz, rif):
    stato = os.path.join(base, "prec")
    crea(stato, *opz)
    rc, out, err = esegui_fino_alla_fine(stato, env={"DAMA_GESTORE_UCCIDI": "esito:3"})
    R.controlla(rc == -signal.SIGKILL, "precedente: il punto 'esito' non è stato raggiunto")
    voci = rileggi(stato)
    senza = [v.campi[0] for v in voci if v.tipo == "LAVORO"
             if v.campi[0] not in {w.campi[0] for w in voci if w.tipo == "ESITO"}
             and os.path.isdir(os.path.join(stato, "lavori", v.campi[0]))]
    R.controlla(len(senza) == 1, "precedente: cartelle senza ESITO: %s" % senza)
    g_vecchia = leggi_generazione(stato)
    rc, out, err = esegui_fino_alla_fine(stato)
    R.controlla(rc == 0 and stato_finale(stato) == rif, "precedente: %d %s" % (rc, stato_finale(stato)))
    for id_ in senza:
        rich = leggi_file_lavoro(stato, id_, "richiesta.txt") or ""
        R.controlla("generazione %d\n" % g_vecchia in rich, "precedente: il lavoro %s è stato rieseguito" % id_)
        e = [v for v in rileggi(stato) if v.tipo == "ESITO" and v.campi[0] == id_]
        R.controlla(len(e) == 1 and e[0].g > g_vecchia, "precedente: ESITO di %s" % id_)
    R.conta("risultati di una generazione precedente accettati", len(senza))


def certificati_di_lavoro(stato):
    """(sha, path in certificati/) of job certificates cited by the composition."""
    comp = os.listdir(os.path.join(stato, "composizione"))[0]
    out = []
    for r in open(os.path.join(stato, "composizione", comp)):
        t = r.split()
        if t and t[0] == "rif":
            sha = t[2][7:]
            out.append((sha, durevole.trova_certificato(os.path.join(stato, "certificati"), sha)))
    return out


def altera(percorso):
    dati = bytearray(open(percorso, "rb").read())
    i = len(dati) // 2
    dati[i] = ord("x") if dati[i] != ord("x") else ord("y")
    open(percorso, "wb").write(bytes(dati))


def test_alterato(base, opz, rif):
    stato = os.path.join(base, "alt")
    crea(stato, *opz)
    esegui_fino_alla_fine(stato)
    citati = certificati_di_lavoro(stato)
    if not R.controlla(bool(citati), "alterato: la composizione non cita certificati"):
        return
    sha, f = citati[0]
    altera(f)
    rc, out, err = esegui_fino_alla_fine(stato)
    al = [v.campi for v in rileggi(stato) if v.tipo == "ALLARME"]
    R.controlla(rc == 0 and stato_finale(stato) == rif, "alterato/ripristino: %d %s" % (rc, stato_finale(stato)))
    R.controlla(["certificato_ripristinato", sha] in al, "alterato: manca certificato_ripristinato %s" % al)
    R.controlla(durevole.impronta_certificato(f) == sha, "alterato: file non ripristinato")
    # now remove every copy
    altera(f)
    for d in os.listdir(os.path.join(stato, "lavori")):
        for sub in ("", "figli"):
            dd = os.path.join(stato, "lavori", d, sub)
            if not os.path.isdir(dd):
                continue
            for nome in os.listdir(dd):
                p = os.path.join(dd, nome)
                if os.path.isfile(p) and nome.startswith(("certificato", sha)) and \
                        durevole.impronta_certificato(p) == sha:
                    os.unlink(p)
    rimuovi_copie_nei_pacchi(stato, sha)   # packed job folders hold copies too
    n_lav = sum(1 for v in rileggi(stato) if v.tipo == "LAVORO")
    rc, out, err = esegui_fino_alla_fine(stato)
    voci = rileggi(stato)
    al = [v.campi for v in voci if v.tipo == "ALLARME"]
    e, sha2 = stato_finale(stato)
    R.controlla(rc == 0 and e == rif[0], "alterato/perso: %d %s %s" % (rc, e, err.strip()[-300:]))
    R.controlla(any(a[:2] == ["certificato_alterato", sha] for a in al), "alterato: manca certificato_alterato")
    R.controlla(any(a[0] == "certificato_con_riferimento_escluso" for a in al),
                "alterato: la composizione non è stata esclusa")
    R.controlla(sum(1 for v in voci if v.tipo == "LAVORO") > n_lav, "alterato: nessun lavoro rieseguito")
    if e:
        prima = verifica_altrove(stato, e, sha2, os.path.join(base, "altrove_alt"))
        R.controlla(prima == "VALIDO", "alterato: certificato finale %s" % prima)
    R.conta("certificati alterati gestiti", 2)


def test_registro(base, opz):
    stato = os.path.join(base, "reg")
    crea(stato, *opz)
    esegui_fino_alla_fine(stato)
    f = os.path.join(stato, "registro", sorted(os.listdir(os.path.join(stato, "registro")))[0])
    righe = open(f, "rb").read().split(b"\n")
    i = len(righe) // 2
    salvata = righe[i]
    # a different last CRC digit (writing "0" over a CRC that ends in "0" altered nothing)
    righe[i] = righe[i].replace(b"NODO", b"NODI", 1) if b"NODO" in righe[i] else \
        righe[i][:-1] + (b"1" if righe[i].endswith(b"0") else b"0")
    open(f, "wb").write(b"\n".join(righe))
    rc, out, err = gestore("esegui", stato)
    R.controlla(rc == 6 and "registro" in err, "registro: riga alterata in mezzo, codice %d %s" % (rc, err))
    rc, out, err = gestore("stato", stato)
    R.controlla(rc != 0, "registro: 'stato' accetta un registro corrotto")
    righe[i] = salvata
    open(f, "wb").write(b"\n".join(righe))
    rc, out, err = gestore("esegui", stato)
    R.controlla(rc == 0, "registro: dopo il ripristino %d %s" % (rc, err))
    R.conta("registro corrotto rifiutato", 1)


def test_due(base, rif):
    stato = os.path.join(base, "due")
    crea(stato, *REALE)
    # Keep A alive through the probes and until B owns a newer generation. A used
    # to be allowed to finish in the gap between `stato` and B's Python startup.
    marca = os.path.join(base, "due.pausa")
    a = avvia(stato, extra=("--processi", "1"),
              env={"DAMA_GESTORE_PAUSA": "lavoro:1", "DAMA_GESTORE_PAUSA_FILE": marca})
    b = None
    try:
        if not R.controlla(attendi_file(marca, a), "due: pausa del primo gestore non raggiunta"):
            return
        rc, out, err = gestore("esegui", stato, timeout=60)
        R.controlla(rc == 5 and "altro gestore" in err, "due: il secondo gestore non è uscito: %d %s" % (rc, err))
        rc, out, err = gestore("stato", stato)
        R.controlla(rc == 0 and "gestore_attivo si" in out, "due: 'stato' durante l'esecuzione: %s" % out)
        prima = leggi_generazione(stato)
        os.unlink(os.path.join(stato, "LOCK"))
        b = avvia(stato, extra=("--processi", "1"))
        limite = time.monotonic() + 120
        while leggi_generazione(stato) <= prima and b.poll() is None and time.monotonic() < limite:
            time.sleep(0.01)
        R.controlla(leggi_generazione(stato) > prima, "due: il sostituto non ha acquisito la generazione")
        os.unlink(marca)
        a.wait(timeout=300)
        erra = a.stderr.read()
        R.controlla(a.returncode == 5 and "escluso" in erra, "due: il primo non si è fermato: %d %s" % (a.returncode, erra))
        b.wait(timeout=1200)
        errb = b.stderr.read()
        R.controlla(b.returncode == 0 and stato_finale(stato) == rif,
                    "due: secondo gestore %d %s %s" % (b.returncode, stato_finale(stato), errb.strip()[-300:]))
        R.conta("gestori esclusi", 2)
    finally:
        if os.path.exists(marca):
            os.unlink(marca)
        for p in (a, b):
            if p is not None:
                if p.poll() is None:
                    p.kill()
                p.wait()
                p.stderr.close()


def attendi_file(f, p, secondi=180):
    t0 = time.monotonic()
    while not os.path.exists(f):
        if p.poll() is not None or time.monotonic() - t0 > secondi:
            return False
        time.sleep(0.02)
    return True


def residui_tmp(stato):
    out = []
    for d in ("", "certificati", "composizione", "registro", "lavori"):
        out += [n for n in os.listdir(os.path.join(stato, d)) if n.endswith(".tmp")]
    return out


def chiudi_dopo(stato, rif, tag):
    """A third manager after the two: same result, log replays, nothing left behind."""
    rc, out, err = esegui_fino_alla_fine(stato)
    R.controlla(rc == 0 and stato_finale(stato) == rif,
                "%s: terzo gestore %d %s %s" % (tag, rc, stato_finale(stato), err.strip()[-300:]))
    R.controlla(not residui_tmp(stato), "%s: file temporanei rimasti %s" % (tag, residui_tmp(stato)))
    scartate = []
    rileggi(stato, scartate)
    return scartate


def test_due_pausa(base, opz, rif, punto, n):
    """M6 made deterministic: the first manager A is paused at a chosen point
    (prove.pausa), LOCK is removed, a second manager B runs the same collection to
    the end, then A is released: A must stop with code 5 (never 1), B's result is
    the reference, a third run replays the log and finds the same result."""
    tag = "due_pausa_%s" % punto
    stato = os.path.join(base, tag)
    crea(stato, *opz)
    marca = os.path.join(base, tag + ".pausa")
    a = avvia(stato, env={"DAMA_GESTORE_PAUSA": "%s:%d" % (punto, n), "DAMA_GESTORE_PAUSA_FILE": marca},
              extra=("--processi", "1"))
    if not R.controlla(attendi_file(marca, a), "%s: il punto di pausa non è stato raggiunto" % tag):
        a.kill()
        a.wait()
        a.stderr.close()
        return
    os.unlink(os.path.join(stato, "LOCK"))
    rc, out, err = esegui_fino_alla_fine(stato, extra=("--processi", "1"))
    R.controlla(rc == 0 and stato_finale(stato) == rif, "%s: secondo gestore %d %s" % (tag, rc, err.strip()[-300:]))
    os.unlink(marca)
    a.wait(timeout=300)
    erra = a.stderr.read()
    a.stderr.close()
    R.controlla(a.returncode == 5 and "escluso" in erra,
                "%s: il primo non si è fermato con 5: %d %s" % (tag, a.returncode, erra.strip()[-500:]))
    scartate = chiudi_dopo(stato, rif, tag)
    if punto == "dopo_controllo":
        R.controlla(len(scartate) >= 1, "%s: nessuna riga della generazione esclusa scartata" % tag)
        R.conta("righe di una generazione esclusa scartate alla rilettura", len(scartate))
    R.conta("M6 deterministico: primo gestore fermato con 5", 1)


def test_due_stress(base, opz, rif, ripetizioni, rng):
    """The timing-based two-managers scenario, repeated: A starts, after a random
    delay LOCK is removed and B runs to the end; A must end with 5 (or 0 if it had
    already finished), B and a third run with the reference result."""
    esiti = {}
    for i in range(ripetizioni):
        tag = "due_stress_%d" % i
        stato = os.path.join(base, tag)
        crea(stato, *opz)
        a = avvia(stato, extra=("--processi", "1"))
        # remove LOCK only once A holds it (A's AVVIO is in the log): removing it
        # earlier just makes A create a new one, and B rightly finds it locked
        t0 = time.monotonic()
        while a.poll() is None and time.monotonic() - t0 < 120:
            try:
                if any(v.tipo == "AVVIO" for v in rileggi(stato)):
                    break
            except Exception:
                pass
            time.sleep(0.01)
        time.sleep(rng.uniform(0.0, 0.8))
        os.unlink(os.path.join(stato, "LOCK"))
        rc, out, err = esegui_fino_alla_fine(stato, extra=("--processi", "1"))
        a.wait(timeout=300)
        erra = a.stderr.read()
        a.stderr.close()
        esiti[a.returncode] = esiti.get(a.returncode, 0) + 1
        R.controlla(a.returncode in (0, 5), "%s: primo gestore %d %s" % (tag, a.returncode, erra.strip()[-500:]))
        R.controlla(rc == 0 and stato_finale(stato) == rif, "%s: secondo gestore %d %s" % (tag, rc, err.strip()[-300:]))
        chiudi_dopo(stato, rif, tag)
        shutil.rmtree(stato, ignore_errors=True)
    for k, v in sorted(esiti.items()):
        R.conta("M6 stress: primo gestore uscito con %d" % k, v)


def test_conflitto(base):
    # Abstract graph whose database claims a node lost for W although W does not lose
    # (G10-like lying table): a PERDE fact for the root's child and the leaf collide.
    stato = os.path.join(base, "confl")
    p = os.path.join(base, "grafo_confl.txt")
    with open(p, "w") as f:
        f.write("GRAFO 1\nnodo r B -> a\nnodo a W -> b\nnodo b B -> a\ndb a S cert\nfine\n")
    crea(stato, "--grafo", p, "--radice", "r", "--obiettivo", "W", "--profondita", "0", "--budget", "100")
    # the worker proves r PERDE (via the certified false label of a) ...
    rc, out, err = esegui_fino_alla_fine(stato)
    e, sha = stato_finale(stato)
    R.controlla(e == "PERDE", "conflitto: preparazione %s" % e)
    # ... and an independent NON_PERDE certificate of a (b -> a cycle) is added as a fact
    cert = ("CERTIFICATO 1\nistanza astratta\ntipo NON_PERDE\nobiettivo W\nradice a\ndatabase nessuno\n"
            "scelta a b\ntutte b\nfine\n")
    shan = __import__("hashlib").sha256(cert.encode()).hexdigest()
    durevole.scrivi_durevole(os.path.join(stato, "certificati", shan + ".txt"), cert)
    reg, voci = nuova_generazione(stato)
    righe = [("VERIFICA", [shan, "VALIDO", "0" * 64, "-"]), ("FATTO", ["a", "NON_PERDE", shan])]
    if not any(v.tipo == "FATTO" and v.campi[:2] == ["a", "PERDE"] for v in voci):
        righe.append(("FATTO", ["a", "PERDE", sha]))  # r's certificate contains a as a PERDE record
    reg.scrivi(righe)
    reg.chiudi()
    rc, out, err = esegui_fino_alla_fine(stato)
    R.controlla(rc == 6 and "fatti opposti" in err, "conflitto: codice %d %s" % (rc, err.strip()[-300:]))
    R.conta("conflitti M5 fermati", 1)


def test_config_precedente(base, opz, rif):
    from gestore.config import Config
    stato = os.path.join(base, "config_precedente")
    crea(stato, *opz)
    esegui_fino_alla_fine(stato)
    path = os.path.join(stato, "CONFIG")
    with open(path, "rb") as f:
        original = f.read()
    c = Config.leggi(path)
    c.politica, c.continuazione = "onde", "no"
    c.perdite, c.resoconto, c.eredita, c.dividi = "certifica", "completo", "no", "sempre"
    c.libro, c.catena_unica, c.ferma_anticipi = None, 'no', 'no'
    c.budget += 1
    durevole.scrivi_durevole(path, c.testo())  # valid checksum, old format, different job semantics
    R.controlla(Config.leggi(path).versione() == 1, 'CONFIG precedente della prova non valida o non in versione 1')
    rc, _, err = esegui_fino_alla_fine(stato)
    R.controlla(rc == 6 and "CONFIG" in err, "CONFIG precedente accettata: %d %s" % (rc, err[-300:]))
    durevole.scrivi_durevole(path, original)
    rc, _, err = esegui_fino_alla_fine(stato)
    R.controlla(rc == 0 and stato_finale(stato) == rif, "CONFIG ripristinata: %d %s" % (rc, err[-300:]))
    R.conta("CONFIG precedente rifiutata senza perdere lo stato", 1)


def main():
    with Cartella("invarianti") as base:
        opz = scenario_grafo(base)
        ref = os.path.join(base, "rif")
        crea(ref, *opz)
        esegui_fino_alla_fine(ref)
        rif = stato_finale(ref)
        test_duplicati(base, opz, rif)
        test_precedente(base, opz, rif)
        test_alterato(base, opz, rif)
        test_registro(base, opz)
        test_config_precedente(base, opz, rif)
        test_conflitto(base)
        for punto, n in (("certificato", 1), ("verifica", 1), ("dopo_controllo", 5), ("lavoro", 2), ("esito", 1)):
            test_due_pausa(base, opz, rif, punto, n)
        test_due_stress(base, opz, rif, int(os.environ.get("DAMA_GESTORE_M6_N", "30")),
                        random.Random(int(os.environ.get("DAMA_GESTORE_SEME", "9"))))
        ref2 = os.path.join(base, "rif_reale")
        crea(ref2, *REALE)
        esegui_fino_alla_fine(ref2)
        test_due(base, stato_finale(ref2))
    return R.fine()


if __name__ == "__main__":
    sys.exit(main())
