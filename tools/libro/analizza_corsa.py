#!/usr/bin/env python3
"""Shape of a manager run (docs/worklog/BOOK_AS_GUIDE.md, part 4): one JSON line per state folder.

    analizza_corsa.py <state folder> [...]

  lavori, espansioni            decided jobs and their expansions (lavori/ or packs)
  nodi, interni                 nodes of the upper graph G, split nodes
  nodi_x, alternative_x         split nodes where X moves, and the children of those that got
                                at least one job or were split in turn (X alternatives tried)
  alternative_x_media           alternative_x / nodi_x
  in_prova / fuori_prova        (root solved) jobs whose certificate or one of whose children
                                certificates is in the closure of the root certificate, and the
                                others; the same for chains of continued jobs (catene_*), and the
                                expansions of the chains in and outside the proof (a chain costs
                                its largest job: a continued job counts from the start)
Untrusted measurement tool, standard library only (run with manager/ on sys.path).
"""

import json
import os
import re
import sys

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(QUI, "..", "..", "manager"))
from gestore import durevole, foglie, pacchi  # noqa: E402
from gestore.principale import carica_stato, espansioni_lavoro  # noqa: E402

HEX = re.compile(r"\b[0-9a-f]{64}\b")


def analizza(stato):
    st, _ = carica_stato(stato)
    cfg = {}
    for r in open(os.path.join(stato, "CONFIG")):
        k, _, v = r.rstrip("\n").partition(" ")
        cfg[k] = v
    x = cfg["obiettivo"]
    pac = pacchi.Pacchi(stato, 10 ** 9) if os.path.isdir(os.path.join(stato, "pacchi")) else None
    esp = {i: espansioni_lavoro(stato, i, pac) for i in st.ordine_lavori}
    figli = {}
    for n, gen in st.nodi:
        if gen is not None:
            figli.setdefault(gen, set()).add(n)
    lavorati = {n for (n, _m) in st.per_nodo}
    interni = set(figli)
    nodi_x = [n for n in interni if n.split(":", 1)[0] == x]
    alt = sum(1 for n in nodi_x for c in figli[n] if c in lavorati or c in interni)
    out = {"stato": os.path.basename(stato), "obiettivo": x, "lavori": len(st.ordine_lavori),
           "espansioni": sum(esp.values()), "nodi": len({n for n, _ in st.nodi}), "interni": len(interni),
           "nodi_x": len(nodi_x), "alternative_x": alt,
           "alternative_x_media": round(alt / len(nodi_x), 3) if nodi_x else None}
    rap = {}
    try:
        for r in open(os.path.join(stato, "rapporto.txt")):
            k, _, v = r.rstrip("\n").partition(" ")
            rap.setdefault(k, v)
    except OSError:
        pass
    out["esito"] = rap.get("esito")
    cert = rap.get("certificato")
    if cert and out["esito"] in ("NON_PERDE", "PERDE"):
        sha = os.path.splitext(os.path.basename(cert))[0]
        cart = os.path.join(stato, "certificati")
        chi = {os.path.splitext(os.path.basename(p))[0]
               for p in foglie.chiusura(sha, lambda s: durevole.trova_certificato(cart, s))}
        dentro = set()
        for i in st.ordine_lavori:
            e = st.esiti.get(i)
            if e and e[1] in chi:
                dentro.add(i)
                continue
            if pac is not None and pac.contiene(i):
                testo = (pac.leggi(i) or {}).get("figli.txt", b"").decode("ascii", "replace")
            else:
                p = os.path.join(stato, "lavori", i, "figli.txt")
                testo = open(p).read() if os.path.exists(p) else ""
            if any(h in chi for h in HEX.findall(testo)):
                dentro.add(i)
        out["certificati_nella_chiusura"] = len(chi)
        out["in_prova"] = len(dentro)
        out["fuori_prova"] = len(st.ordine_lavori) - len(dentro)
        # chains (docs/worklog/JOB_CONTINUATION.md): a job that a later one continues has no
        # certificate of its own, and the files of a continued job are those of the job run from
        # the start (cumulative expansions): a chain is in the proof if one of its jobs is, and
        # it costs the expansions of its largest job
        testa = {}
        for i in st.ordine_lavori:
            prec = st.lavori[i].prec
            testa[i] = testa.get(prec, prec) if prec else i
        catene = {}
        for i in st.ordine_lavori:
            catene.setdefault(testa[i], []).append(i)
        cin = [c for c, js in catene.items() if any(j in dentro for j in js)]
        costo = {c: max(esp[j] for j in js) for c, js in catene.items()}
        out["catene"] = len(catene)
        out["catene_in_prova"] = len(cin)
        out["catene_fuori_prova"] = len(catene) - len(cin)
        out["espansioni_catene"] = sum(costo.values())
        out["espansioni_in_prova"] = sum(costo[c] for c in cin)
        out["espansioni_fuori_prova"] = out["espansioni_catene"] - out["espansioni_in_prova"]
    return out


def main():
    for s in sys.argv[1:]:
        try:
            print(json.dumps(analizza(s), sort_keys=True), flush=True)
        except Exception as e:  # a broken folder must not hide the others
            print(json.dumps({"stato": os.path.basename(s), "errore": repr(e)}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
