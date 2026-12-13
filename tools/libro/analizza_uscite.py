#!/usr/bin/env python3
"""docs/worklog/BOOK_EXITS.md: tables of the single-job measurement on the exits of the book's
proof skeleton (A = opponent reply outside the book, B = X without a book move) and on the
in-book controls (C), per goal x piece-count stratum.

    python3 -I -B tools/libro/analizza_uscite.py --risultati J1.json [J2.json ...] \
        --popolazione _libro_carico/uscite.tsv --strati _libro_carico/campione.txt.strati.tsv

Unresolved jobs are censored at the budget: they count as "more than the budget" in every
order statistic (a quantile that falls among them is printed as "> budget").  Intervals are
percentile bootstraps (2000 resamples, fixed seed) inside each stratum.
Untrusted analysis tool, standard library only.
"""

import argparse
import json
import math
import os
import random
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from libro import COLONNE_USCITE, strato  # noqa: E402

INF = float("inf")
RISOLTO = ("NON_PERDE", "PERDE", "PERDE_INDIZIO")
ORDINE = ["11-14", "15-16", "17-18", "19-20", "21-22", "23-24"]


def leggi(a):
    pop = {}
    for riga in open(a.popolazione):
        if riga.startswith("#") or riga.startswith("goal\t"):
            continue
        d = dict(zip(COLONNE_USCITE, riga.rstrip("\n").split("\t")))
        pop[(d["goal"], d["fen"], d["tipo"])] = d
    strati = {}
    for riga in open(a.strati):
        t = riga.split()
        if t[0] == "goal":
            continue
        strati[(t[0], t[1], t[2])] = dict(posizioni=int(t[3]), archi=int(t[4]), campione=int(t[5]))
    righe = {}
    for p in a.risultati:
        for r in json.load(open(p))["rows"]:
            righe[r["job"]] = r          # a job rerun later replaces the earlier row
    out = []
    for r in righe.values():
        tipo = r["job"][0]
        d = pop[(r["goal"], r["fen"], tipo)]
        st = r["stats"] or {}
        esp = int(st.get("espansioni", 0))
        es = r["esito"]
        ok = es in RISOLTO and "error" not in r
        if es == "NON_PERDE" and not (r["verify"] or {}).get("ok"):
            ok = False
        out.append(dict(job=r["job"], goal=r["goal"], tipo=tipo, strato=strato(int(d["pezzi"])), esito=es,
                        risolto=ok, valido=es == "NON_PERDE" and (r["verify"] or {}).get("ok", False),
                        errore="error" in r, esp=esp, costo=esp if ok else INF, cpu=r["cpu"], wall=r["wall"], d=d))
    return out, strati


def quantile(xs, q):
    xs = sorted(xs)
    if not xs:
        return None
    k = q * (len(xs) - 1)
    i, f = int(math.floor(k)), k - math.floor(k)
    if i + 1 >= len(xs) or f == 0:
        return xs[i]
    if xs[i + 1] == INF:
        return INF
    return xs[i] * (1 - f) + xs[i + 1] * f


def fmt(x, budget):
    if x is None:
        return "-"
    if x == INF:
        return "> %.0e" % budget
    if x >= 1e5:
        return "%.1e" % x
    return "%d" % x


def boot(xs, f, n=2000, seme=7):
    rng = random.Random(seme)
    v = []
    for _ in range(n):
        s = [rng.choice(xs) for _ in xs]
        v.append(f(s))
    v.sort()
    return v[int(0.025 * n)], v[int(0.975 * n) - 1]


def p_meno(a, b):
    """P(a random exit costs less than a random control), ties (both censored) count 1/2."""
    if not a or not b:
        return None
    s = 0.0
    for x in a:
        for y in b:
            s += 1.0 if x < y else 0.5 if x == y else 0.0
    return s / (len(a) * len(b))


def wilson(k, n, z=1.96):
    if n == 0:
        return (0, 0)
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, c - h), min(1.0, c + h)


def spearman(xs, ys):
    def rank(v):
        o = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(o):
            j = i
            while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]:
                j += 1
            for k in range(i, j + 1):
                r[o[k]] = (i + j) / 2.0
            i = j + 1
        return r
    if len(xs) < 5:
        return None
    rx, ry = rank(xs), rank(ys)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    sxy = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    sx = math.sqrt(sum((a - mx) ** 2 for a in rx))
    sy = math.sqrt(sum((b - my) ** 2 for b in ry))
    return sxy / (sx * sy) if sx and sy else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--risultati", nargs="+", required=True)
    ap.add_argument("--popolazione", required=True)
    ap.add_argument("--strati", required=True)
    ap.add_argument("--budget", type=float, default=1e8)
    ap.add_argument("--nodo-core", type=int, default=28)
    ap.add_argument("--non-risolti", help="write the unresolved jobs (id goal tipo strato fen) here")
    ap.add_argument("--bersagli-gestore", help="write the manager targets (minipilota list) here")
    ap.add_argument("--per-tipo", type=int, default=6)
    ap.add_argument("--seme", type=int, default=20261116)
    a = ap.parse_args()
    rs, strati = leggi(a)
    B = a.budget
    g = defaultdict(list)
    for r in rs:
        g[(r["goal"], r["strato"], r["tipo"])].append(r)
    bad = [r for r in rs if r["errore"] or (r["esito"] == "NON_PERDE" and not r["valido"])]
    print("lavori %d; errori o certificati non VALIDO %d; NON_PERDE VALIDO %d; PERDE_INDIZIO %d" % (
        len(rs), len(bad), sum(r["valido"] for r in rs), sum(r["esito"] == "PERDE_INDIZIO" for r in rs)))
    us = sorted(1e6 * r["cpu"] / r["esp"] for r in rs if r["esp"] >= 10 ** 6)
    usm = us[len(us) // 2] if us else 2.0
    print("µs CPU per espansione (lavori >= 10^6, %d): mediana %.2f, quartili %.2f-%.2f" % (
        len(us), usm, quantile(us, .25) or 0, quantile(us, .75) or 0))

    print("\n## Per strato\n")
    print("| obiettivo | pezzi | tipo | popolazione (posizioni / archi) | campione | NON_PERDE | PERDE_IND. | non risolti | "
          "risolti (IC 95%) | esp. dei risolti: q1 / mediana / q3 | mediana su tutti (IC 95%) | CPU s mediana |")
    print("|---|---|---|---|---:|---:|---:|---:|---|---|---|---:|")
    for x in "WB":
        for st in ORDINE:
            for t in "ABC":
                v = g.get((x, st, t), [])
                p = strati.get((x, st, t))
                if not v:
                    continue
                ris = [r["esp"] for r in v if r["risolto"]]
                c = [r["costo"] for r in v]
                lo, hi = wilson(len(ris), len(v))
                med = quantile(c, .5)
                bi = boot(c, lambda s: quantile(s, .5)) if len(c) >= 5 else (None, None)
                print("| %s | %s | %s | %s | %d | %d | %d | %d | %d%% (%d–%d%%) | %s / %s / %s | %s (%s – %s) | %.0f |" % (
                    x, st, t, "%d / %d" % (p["posizioni"], p["archi"]) if p else "?", len(v),
                    sum(r["valido"] for r in v), sum(r["esito"] == "PERDE_INDIZIO" for r in v),
                    sum(not r["risolto"] for r in v), round(100 * len(ris) / len(v)), round(100 * lo), round(100 * hi),
                    fmt(quantile(ris, .25), B), fmt(quantile(ris, .5), B), fmt(quantile(ris, .75), B),
                    fmt(med, B), fmt(bi[0], B), fmt(bi[1], B), quantile([r["cpu"] for r in v], .5)))

    print("\n## Uscita contro controllo (stesso obiettivo e strato)\n")
    print("| obiettivo | pezzi | tipo | n uscite / n controlli | P(uscita più economica) (IC 95%) | "
          "rapporto delle mediane controllo/uscita (IC 95%) |")
    print("|---|---|---|---|---|---|")
    for x in "WB":
        for st in ORDINE:
            cc = [r["costo"] for r in g.get((x, st, "C"), [])]
            for t in "AB":
                ee = [r["costo"] for r in g.get((x, st, t), [])]
                if not ee or not cc:
                    continue
                pm = p_meno(ee, cc)
                rng = random.Random(11)
                ps, rr = [], []
                for _ in range(1000):
                    e2 = [rng.choice(ee) for _ in ee]
                    c2 = [rng.choice(cc) for _ in cc]
                    ps.append(p_meno(e2, c2))
                    me, mc = quantile(e2, .5), quantile(c2, .5)
                    rr.append(INF if me != INF and mc == INF else (mc / me if me != INF else float("nan")))
                ps.sort()
                me, mc = quantile(ee, .5), quantile(cc, .5)
                r0 = "%.1f" % (mc / me) if me != INF and mc != INF else ("> %.0f" % (B / me) if me != INF else "?")
                rv = sorted(z for z in rr if z == z)
                ric = "%s – %s" % tuple(("inf" if z == INF else "%.1f" % z) for z in (rv[int(.025 * len(rv))], rv[int(.975 * len(rv)) - 1])) if len(rv) > 900 else "non definito"
                print("| %s | %s | %s | %d / %d | %.2f (%.2f – %.2f) | %s (%s) |" % (
                    x, st, t, len(ee), len(cc), pm, ps[25], ps[974], r0, ric))

    print("\n## Che cosa predice il costo delle uscite A (Spearman, non risolti = ultimi a pari merito)\n")
    print("| obiettivo | pezzi | n | punteggio del genitore visto da X | materiale di X | X deve prendere | mosse di X | risposta era una presa |")
    print("|---|---|---:|---:|---:|---:|---:|---:|")
    for x in "WB":
        for st in ORDINE + ["tutti"]:
            v = [r for r in rs if r["goal"] == x and r["tipo"] == "A" and (st == "tutti" or r["strato"] == st)]
            if len(v) < 5:
                continue
            c = [r["costo"] for r in v]
            segno = 1 if x == "B" else -1
            feats = [[segno * int(r["d"]["val_padre"]) for r in v], [int(r["d"]["materiale_x"]) + 2 * int(r["d"]["dame_x"]) for r in v],
                     [int(r["d"]["presa_x"]) for r in v], [int(r["d"]["mosse_x"]) for r in v], [int(r["d"]["presa_risposta"]) for r in v]]
            cells = []
            for f in feats:
                s = spearman(f, c)
                cells.append("-" if s is None else "%+.2f" % s)
            print("| %s | %s | %d | %s |" % (x, st, len(v), " | ".join(cells)))

    print("\n## PERDE_INDIZIO: lo scheletro sbagliato\n")
    for r in sorted(rs, key=lambda r: r["job"]):
        if r["esito"] == "PERDE_INDIZIO":
            d = r["d"]
            print("- %s: %s, punteggio del genitore %s, mossa %s, materiale di X %s, esp %d" % (
                r["job"], d["fen"], d["val_padre"], d["mossa"], d["materiale_x"], r["esp"]))

    print("\n## Estrapolazione allo scheletro intero (uscite A + B, posizioni distinte)\n")
    print("Media per posizione con i non risolti contati al budget (limite inferiore se ce ne sono); "
          "ore-nodo = espansioni x %.2f µs / %d core.\n" % (usm, a.nodo_core))
    print("Seconda tabella: la parte risolta (posizioni stimate risolte in un lavoro singolo e il loro "
          "costo) e la parte aperta (posizioni stimate oltre 10^8, costo ignoto).\n")
    h = lambda e: e * usm * 1e-6 / a.nodo_core / 3600
    print("| obiettivo | pezzi | tipo | posizioni | risolte nel lavoro singolo (IC 95%) | espansioni della parte risolta (IC 95%) | ore-nodo | posizioni oltre 10^8 (IC 95%) |")
    print("|---|---|---|---:|---|---|---|---|")
    for x in "WB":
        sr = [0.0, 0.0, 0.0]
        sa = [0.0, 0.0, 0.0]
        for st in ORDINE:
            for t in "AB":
                p = strati.get((x, st, t))
                v = g.get((x, st, t), [])
                if not p or not v:
                    continue
                N = p["posizioni"]
                c = [r["esp"] if r["risolto"] else 0 for r in v]
                m = sum(c) / len(c)
                lo, hi = boot(c, lambda s: sum(s) / len(s))
                k = sum(r["risolto"] for r in v)
                wl, wh = wilson(len(v) - k, len(v))
                fa = (len(v) - k) / len(v)
                for i, z in enumerate((m, lo, hi)):
                    sr[i] += N * z
                for i, z in enumerate((fa, wl, wh)):
                    sa[i] += N * z
                print("| %s | %s | %s | %d | %d/%d | %.1e (%.1e – %.1e) | %.2g (%.2g – %.2g) | %d (%d – %d) |" % (
                    x, st, t, N, k, len(v), N * m, N * lo, N * hi, h(N * m), h(N * lo), h(N * hi),
                    round(N * fa), round(N * wl), round(N * wh)))
        print("| %s | tutti | | | | %.1e (%.1e – %.1e) | %.2g (%.2g – %.2g) | %d (%d – %d) |" % (
            x, sr[0], sr[1], sr[2], h(sr[0]), h(sr[1]), h(sr[2]), round(sa[0]), round(sa[1]), round(sa[2])))
    print()
    print("| obiettivo | pezzi | tipo | posizioni | risolti | media (IC 95%) espansioni per posizione | totale espansioni | ore-nodo | |")
    print("|---|---|---|---:|---|---|---|---|---|")
    for x in "WB":
        tot_lo = tot_hi = tot = 0.0
        aperto = False
        for st in ["db"] + ORDINE:
            for t in "AB":
                p = strati.get((x, st, t))
                if not p:
                    continue
                N = p["posizioni"]
                if st == "db":
                    print("| %s | ≤ 10 | %s | %d | database | 0 | 0 | 0 | |" % (x, t, N))
                    continue
                v = g.get((x, st, t), [])
                if not v:
                    print("| %s | %s | %s | %d | non misurato | ? | ? | ? | ignoto |" % (x, st, t, N))
                    aperto = True
                    continue
                c = [min(r["esp"], B) if r["risolto"] else B for r in v]
                m = sum(c) / len(c)
                lo, hi = boot(c, lambda s: sum(s) / len(s))
                tutti = all(r["risolto"] for r in v)
                nota = "" if tutti else "almeno; ignoto sopra"
                aperto |= not tutti
                tot_lo += N * lo
                tot_hi += N * hi
                tot += N * m
                print("| %s | %s | %s | %d | %d/%d | %s%.1e (%.1e – %.1e) | %s%.1e | %s%.2g (%.2g – %.2g) | %s |" % (
                    x, st, t, N, sum(r["risolto"] for r in v), len(v), "≥ " if not tutti else "", m, lo, hi,
                    "≥ " if not tutti else "", N * m, "≥ " if not tutti else "", h(N * m), h(N * lo), h(N * hi), nota))
        q = "≥ " if aperto else ""
        print("| %s | tutti | | | | | %s%.1e (%.1e – %.1e) | %s%.2g (%.2g – %.2g) | %s |" % (
            x, q, tot, tot_lo, tot_hi, q, h(tot), h(tot_lo), h(tot_hi), "limite inferiore: ignoto sopra" if aperto else ""))
    if a.bersagli_gestore:
        # targets for the manager: per goal, a.per_tipo unresolved A exits and as many unresolved
        # controls C, from the strata 19-20 and 21-22, alternating strata, fixed seed
        rng = random.Random(a.seme)
        out = []
        for x in "WB":
            for t in "AC":
                pool = {st: sorted((r for r in rs if r["goal"] == x and r["tipo"] == t and r["strato"] == st
                                    and not r["risolto"]), key=lambda r: r["job"]) for st in ("19-20", "21-22")}
                for st in pool:
                    rng.shuffle(pool[st])
                scelti = []
                while len(scelti) < a.per_tipo and any(pool.values()):
                    for st in ("21-22", "19-20"):
                        if pool[st] and len(scelti) < a.per_tipo:
                            scelti.append(pool[st].pop())
                for r in scelti:
                    out.append("%s %s %s raccomandata 1000000 2 2 11" % (r["job"], r["d"]["fen"], x))
        with open(a.bersagli_gestore, "w") as f:
            f.write("\n".join(out) + "\n")
    if a.non_risolti:
        with open(a.non_risolti, "w") as f:
            for r in sorted(rs, key=lambda r: r["job"]):
                if not r["risolto"]:
                    f.write("%s %s %s %s %s\n" % (r["job"], r["goal"], r["tipo"], r["strato"], r["d"]["fen"]))


if __name__ == "__main__":
    main()
