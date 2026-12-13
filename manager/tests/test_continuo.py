"""The continuous proof-number manager (docs/worklog/MANAGER_FOR_THE_PILOT.md).

The whole suite also runs with DAMA_GESTORE_CREA="--politica pn ..." (oracle,
real positions, injected faults, invariants M2-M6, kill/restart with byte-equal
root certificates for sequenza fissa).  This file adds what only the new
manager has:

  fissa       P = 1, 2, 3 and two windows: per window, the same jobs and root
              certificate whatever P (determinism without waves)
  libera      results consumed on arrival: same outcome as the oracle / the
              reference, root certificate valid elsewhere, also under random
              SIGKILLs of the manager (outcome-only: the certificate may differ)
  pacchi      job folders packed and removed; SIGKILL while a record is half
              written (crash point `pacco`): restart, same result, no folder
              left, every record readable, M2 restores an altered certificate
              from a pack
  istantanee  snapshots every few lines with log compaction: same result as
              without; the replayed state from the newest snapshot equals the
              one from the older snapshot plus more log; a damaged newest
              snapshot is detected and skipped; damaged snapshots with a
              compacted log stop the manager (exit 6); SIGKILLs at the crash
              points `istantanea` and `compatta`
  potatura    final pruning (`esegui --compatta si` and `dama_gestore compatta`):
              certificati/ is exactly the closure of the root certificate, a
              restart proves the same root with no alarm, the root certificate is
              VALID in a folder holding only what it cites; SIGKILL between the
              POTATURA lines and the removals (crash point `potatura`)
  lemmi       retries with the children certificates of earlier attempts as
              lemmas: lemma files written, certificates citing them checked with
              their closure (VALIDO), same outcome with lemmi no
  foglie      leaves by number of pieces, text and binary (dama_verify converti)
  esporta     the durable part copied while idle; `esegui` on the copy ends with
              the same root certificate
"""

import os
import random
import shutil
import signal
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune  # noqa: E402
from comune import (VERIFY, Cartella, Rapporto, avvia, crea, esegui_fino_alla_fine, gestore,  # noqa: E402
                    processi_lavoro, rapporto, stato_finale, verifica_altrove)

import generatore  # noqa: E402
import oracolo  # noqa: E402
from gestore import durevole, foglie, pacchi  # noqa: E402
from gestore.principale import carica_stato  # noqa: E402

R = Rapporto("continuo")
comune.CREA = []   # this file sets the policy itself
REALE = ["--fen", "B:W22,K14:B5,9", "--obiettivo", "W", "--modo", "certo", "--profondita", "1",
         "--budget", "64", "--tentativi", "2"]
PN = ["--politica", "pn"]


def grafo(base, seme=2026, n=22):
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
                  "--tentativi", "2"]


def lavori_decisi(stato):
    return carica_stato(stato)[0].ordine_lavori


def esegui(stato, *extra, env=None):
    rc, out, err = esegui_fino_alla_fine(stato, env=env, extra=extra)
    return rc, err


def controlla_altrove(stato, tag, base):
    e, sha = stato_finale(stato)
    if e in ("NON_PERDE", "PERDE"):
        prima = verifica_altrove(stato, e, sha, os.path.join(base, "altrove"))
        R.controlla(prima == "VALIDO", "%s: certificato finale altrove: %s" % (tag, prima))
    return e, sha


# ---------------------------------------------------------------- politica (pure)

def test_politica(base):
    """politica.numeri / seleziona on a hand-made upper graph (goal W):

        r (W, OR) -> a, b, h          a (B, AND) -> a1, a2      b (B, AND) -> b1
        a2 (W, OR) -> r (a repetition)  h: hint leaf (pn INF)   a1, b1: open leaves
    """
    from gestore import politica
    from gestore.istanza import Classe
    from gestore.superiore import APERTO, INTERNO, Superiore

    class Ist:
        succ = {"r": ["a", "b", "h"], "a": ["a1", "a2"], "b": ["b1"], "a2": ["r"]}

        def tratto(self, n):
            return "W" if n in ("r", "a1", "a2", "b1", "h") else "B"

        def successori(self, n):
            return list(self.succ.get(n, []))
    G = Superiore(Ist(), "W", "indizi")
    for n in ("r", "a", "b", "h", "a1", "a2", "b1"):
        G.aggiungi(n, None, Classe("NON_FOGLIA", motivo="-"))
    for n in ("r", "a", "b", "a2"):
        G.segna_interno(n)
    st = G.stati({})
    st["a1"] = st["b1"] = st["h"] = APERTO
    INF = politica.INF
    stime = {"a1": (3, 5), "b1": (10, 2), "h": (INF, 1)}
    num = politica.numeri(G, st, set(), {}, lambda n: stime.get(n, (1, 1)), INTERNO, APERTO)
    # a2 -> r is a back edge (a repetition, good for W): (1, INF); a = AND(a1, a2) = (3 + 1, min(5, INF))
    R.controlla(num["a2"] == (1, INF), "politica: arco all'indietro: %s" % (num.get("a2"),))
    R.controlla(num["a"] == (4, 5), "politica: numeri di a %s" % (num.get("a"),))
    R.controlla(num["r"] == (4, 8), "politica: numeri della radice %s" % (num.get("r"),))
    scelta = politica.seleziona(G, st, set(), {}, num, lambda n: True, INTERNO, APERTO)
    R.controlla(scelta == "a1", "politica: scelto %s invece di a1 (pn minimo)" % scelta)
    # with a1 in flight the next best is b1, never the hint h (pn INF under a provable OR node)
    scelta = politica.seleziona(G, st, set(), {}, num, lambda n: n != "a1", INTERNO, APERTO)
    R.controlla(scelta == "b1", "politica: con a1 in volo scelto %s invece di b1" % scelta)
    scelta = politica.seleziona(G, st, set(), {}, num, lambda n: n not in ("a1", "b1"), INTERNO, APERTO)
    R.controlla(scelta is None, "politica: indizio scelto mentre la radice è dimostrabile: %s" % scelta)
    # once a and b cannot be proved, the root's pn is INF and the hint is worked on (disproof)
    stime.update({"a1": (INF, 4), "b1": (INF, 2)})
    num = politica.numeri(G, st, set(), {}, lambda n: stime.get(n, (1, 1)), INTERNO, APERTO)
    scelta = politica.seleziona(G, st, set(), {}, num, lambda n: True, INTERNO, APERTO)
    R.controlla(num["r"][0] >= INF and scelta == "h", "politica: confutazione, scelto %s, numeri %s" % (
        scelta, num["r"]))
    R.conta("politica: numeri, bandierine e indizi su un grafo a mano")


# ---------------------------------------------------------------- fissa

def test_fissa(base):
    for nome, opz in (("grafo", grafo(base)[2]), ("reale", REALE)):
        for L in (1, 4):
            rif = lav_rif = None
            for P in (1, 2, 3):
                stato = os.path.join(base, "fissa_%s_%d_%d" % (nome, L, P))
                crea(stato, *(opz + PN + ["--finestra", str(L)]))
                rc, err = esegui(stato, "--processi", str(P))
                R.controlla(rc in (0, 4), "fissa %s L=%d P=%d: codice %d %s" % (nome, L, P, rc, err[-300:]))
                fin, lav = stato_finale(stato), lavori_decisi(stato)
                if rif is None:
                    rif, lav_rif = fin, lav
                    controlla_altrove(stato, "fissa %s L=%d" % (nome, L), base)
                else:
                    R.controlla(fin == rif, "fissa %s L=%d: P=%d dà %s, P=1 %s" % (nome, L, P, fin, rif))
                    R.controlla(lav == lav_rif, "fissa %s L=%d: P=%d decide altri lavori" % (nome, L, P))
            R.conta("fissa: stessi lavori e certificato con P = 1, 2, 3 (%s, L=%d)" % (nome, L))
            # memory admission (--memoria-gb, tiny: one job at a time) changes only when jobs start
            stato = os.path.join(base, "fissa_%s_%d_memoria" % (nome, L))
            crea(stato, *(opz + PN + ["--finestra", str(L)]))
            rc, err = esegui(stato, "--processi", "3", "--memoria-gb", "0.001")
            R.controlla(rc in (0, 4) and stato_finale(stato) == rif and lavori_decisi(stato) == lav_rif,
                        "fissa %s L=%d: con --memoria-gb altri lavori o altro certificato" % (nome, L))


# ---------------------------------------------------------------- speculazione

def test_speculazione(base):
    """crea --speculazione si (a node whose job is in flight is split when nothing else is
    free): outcome of the oracle, same jobs and certificate with P = 1 and 3, final
    certificate valid elsewhere."""
    for seme in (2026, 5, 17):
        g, q, opz = grafo(base, seme=seme, n=24)
        atteso = "NON_PERDE" if q in oracolo.np_set(g, "W") else "PERDE"
        rif = None
        for P in (1, 3):
            stato = os.path.join(base, "spec_%d_%d" % (seme, P))
            crea(stato, *(opz + PN + ["--speculazione", "si", "--finestra", "6", "--profondita", "0"]))
            rc, err = esegui(stato, "--processi", str(P))
            fin = stato_finale(stato)
            R.controlla(rc == 0 and fin[0] == atteso, "speculazione %d P=%d: %d %s, oracolo %s %s" % (
                seme, P, rc, fin, atteso, err[-200:]))
            if rif is None:
                rif = (fin, lavori_decisi(stato))
                controlla_altrove(stato, "speculazione %d" % seme, base)
            else:
                R.controlla((fin, lavori_decisi(stato)) == rif, "speculazione %d: P=3 diverso da P=1" % seme)
        R.conta("speculazione: esito dell'oracolo, stessi lavori con P = 1 e 3")


# ---------------------------------------------------------------- libera

def test_libera(base, rng):
    for i in range(comune.scala(8)):
        g, q, opz = grafo(base, seme=100 + i, n=rng.randint(8, 24))
        x = rng.choice("WB")
        opz = [o if o != "W" else x for o in opz]
        stato = os.path.join(base, "libera_%d" % i)
        crea(stato, *(opz + PN + ["--sequenza", "libera", "--finestra", "3"]))
        rc, err = esegui(stato)
        e, _ = controlla_altrove(stato, "libera %d" % i, base)
        atteso = "NON_PERDE" if q in oracolo.np_set(g, x) else "PERDE"
        R.controlla(rc == 0 and e == atteso, "libera %d: %d %s, oracolo %s %s" % (i, rc, e, atteso, err[-200:]))
        R.conta("libera: esito dell'oracolo")
    # random kills, outcome only
    _, _, opz = grafo(base)
    ref = os.path.join(base, "libera_rif")
    crea(ref, *(REALE + PN + ["--sequenza", "libera"]))
    esegui(ref)
    rif = stato_finale(ref)[0]
    stato = os.path.join(base, "libera_uccisioni")
    crea(stato, *(REALE + PN + ["--sequenza", "libera"]))
    n = 0
    while n < comune.scala(20):
        p = avvia(stato)
        try:
            p.wait(timeout=rng.uniform(0.2, 1.5))
            p.stderr.close()
            break
        except subprocess.TimeoutExpired:
            p.send_signal(signal.SIGKILL)
            p.wait()
            p.stderr.close()
            n += 1
    rc, err = esegui(stato)
    e, _ = controlla_altrove(stato, "libera uccisioni", base)
    R.controlla(rc == 0 and e == rif, "libera uccisioni: %d %s, riferimento %s" % (rc, e, rif))
    R.conta("libera: uccisioni del gestore", n)


# ---------------------------------------------------------------- pacchi

def test_pacchi(base, rif):
    stato = os.path.join(base, "pacchi")
    crea(stato, *(REALE + PN))
    uccisioni = 0
    for k in (1, 3, 7, 15):
        rc, err = esegui(stato, env={"DAMA_GESTORE_UCCIDI": "pacco:%d" % k})
        if rc == -signal.SIGKILL:
            uccisioni += 1
    rc, err = esegui(stato)
    R.controlla(rc == 0 and stato_finale(stato) == rif, "pacchi: %d %s %s" % (rc, stato_finale(stato), err[-300:]))
    R.conta("pacchi: uccisioni a metà di un record", uccisioni)
    rimaste = [d for d in os.listdir(os.path.join(stato, "lavori"))]
    R.controlla(not rimaste, "pacchi: cartelle dei lavori rimaste: %s" % rimaste[:3])
    st, _ = carica_stato(stato)
    p = pacchi.Pacchi(stato, -1)
    mancanti = [i for i in st.esiti if st.esiti[i][0] not in ("ERRORE", "ANNULLATO") and not p.contiene(i)]
    R.controlla(not mancanti, "pacchi: lavori senza record: %d" % len(mancanti))
    R.controlla(all(p.leggi(i) is not None for i in st.esiti if p.contiene(i)), "pacchi: record illeggibili")
    n_file = sum(len(fs) for _, _, fs in os.walk(stato))
    R.conta("pacchi: %d lavori in %d file in tutto" % (len(st.esiti), n_file))
    # M2: an altered job certificate cited by the composition is restored from its pack
    comp = os.listdir(os.path.join(stato, "composizione"))
    if R.controlla(bool(comp), "pacchi: nessuna composizione"):
        citati = foglie.riferimenti(os.path.join(stato, "composizione", comp[0]))
        sha = citati[0]
        f = durevole.trova_certificato(os.path.join(stato, "certificati"), sha)
        dati = bytearray(open(f, "rb").read())
        dati[len(dati) // 2] ^= 1
        open(f, "wb").write(bytes(dati))
        rc, err = esegui(stato)
        al = carica_stato(stato)[0].allarmi
        R.controlla(rc == 0 and stato_finale(stato) == rif, "pacchi/M2: %d %s" % (rc, err[-300:]))
        R.controlla(("certificato_ripristinato %s" % sha) in al, "pacchi/M2: non ripristinato dal pacco")
        R.controlla(durevole.impronta_certificato(f) == sha, "pacchi/M2: file non ripristinato")


# ---------------------------------------------------------------- istantanee

def test_istantanee(base, rng):
    _, _, opz = grafo(base, seme=31, n=30)
    ref = os.path.join(base, "ist_rif")
    crea(ref, *(opz + PN))
    esegui(ref)
    rif = stato_finale(ref)
    stato = os.path.join(base, "ist")
    crea(stato, *(opz + PN))
    rc, err = esegui(stato, "--istantanea", "15")
    R.controlla(rc in (0, 4) and stato_finale(stato) == rif, "istantanee: %d %s, rif %s %s" % (
        rc, stato_finale(stato), rif, err[-300:]))
    reg = os.path.join(stato, "registro")
    ist = sorted(f for f in os.listdir(reg) if f.startswith("istantanea."))
    R.controlla(len(ist) == 2, "istantanee: %d istantanee tenute (attese 2)" % len(ist))
    seg = [f for f in os.listdir(reg) if f.startswith("registro.")]
    R.conta("istantanee: file del registro dopo la compattazione", len(seg))
    try:
        from gestore.registro import rileggi
        rileggi(stato)
        R.errore("istantanee: il registro intero è ancora leggibile da 1 (nessuna compattazione)")
    except Exception:
        R.conta("istantanee: registro compattato (non rileggibile da 1)")
    st_nuova, _ = carica_stato(stato)
    # the older snapshot plus more log gives the same state
    nuova = os.path.join(reg, max(ist, key=lambda f: int(f.split(".")[1])))
    salvata = open(nuova, "rb").read()
    os.rename(nuova, nuova + ".via")
    note = []
    st_vecchia, _ = carica_stato(stato, None, note)
    R.controlla(st_vecchia.a_dati() == st_nuova.a_dati(), "istantanee: stato diverso dall'istantanea precedente")
    os.rename(nuova + ".via", nuova)
    # a damaged newest snapshot is detected and skipped
    open(nuova, "wb").write(salvata.replace(b'"onde"', b'"ondE"', 1))
    note = []
    st_d, _ = carica_stato(stato, None, note)
    R.controlla(any(n[1] == "impronta" for n in note), "istantanee: istantanea alterata non rilevata")
    R.controlla(st_d.a_dati() == st_nuova.a_dati(), "istantanee: ripiego sull'istantanea precedente diverso")
    rc, err = esegui(stato)
    R.controlla(rc in (0, 4) and stato_finale(stato) == rif and "scartata" in err,
                "istantanee: ripartenza con istantanea alterata %d %s" % (rc, err[-300:]))
    # every snapshot damaged and the log compacted: the manager stops (exit 6)
    for f in os.listdir(reg):
        if f.startswith("istantanea."):
            p = os.path.join(reg, f)
            open(p, "ab").write(b"x")
    rc, err = esegui(stato)
    R.controlla(rc == 6 and "registro" in err, "istantanee: tutte alterate, codice %d %s" % (rc, err[-300:]))
    # kills at the snapshot / compaction crash points
    stato = os.path.join(base, "ist_uccisioni")
    crea(stato, *(opz + PN))
    colpi = 0
    for k in range(1, 30):
        punto = rng.choice(("istantanea", "compatta"))
        rc, err = esegui(stato, "--istantanea", "7", env={"DAMA_GESTORE_UCCIDI": "%s:%d" % (punto, 1 + k % 3)})
        if rc != -signal.SIGKILL:
            break
        colpi += 1
    rc, err = esegui(stato, "--istantanea", "7")
    R.controlla(rc in (0, 4) and stato_finale(stato) == rif, "istantanee/uccisioni: %d %s" % (rc, err[-300:]))
    R.conta("istantanee: uccisioni ai punti istantanea/compatta", colpi)


# ---------------------------------------------------------------- potatura

def citati_dalla_radice(stato, sha):
    return {os.path.splitext(os.path.basename(p))[0] for p in
            foglie.chiusura(sha, lambda s: durevole.trova_certificato(os.path.join(stato, "certificati"), s))}


def test_potatura(base, rif):
    for modo in ("esegui", "comando", "uccisione"):
        stato = os.path.join(base, "potatura_" + modo)
        crea(stato, *(REALE + PN))
        if modo == "esegui":
            rc, err = esegui(stato, "--compatta", "si")
        elif modo == "comando":
            esegui(stato)
            rc, out, err = gestore("compatta", stato)
        else:
            rc, err = esegui(stato, "--compatta", "si", env={"DAMA_GESTORE_UCCIDI": "potatura:1"})
            R.controlla(rc == -signal.SIGKILL, "potatura: punto non raggiunto (%d)" % rc)
            rc, err = esegui(stato, "--compatta", "si")
        R.controlla(rc == 0 and stato_finale(stato) == rif, "potatura %s: %d %s %s" % (
            modo, rc, stato_finale(stato), err[-300:]))
        e, sha = stato_finale(stato)
        if sha is None:
            continue
        tenuti = {os.path.splitext(f)[0] for f in os.listdir(os.path.join(stato, "certificati"))}
        R.controlla(tenuti == citati_dalla_radice(stato, sha), "potatura %s: certificati/ diverso dalla chiusura "
                    "(%d contro %d)" % (modo, len(tenuti), len(citati_dalla_radice(stato, sha))))
        al = len(carica_stato(stato)[0].allarmi)
        rc, err = esegui(stato)
        R.controlla(rc == 0 and stato_finale(stato) == rif and len(carica_stato(stato)[0].allarmi) == al,
                    "potatura %s: ripartenza %d %s" % (modo, rc, err[-300:]))
        controlla_altrove(stato, "potatura %s" % modo, base)
        R.conta("potatura %s: %d certificati tenuti" % (modo, len(tenuti)))


# ---------------------------------------------------------------- lemmi

def test_lemmi(base):
    """Random graphs (seeds where a retry cites lemmas, found once by search): the root
    alone (D = 0) with tiny budgets, so that its attempts fail, extract children
    certificates, and the next attempt gets them as lemmas."""
    citanti_tot = con_tot = 0
    for seme, x in ((1, "B"), (4, "W"), (10, "W"), (14, "W"), (23, "B"), (24, "B"), (2, "W"), (3, "B")):
        rng = random.Random(seme)
        g = generatore.grafo_casuale(rng, rng.randint(15, 40), p_db=0.0)
        gp = os.path.join(base, "lemmi_grafo_%d.txt" % seme)
        open(gp, "w").write(g.testo())
        q = g.ordine[0]
        atteso = "NON_PERDE" if q in oracolo.np_set(g, x) else "PERDE"
        esiti = {}
        for lem in ("si", "no"):
            stato = os.path.join(base, "lemmi_%d_%s" % (seme, lem))
            crea(stato, "--grafo", gp, "--radice", q, "--obiettivo", x, "--profondita", "0", "--budget", "1",
                 "--tentativi", "1", *(PN + ["--budget-max", "64", "--lemmi", lem]))
            rc, err = esegui(stato, "--processi", "1")
            esiti[lem] = stato_finale(stato)[0]
            R.controlla(rc == 0 and esiti[lem] == atteso, "lemmi %d %s: %d %s, oracolo %s %s" % (
                seme, lem, rc, esiti[lem], atteso, err[-200:]))
            controlla_altrove(stato, "lemmi %d %s" % (seme, lem), base)
            st, _ = carica_stato(stato)
            con = [i for i in st.ordine_lavori if st.lavori[i].lemmi]
            if lem == "no":
                R.controlla(not con, "lemmi no: lavori con lemmi")
                continue
            con_tot += len(con)
            for i in con:
                R.controlla(os.path.exists(os.path.join(stato, "lemmi", st.lavori[i].lemmi + ".txt")),
                            "lemmi: file dei lemmi mancante")
                sha = st.esiti.get(i, ("?", None))[1]
                f = sha and durevole.trova_certificato(os.path.join(stato, "certificati"), sha)
                if f and foglie.riferimenti(f):
                    citanti_tot += 1
                    R.controlla(st.verifiche.get(sha, ("?",))[0] == "VALIDO",
                                "lemmi %d: certificato che cita lemmi non VALIDO" % seme)
    R.controlla(citanti_tot > 0, "lemmi: nessun certificato cita un lemma")
    R.conta("lemmi: lavori con lemmi %d, certificati che li citano (tutti VALIDO) %d" % (con_tot, citanti_tot))


# ---------------------------------------------------------------- foglie

def test_foglie(base):
    regole = subprocess.run([VERIFY, "impronta-regole"], capture_output=True, text=True).stdout.split()[0]
    fen = {10: "W:W21,22,23,24,25:B5,6,7,8,9", 9: "B:W21,22,23,24:B5,6,7,8,9", 4: "W:W21,22:B5,6",
           "9b": "W:WK1,21,22,23:B5,6,7,8,K30"}
    testo = ("CERTIFICATO 1\nistanza dama\ntipo NON_PERDE\nobiettivo W\nradice %s\nregole %s\n"
             "database kingsrow2 %s\n" % (fen[10], regole, "0" * 64))
    testo += "".join("foglia %s\n" % f for f in fen.values()) + "fine\n"
    t = os.path.join(base, "foglie.txt")
    open(t, "w").write(testo)
    b = os.path.join(base, "foglie.bin")
    p = subprocess.run([VERIFY, "converti", t, b], capture_output=True, text=True)
    if not R.controlla(p.returncode == 0, "foglie: converti %s" % p.stderr.strip()):
        return
    atteso = {10: 1, 9: 2, 4: 1}
    R.controlla(foglie.conta([t]) == atteso, "foglie testo: %s" % foglie.conta([t]))
    R.controlla(foglie.conta([b]) == atteso, "foglie binario: %s" % foglie.conta([b]))
    R.controlla(foglie.conta([t, b]) == atteso, "foglie: posizioni contate due volte")
    R.controlla(foglie.riga_rapporto(atteso).startswith("foglie_9_10 2 1 totale 4"), "foglie: riga del rapporto")
    R.conta("foglie: conteggio per pezzi testo = binario")


# ---------------------------------------------------------------- esporta

def test_esporta(base, rif):
    # (1) while the manager runs, without packs: the copy resumes to the same outcome
    # (planning data of the packs is missing, so the certificate may differ)
    stato = os.path.join(base, "esp")
    crea(stato, *(REALE + PN))
    p = avvia(stato)
    time.sleep(1.0)
    dest = os.path.join(base, "esp_copia")
    rc, out, err = gestore("esporta", stato, dest)
    p.wait()
    p.stderr.close()
    R.controlla(rc == 0, "esporta: %d %s" % (rc, err))
    rc, err = esegui(dest)
    R.controlla(rc == 0 and stato_finale(dest)[0] == rif[0],
                "esporta: copia %d %s %s" % (rc, stato_finale(dest), err[-300:]))
    al = [a for a in carica_stato(dest)[0].allarmi if a.startswith("certificato_alterato")]
    R.controlla(not al, "esporta: certificati mancanti nella copia: %s" % al[:3])
    controlla_altrove(dest, "esporta", base)
    # (2) manager killed, then a full export with packs: the copy ends exactly as the reference
    stato = os.path.join(base, "esp2")
    crea(stato, *(REALE + PN))
    p = avvia(stato)
    time.sleep(1.0)
    p.send_signal(signal.SIGKILL)
    p.wait()
    p.stderr.close()
    dest = os.path.join(base, "esp2_copia")
    rc, out, err = gestore("esporta", stato, dest, "--pacchi")
    rc, err = esegui(dest)
    R.controlla(rc == 0 and stato_finale(dest) == rif,
                "esporta --pacchi: copia %d %s %s" % (rc, stato_finale(dest), err[-300:]))
    R.conta("esporta: copie riprese fino alla radice")


def main():
    rng = random.Random(int(os.environ.get("DAMA_GESTORE_SEME", "11")))
    scelti = os.environ.get("DAMA_GESTORE_CONTINUO", "politica,fissa,speculazione,libera,pacchi,istantanee,"
                            "potatura,lemmi,foglie,esporta").split(",")
    with Cartella("continuo") as base:
        ref = os.path.join(base, "rif_reale")
        crea(ref, *(REALE + PN))
        esegui(ref)
        rif = stato_finale(ref)
        R.controlla(rif[0] == "NON_PERDE", "riferimento reale: %s" % (rif,))
        for nome in scelti:
            t0 = time.monotonic()
            if nome == "politica":
                test_politica(base)
            elif nome == "fissa":
                test_fissa(base)
            elif nome == "speculazione":
                test_speculazione(base)
            elif nome == "libera":
                test_libera(base, rng)
            elif nome == "pacchi":
                test_pacchi(base, rif)
            elif nome == "istantanee":
                test_istantanee(base, rng)
            elif nome == "potatura":
                test_potatura(base, rif)
            elif nome == "lemmi":
                test_lemmi(base)
            elif nome == "foglie":
                test_foglie(base)
            elif nome == "esporta":
                test_esporta(base, rif)
            print("%s: %.1f s" % (nome, time.monotonic() - t0), flush=True)
        R.controlla(not [pid for pid, _ in processi_lavoro(base)], "processi rimasti")
    return R.fine()


if __name__ == "__main__":
    sys.exit(main())
