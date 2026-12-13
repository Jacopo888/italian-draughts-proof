"""docs/CAMPAIGN.md 5: the skeleton as ONE certificate in the existing format (CERTIFICATE_SPEC.md 5.3).

    X node  (one move)         ->  scelta <node> <chosen successor>
    opponent node (all moves)  ->  tutte <node>          (the checker generates every reply itself)
    exit                       ->  uscita <exit> <i>, rif <i> sha256:<its certificate> NON_PERDE X <exit>
    transposition              ->  one record per position (the skeleton is a graph, not a tree)

This is exactly a composition certificate of the manager (CERTIFICATE_SPEC 4.7): nothing in the format
distinguishes it from any other certificate.  The book is not in it: only positions and moves."""

import hashlib
import os

from . import certificati, durevole


class UsciteAperte(Exception):
    def __init__(self, aperte):
        super().__init__("%d uscite senza certificato accettato, es. %s" % (len(aperte), aperte[:3]))
        self.aperte = aperte


def ordine_bfs(sk):
    vis, ordine = {sk.radice}, [sk.radice]
    i = 0
    while i < len(ordine):
        for s in sk.successori(ordine[i]):
            if s not in vis:
                vis.add(s)
                ordine.append(s)
        i += 1
    return ordine


def componi(sk, st, pozzo, nome=None):
    """(text of the certificate, its sha, {sha: path} of the cited exit certificates)."""
    if sk.radice in sk.uscite:
        raise ValueError("la radice e' un'uscita: il suo certificato e' gia' la prova")
    rif, aperte = {}, []
    for u in sorted(sk.uscite):
        p = st.prova(u)
        if p is None:
            aperte.append(u)
            continue
        rif[u] = p[1]
    if aperte:
        raise UsciteAperte(aperte)
    teste = {}
    regole, db = set(), set()
    for u, s in rif.items():
        perc = pozzo.trova(s)
        if perc is None:
            raise FileNotFoundError("certificato %s dell'uscita %s non e' nel pozzo" % (s, u))
        t = certificati.leggi_testa(perc)
        if t.tipo != "NON_PERDE" or t.obiettivo != sk.obiettivo or t.radice != u:
            raise ValueError("il certificato %s non e' NON_PERDE %s con radice %s" % (s, sk.obiettivo, u))
        teste[s] = t
        if t.regole:
            regole.add(t.regole)
        if t.database[0] != "nessuno":
            db.add(t.database)
    if len(regole) > 1 or len(db) > 1:
        raise ValueError("certificati delle uscite con regole o database diversi: %s %s" % (regole, db))
    r = ["CERTIFICATO 1"]
    if nome:
        r.append("nome %s" % nome)
    r += ["istanza %s" % sk.istanza, "tipo NON_PERDE", "obiettivo %s" % sk.obiettivo, "radice %s" % sk.radice]
    if sk.istanza == "dama":
        if not regole:
            raise ValueError("impronta delle regole sconosciuta (nessun certificato di uscita la dichiara)")
        r.append("regole %s" % regole.pop())
    if db:
        t, h = db.pop()
        r.append("database %s%s" % (t, (" " + h) if h else ""))
    else:
        r.append("database nessuno")
    indice = {}
    for k, s in enumerate(sorted(set(rif.values())), 1):
        indice[s] = k
        r.append("rif %d sha256:%s NON_PERDE %s %s" % (k, s, sk.obiettivo, teste[s].radice))
    for u in sorted(sk.uscite):
        r.append("uscita %s %d" % (u, indice[rif[u]]))
    for n in ordine_bfs(sk):
        if n in sk.x:
            r.append("scelta %s %s" % (n, sk.x[n]))
        elif n in sk.y:
            r.append("tutte %s" % n)
    r.append("fine")
    testo = "\n".join(r) + "\n"
    sha = hashlib.sha256(testo.encode()).hexdigest()
    return testo, sha, {s: pozzo.trova(s) for s in set(rif.values())}


def scrivi_e_chiudi(sk, st, pozzo, cartella_composizioni, nome=None):
    """Writes the certificate (composizioni/ and the pool) and returns (sha, path, closure)."""
    testo, sha, _ = componi(sk, st, pozzo, nome)
    perc = os.path.join(cartella_composizioni, sha + ".txt")
    durevole.scrivi(perc, testo.encode())
    pozzo.aggiungi(perc, sha)
    return sha, pozzo.trova(sha), pozzo.chiusura(sha)
