#!/usr/bin/env python3
"""docs/worklog/PARALLEL_SAMPLE.md 5: tables of the wide sample (registry of tools/camp/campione.py) against
today's manager on the same exits.

    analisi.py REGISTRO.jsonl CODA.txt GESTORE.tsv

GESTORE.tsv (built by `analisi.py --gestore DIR... > GESTORE.tsv` from the minipilota folders of the
pilots, `dama-uscite/_cluster/...`): name, outcome, wall s, expansions, CPU s, run.
Untrusted analysis tool, standard library only.
"""
import json
import os
import random
import statistics
import sys


def q(xs, p):
    xs = sorted(xs)
    if not xs:
        return float("nan")
    k = p * (len(xs) - 1)
    i = int(k)
    return xs[i] if i + 1 >= len(xs) else xs[i] + (xs[i + 1] - xs[i]) * (k - i)


def gestore(dirs):
    print("nome\tesito\twall_s\tespansioni\tcpu_s\tcorsa")
    seen = set()
    for d in dirs:
        for t in sorted(os.listdir(d)):
            f = os.path.join(d, t, t, "riassunto.json")
            if t in seen or not os.path.exists(f):
                continue
            seen.add(t)
            r = json.load(open(f))
            cpu = float(open(os.path.join(d, t, t + ".cpu.txt")).read().split()[1])
            print("%s\t%s\t%.0f\t%.4g\t%.0f\t%s" % (t, r["meta"]["rapporto"].get("esito", "aperto") or "aperto",
                                                   r["meta"]["wall"], r["continuazione"]["espansioni_fatte"], cpu,
                                                   os.path.basename(d.rstrip("/"))))


def main():
    if sys.argv[1] == "--gestore":
        return gestore(sys.argv[2:])
    reg = [json.loads(l) for l in open(sys.argv[1])]
    coda = [l.split()[0] for l in open(sys.argv[2]) if l.split()]
    ges = {}
    for l in open(sys.argv[3]).read().splitlines()[1:]:
        t = l.split("\t")
        ges[t[0]] = dict(esito=t[1], wall=float(t[2]), esp=float(t[3]), cpu=float(t[4]), corsa=t[5])
    by = {}
    for r in reg:
        by.setdefault(r["nome"], {})[r["giro"]] = r
    pop = lambda n: "C" if n.startswith("G") else ("N" if n.startswith("SAB") else "P")
    ok = lambda r: r is not None and r["esito"] == "NON_PERDE" and r["verificato"]

    print("## Per uscita\n")
    print("| # | uscita | gruppo | giro 1 (14 core) | s | core-s occupati | espansioni | picco RSS GB | dopo la squadra s | certificato MB | giro 2 (28 core) | s | espansioni | gestore oggi |")
    print("|---:|---|---|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---|")
    for i, n in enumerate(coda, 1):
        a, b = by.get(n, {}).get(1), by.get(n, {}).get(2)
        g = ges.get(n)
        gs = "-" if g is None else ("%s, %.0f min, %.2g esp., %.0f core-s (%s)" % (
            "chiusa" if g["esito"] == "NON_PERDE" else "aperta", g["wall"] / 60, g["esp"], g["cpu"], g["corsa"]))
        e1 = ("NON_PERDE, VALIDO" if ok(a) else "%s (%s)" % (a["esito"], a.get("motivo") or "-")) if a else "-"
        e2 = ("NON_PERDE, VALIDO" if ok(b) else "%s (%s)" % (b["esito"], b.get("motivo") or "-")) if b else ""
        print("| %d | %s | %s | %s | %.0f | %.0f | %.2g | %.0f | %.0f | %s | %s | %s | %s | %s |" % (
            i, n, pop(n), e1, a["wall_s"], a["core_s_occupati"], a["espansioni"], a["picco_rss"] / 1e9,
            a["dopo_squadra_s"] or 0, "%.0f" % (a["cert_byte"] / 1e6) if a["cert_byte"] else "-", e2,
            "%.0f" % b["wall_s"] if b else "", "%.2g" % b["espansioni"] if b else "", gs))

    g1 = [by[n][1] for n in coda if 1 in by.get(n, {})]
    c1 = [r for r in g1 if ok(r)]
    t1 = [r["wall_s"] for r in c1]
    print("\n## Giro 1\n")
    print("chiuse %d su %d; non chiuse: %s" % (len(c1), len(g1), ", ".join(
        "%s %s %.2g" % (r["nome"], r.get("motivo"), r["espansioni"]) for r in g1 if not ok(r))))
    print("tempi delle chiuse (s): mediana %.0f, quartili %.0f–%.0f, 90° %.0f, massimo %.0f" % (
        q(t1, .5), q(t1, .25), q(t1, .75), q(t1, .9), max(t1)))
    print("entro 1/5/10/20 min: %s su %d" % ([sum(t <= m * 60 for t in t1) for m in (1, 5, 10, 20)], len(g1)))
    g2 = [by[n][2] for n in coda if 2 in by.get(n, {})]
    print("\n## Giro 2\n\nchiuse %d su %d: %s; non chiuse %s" % (
        sum(map(ok, g2)), len(g2), ", ".join("%s %.0f s %.2g" % (r["nome"], r["wall_s"], r["espansioni"]) for r in g2 if ok(r)),
        ", ".join("%s %s %.2g" % (r["nome"], r.get("motivo"), r["espansioni"]) for r in g2 if not ok(r))))

    # work per exit (allocated core-seconds, all rounds) against the manager (CPU received)
    print("\n## Lavoro per uscita (core-s occupati, tutti i giri) contro il gestore (CPU ricevuta)\n")
    print("| gruppo | uscite | chiuse parallelo | lavoro parallelo: mediana / somma (core-s) | chiuse gestore | gestore: mediana / somma (core-s) | stesse uscite chiuse da entrambi: parallelo / gestore (somma) | peso dei due più cari (parallelo) |")
    print("|---|---:|---:|---|---:|---|---|---:|")
    for grp in ("C", "N", "P", "tutte"):
        ns = [n for n in coda if grp == "tutte" or pop(n) == grp]
        lav = {n: sum(r["core_s_occupati"] for r in by[n].values()) for n in ns}
        closed = [n for n in ns if ok(by[n].get(1)) or ok(by[n].get(2))]
        gn = [n for n in ns if n in ges]
        gcl = [n for n in gn if ges[n]["esito"] == "NON_PERDE"]
        both = [n for n in closed if n in gcl]
        top2 = sum(sorted(lav.values())[-2:]) / sum(lav.values())
        print("| %s | %d | %d | %.0f / %.0f | %d di %d | %s | %s | %.0f%% |" % (
            grp, len(ns), len(closed), statistics.median(lav.values()), sum(lav.values()), len(gcl), len(gn),
            "%.0f / %.0f" % (statistics.median(ges[n]["cpu"] for n in gn), sum(ges[n]["cpu"] for n in gn)) if gn else "-",
            "%.0f / %.0f su %d (rapporto %.1f)" % (sum(lav[n] for n in both), sum(ges[n]["cpu"] for n in both), len(both),
                                                  sum(ges[n]["cpu"] for n in both) / max(1, sum(lav[n] for n in both))) if both else "-",
            100 * top2))

    # campaign estimate for N (cost-optimal skeleton, Black): core-hours per hard exit from the N exits
    ns = [n for n in coda if pop(n) == "N"]
    lav = [sum(r["core_s_occupati"] for r in by[n].values()) for n in ns]
    rng = random.Random(3)
    bs = sorted(sum(rng.choice(lav) for _ in lav) / len(lav) for _ in range(5000))
    m = sum(lav) / len(lav)
    nchiuse = sum(1 for n in ns if ok(by[n].get(1)) or ok(by[n].get(2)))
    print("\n## Stima per le uscite dure del Nero (scheletro a costo minimo)\n")
    print("N: %d uscite, chiuse %d; lavoro medio per uscita %.0f core-s = %.2f core-ore (IC 95%% %.2f–%.2f), mediana %.2f" % (
        len(ns), nchiuse, m, m / 3600, bs[125] / 3600, bs[4874] / 3600, statistics.median(lav) / 3600))
    for N, lo, hi in ((1171, 857, 1603),):
        print("1171 uscite: %.0f core-ore (forchetta %.0f–%.0f) = %.0f ore-nodo da 28 core (%.0f–%.0f)" % (
            N * m / 3600, lo * bs[125] / 3600, hi * bs[4874] / 3600, N * m / 3600 / 28, lo * bs[125] / 3600 / 28,
            hi * bs[4874] / 3600 / 28))


if __name__ == "__main__":
    main()
