#!/usr/bin/env python3
"""Tables of docs/worklog/MOVE_ORDERING.md from the extracts of estrai.py.

    python -I -B tools/ordine_mosse/analizza.py [--estratti DIR] [--uscita FILE]

Standard library only, read only on the extracts.  Prints markdown tables (target names and
aggregates only, no positions); the per-node detail with positions goes to
_libro_carico/ordine_mosse/nodi.tsv (git-ignored).

Unit: an X-node of the final proof with at least two moves that the manager split.  Cost of a
move: expansions of every job (or execution segment) whose node leaves the proof through that
move (first-parent path, corsa.Corsa.attribuisci).  Physical expansions where the accounting
was on, logical (report expansions, chain predecessor subtracted) otherwise.

Orders (smaller key first).  Ties are broken at random: ranks and savings are expectations
over the ties (the manager breaks ties by the order of G, which is also the order in which
the composition picks the proof's move among proved moves: that tie-break would favour
the proof's move by construction).
"""

import argparse
import collections
import glob
import json
import os
import sys

QUI = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.normpath(os.path.join(QUI, "..", ".."))
ESTRATTI = os.path.join(BASE, "_libro_carico", "ordine_mosse", "estratti")
INF = 1 << 62
GRANDE = 256_000_000      # budget_max of every run here


def ordini():
    """name -> key(child) (None: order not available at this node)."""
    def num(campo_p, campo_d):
        return lambda c: None if c[campo_p] is None else (c[campo_p], c[campo_d])
    return collections.OrderedDict([
        ("perfetto", lambda c: 0 if c["prova"] else 1),
        ("casuale", lambda c: 0),
        ("gestore alla divisione", num("split_pn", "split_dn")),
        ("gestore dopo la sonda", num("sonda_pn", "sonda_dn")),
        ("solo pn (sonda)", lambda c: None if c["sonda_pn"] is None else c["sonda_pn"]),
        ("solo dn (sonda)", lambda c: None if c["sonda_dn"] is None else -c["sonda_dn"]),
        ("indizio del database (sonda)", lambda c: None if c["sonda_pn"] is None else int(c["sonda_pn"] >= INF - 1)),
        ("regola del responsabile", lambda c: (not c["presa"], c["pezzi"], c["risposte"])),
        ("  solo presa obbligata", lambda c: not c["presa"]),
        ("  solo meno pezzi", lambda c: c["pezzi"]),
        ("  solo meno risposte", lambda c: c["risposte"]),
        ("regola rovesciata (mosse quiete)", lambda c: (c["presa"], -c["risposte"])),
        ("materiale dopo la sequenza", lambda c: -c["materiale"]),
        # exploratory combinations, fixed on principle (not tuned on these data): the safety
        # filter of the owner's proposal approximated by the probe (moves the probe found lost
        # for X, or labelled lost by the database, last), then material, then the probe's dn
        ("filtro (sonda) + materiale", lambda c: None if c["sonda_pn"] is None else
            (int(c["sonda_pn"] >= INF - 1), -c["materiale"])),
        ("filtro (sonda) + materiale + dn", lambda c: None if c["sonda_pn"] is None else
            (int(c["sonda_pn"] >= INF - 1), -c["materiale"], -c["sonda_dn"])),
    ])


def valuta(nodo, chiave, costo, dopo_giro=False):
    """dopo_giro: a probe order; the probe (first job of every move) is paid whatever the order."""
    """Expected rank of the proof's move, P(first), expected saving and payment, P(first is proved)."""
    fs = nodo["figli"]
    ks = [chiave(c) for c in fs]
    if any(k is None for k in ks):
        return None
    w = next(i for i, c in enumerate(fs) if c["prova"])
    kw = ks[w]
    meglio = sum(1 for i, k in enumerate(ks) if i != w and k < kw)
    pari = sum(1 for i, k in enumerate(ks) if i != w and k == kw)
    rango = 1 + meglio + pari / 2.0
    primo = (1.0 / (pari + 1)) if meglio == 0 else 0.0
    risp = paga = 0.0
    for i, c in enumerate(fs):
        if i == w:
            continue
        v = c[costo]
        if dopo_giro:
            v = max(0.0, v - (c["sonda_log"] or 0))
        q = 1.0 if ks[i] > kw else (0.5 if ks[i] == kw else 0.0)
        risp += q * v
        paga += (1 - q) * v
    top = min(ks)
    gruppo = [c for c, k in zip(fs, ks) if k == top]
    primo_dim = sum(c["verdetto"] == "dimostrata" for c in gruppo) / len(gruppo)
    dist = collections.Counter()
    for r in range(meglio + 1, meglio + pari + 2):
        dist[min(4, r)] += 1.0 / (pari + 1)
    return {"rango": rango, "primo": primo, "risparmio": risp, "pagato": paga, "primo_dimostrato": primo_dim,
            "gruppo_top": gruppo, "dist": dist}


def carica(d):
    out = []
    for f in sorted(glob.glob(os.path.join(d, "*.json"))):
        with open(f) as g:
            j = json.load(g)
        j["file"] = os.path.basename(f)[:-5]
        out.append(j)
    return out


def m(x):
    return "%.0f" % (x / 1e6)


def pc(a, b):
    return "%.0f%%" % (100.0 * a / b) if b else "-"


def insiemi(tutte):
    """The pools reported (never mixed): B = 36952 B1 (accounting), SL hard targets, pilots."""
    s = collections.OrderedDict()
    s["scala B (36952 B1, fisiche)"] = ([j for j in tutte if j["file"].startswith("gestore5_36952_") and "-B1_" in j["file"]], "fis")
    s["scala B (36952 B1, fisiche senza anticipi scartati)"] = (s["scala B (36952 B1, fisiche)"][0], "fisn")
    s["scala B (36952 B1, logiche)"] = (s["scala B (36952 B1, fisiche)"][0], "log")
    duri = [j for j in tutte if j["file"] in ("gestore6_36983_AW_23_24_35-SL_AW_23_24_35",
                                             "gestore6b_37016_AB_21_22_10-SL200_AB_21_22_10")]
    s["bersagli duri SL (fisiche)"] = (duri, "fis")
    s["bersagli duri SL (fisiche senza anticipi scartati)"] = (duri, "fisn")
    s["piloti (logiche)"] = ([j for j in tutte if j["riepilogo"]["gruppo"] == "pilota"], "log")
    return s


def sintesi(tutte, out):
    """Saving of each order as a share of the whole run's expansions, per pool."""
    p = lambda *a: print(*a, file=out)  # noqa: E731
    ins = insiemi(tutte)
    O = ordini()
    nomi = list(ins)
    p("## Sintesi: espansioni risparmiate, in percentuale del totale della corsa\n")
    p("Tetto = ordine perfetto; ogni altra riga: alternative messe dopo la mossa della prova (attese sui pari "
      "merito; per gli ordini con sonda la sonda è pagata). Ipotesi comune: i core restano usati sotto la mossa "
      "scelta.\n")
    p("| Ordine | " + " | ".join(nomi) + " |")
    p("|---|" + "---:|" * len(nomi))
    for o, k in O.items():
        celle = []
        for nome in nomi:
            js, u = ins[nome]
            T = sum({"fis": j["riepilogo"]["fisiche"], "fisn": j["riepilogo"]["fisiche_senza_anticipi"],
                     "log": j["riepilogo"]["logiche"]}[u] for j in js)
            s = 0.0
            nv = nt = 0
            for j in js:
                for n in j["nodi_x"]:
                    nt += 1
                    v = valuta(n, k, u + "_tot", dopo_giro="sonda" in o)
                    if v:
                        nv += 1
                        s += v["risparmio"]
            celle.append(pc(s, T) + ("" if nv == nt else " (%d/%d nodi)" % (nv, nt)))
        p("| %s | %s |" % (o.strip(), " | ".join(celle)))
    p("")
    pool = [("scala B (36952 B1, fisiche senza anticipi scartati)", "scala"),
            ("bersagli duri SL (fisiche senza anticipi scartati)", "duri"), ("piloti (logiche)", "piloti")]
    p("## Sintesi per nodo: mossa della prova prima, e risparmio sulle alternative\n")
    p("| Ordine | " + " | ".join("%s: prima | %s: risp. alt." % (b, b) for _, b in pool) + " |")
    p("|---|" + "---:|" * (2 * len(pool)))
    for o, k in O.items():
        celle = []
        for nome, _ in pool:
            js, u = ins[nome]
            vs = [(n, valuta(n, k, u + "_tot", dopo_giro="sonda" in o)) for j in js for n in j["nodi_x"]]
            vs = [(n, v) for n, v in vs if v]
            alt = sum(c[u + "_tot"] for n, _ in vs for c in n["figli"] if not c["prova"])
            celle += ["%.0f%%" % (100 * sum(v["primo"] for _, v in vs) / len(vs)) if vs else "-",
                      pc(sum(v["risparmio"] for _, v in vs), alt)]
        p("| %s | %s |" % (o.strip(), " | ".join(celle)))
    p("")


def tabelle(tutte, out):
    p = lambda *a: print(*a, file=out)  # noqa: E731
    ins = insiemi(tutte)
    O = ordini()
    sintesi(tutte, out)

    p("## Corse ricostruite\n")
    p("| Gruppo | Corse chiuse | composizione ricostruita uguale | nodi X della prova con ≥2 mosse | mosse in quei nodi |")
    p("|---|---:|---:|---:|---:|")
    grp = collections.defaultdict(list)
    for j in tutte:
        grp[j["riepilogo"]["gruppo"]].append(j)
    for g, js in sorted(grp.items()):
        p("| %s | %d | %d | %d | %d |" % (g, len(js), sum(j["riepilogo"]["valida"] for j in js),
                                          sum(len(j["nodi_x"]) for j in js),
                                          sum(n["k"] for j in js for n in j["nodi_x"])))
    # identity of the baseline duplicates
    p("\nCorse B dello stesso bersaglio (36952 B1/B2, 36896, 36993 B1/V0): impronta della lista dei lavori decisi.\n")
    p("| Bersaglio | impronte distinte | corse | alternative di X fisiche / totale, per corsa |")
    p("|---|---:|---:|---|")
    per_b = collections.defaultdict(list)
    for j in grp["B"]:
        per_b[j["riepilogo"]["bersaglio"]].append(j)
    for b, js in sorted(per_b.items()):
        quote = []
        for j in js:
            r = j["riepilogo"]
            a = r["fisiche_per_ramo"].get("alt", 0)
            quote.append(pc(a, r["fisiche"]) if r["fisiche"] else "-")
        p("| %s | %d | %d | %s |" % (b, len({j["riepilogo"]["decisioni"] for j in js}), len(js), " ".join(quote)))

    for nome, (js, unita) in ins.items():
        costo = unita
        p("\n## %s\n" % nome)
        # per target ceiling
        p("### Tetto e risparmio per bersaglio (milioni di espansioni %s)\n" % {"fis": "fisiche", "fisn": "fisiche senza anticipi scartati", "log": "logiche"}[unita])
        nomi = ["perfetto", "gestore alla divisione", "gestore dopo la sonda", "regola del responsabile", "casuale"]
        p("| Bersaglio | nodi | totale | alternative | quota | " + " | ".join("risp. " + n for n in nomi[1:]) + " |")
        p("|---|---:|---:|---:|---:|" + "---:|" * (len(nomi) - 1))
        tot_g = collections.Counter()
        for j in js:
            r = j["riepilogo"]
            T = {"fis": r["fisiche"], "fisn": r["fisiche_senza_anticipi"], "log": r["logiche"]}[unita]
            riga = collections.Counter()
            for n in j["nodi_x"]:
                for o in nomi:
                    v = valuta(n, O[o], costo + "_tot", dopo_giro="sonda" in o)
                    riga[o] += v["risparmio"] if v else 0.0
            tot_g["T"] += T
            for o in nomi:
                tot_g[o] += riga[o]
            p("| %s | %d | %s | %s | %s | %s |" % (r["bersaglio"], len(j["nodi_x"]), m(T), m(riga["perfetto"]),
                                                    pc(riga["perfetto"], T),
                                                    " | ".join(pc(riga[o], T) for o in nomi[1:])))
        p("| **totale** | %d | %s | %s | %s | %s |" % (sum(len(j["nodi_x"]) for j in js), m(tot_g["T"]), m(tot_g["perfetto"]),
                                                       pc(tot_g["perfetto"], tot_g["T"]),
                                                       " | ".join(pc(tot_g[o], tot_g["T"]) for o in nomi[1:])))

        # point 1 and 3 by order
        nodi = [n for j in js for n in j["nodi_x"]]
        if not nodi:
            continue
        p("\n### Punti 1 e 3: dove sta la mossa della prova in ogni ordine (%d nodi)\n" % len(nodi))
        p("| Ordine | nodi valutabili | rango medio | prima | ranghi 1/2/3/≥4 | prima mossa dimostrata | risparmio sulle alternative | pagato prima della mossa della prova |")
        p("|---|---:|---:|---:|---|---:|---:|---:|")
        alt_tot = sum(c[costo + "_tot"] for n in nodi for c in n["figli"] if not c["prova"])
        for o, k in O.items():
            vs = [(n, valuta(n, k, costo + "_tot", dopo_giro="sonda" in o)) for n in nodi]
            vs = [(n, v) for n, v in vs if v]
            if not vs:
                continue
            dist = collections.Counter()
            for n, v in vs:
                dist.update(v["dist"])
            alt_v = sum(c[costo + "_tot"] for n, _ in vs for c in n["figli"] if not c["prova"])
            p("| %s | %d | %.2f | %.0f%% | %.0f/%.0f/%.0f/%.0f | %.0f%% | %s | %s |" % (
                o, len(vs), sum(v["rango"] for _, v in vs) / len(vs), 100 * sum(v["primo"] for _, v in vs) / len(vs),
                dist[1], dist[2], dist[3], dist[4], 100 * sum(v["primo_dimostrato"] for _, v in vs) / len(vs),
                pc(sum(v["risparmio"] for _, v in vs), alt_v), pc(sum(v["pagato"] for _, v in vs), alt_v)))
        p("\nMosse per nodo in media: %.1f. Alternative in questi nodi: %s M." % (
            sum(n["k"] for n in nodi) / len(nodi), m(alt_tot)))

        # point 2
        p("\n### Punto 2: che cosa sono costate le altre mosse\n")
        verd = collections.Counter()
        verd_c = collections.Counter()
        prima = dopo = 0.0
        dim_alt = dim_meno = 0
        nodi_con_altra = 0
        for n in nodi:
            w = next(c for c in n["figli"] if c["prova"])
            altra = False
            for c in n["figli"]:
                if c["prova"]:
                    continue
                verd[c["verdetto"]] += 1
                verd_c[c["verdetto"]] += c[costo + "_tot"]
                prima += c[costo + "_prima"]
                dopo += c[costo + "_tot"] - c[costo + "_prima"]
                if c["verdetto"] == "dimostrata":
                    dim_alt += 1
                    altra = True
                    if c[costo + "_tot"] < w[costo + "_tot"]:
                        dim_meno += 1
            nodi_con_altra += altra
        p("| Esito dell'alternativa a fine corsa | mosse | costo M | quota del costo |")
        p("|---|---:|---:|---:|")
        tot_alt = sum(verd_c.values())
        for v in ("dimostrata", "confutata", "indizio", "aperta", "mai_lavorata"):
            p("| %s | %d | %s | %s |" % (v, verd[v], m(verd_c[v]), pc(verd_c[v], tot_alt)))
        aperte_grandi = sum(1 for n in nodi for c in n["figli"] if not c["prova"] and c["verdetto"] == "aperta"
                            and c[costo + "_tot"] >= GRANDE)
        p("\nAperte con almeno 256 M nel sottoalbero: %d. Spesa sulle alternative prima che la mossa della prova "
          "fosse dimostrata: %s M (%s); dopo: %s M (%s)." % (aperte_grandi, m(prima), pc(prima, prima + dopo), m(dopo),
                                                             pc(dopo, prima + dopo)))
        p("Nodi con almeno un'altra mossa dimostrata: %d su %d; alternative dimostrate %d, di cui %d costate meno "
          "della mossa della prova." % (nodi_con_altra, len(nodi), dim_alt, dim_meno))

        # point 4
        p("\n### Punto 4: la prima mossa della regola è sicura?\n")
        p("| Ordine | prima mossa = prova | altra dimostrata | confutata o indizio | aperta ≥256 M | aperta <256 M | mai lavorata | costo atteso delle prime mosse cattive M |")
        p("|---|---:|---:|---:|---:|---:|---:|---:|")
        for o in ("regola del responsabile", "  solo presa obbligata", "gestore dopo la sonda", "materiale dopo la sequenza", "regola rovesciata (mosse quiete)"):
            cnt = collections.Counter()
            costo_cattive = 0.0
            nv = 0
            for n in nodi:
                v = valuta(n, O[o], costo + "_tot")
                if not v:
                    continue
                nv += 1
                g = v["gruppo_top"]
                for c in g:
                    q = 1.0 / len(g)
                    if c["prova"]:
                        cnt["prova"] += q
                    elif c["verdetto"] == "dimostrata":
                        cnt["dim"] += q
                    elif c["verdetto"] in ("confutata", "indizio"):
                        cnt["cattiva"] += q
                        costo_cattive += q * c[costo + "_tot"]
                    elif c["verdetto"] == "aperta":
                        k = "grande" if c[costo + "_tot"] >= GRANDE else "piccola"
                        cnt[k] += q
                        costo_cattive += q * c[costo + "_tot"]
                    else:
                        cnt["mai"] += q
            p("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
                o.strip(), *("%.1f" % cnt[k] for k in ("prova", "dim", "cattiva", "grande", "piccola", "mai")),
                m(costo_cattive)))
        p("\n(Conteggi attesi sui pari merito: su %d nodi.)" % len(nodi))

        # point 5
        p("\n### Punto 5: dove stanno le alternative\n")
        for titolo, f in (("profondità del nodo X", lambda n: str(n["profondita"]) if n["profondita"] < 3 else "≥3"),
                          ("mosse di X", lambda n: "2" if n["k"] == 2 else ("3–6" if n["k"] <= 6 else
                                                                            ("7–9" if n["k"] <= 9 else "≥10"))),
                          ("pezzi", lambda n: "≤16" if n["pezzi"] <= 16 else ("17–20" if n["pezzi"] <= 20 else "21–24"))):
            acc = collections.defaultdict(lambda: [0, 0.0, 0.0])
            for n in nodi:
                a = acc[f(n)]
                a[0] += 1
                a[1] += sum(c[costo + "_tot"] for c in n["figli"] if not c["prova"])
                a[2] += next(c[costo + "_tot"] for c in n["figli"] if c["prova"])
            p("| %s | nodi | alternative M | quota | sotto la mossa della prova M |" % titolo)
            p("|---|---:|---:|---:|---:|")
            for k in sorted(acc):
                a = acc[k]
                p("| %s | %d | %s | %s | %s |" % (k, a[0], m(a[1]), pc(a[1], tot_alt), m(a[2])))
            p("")


def dettaglio(tutte, percorso):
    os.makedirs(os.path.dirname(percorso), exist_ok=True)
    with open(percorso, "w") as f:
        f.write("corsa\tnodo\tk\tprofondita\tpezzi\tfiglio\tprova\tverdetto\tpresa\tpezzi_dopo\trisposte\tmateriale"
                "\tsplit_pn\tsplit_dn\tsonda_pn\tsonda_dn\tsonda_log\tfis_tot\tfisn_tot\tlog_tot\tfis_prima\tlog_prima\n")
        for j in tutte:
            for n in j["nodi_x"]:
                for c in n["figli"]:
                    f.write("\t".join(str(x) for x in (
                        j["file"], n["nodo"], n["k"], n["profondita"], n["pezzi"], c["nodo"], int(c["prova"]),
                        c["verdetto"], int(c["presa"]), c["pezzi"], c["risposte"], c["materiale"], c["split_pn"],
                        c["split_dn"], c["sonda_pn"], c["sonda_dn"], c["sonda_log"], c["fis_tot"], c["fisn_tot"], c["log_tot"], round(c["fis_prima"]),
                        round(c["log_prima"]))) + "\n")


def negativi(tutte, out):
    """U/SLU/SLR/SCR (one move at a time in the manager's order): same proof moves as B?"""
    p = lambda *a: print(*a, file=out)  # noqa: E731
    ref = {}
    for j in tutte:
        if j["file"].startswith("gestore5_36952_") and "-B1_" in j["file"]:
            ref[j["riepilogo"]["bersaglio"]] = j
    p("\n## Varianti negative una alla volta (registro)\n")
    p("| Corsa | nodi X | stesse mosse della prova di B | alternative fisiche / totale | totale M (B) |")
    p("|---|---:|---:|---:|---|")
    for j in tutte:
        g = j["riepilogo"]["gruppo"]
        if g not in ("U", "SLU", "SLR", "SCR"):
            continue
        b = ref.get(j["riepilogo"]["bersaglio"])
        sb = {n["nodo"]: n["scelta"] for n in b["nodi_x"]} if b else {}
        uguali = sum(1 for n in j["nodi_x"] if sb.get(n["nodo"]) == n["scelta"])
        comuni = sum(1 for n in j["nodi_x"] if n["nodo"] in sb)
        r = j["riepilogo"]
        p("| %s %s | %d | %d su %d comuni | %s | %s (%s) |" % (
            r["bersaglio"], g, len(j["nodi_x"]), uguali, comuni, pc(r["fisiche_per_ramo"].get("alt", 0), r["fisiche"]),
            m(r["fisiche"]), m(b["riepilogo"]["fisiche"]) if b else "-"))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--estratti", default=ESTRATTI)
    ap.add_argument("--uscita")
    ap.add_argument("--dettaglio", default=os.path.join(BASE, "_libro_carico", "ordine_mosse", "nodi.tsv"))
    ap.add_argument("--kingsrow", action="store_true", help="also the tables of the engine's logs (kingsrow_analisi)")
    ap.add_argument("--da-sola", nargs="*", default=[], help="registry folders of da_sola.py (e.g. _cluster/ordine)")
    a = ap.parse_args(argv)
    tutte = carica(a.estratti)
    out = open(a.uscita, "w", encoding="utf-8") if a.uscita else sys.stdout
    tabelle(tutte, out)
    negativi(tutte, out)
    if a.kingsrow:
        sys.path.insert(0, QUI)
        import kingsrow_analisi
        kingsrow_analisi.tabelle(tutte, out)
    if a.da_sola:
        sys.path.insert(0, QUI)
        import da_sola_analisi
        da_sola_analisi.tabelle(tutte, out, a.da_sola)
    dettaglio(tutte, a.dettaglio)
    return 0


if __name__ == "__main__":
    sys.exit(main())
