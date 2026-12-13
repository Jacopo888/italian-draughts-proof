"""Tables of docs/worklog/MOVE_ORDERING.md 8.8 from the registries of da_sola.py (no engine, no cluster).

    python -I -B tools/ordine_mosse/analizza.py --da-sola _cluster/ordine [--uscita FILE]

The cost "alone" of a move: the expansions of one solver job on the child position (goal: X does not
lose), budget 10^8 (stage A) then 10^9 for what stayed open (stage B): one cap of 10^9.  Outcomes:
  chiude    NON_PERDE within the cap, cost = its expansions;
  persa     PERDE_INDIZIO (a loss for X per the database labels) or PERDE, cost = its expansions;
  censurata still open at the cap: cost > 10^9 (or > 10^8 if stage B has not reached it yet).
Kingsrow's order: the 1 s scores of the batch (kingsrow_analisi.punteggi).
"""

import collections
import glob
import json
import os

import analizza as A
import kingsrow_analisi as K

TETTO = 10 ** 9
ESPORTA = os.path.join(A.BASE, "_libro_carico", "ordine_mosse", "da_sola", "mosse.tsv")
POOL = K.POOL


def leggi(cartelle):
    rs = []
    for c in cartelle:
        for p in sorted(glob.glob(os.path.join(c, "*", "registro.jsonl")) + glob.glob(os.path.join(c, "registro.jsonl"))):
            with open(p) as f:
                for line in f:
                    if line.strip():
                        try:
                            rs.append(json.loads(line))
                        except ValueError:
                            pass
    per = collections.defaultdict(dict)
    for r in rs:
        if "errore" not in r:
            per[r["fen"]][r["stadio"]] = r
    out = {}
    for fen, st in per.items():
        a, b = st.get("A"), st.get("B")
        if a is None:
            continue
        r = a if a["esito"] != "IGNOTO" or b is None else b
        tetto = r["budget"]
        if r["esito"] == "NON_PERDE":
            out[fen] = ("chiude", r["espansioni"], tetto, r)
        elif r["esito"] in ("PERDE_INDIZIO", "PERDE"):
            out[fen] = ("persa", r["espansioni"], tetto, r)
        else:
            out[fen] = ("censurata", r["budget"], tetto, r)
    controllo = [(st["C"], st["A"]) for st in per.values() if "C" in st and "A" in st]
    return out, controllo


def costo_ordine(ordine, ds):
    """Paid trying the moves in this order until one closes alone; a censored move costs its cap and
    does not close; (paid, closed?)."""
    tot = 0
    for f in ordine:
        e, c, t, _ = ds[f["nodo"]]
        tot += c
        if e == "chiude":
            return tot, True
    return tot, False


def costo_caso(n, ds):
    fs = n["figli"]
    nc = sum(ds[f["nodo"]][0] == "chiude" for f in fs)
    if not nc:
        return sum(ds[f["nodo"]][1] for f in fs)
    return sum(ds[f["nodo"]][1] / (nc if ds[f["nodo"]][0] == "chiude" else nc + 1) for f in fs)


def condividi(attive, coda, mosse):
    """Processor sharing with equal shares (perfectly divisible work): the active moves progress
    together; a move ends at its cost (alone); the first one that closes ends the node.  When an
    active move ends without closing, the next move of `coda` (if any) takes its place.  Returns
    (expansions spent, closed?).  mosse: dict id -> (cost, closes)."""
    rest = {m: mosse[m][0] for m in attive}
    coda = list(coda)
    speso = 0.0
    while rest:
        m = min(rest, key=lambda k: rest[k])
        passo = rest[m]
        speso += passo * len(rest)
        for k in rest:
            rest[k] -= passo
        del rest[m]
        if mosse[m][1]:
            return speso, True
        if coda:
            n = coda.pop(0)
            rest[n] = mosse[n][0]
    return speso, False


SOGLIE = (0, 5, 10, 20, 50)


def politiche(nodi, ds, s, p):
    """(a) the moves within S of Kingsrow's best in parallel, the others never; (b) the same, the
    others take the place of a move that ends without closing (Kingsrow's order); reference: every
    move in parallel (the manager today)."""
    p("| Insieme | S | mosse per nodo nel gruppo | nodi in cui una mossa entro S chiude | nodi in cui la più economica è entro S | (a) costo (M) | (a) nodi non chiusi | (b) costo (M) | (b) nodi non chiusi | tutte in parallelo (M) | costo nel gestore (M, sua unità) |")
    p("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for b, ns, u in nodi:
        if not ns:
            continue
        tutte = sum(condividi([f["nodo"] for f in n["figli"]], [], {f["nodo"]: (ds[f["nodo"]][1], ds[f["nodo"]][0] == "chiude")
                                                                   for f in n["figli"]})[0] for n in ns)
        gestore = sum(f[u + "_tot"] for n in ns for f in n["figli"])
        for S in SOGLIE:
            ca = cb = 0.0
            na = nb = dentro = eco_dentro = 0
            mg = 0
            for n in ns:
                best = max(s[f["nodo"]] for f in n["figli"])
                o = sorted(n["figli"], key=lambda f: (-s[f["nodo"]], f["ordine_g"]))
                gruppo = [f["nodo"] for f in o if s[f["nodo"]] >= best - S]
                altre = [f["nodo"] for f in o if s[f["nodo"]] < best - S]
                mosse = {f["nodo"]: (ds[f["nodo"]][1], ds[f["nodo"]][0] == "chiude") for f in n["figli"]}
                mg += len(gruppo)
                dentro += any(mosse[g][1] for g in gruppo)
                ch = [f for f in n["figli"] if mosse[f["nodo"]][1]]
                if ch and min(ch, key=lambda f: mosse[f["nodo"]][0])["nodo"] in gruppo:
                    eco_dentro += 1
                x, ok = condividi(gruppo, [], mosse)
                ca += x
                na += not ok
                x, ok = condividi(gruppo, altre, mosse)
                cb += x
                nb += not ok
            p("| %s | %d | %.1f | %d/%d | %d/%d | %.0f | %d | %.0f | %d | %.0f | %.0f |" % (
                b, S, mg / len(ns), dentro, len(ns), eco_dentro, len(ns), ca / 1e6, na, cb / 1e6, nb, tutte / 1e6,
                gestore / 1e6))


def esporta(nodi_tutti, ds, sc, percorso):
    """One row per move of the 74 nodes: everything a policy designer needs (outside git)."""
    t1, t2 = sorted(sc)[:2]
    os.makedirs(os.path.dirname(percorso), exist_ok=True)
    col = ["insieme", "corsa", "nodo", "x", "mossa", "k1s", "k10s", "rango1s", "scarto1s", "esito_da_sola",
           "costo_da_sola", "tetto_da_sola", "pn_da_sola", "dn_da_sola", "esito_gestore", "costo_gestore",
           "unita_gestore", "mossa_della_prova", "presa", "pezzi_dopo", "risposte", "materiale", "mosse_del_nodo"]
    with open(percorso, "w", newline="\n") as f:
        f.write("\t".join(col) + "\n")
        for b, run, n, u, x in nodi_tutti:
            s1, s2 = sc[t1], sc[t2]
            best = max(s1[g["nodo"]] for g in n["figli"])
            o = sorted(n["figli"], key=lambda g: (-s1[g["nodo"]], g["ordine_g"]))
            for g in n["figli"]:
                e, c, t, r = ds[g["nodo"]]
                riga = [b, run, n["nodo"], x, g["nodo"], s1[g["nodo"]], s2.get(g["nodo"], ""), o.index(g) + 1,
                        best - s1[g["nodo"]], e, c, t, r.get("pn"), r.get("dn"),
                        "prova" if g["prova"] else g["verdetto"], round(g[u + "_tot"]), u, int(g["prova"]),
                        int(g["presa"]), g["pezzi"], g["risposte"], g["materiale"], n["k"]]
                f.write("\t".join(str(v) for v in riga) + "\n")


def tabelle(tutte, out, cartelle):
    p = lambda *a: print(*a, file=out)  # noqa: E731
    ds, controllo = leggi(cartelle)
    p("\n# Il costo «da sola» di ogni mossa di X\n")
    if not ds:
        p("Nessun registro in %s." % cartelle)
        return
    sc, _ = K.punteggi()
    s = sc[sorted(sc)[0]]
    ins = A.insiemi(tutte)
    stati = collections.Counter(v[0] + (" (tetto 10^8)" if v[0] == "censurata" and v[2] < TETTO else "") for v in ds.values())
    p("Bersagli misurati %d: %s." % (len(ds), dict(stati)))
    if controllo:
        p("Controllo del budget: %d bersagli chiusi a 10^8 rifatti a 10^9, espansioni uguali in %d." % (
            len(controllo), sum(c["espansioni"] == a["espansioni"] and c["esito"] == a["esito"] for c, a in controllo)))
    nodi = {}
    for nome, b in POOL:
        nodi[b] = [n for j in ins[nome][0] for n in j["nodi_x"]
                   if all(f["nodo"] in ds and f["nodo"] in s for f in n["figli"])]
        p("%s: nodi con tutte le mosse misurate %d su %d." % (
            b, len(nodi[b]), sum(len(j["nodi_x"]) for j in ins[nome][0])))

    def kord(n):
        return sorted(n["figli"], key=lambda f: (-s[f["nodo"]], f["ordine_g"]))

    # 1. by Kingsrow rank
    p("\n## Per rango Kingsrow (1 s)\n")
    p("| Insieme | k | mosse | chiude entro il tetto | persa | censurata | costo mediano se chiude (M) | quartili (M) |")
    p("|---|---|---:|---:|---:|---:|---:|---|")
    for _, b in POOL:
        for k in (1, 2, 3, 4, 5):
            fs = []
            for n in nodi[b]:
                o = kord(n)
                fs += o[k - 1:k] if k < 5 else o[4:]
            c = collections.Counter(ds[f["nodo"]][0] for f in fs)
            costi = sorted(ds[f["nodo"]][1] for f in fs if ds[f["nodo"]][0] == "chiude")
            q = lambda x: "%.1f" % (costi[min(len(costi) - 1, int(x * len(costi)))] / 1e6)  # noqa: E731
            p("| %s | %s | %d | %s | %d | %d | %s | %s |" % (
                b, k if k < 5 else "5+", len(fs), A.pc(c["chiude"], len(fs)) if fs else "-", c["persa"], c["censurata"],
                q(0.5) if costi else "-", "%s–%s" % (q(0.25), q(0.75)) if costi else "-"))

    # 2. strategies
    p("\n## Strategie: costo fino alla prima mossa che chiude da sola\n")
    p("Una mossa censurata costa il tetto e non chiude; nodi in cui nessuna mossa chiude entro il tetto: si "
      "pagano tutte le mosse (contati a parte). «Rapporto» = costo totale / costo del tetto teorico (prima la "
      "più economica che chiude).\n")
    p("| Insieme | strategia | costo totale (M) | rapporto col tetto | nodi in cui la prima mossa provata chiude |")
    p("|---|---|---:|---:|---:|")
    O = A.ordini()
    for nome, b in POOL:
        ns = nodi[b]
        if not ns:
            continue
        risolti = [n for n in ns if any(ds[f["nodo"]][0] == "chiude" for f in n["figli"])]
        tetto = sum(min(ds[f["nodo"]][1] for f in n["figli"] if ds[f["nodo"]][0] == "chiude") for n in risolti) + \
            sum(sum(ds[f["nodo"]][1] for f in n["figli"]) for n in ns if n not in risolti)
        strategie = []
        for k in (1, 2, 3, 4):
            strategie.append(("Kingsrow, prima la %da" % k if k > 1 else "Kingsrow (ordine intero)",
                              lambda n, k=k: (lambda o: [o[k - 1]] + o[:k - 1] + o[k:] if k <= len(o) else o)(kord(n))))
        strategie.append(("ordine attuale del gestore", lambda n: sorted(
            n["figli"], key=lambda f: (O["gestore alla divisione"](f), f["ordine_g"]))))
        strategie.append(("mossa della prova del gestore per prima", lambda n: sorted(n["figli"], key=lambda f: not f["prova"])))
        righe = [(nomes, sum(costo_ordine(fn(n), ds)[0] for n in ns),
                  sum(ds[fn(n)[0]["nodo"]][0] == "chiude" for n in ns)) for nomes, fn in strategie]
        righe.append(("ordine casuale (atteso)", sum(costo_caso(n, ds) for n in ns), None))
        righe.append(("tetto: prima la più economica che chiude", tetto, len(risolti)))
        for nomes, v, prima in righe:
            p("| %s | %s | %.0f | %.2f | %s |" % (b, nomes, v / 1e6, v / tetto if tetto else 0,
                                                  "-" if prima is None else "%d/%d" % (prima, len(ns))))
        p("| %s | nodi in cui nessuna mossa chiude entro il tetto | %d | | |" % (b, len(ns) - len(risolti)))

    # 3. cheapest closing move and the score gap
    p("\n## Rango della più economica e scarto di punteggio\n")
    dist = collections.Counter()
    for _, b in POOL:
        for n in nodi[b]:
            o = kord(n)
            ch = [f for f in o if ds[f["nodo"]][0] == "chiude"]
            if ch:
                eco = min(ch, key=lambda f: ds[f["nodo"]][1])
                dist[min(5, o.index(eco) + 1)] += 1
    p("Rango Kingsrow della mossa che chiude più economica (nodi con almeno una mossa che chiude): " +
      ", ".join("%s: %d" % (k if k < 5 else "5+", dist[k]) for k in (1, 2, 3, 4, 5)) + ".")
    p("\n| scarto dal primo (punti) | mosse | chiude | persa | censurata | costo mediano se chiude (M) |")
    p("|---|---:|---:|---:|---:|---:|")
    fasce = [(0, 0), (1, 10), (11, 20), (21, 50), (51, 100), (101, 10 ** 9)]
    acc = collections.defaultdict(list)
    for _, b in POOL:
        for n in nodi[b]:
            best = max(s[f["nodo"]] for f in n["figli"])
            for f in n["figli"]:
                g = best - s[f["nodo"]]
                fa = next(x for x in fasce if x[0] <= g <= x[1])
                acc[fa].append(ds[f["nodo"]])
    for fa in fasce:
        xs = acc[fa]
        if not xs:
            continue
        c = collections.Counter(x[0] for x in xs)
        costi = sorted(x[1] for x in xs if x[0] == "chiude")
        p("| %s | %d | %s | %d | %d | %s |" % ("0" if fa == (0, 0) else ("%d–%d" % fa if fa[1] < 10 ** 9 else "oltre 100"),
                                               len(xs), A.pc(c["chiude"], len(xs)), c["persa"], c["censurata"],
                                               "%.1f" % (costi[len(costi) // 2] / 1e6) if costi else "-"))

    # 5. for the policy designer
    p("\n## Politiche «entro S dal migliore in parallelo» (costi da sola, core divisi equamente)\n")
    p("Unità: espansioni di un lavoro da solo. (a) le altre mosse mai; (b) quando una mossa del gruppo finisce "
      "senza chiudere, il suo posto passa alla prossima mossa nell'ordine di Kingsrow. Una mossa censurata corre "
      "fino al tetto (10^9) e non chiude. «Tutte in parallelo» è il riferimento con le stesse regole. L'ultima "
      "colonna è il costo effettivo dei nodi nel gestore, nella sua unità (non confrontabile alla pari).\n")
    politiche([(b, nodi[b], ins[nome][1]) for nome, b in POOL], ds, s, p)
    tutti_nodi = [(b, j["file"], n, ins[nome][1], j["riepilogo"]["x"]) for nome, b in POOL for j in ins[nome][0]
                  for n in j["nodi_x"] if n in nodi[b]]
    esporta(tutti_nodi, ds, sc, ESPORTA)
    p("\nTabella per mossa (programmi): `%s` (fuori da git)." % os.path.relpath(ESPORTA, A.BASE).replace(os.sep, "/"))

    # 4. against the cost inside the manager
    p("\n## Costo da sola contro costo dentro il gestore\n")
    p("| Insieme | esito nel gestore | mosse | da sola: chiude / persa / censurata | costo da sola mediano se chiude (M) | costo nel gestore mediano (M) |")
    p("|---|---|---:|---|---:|---:|")
    for nome, b in POOL:
        u = ins[nome][1]
        gruppi = collections.defaultdict(list)
        for n in nodi[b]:
            for f in n["figli"]:
                if f["prova"]:
                    g = "mossa della prova"
                elif f["verdetto"] == "dimostrata":
                    g = "altra dimostrata, quasi gratis (<1 M)" if f[u + "_tot"] < 1e6 else "altra dimostrata"
                elif f["verdetto"] in ("indizio", "confutata"):
                    g = "persa per il database"
                else:
                    g = "aperta"
                gruppi[g].append((f, ds[f["nodo"]]))
        for g in ("mossa della prova", "altra dimostrata", "altra dimostrata, quasi gratis (<1 M)", "persa per il database", "aperta"):
            xs = gruppi.get(g, [])
            if not xs:
                continue
            c = collections.Counter(d[0] for _, d in xs)
            costi = sorted(d[1] for _, d in xs if d[0] == "chiude")
            mg = sorted(f[u + "_tot"] for f, _ in xs)
            p("| %s | %s | %d | %d / %d / %d | %s | %.1f |" % (b, g, len(xs), c["chiude"], c["persa"], c["censurata"],
                                                            "%.1f" % (costi[len(costi) // 2] / 1e6) if costi else "-",
                                                            mg[len(mg) // 2] / 1e6))
