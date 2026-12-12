"""Run the certificate corpus (corpus/certificati/MANIFEST.tsv) through the
reference checker.  Placeholders @REGOLE@, @T1@, @T2@ are replaced in memory
(CERTIFICATI 8.1); the files on disk keep them."""

import os

from certificati import (IstanzaAstratta, IstanzaDama, TabellaFinta, impronta_regole,
                         impronta_testo, verifica)
from grafo import leggi_grafo

HERE = os.path.dirname(os.path.abspath(__file__))
CORPUS = os.path.join(os.path.dirname(HERE), "corpus", "certificati")


def leggi(rel, base=CORPUS):
    with open(os.path.join(base, rel), "rb") as f:
        return f.read()


def manifesto(base=CORPUS):
    lines = leggi("MANIFEST.tsv", base).decode("utf-8").split("\n")
    head = lines[0].split("\t")
    return [dict(zip(head, line.split("\t"))) for line in lines[1:] if line]


def sostituzioni(base=CORPUS):
    sub = {b"@REGOLE@": impronta_regole().encode()}
    for t in ("T1", "T2"):
        path = "tabelle/%s.txt" % t.lower()
        if os.path.exists(os.path.join(base, path)):
            sub[("@%s@" % t).encode()] = impronta_testo(leggi(path, base)).encode()
    return sub


def sostituisci(data, sub):
    for k, v in sub.items():
        data = data.replace(k, v)
    return data


def esegui(row, base=CORPUS, sub=None):
    """Return the Esito of one manifest row."""
    if sub is None:
        sub = sostituzioni(base)
    if row["grafo"] != "-":
        istanza = IstanzaAstratta(leggi_grafo(leggi(row["grafo"], base)))
    else:
        tab = None
        if row["db"] != "-":
            kind, path = row["db"].split(" ", 1)
            assert kind == "finta"
            tab = TabellaFinta(leggi(path, base))
        istanza = IstanzaDama(impronta_regole(), tab)
    main = sostituisci(leggi(row["principale"], base), sub)
    pac = []
    if row["pacchetto"] != "-":
        pac = [sostituisci(leggi(p, base), sub) for p in row["pacchetto"].split(",")]
    return verifica(istanza, (row["tipo"], row["obiettivo"], row["radice"]), main, pac)


def atteso(row, sub=None):
    """(first line, premises) expected by the manifest, placeholders replaced."""
    if row["atteso"] == "VALIDO":
        first = "VALIDO"
    else:
        first = "NON_VALIDO %s %s %s" % (row["codice"], row["certificato"], row["nodo"])
    prem = [] if row["premesse"] == "-" else row["premesse"].split(";")
    if sub:
        prem = [sostituisci(p.encode(), sub).decode() for p in prem]
    return first, sorted(prem)
