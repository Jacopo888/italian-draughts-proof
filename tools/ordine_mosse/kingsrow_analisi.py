"""Tables of "Kingsrow as an oracle" (docs/worklog/MOVE_ORDERING.md) from the logs of the driver.

    python -I -B tools/ordine_mosse/analizza.py --kingsrow [--uscita FILE]

Reads only _libro_carico/ordine_mosse/kingsrow/{convenzioni.json,lotto.jsonl} and the extracts of
estrai.py; never runs the engine (kingsrow_guida.py is not imported).  Scores are converted to X's
point of view: the engine scores the position after X's move, the opponent to move.  The engine's
answers are hints; nothing in the proof chain depends on them.
"""

import collections
import os

import analizza as A
import kingsrow_lettura as L

POOL = [("scala B (36952 B1, fisiche senza anticipi scartati)", "scala"),
        ("bersagli duri SL (fisiche senza anticipi scartati)", "duri"), ("piloti (logiche)", "piloti")]
MARGINI = (5, 10, 20)


def punteggi(cartella=L.CARTELLA):
    """{maxtime: {fen: score for X}} and the conventions, or (None, conv) without data."""
    conv = L.leggi_convenzioni(os.path.join(cartella, "convenzioni.json"))
    if not conv or "mappatura" not in conv or "segno" not in conv:
        return None, conv
    out = collections.defaultdict(dict)
    forme = collections.Counter()
    for r in L.leggi_log(os.path.join(cartella, "lotto.jsonl")):
        if (r.get("tipo") != "mossa" or not r.get("ok") or r.get("mappatura") != conv["mappatura"]
                or r.get("scopo") != "lotto"):
            continue
        p = L.leggi_punteggio(r.get("str"))
        forme[(r["maxtime"], p["relazione"])] += 1
        # exact scores and database draws; a bound (value>/value<, rare with info 0) is kept as an
        # approximate score and counted in `forme`
        v = L.per_chi_muove(r["fen"], p["valore"], conv["segno"])
        if v is not None:
            out[r["maxtime"]][r["fen"]] = -v    # the opponent is to move: X's score is the opposite
    conv = dict(conv, forme={"%g s %s" % k: n for k, n in sorted(forme.items(), key=str)})
    return dict(out), conv


def controllo_allscores(sc, conv, cartella=L.CARTELLA):
    """Compare, node by node, the `allscores` line of the node position (X to move) with the
    one-call-per-move scores: same first move, Spearman of the two rankings.  Both readings of the
    allscores sign are tried (good for Black / good for the side to move)."""
    righe = []
    for r in L.leggi_log(os.path.join(cartella, "lotto.jsonl")):
        if r.get("tipo") != "mossa" or not r.get("ok") or r.get("scopo") != "tutte":
            continue
        tutti = L.leggi_tutti_i_punteggi(r.get("str"))
        pos = L.rf.parse_fen(r["fen"])
        x = pos.side
        per_chiave = collections.defaultdict(set)
        for mv in L.rules.legal_moves(pos):
            q = mv.notation().replace("x", "-").split("-")
            per_chiave[(q[0], q[-1])].add(L.rf.to_fen(L.rules.apply_move(pos, mv)))
        a, b = {}, {}
        for m, v in tutti.items():
            q = m.replace("x", "-").split("-")
            fs = per_chiave.get((q[0], q[-1]), set())
            if len(fs) == 1:
                f = next(iter(fs))
                a[f] = v if x == "B" else -v       # allscores good for Black -> good for X
                b[f] = v                           # allscores good for the side to move (X)
        s = sc.get(r["maxtime"], {})
        comuni = [f for f in a if f in s]
        if len(comuni) < 2:
            righe.append((r["maxtime"], r["fen"], len(tutti), len(comuni), None, None, None, None))
            continue
        uno = [s[f] for f in comuni]
        res = []
        for d in (a, b):
            _, sp, _ = L.correlazioni([d[f] for f in comuni], uno)
            res += [max(comuni, key=lambda f: d[f]) == max(comuni, key=lambda f: s[f]), sp]
        righe.append((r["maxtime"], r["fen"], len(tutti), len(comuni)) + tuple(res))
    return righe


def ordini_kingsrow(sc):
    """name -> key, for each budget (seconds) present in the log."""
    O = collections.OrderedDict()
    for t in sorted(sc):
        s = sc[t]
        nome = "Kingsrow %g s" % t

        def k(c, s=s):
            return None if c["nodo"] not in s else -s[c["nodo"]]

        def km(c, s=s):
            return None if c["nodo"] not in s else (-s[c["nodo"]], -c["materiale"])
        O[nome] = k
        O[nome + " + materiale"] = km
    return O


def chiusura(sc, ins, p):
    """Kingsrow's first move (best score, ties by the order of G) is the proof's move, or another
    move known to close (proved at the end of the run)."""
    p("\n## Prima mossa di Kingsrow e mosse che chiudono\n")
    p("| budget | insieme | nodi | prima = mossa della prova | prima = un'altra mossa che chiude | prima = una mossa che chiude | rango medio della mossa della prova |")
    p("|---:|---|---:|---:|---:|---:|---:|")
    for t in sorted(sc):
        s = sc[t]
        tot = collections.Counter()
        for nome, b in POOL:
            js, u = ins[nome]
            c = collections.Counter()
            for j in js:
                for n in j["nodi_x"]:
                    if any(f["nodo"] not in s for f in n["figli"]):
                        continue
                    c["n"] += 1
                    top = max(n["figli"], key=lambda f: (s[f["nodo"]], -f["ordine_g"]))
                    c["prova"] += top["prova"]
                    c["altra"] += (not top["prova"]) and top["verdetto"] == "dimostrata"
                    v = A.valuta(n, lambda f: -s[f["nodo"]], u + "_tot")
                    c["rango"] += v["rango"]
            tot.update(c)
            p("| %g | %s | %d | %d | %d | %d | %.2f |" % (t, b, c["n"], c["prova"], c["altra"], c["prova"] + c["altra"],
                                                          c["rango"] / max(1, c["n"])))
        p("| %g | **tutti** | %d | %d | %d | %d | %.2f |" % (t, tot["n"], tot["prova"], tot["altra"],
                                                            tot["prova"] + tot["altra"], tot["rango"] / max(1, tot["n"])))


def strati(sc, ins, O, p):
    """Results by piece band of the X-node and by X's colour (all pools together: counts and
    first-move shares; savings per pool unit are not summed across pools)."""
    p("\n## Per fascia di pezzi e per colore di X (tre insiemi insieme: conteggi di nodi)\n")
    p("| gruppo | nodi | caso: prima | gestore: prima | Kingsrow 1 s: prima | Kingsrow 10 s: prima | Kingsrow 1 s: risp. alt. | caso: risp. alt. |")
    p("|---|---:|---:|---:|---:|---:|---:|---:|")
    righe = collections.OrderedDict()
    for nome, _ in POOL:
        js, u = ins[nome]
        for j in js:
            x = j["riepilogo"]["x"]
            for n in j["nodi_x"]:
                fascia = "≤16 pezzi" if n["pezzi"] <= 16 else ("17–20 pezzi" if n["pezzi"] <= 20 else "21–24 pezzi")
                for g in (fascia, "X = %s" % ("Bianco" if x == "W" else "Nero")):
                    righe.setdefault(g, []).append((n, u))
    tempi = sorted(sc)
    for g in sorted(righe, key=lambda k: (k.startswith("X"), k)):
        nodi = righe[g]
        cel = [len(nodi)]
        for k in (O["casuale"], O["gestore alla divisione"]) + tuple(
                (lambda f, s=sc[t]: None if f["nodo"] not in s else -s[f["nodo"]]) for t in tempi[:2]):
            vs = [A.valuta(n, k, u + "_tot") for n, u in nodi]
            vs = [v for v in vs if v]
            cel.append("%.0f%%" % (100 * sum(v["primo"] for v in vs) / len(vs)) if vs else "-")
        for k in ((lambda f, s=sc[tempi[0]]: None if f["nodo"] not in s else -s[f["nodo"]]), O["casuale"]):
            risp = alt = 0.0
            for n, u in nodi:
                v = A.valuta(n, k, u + "_tot")
                if v:
                    risp += v["risparmio"]
                    alt += sum(f[u + "_tot"] for f in n["figli"] if not f["prova"])
            cel.append(A.pc(risp, alt))
        p("| %s | %s |" % (g, " | ".join(str(c) for c in cel)))
    p("\nRisparmio sulle alternative con l'unità di ogni insieme (fisiche senza anticipi per scala e duri, logiche "
      "per i piloti), sommato fra insiemi: è una quota, non un totale di espansioni.")


def limiti_e_tratti(sc, ins, conv, cartella, p):
    """The bounded replies and their nodes; the one-engine and the four-engine stretches compared
    on the engine's own search statistics (depth, kN/s) at the same budget."""
    import re
    log = [r for r in L.leggi_log(os.path.join(cartella, "lotto.jsonl"))
           if r.get("tipo") == "mossa" and r.get("ok") and r.get("scopo") == "lotto"]
    padre = {}
    for nome, _ in POOL:
        for j in ins[nome][0]:
            for n in j["nodi_x"]:
                for f in n["figli"]:
                    padre.setdefault(f["nodo"], []).append((n, f))
    p("\n## Risposte a limite (`value<` / `value>`)\n")
    nb = 0
    for r in log:
        q = L.leggi_punteggio(r.get("str"))
        if q["relazione"] in ("<", ">"):
            nb += 1
            s = sc.get(r["maxtime"], {})
            for n, f in padre.get(r["fen"], []):
                top = max(n["figli"], key=lambda g: (s.get(g["nodo"], -10 ** 9), -g["ordine_g"]))
                p("- %g s: limite %s%d; la mossa è %s; nel suo nodo la prima di Kingsrow %s la mossa della prova." % (
                    r["maxtime"], q["relazione"], q["valore"], "la mossa della prova" if f["prova"] else "un'alternativa",
                    "è" if top["prova"] else "non è"))
    if not nb:
        p("Nessuna.")
    p("\n## Un motore contro quattro motori (stesso budget)\n")
    p("| budget | motori | chiamate | profondità nominale mediana | profondità media delle foglie mediana | kN/s mediano |")
    p("|---:|---:|---:|---:|---:|---:|")
    grp = collections.defaultdict(list)
    for r in log:
        m = re.search(r"depth (\d+)/([\d.]+)/\d+,.*?([\d.]+) kN/s", r.get("str") or "")
        if m:
            grp[(r["maxtime"], r.get("paralleli", 1))].append((int(m.group(1)), float(m.group(2)), float(m.group(3))))
    for (t, par), xs in sorted(grp.items()):
        med = lambda i: sorted(x[i] for x in xs)[len(xs) // 2]  # noqa: E731
        p("| %g | %d | %d | %d | %.1f | %.0f |" % (t, par, len(xs), med(0), med(1), med(2)))


def chiude(f):
    return f["prova"] or f["verdetto"] == "dimostrata"


def classe_rango(f):
    if f["prova"]:
        return "prova"
    if f["verdetto"] == "dimostrata":
        return "altra che chiude"
    if f["verdetto"] in ("indizio", "confutata"):
        return "persa"
    return "aperta"


def pagato(ordine, u):
    """Cost paid at the node trying the moves in this order until the first that closes: the
    observed cost of each move tried (an open move's cost is partial: it is counted as wasted)."""
    tot = 0.0
    for f in ordine:
        tot += f[u + "_tot"]
        if chiude(f):
            break
    return tot


def pagato_caso(n, u):
    """Expected cost paid with the moves in random order (exact): a move that does not close is
    paid if it comes before every closing one, a closing one if it is the first closing one."""
    nc = sum(chiude(f) for f in n["figli"])
    return sum(f[u + "_tot"] / (nc if chiude(f) else nc + 1) for f in n["figli"])


def ranghi(sc, ins, p, tempi=None):
    """The user's question: is Kingsrow's 2nd, 3rd, 4th move a better first try than its 1st?"""
    tempi = tempi or sorted(sc)[:1]
    for t in tempi:
        s = sc[t]
        p("\n## Kingsrow %g s: le mosse per rango\n" % t)
        p("Rango k = posizione nella classifica di Kingsrow (1 = la migliore per il motore). Conteggi di nodi; "
          "«5+» conta mosse. Costi con l'unità di ogni insieme; «rapporto» = costo / costo della mossa che chiude "
          "più economica nota nel nodo.\n")
        p("| Insieme | k | prova | altra che chiude | aperta | persa | inesistente | costo mediano se chiude (M) | somma (M) | rapporto mediano |")
        p("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
        for nome, b in POOL:
            js, u = ins[nome]
            nodi = [n for j in js for n in j["nodi_x"] if all(f["nodo"] in s for f in n["figli"])]
            for k in (1, 2, 3, 4, 5):
                c = collections.Counter()
                costi, rapp = [], []
                for n in nodi:
                    o = sorted(n["figli"], key=lambda f: (-s[f["nodo"]], f["ordine_g"]))
                    sel = o[k - 1:k] if k < 5 else o[4:]
                    if not sel:
                        c["inesistente"] += 1
                    minimo = min(f[u + "_tot"] for f in n["figli"] if chiude(f))
                    for f in sel:
                        c[classe_rango(f)] += 1
                        if chiude(f):
                            costi.append(f[u + "_tot"])
                            rapp.append(f[u + "_tot"] / minimo if minimo > 0 else float("inf"))
                costi.sort()
                rapp.sort()
                p("| %s | %s | %d | %d | %d | %d | %d | %s | %s | %s |" % (
                    b, k if k < 5 else "5+", c["prova"], c["altra che chiude"], c["aperta"], c["persa"], c["inesistente"],
                    "%.0f" % (costi[len(costi) // 2] / 1e6) if costi else "-", "%.0f" % (sum(costi) / 1e6) if costi else "-",
                    ("%.2f" % rapp[len(rapp) // 2] if rapp[len(rapp) // 2] != float("inf") else "∞") if rapp else "-"))

        p("\n## Kingsrow %g s: «provo per prima sempre la k-esima»\n" % t)
        p("Modello del costo pagato al nodo: si prova la k-esima, poi le altre nell'ordine di Kingsrow, fino alla "
          "prima mossa che chiude (la prova o un'altra dimostrata), pagando il costo osservato di ciascuna. "
          "Pessimista: tutti i nodi; una mossa aperta non chiude e il suo costo (parziale) è sprecato. Ottimista: "
          "esclusi i nodi in cui la k-esima è aperta. «Risp.» = 1 − pagato / costo di tutte le mosse del nodo nella "
          "corsa; «corsa» = espansioni risparmiate / espansioni delle corse (solo pessimista).\n")
        p("| Insieme | strategia | pessimista: risp. nodi | pessimista: risp. corsa | ottimista: nodi | ottimista: risp. nodi |")
        p("|---|---|---:|---:|---:|---:|")
        for nome, b in POOL:
            js, u = ins[nome]
            T = sum({"fisn": j["riepilogo"]["fisiche_senza_anticipi"], "log": j["riepilogo"]["logiche"],
                     "fis": j["riepilogo"]["fisiche"]}[u] for j in js)
            nodi = [n for j in js for n in j["nodi_x"] if all(f["nodo"] in s for f in n["figli"])]
            C = sum(f[u + "_tot"] for n in nodi for f in n["figli"])
            righe = []
            for k in (1, 2, 3, 4):
                pp = po = Co = 0.0
                no = 0
                for n in nodi:
                    o = sorted(n["figli"], key=lambda f: (-s[f["nodo"]], f["ordine_g"]))
                    if k > len(o):
                        o2 = o            # fewer than k moves: Kingsrow's order
                    else:
                        o2 = [o[k - 1]] + o[:k - 1] + o[k:]
                    pg = pagato(o2, u)
                    pp += pg
                    if k <= len(o) and classe_rango(o[k - 1]) == "aperta":
                        continue
                    no += 1
                    po += pg
                    Co += sum(f[u + "_tot"] for f in n["figli"])
                righe.append(("k = %d" % k, pp, po, Co, no))
            caso = sum(pagato_caso(n, u) for n in nodi)
            perf = sum(min(f[u + "_tot"] for f in n["figli"] if chiude(f)) for n in nodi)
            prova = sum(next(f[u + "_tot"] for f in n["figli"] if f["prova"]) for n in nodi)
            for nomes, v in (("ordine casuale (atteso)", caso), ("prima la mossa della prova", prova),
                             ("prima la più economica che chiude (tetto)", perf)):
                righe.append((nomes, v, v, C, len(nodi)))
            for nomes, pp, po, Co, no in righe:
                p("| %s | %s | %s | %s | %d/%d | %s |" % (b, nomes, A.pc(C - pp, C), A.pc(C - pp, T), no, len(nodi),
                                                         A.pc(Co - po, Co)))

        p("\n## Kingsrow %g s: la k-esima contro la prima, nodo per nodo\n" % t)
        p("Costo pagato al nodo provando per prima la k-esima invece della prima di Kingsrow (modello sopra). "
          "«Note entrambe»: nodi in cui né la prima né la k-esima sono aperte, dove il confronto non dipende da "
          "un costo parziale.\n")
        p("| k | nodi | k-esima costa meno | uguale | costa di più | note entrambe: meno / uguale / di più |")
        p("|---:|---:|---:|---:|---:|---|")
        for k in (2, 3, 4):
            c = collections.Counter()
            for nome, b in POOL:
                js, u = ins[nome]
                for j in js:
                    for n in j["nodi_x"]:
                        if any(f["nodo"] not in s for f in n["figli"]):
                            continue
                        o = sorted(n["figli"], key=lambda f: (-s[f["nodo"]], f["ordine_g"]))
                        if k > len(o):
                            continue
                        a1 = pagato(o, u)
                        ak = pagato([o[k - 1]] + o[:k - 1] + o[k:], u)
                        esito = "meno" if ak < a1 * 0.999 else ("di più" if ak > a1 * 1.001 else "uguale")
                        c[esito] += 1
                        c["n"] += 1
                        if classe_rango(o[0]) != "aperta" and classe_rango(o[k - 1]) != "aperta":
                            c["note " + esito] += 1
            p("| %d | %d | %d | %d | %d | %d / %d / %d |" % (k, c["n"], c["meno"], c["uguale"], c["di più"],
                                                            c["note meno"], c["note uguale"], c["note di più"]))
        zero = 0
        for nome, b in POOL:
            js, u = ins[nome]
            for j in js:
                for n in j["nodi_x"]:
                    if sum(chiude(f) for f in n["figli"]) >= 2 and \
                            min(f[u + "_tot"] for f in n["figli"] if chiude(f)) < 1e6:
                        zero += 1
        p("\nNodi con due o più mosse che chiudono in cui la più economica è costata meno di 1 M nel suo "
          "sottoalbero (dimostrata quasi gratis, spesso dal lavoro di altri rami): %d." % zero)

        p("\n## Kingsrow %g s: dove sta la mossa che chiude più economica\n" % t)
        dist = collections.Counter()
        topcheap = topdear = topnon = 0
        rapporti = []
        nn = 0
        for nome, b in POOL:
            js, u = ins[nome]
            for j in js:
                for n in j["nodi_x"]:
                    if any(f["nodo"] not in s for f in n["figli"]):
                        continue
                    ch = [f for f in n["figli"] if chiude(f)]
                    if len(ch) < 2:
                        continue
                    nn += 1
                    o = sorted(n["figli"], key=lambda f: (-s[f["nodo"]], f["ordine_g"]))
                    eco = min(ch, key=lambda f: f[u + "_tot"])
                    dist[min(4, o.index(eco) + 1)] += 1
                    top = o[0]
                    if not chiude(top):
                        topnon += 1
                    elif top is eco:
                        topcheap += 1
                    else:
                        topdear += 1
                        rapporti.append(top[u + "_tot"] / max(1.0, eco[u + "_tot"]))
        p("Nodi con almeno due mosse che chiudono: %d su 74. Rango Kingsrow della più economica: 1 in %d, 2 in %d, "
          "3 in %d, 4 o oltre in %d. La prima di Kingsrow: è la più economica in %d, chiude ma costa di più in %d "
          "(rapporto mediano %s), non chiude in %d." % (
              nn, dist[1], dist[2], dist[3], dist[4], topcheap, topdear,
              "%.1f" % sorted(rapporti)[len(rapporti) // 2] if rapporti else "-", topnon))
        p("\n| rango Kingsrow della mossa della prova | nodi | costo della prova / costo del nodo (mediana) | distanza dal primo (mediana, punti) |")
        p("|---|---:|---:|---:|")
        acc = collections.defaultdict(list)
        for nome, b in POOL:
            js, u = ins[nome]
            for j in js:
                for n in j["nodi_x"]:
                    if any(f["nodo"] not in s for f in n["figli"]):
                        continue
                    o = sorted(n["figli"], key=lambda f: (-s[f["nodo"]], f["ordine_g"]))
                    w = next(f for f in o if f["prova"])
                    C = sum(f[u + "_tot"] for f in n["figli"])
                    acc[min(4, o.index(w) + 1)].append((w[u + "_tot"] / C if C else 0, s[o[0]["nodo"]] - s[w["nodo"]]))
        for k in sorted(acc):
            xs = acc[k]
            a_ = sorted(x for x, _ in xs)
            g_ = sorted(y for _, y in xs)
            p("| %s | %d | %.0f%% | %d |" % (k if k < 4 else "4+", len(xs), 100 * a_[len(a_) // 2], g_[len(g_) // 2]))

        p("\n## Kingsrow %g s: la mossa economica quando non è la prima\n" % t)
        p("Nodi in cui la mossa che chiude più economica non è la prima di Kingsrow: confronto delle caratteristiche "
          "(caratteristiche.py) della più economica con la prima di Kingsrow.\n")
        cf = collections.Counter()
        nd = 0
        for nome, b in POOL:
            js, u = ins[nome]
            for j in js:
                for n in j["nodi_x"]:
                    if any(f["nodo"] not in s for f in n["figli"]):
                        continue
                    o = sorted(n["figli"], key=lambda f: (-s[f["nodo"]], f["ordine_g"]))
                    eco = min((f for f in n["figli"] if chiude(f)), key=lambda f: f[u + "_tot"])
                    if eco is o[0]:
                        continue
                    nd += 1
                    top = o[0]
                    for nomec, a1, a2 in (("pezzi dopo la sequenza", eco["pezzi"], top["pezzi"]),
                                          ("risposte dell'avversario", eco["risposte"], top["risposte"]),
                                          ("materiale di X", eco["materiale"], top["materiale"])):
                        cf[(nomec, "meno" if a1 < a2 else ("uguale" if a1 == a2 else "di più"))] += 1
                    cf[("offre una presa", "sì" if eco["presa"] else "no")] += 1
                    cf[("offre una presa (prima di Kingsrow)", "sì" if top["presa"] else "no")] += 1
                    cf[("distanza dal primo ≤20", "sì" if s[top["nodo"]] - s[eco["nodo"]] <= 20 else "no")] += 1
        p("| caratteristica della più economica rispetto alla prima di Kingsrow | meno / sì | uguale | di più / no |")
        p("|---|---:|---:|---:|")
        for nomec in ("pezzi dopo la sequenza", "risposte dell'avversario", "materiale di X"):
            p("| %s | %d | %d | %d |" % (nomec, cf[(nomec, "meno")], cf[(nomec, "uguale")], cf[(nomec, "di più")]))
        for nomec in ("offre una presa", "offre una presa (prima di Kingsrow)", "distanza dal primo ≤20"):
            p("| %s | %d | - | %d |" % (nomec, cf[(nomec, "sì")], cf[(nomec, "no")]))
        p("\n(%d nodi.)" % nd)

        p("\n## Kingsrow %g s: regola combinata «entro N punti dal migliore, prima chi semplifica»\n" % t)
        p("Scelta guardando questi stessi dati: rischio di adattamento al campione (74 nodi). Fra le mosse entro N "
          "punti dal migliore di Kingsrow, prima quella con meno pezzi dopo la sequenza forzata, poi il punteggio; "
          "le altre dopo, nell'ordine di Kingsrow.\n")
        p("| Insieme | regola | risp. alt. (metrica delle tabelle 8.3) | pessimista: risp. nodi |")
        p("|---|---|---:|---:|")
        for nome, b in POOL:
            js, u = ins[nome]
            nodi = [n for j in js for n in j["nodi_x"] if all(f["nodo"] in s for f in n["figli"])]
            C = sum(f[u + "_tot"] for n in nodi for f in n["figli"])
            alt = sum(f[u + "_tot"] for n in nodi for f in n["figli"] if not f["prova"])
            for N in (None, 5, 10, 20):
                risp = pg = 0.0
                for n in nodi:
                    best = max(s[f["nodo"]] for f in n["figli"])
                    if N is None:
                        key = lambda f: -s[f["nodo"]]  # noqa: E731  (ties random, as in 8.3)
                    else:
                        key = lambda f, best=best, N=N: ((0, f["pezzi"]) if s[f["nodo"]] >= best - N else (1, 0),  # noqa: E731
                                                         -s[f["nodo"]])
                    risp += A.valuta(n, key, u + "_tot")["risparmio"]
                    pg += pagato(sorted(n["figli"], key=lambda f, key=key: (key(f), f["ordine_g"])), u)
                p("| %s | %s | %s | %s |" % (b, "Kingsrow puro" if N is None else "entro %d, prima meno pezzi" % N,
                                             A.pc(risp, alt), A.pc(C - pg, C)))


def margine(n, s, mg):
    """key for "within mg of Kingsrow's best at this node" (0) or not (1); None without scores."""
    vals = [s.get(c["nodo"]) for c in n["figli"]]
    if any(v is None for v in vals):
        return None
    best = max(vals)
    return lambda c: 0 if s[c["nodo"]] >= best - mg else 1


def classe(c, unita):
    if c["verdetto"] == "aperta":
        return "aperta ≥256 M" if c[unita + "_tot"] >= A.GRANDE else "aperta <256 M"
    return {"dimostrata": "dimostrata", "indizio": "persa per il database", "confutata": "persa per il database",
            "mai_lavorata": "mai lavorata"}[c["verdetto"]]


def tabelle(tutte, out, cartella=L.CARTELLA):
    p = lambda *a: print(*a, file=out)  # noqa: E731
    sc, conv = punteggi(cartella)
    p("\n# Kingsrow as an oracle\n")
    if not sc:
        p("Nessun dato: mancano convenzioni.json (da `valida`) o lotto.jsonl (da `lotto`).")
        return
    p("Mappatura %s, convenzione del segno «%s». Budget nel registro: %s s. Forme delle risposte: %s." % (
        conv["mappatura"], conv["segno"], ", ".join("%g" % t for t in sorted(sc)), conv.get("forme")))
    ctl = controllo_allscores(sc, conv, cartella)
    if ctl:
        p("\n## Controllo di `allscores` (una ricerca sul nodo) contro una chiamata per mossa\n")
        p("| budget | mosse lette | mosse confrontate | stessa prima (segno Nero) | Spearman (segno Nero) | stessa prima (segno di chi muove) | Spearman (segno di chi muove) |")
        p("|---:|---:|---:|---|---:|---|---:|")
        for t, _, nl, nc, p1, s1, p2, s2 in ctl:
            f = lambda x: "-" if x is None else ("%.2f" % x if isinstance(x, float) else str(x))  # noqa: E731
            p("| %g | %d | %d | %s | %s | %s | %s |" % (t, nl, nc, f(p1), f(s1), f(p2), f(s2)))
    ins = A.insiemi(tutte)
    O = A.ordini()
    base = ["perfetto", "casuale", "gestore alla divisione", "regola del responsabile", "materiale dopo la sequenza",
            "filtro (sonda) + materiale + dn"]
    OK = ordini_kingsrow(sc)
    righe = [(o, O[o], "sonda" in o) for o in base] + [(o, k, False) for o, k in OK.items()]

    # rank, first, savings (per node) and saving as share of the run
    p("\n## Rango della mossa della prova, prima, risparmio\n")
    p("| Ordine | " + " | ".join("%s: nodi | %s: rango | %s: prima | %s: risp. alt. | %s: risp. corsa" % ((b,) * 5)
                               for _, b in POOL) + " |")
    p("|---|" + "---:|" * (5 * len(POOL)))
    for o, k, sonda in righe:
        celle = []
        for nome, _ in POOL:
            js, u = ins[nome]
            T = sum({"fisn": j["riepilogo"]["fisiche_senza_anticipi"], "log": j["riepilogo"]["logiche"],
                     "fis": j["riepilogo"]["fisiche"]}[u] for j in js)
            nodi = [n for j in js for n in j["nodi_x"]]
            vs = [(n, A.valuta(n, k, u + "_tot", dopo_giro=sonda)) for n in nodi]
            vs = [(n, v) for n, v in vs if v]
            if not vs:
                celle += ["0", "-", "-", "-", "-"]
                continue
            alt = sum(c[u + "_tot"] for n, _ in vs for c in n["figli"] if not c["prova"])
            risp = sum(v["risparmio"] for _, v in vs)
            celle += ["%d/%d" % (len(vs), len(nodi)), "%.2f" % (sum(v["rango"] for _, v in vs) / len(vs)),
                      "%.0f%%" % (100 * sum(v["primo"] for _, v in vs) / len(vs)), A.pc(risp, alt), A.pc(risp, T)]
        p("| %s | %s |" % (o.strip(), " | ".join(celle)))

    for t in sorted(sc):
        s = sc[t]
        p("\n## Kingsrow %g s: candidate entro un margine dal migliore\n" % t)
        p("Margine in unità del motore (100 = una pedina, se la validazione 4 lo conferma). «Risp.»: le mosse "
          "fuori dal margine sono risparmiate, quelle dentro sono pagate in ordine casuale.\n")
        p("| Insieme | margine | candidate per nodo (media / mosse) | prova dentro | almeno una dimostrata dentro | risp. alt. |")
        p("|---|---:|---:|---:|---:|---:|")
        for nome, b in POOL:
            js, u = ins[nome]
            nodi = [n for j in js for n in j["nodi_x"]]
            for mg in MARGINI:
                cand = dentro = dim = 0
                risp = alt = 0.0
                nv = 0
                for n in nodi:
                    k = margine(n, s, mg)
                    if k is None:
                        continue
                    nv += 1
                    inset = [c for c in n["figli"] if k(c) == 0]
                    cand += len(inset)
                    dentro += any(c["prova"] for c in inset)
                    dim += any(c["verdetto"] == "dimostrata" or c["prova"] for c in inset)
                    v = A.valuta(n, k, u + "_tot")
                    risp += v["risparmio"]
                    alt += sum(c[u + "_tot"] for c in n["figli"] if not c["prova"])
                if nv:
                    mosse = sum(n["k"] for n in nodi if margine(n, s, mg)) / nv
                    p("| %s | %d | %.1f / %.1f | %d/%d | %d/%d | %s |" % (b, mg, cand / nv, mosse, dentro, nv, dim, nv,
                                                                       A.pc(risp, alt)))

        p("\n## Kingsrow %g s: distanza dal migliore per esito della mossa\n" % t)
        p("| Insieme | esito | mosse | distanza mediana | quartili | entro 10 | entro 20 |")
        p("|---|---|---:|---:|---|---:|---:|")
        for nome, b in POOL:
            js, u = ins[nome]
            per = collections.defaultdict(list)
            for j in js:
                for n in j["nodi_x"]:
                    if any(c["nodo"] not in s for c in n["figli"]):
                        continue
                    best = max(s[c["nodo"]] for c in n["figli"])
                    for c in n["figli"]:
                        per["mossa della prova" if c["prova"] else classe(c, u)].append(best - s[c["nodo"]])
            for cl in ("mossa della prova", "dimostrata", "persa per il database", "aperta ≥256 M", "aperta <256 M",
                       "mai lavorata"):
                d = sorted(per.get(cl, []))
                if not d:
                    continue
                q = lambda f: d[min(len(d) - 1, int(f * len(d)))]  # noqa: E731
                p("| %s | %s | %d | %d | %d–%d | %.0f%% | %.0f%% |" % (
                    b, cl, len(d), q(0.5), q(0.25), q(0.75), 100 * sum(x <= 10 for x in d) / len(d),
                    100 * sum(x <= 20 for x in d) / len(d)))

        p("\n## Kingsrow %g s: quando la prima scelta non è la mossa della prova\n" % t)
        p("| Insieme | nodi | prima = prova | altra dimostrata (più economica / più cara) | persa per il database | aperta ≥256 M | aperta <256 M |")
        p("|---|---:|---:|---|---:|---:|---:|")
        for nome, b in POOL:
            js, u = ins[nome]
            cnt = collections.Counter()
            nv = 0
            for j in js:
                for n in j["nodi_x"]:
                    if any(c["nodo"] not in s for c in n["figli"]):
                        continue
                    nv += 1
                    top = max(n["figli"], key=lambda c: (s[c["nodo"]], -c["ordine_g"]))
                    w = next(c for c in n["figli"] if c["prova"])
                    if top["prova"]:
                        cnt["prova"] += 1
                    elif top["verdetto"] == "dimostrata":
                        cnt["dim_meno" if top[u + "_tot"] < w[u + "_tot"] else "dim_piu"] += 1
                    else:
                        cnt[classe(top, u)] += 1
            p("| %s | %d | %d | %d (%d / %d) | %d | %d | %d |" % (
                b, nv, cnt["prova"], cnt["dim_meno"] + cnt["dim_piu"], cnt["dim_meno"], cnt["dim_piu"],
                cnt["persa per il database"], cnt["aperta ≥256 M"], cnt["aperta <256 M"]))

    chiusura(sc, ins, p)
    ranghi(sc, ins, p, sorted(sc))
    strati(sc, ins, O, p)
    limiti_e_tratti(sc, ins, conv, cartella, p)

    if len(sc) >= 2:
        t1, t2 = sorted(sc)[:2]
        p("\n## Sensibilità al budget (%g s contro %g s)\n" % (t1, t2))
        uguali = tot = 0
        xs, ys = [], []
        for nome, _ in POOL:
            for j in ins[nome][0]:
                for n in j["nodi_x"]:
                    fs = [c["nodo"] for c in n["figli"]]
                    if any(f not in sc[t1] or f not in sc[t2] for f in fs):
                        continue
                    tot += 1
                    uguali += max(fs, key=lambda f: sc[t1][f]) == max(fs, key=lambda f: sc[t2][f])
                    xs += [sc[t1][f] for f in fs]
                    ys += [sc[t2][f] for f in fs]
        pear, spear, _ = L.correlazioni(xs, ys)
        p("Stessa prima scelta in %d nodi su %d; correlazione dei punteggi delle mosse: Pearson %s, Spearman %s."
          % (uguali, tot, "-" if pear is None else "%.2f" % pear, "-" if spear is None else "%.2f" % spear))
