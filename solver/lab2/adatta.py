#!/usr/bin/env python3
"""Laboratory 2 (docs/worklog/LAB_2_LEARNED_ESTIMATES.md): fitting the learned initial estimates.

    adatta.py PACK [PACK ...] --modello OUT.txt [--termini base|ricchi] [--alfa A] [--lambda L]
              [--valuta] [--tau 3/8,1/2,...]

Offline, with numpy only. From the training rows of solved and unsolved jobs (banco.py --dump):

  * every expanded node whose fate is known at the end of its job (proved for X: table state
    DIM or archive NON_PERDE; refuted: CONF / INDIZIO / archive PERDE) is one example, with
    w = its `lavoro` (expansions spent below it over the whole job);
  * c_p is fitted on the proved nodes, target log2(w) - log2(pn of laboratory 1); c_d on the
    refuted ones, target log2(w) - log2(dn of laboratory 1); z (logit of "proved") on both;
    separately for OR nodes (X to move) and AND nodes; additive model (linear terms and
    tables indexed by one feature), ridge least squares and ridge logistic regression;
  * c_p, c_d are shifted so that the median node at most 10 pieces after the captures gets
    factor 1 (as the hand rule --lab-pezzi); the solver applies 2^(tau * c) to the numbers of
    laboratory 1 (search.hpp, Lab2Model).

Positions are split by root (a hash of the root FEN): one fifth of the roots is held out of
the fit and used for the diagnostics (--valuta): fit quality, and how the siblings would have
been ordered (the "ordering" table: in the groups where the search learned the fate of at
least one good and one bad child, is the child with the smallest number a good one, and how
much work went into bad children ranked before the first good one).
"""

import argparse
import collections
import math
import os
import sys
import zlib

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dati import F, NF, NOMI, baseline, esito_nodo, leggi_pacco, chiave  # noqa: E402

# (kind, feature, lo, hi): "lin" = weight * value; "tab" = table on the clamped value
TERMINI = {
    "pezzi": [("lin", "sopra_db", 0, 0)],
    "base": [("lin", "pezzi_q", 0, 0), ("lin", "sopra_db", 0, 0), ("tab", "qclass", -2, 2), ("tab", "mob", 1, 24),
             ("tab", "mob_altro", 0, 24), ("tab", "presa", 0, 1), ("tab", "presa_altro", 0, 1),
             ("tab", "dmen", -3, 3), ("tab", "dking", -3, 3), ("tab", "xk", 0, 4), ("tab", "yk", 0, 4)],
    "ricchi": [("lin", "pezzi_q", 0, 0), ("lin", "sopra_db", 0, 0), ("tab", "qclass", -2, 2), ("tab", "mob", 1, 24),
               ("tab", "mob_altro", 0, 24), ("tab", "presa", 0, 1), ("tab", "presa_altro", 0, 1),
               ("tab", "dmen", -3, 3), ("tab", "dking", -3, 3), ("tab", "xk", 0, 4), ("tab", "yk", 0, 4),
               ("lin", "xadv", 0, 0), ("lin", "yadv", 0, 0), ("tab", "tempo", -12, 12),
               ("tab", "xnear", 0, 4), ("tab", "ynear", 0, 4), ("tab", "xback", 0, 4), ("tab", "yback", 0, 4),
               ("tab", "xbloc", 0, 6), ("tab", "ybloc", 0, 6), ("tab", "xcentro", 0, 6), ("tab", "ycentro", 0, 6)],
    # no feature of the material balance or of the evaluation class: these predict whether a
    # node is proved, and fitted on the cost of the proved nodes only they undo the penalty
    # that laboratory 1 gives to the lost-looking positions (docs/LAB_2_LEARNED_ESTIMATES 7.1)
    "costo": [("lin", "pezzi_q", 0, 0), ("lin", "sopra_db", 0, 0), ("tab", "mob", 1, 24), ("tab", "mob_altro", 0, 24),
              ("tab", "presa", 0, 1), ("tab", "presa_altro", 0, 1), ("lin", "xadv", 0, 0), ("lin", "yadv", 0, 0),
              ("tab", "xnear", 0, 4), ("tab", "ynear", 0, 4), ("tab", "xback", 0, 4), ("tab", "yback", 0, 4),
              ("tab", "xbloc", 0, 6), ("tab", "ybloc", 0, 6), ("tab", "xcentro", 0, 6), ("tab", "ycentro", 0, 6)],
    # "costo" without the moves and captures of the other side (one move count less per new node)
    "leggeri": [("lin", "pezzi_q", 0, 0), ("lin", "sopra_db", 0, 0), ("tab", "mob", 1, 24),
                ("lin", "xadv", 0, 0), ("lin", "yadv", 0, 0), ("tab", "xnear", 0, 4), ("tab", "ynear", 0, 4),
                ("tab", "xback", 0, 4), ("tab", "yback", 0, 4), ("tab", "xbloc", 0, 6), ("tab", "ybloc", 0, 6),
                ("tab", "xcentro", 0, 6), ("tab", "ycentro", 0, 6)],
}
SIG_LO, SIG_HI = -160, 160  # z / 16 in [-10, 10] nats


def interni(ch):
    """1 for the children that are internal nodes (they get INIZ): expanded, or kept only in
    the archive; 0 for the terminal ones (database, no moves), which the search never chooses."""
    return (((ch["flags"] & 1) != 0) | ((ch["stato"] == 0) & ((ch["flags"] & 0xC0) != 0))).astype(np.int64)


def carica(paths):
    """Nodes (deduplicated per job) and sibling groups from the packs."""
    nodes = collections.defaultdict(list)
    groups = []  # (job, head row, children rows)
    jobs = []
    for p in paths:
        for jid, h, r in leggi_pacco(p):
            j = len(jobs)
            jobs.append(dict(id=jid, radice=h["radice"], esito=h["esito"], espansioni=int(h["espansioni"]),
                             obiettivo=h["obiettivo"], fold=zlib.crc32(h["radice"].encode()) % 5))
            e = esito_nodo(r)
            ok = ((r["flags"] & 1) != 0) & (e != 0) & (r["lavoro"] > 0)
            sel = r[ok]
            k = chiave(sel)
            _, first = np.unique(k, return_index=True)
            sel = sel[first]
            nodes["f"].append(sel["f"].astype(np.int32))
            nodes["w"].append(sel["lavoro"].astype(np.float64))
            nodes["e"].append(esito_nodo(sel))
            nodes["job"].append(np.full(len(sel), j, np.int32))
            # sibling groups
            heads = np.nonzero(r["tipo"] != 1)[0]
            bounds = list(heads) + [len(r)]
            for a, b in zip(bounds[:-1], bounds[1:]):
                groups.append((j, r[a], r[a + 1:b]))
    N = {k: np.concatenate(v) for k, v in nodes.items()}
    return jobs, N, groups


def design(f, termini):
    cols, names = [np.ones(len(f))], [("bias",)]
    for kind, name, lo, hi in termini:
        v = f[:, F[name]]
        if kind == "lin":
            cols.append(v.astype(np.float64))
            names.append(("lin", name))
        else:
            c = np.clip(v, lo, hi)
            for x in range(lo, hi + 1):
                cols.append((c == x).astype(np.float64))
                names.append(("tab", name, x))
    return np.stack(cols, axis=1), names


def ridge(M, y, alfa, wt=None):
    wt = np.ones(len(y)) if wt is None else wt
    A = (M * wt[:, None]).T @ M + alfa * wt.sum() * np.diag([0.0] + [1.0] * (M.shape[1] - 1))
    return np.linalg.solve(A, M.T @ (wt * y))


def logistica(M, t, alfa, iters=12, wt=None):
    """Ridge logistic regression; t may be a soft label in [0, 1]."""
    wt = np.ones(len(t)) if wt is None else wt
    b = np.zeros(M.shape[1])
    R = alfa * wt.sum() * np.diag([0.0] + [1.0] * (M.shape[1] - 1))
    for _ in range(iters):
        z = np.clip(M @ b, -30, 30)
        p = 1 / (1 + np.exp(-z))
        W = wt * (p * (1 - p) + 1e-6)
        g = M.T @ (wt * (t - p)) - R @ b
        H = (M * W[:, None]).T @ M + R
        b = b + np.linalg.solve(H, g)
    return b


def logcosti(f):
    p0, q0 = baseline(f)
    return np.log2(p0), np.log2(q0)


def adatta(N, jobs, termini, alfa, solo_fold=None):
    """Coefficients per (orn, output) on the closed nodes of the training folds. (The second
    iteration tried the open nodes as censored data, by EM: much worse on validation, removed;
    docs/worklog/LAB_2_LEARNED_ESTIMATES.md, S5.)"""
    fold = np.array([jb["fold"] for jb in jobs])[N["job"]]
    tr = fold != 0 if solo_fold is None else np.ones(len(fold), bool)
    f, w, e = N["f"], N["w"], N["e"]
    lp0, lq0 = logcosti(f)
    coef, info = {}, {}
    for orn in (0, 1):
        m = tr & (f[:, F["orn"]] == orn)
        M, names = design(f[m], termini)
        y = np.log2(w[m])
        pro, dis = e[m] == 1, e[m] == -1
        coef[orn, "p"] = ridge(M[pro], y[pro] - lp0[m][pro], alfa)
        coef[orn, "d"] = ridge(M[dis], y[dis] - lq0[m][dis], alfa)
        coef[orn, "z"] = logistica(M, pro.astype(np.float64), alfa)
        info[orn] = dict(n=int(m.sum()), pro=int(pro.sum()), dis=int(dis.sum()))
        coef["names"] = names
    # factor 1 at the median node within 10 pieces after the captures (as the hand rule)
    shift = {}
    for orn in (0, 1):
        m = tr & (f[:, F["orn"]] == orn) & (f[:, F["sopra_db"]] == 0)
        M, _ = design(f[m], termini)
        for o in ("p", "d"):
            shift[orn, o] = -float(np.median(M @ coef[orn, o])) if m.any() else 0.0
    return coef, shift, info


def coppie(groups, jobs, fold_ok):
    """Pairs (good, bad) of known siblings: OR nodes proved (out 'p', children are AND nodes)
    and AND nodes refuted (out 'd', children are OR nodes). Returns per out: features of the
    good and of the bad child of every pair, and the pair weight (each group counts 1)."""
    acc = {"p": ([], [], []), "d": ([], [], [])}
    for j, head, ch in groups:
        if not fold_ok(jobs[j]["fold"]) or len(ch) < 2:
            continue
        eh = esito_nodo(head[None])[0]
        orn = head["f"][F["orn"]] == 1
        ec = esito_nodo(ch) * interni(ch)  # only internal children get initial numbers
        if orn and eh == 1:
            out, good, bad = "p", ec == 1, ec == -1
        elif not orn and eh == -1:
            out, good, bad = "d", ec == -1, ec == 1
        else:
            continue
        gi, bi = np.nonzero(good)[0], np.nonzero(bad)[0]
        if not len(gi) or not len(bi):
            continue
        G, B = np.meshgrid(gi, bi, indexing="ij")
        fg, fb, wt = acc[out]
        f = ch["f"].astype(np.int32)
        fg.append(f[G.ravel()])
        fb.append(f[B.ravel()])
        wt.append(np.full(G.size, 1.0 / G.size))
    return {o: tuple(np.concatenate(x) if x else None for x in v) for o, v in acc.items()}


def adatta_rango(groups, jobs, termini, alfa, fold_ok):
    """c_p of AND nodes and c_d of OR nodes fitted on the order of siblings: logistic
    regression of "the good child has the smaller number" on the differences of the
    features, with the difference of log2 of the laboratory-1 numbers as a free covariate
    (its weight k gives the scale: c = w / k, in bits of the laboratory-1 numbers)."""
    res = {}
    for out, (fg, fb, wt) in coppie(groups, jobs, fold_ok).items():
        if fg is None:
            continue
        Mg, names = design(fg, termini)
        Mb, _ = design(fb, termini)
        lg = np.log2(baseline(fg)[0 if out == "p" else 1])
        lb = np.log2(baseline(fb)[0 if out == "p" else 1])
        D = np.column_stack([lb - lg, (Mb - Mg)[:, 1:]])  # bias cancels
        X = np.vstack([D, -D])
        t = np.concatenate([np.ones(len(D)), np.zeros(len(D))])
        w = np.concatenate([wt, wt])
        b = np.zeros(X.shape[1])
        R = alfa * w.sum() * np.diag([0.0] + [1.0] * (X.shape[1] - 1))
        for _ in range(15):
            z = np.clip(X @ b, -30, 30)
            p = 1 / (1 + np.exp(-z))
            W = w * (p * (1 - p) + 1e-9)
            g = X.T @ (w * (t - p)) - R @ b
            H = (X * W[:, None]).T @ X + R
            b = b + np.linalg.solve(H, g)
        k = b[0]
        res[out] = (np.concatenate([[0.0], b[1:] / k]), k, len(D))
    return res


def predici(coef, shift, termini, f, lam=0.0):
    """log2 factors (float) of pn and dn, before tau, for feature rows f."""
    sp, sd = np.zeros(len(f)), np.zeros(len(f))
    for orn in (0, 1):
        m = f[:, F["orn"]] == orn
        if not m.any():
            continue
        M, _ = design(f[m], termini)
        sp[m] = M @ coef[orn, "p"] + shift[orn, "p"]
        sd[m] = M @ coef[orn, "d"] + shift[orn, "d"]
        if lam:
            z = M @ coef[orn, "z"]
            sp[m] += lam * -np.log2(1 / (1 + np.exp(-z)))
            sd[m] += lam * -np.log2(1 / (1 + np.exp(z)))
    return sp, sd


def scrivi_modello(path, coef, shift, termini, lam, descr, uscite="pd"):
    S = 256
    out = ["LAB2-MODELLO 1", "# " + descr, "nf %d" % NF, "lambda %d" % round(16 * lam)]
    sig = [round(S * -math.log2(1 / (1 + math.exp(-k / 16)))) for k in range(SIG_LO, SIG_HI + 1)]
    out.append("sigmoide %d %d %s" % (SIG_LO, SIG_HI, " ".join(map(str, sig))))
    for orn in (0, 1):
        for o in ("p", "d", "z"):
            c = coef[orn, o]
            names = coef["names"]
            if o != "z" and o not in uscite:  # this output not used: factor 1
                c = np.zeros_like(c)
            b = c[0] + (shift[orn, o] if o != "z" and o in uscite else 0.0)
            # tables: put each table's mean into the bias (smaller integers, same function)
            i = 1
            lines = []
            for kind, name, lo, hi in termini:
                if kind == "lin":
                    lines.append("lineare %d %s %d %d" % (orn, o, F[name], round(S * c[i])))
                    i += 1
                else:
                    t = c[i:i + hi - lo + 1]
                    i += hi - lo + 1
                    mu = float(np.mean(t))
                    b += mu
                    lines.append("tabella %d %s %d %d %d %s" % (orn, o, F[name], lo, hi,
                                                              " ".join(str(round(S * (x - mu))) for x in t)))
            assert i == len(names)
            out.append("bias %d %s %d" % (orn, o, round(S * b)))
            out += lines
    out.append("fine")
    open(path, "w").write("\n".join(out) + "\n")


# ------------------------------------------------------------------ diagnostics
def ordinamento(groups, jobs, numeri, only_fold=0):
    """The ordering table. numeri(f) -> (pn, dn) arrays for the feature rows f."""
    res = collections.defaultdict(lambda: [0, 0, 0.0, 0.0, 0])  # kind -> [groups, first good, wasted, total, ties]
    perjob = collections.defaultdict(lambda: [0, 0])
    for j, head, ch in groups:
        if only_fold is not None and jobs[j]["fold"] != only_fold:
            continue
        eh = esito_nodo(head[None])[0]
        orn = head["f"][F["orn"]] == 1
        if len(ch) < 2 or eh == 0:
            continue
        ec = esito_nodo(ch) * interni(ch)  # only internal children get initial numbers
        if orn and eh == 1:
            good, bad, kind = ec == 1, ec == -1, "OR dimostrato"
        elif not orn and eh == -1:
            good, bad, kind = ec == -1, ec == 1, "AND confutato"
        else:
            continue
        if not good.any() or not bad.any():
            continue
        known = good | bad
        p, d = numeri(ch["f"].astype(np.int32))
        v = (p if orn else d)[known]
        g = good[known]
        lav = ch["lavoro"][known].astype(np.float64)
        order = np.argsort(v, kind="stable")  # the solver takes the first smallest in key order
        first_good = int(np.argmax(g[order]))
        r = res[kind]
        r[0] += 1
        r[1] += bool(g[order[0]])
        r[2] += float(lav[order[:first_good]].sum())
        r[3] += float(lav.sum())
        r[4] += int((v == v[order[0]]).sum() > 1)
        perjob[j][0] += 1
        perjob[j][1] += bool(g[order[0]])
    return res, perjob


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pacchi", nargs="+")
    ap.add_argument("--modello")
    ap.add_argument("--termini", default="ricchi")
    ap.add_argument("--alfa", type=float, default=1e-4)
    ap.add_argument("--lambda", dest="lam", type=float, default=0.0)
    ap.add_argument("--valuta", action="store_true")
    ap.add_argument("--tau", default="1/4,3/8,1/2,3/4,1")
    ap.add_argument("--tutti", action="store_true", help="fit on every fold (the final model)")
    ap.add_argument("--uscite", default="pd", help="outputs written (the others give factor 1)")
    ap.add_argument("--rango", action="store_true",
                    help="c_p of AND nodes and c_d of OR nodes from the order of siblings (adatta_rango)")
    a = ap.parse_args()
    jobs, N, groups = carica(a.pacchi)
    termini = TERMINI[a.termini]
    print("lavori %d, nodi con esito noto %d (dimostrati %d, confutati %d), gruppi %d" % (
        len(jobs), len(N["w"]), int((N["e"] == 1).sum()), int((N["e"] == -1).sum()), len(groups)))
    coef, shift, info = adatta(N, jobs, termini, a.alfa, solo_fold=None if not a.tutti else "all")
    print("esempi per tipo di nodo:", info)
    if a.rango:
        rr = adatta_rango(groups, jobs, termini, a.alfa, (lambda fo: True) if a.tutti else (lambda fo: fo != 0))
        for out, (c, k, n) in rr.items():
            orn = 0 if out == "p" else 1
            coef[orn, out] = c
            print("ordine dei fratelli, c_%s dei nodi %s: %d coppie, peso dei numeri del laboratorio 1 %.3f" % (
                out, "AND" if orn == 0 else "OR", n, k))
        for orn, out in ((0, "p"), (1, "d")):  # median at most 10 pieces after the captures: factor 1
            fold = np.array([jb["fold"] for jb in jobs])[N["job"]]
            m = (N["f"][:, F["orn"]] == orn) & (N["f"][:, F["sopra_db"]] == 0) & ((fold != 0) | a.tutti)
            M, _ = design(N["f"][m], termini)
            shift[orn, out] = -float(np.median(M @ coef[orn, out]))
    if a.modello:
        scrivi_modello(a.modello, coef, shift, termini, a.lam,
                       "termini %s alfa %g lambda %g, %d lavori, %s" % (a.termini, a.alfa, a.lam, len(jobs),
                                                                     "tutte le radici" if a.tutti else "4/5 delle radici"), a.uscite)
        print("modello scritto:", a.modello)
    if not a.valuta:
        return
    # fit quality on the held-out roots
    fold = np.array([jb["fold"] for jb in jobs])[N["job"]]
    te = fold == 0
    f, w, e = N["f"][te], np.log2(N["w"][te]), N["e"][te]
    lp0, lq0 = logcosti(f)
    sp, sd = predici(coef, shift, termini, f)
    for orn in (0, 1):
        for o, sel, base, pred in (("p", e == 1, lp0, sp), ("d", e == -1, lq0, sd)):
            m = sel & (f[:, F["orn"]] == orn)
            y = w[m] - base[m]
            if m.sum() < 10:
                continue
            r2 = 1 - np.var(y - pred[m]) / np.var(y)
            rp = 1 - np.var(y - np.maximum(0, f[m][:, F["sopra_db"]]) * np.log2(1.5)) / np.var(y)
            print("nodi %s, c_%s: n %d, R2 tenuti da parte %.3f (regola dei pezzi %.3f), pendenza per pezzo %.2f bit" % (
                "OR" if orn else "AND", o, m.sum(), r2, rp,
                np.polyfit(f[m][:, F["pezzi_q"]], y, 1)[0]))
    # orderings
    def var_base(ff):
        return baseline(ff)

    def var_pezzi(ff):
        p0, q0 = baseline(ff)
        k = 1.5 ** np.maximum(0, ff[:, F["sopra_db"]])
        return p0 * k, q0 * k

    def var_model(tau, lam):
        def g(ff):
            p0, q0 = baseline(ff)
            sp, sd = predici(coef, shift, termini, ff, lam)
            return p0 * 2 ** (tau * sp), q0 * 2 ** (tau * sd)
        return g

    variants = [("laboratorio 1", var_base), ("regola dei pezzi 3/2", var_pezzi)]
    for t in a.tau.split(","):
        x, y = t.split("/") if "/" in t else (t, "1")
        for lam in sorted({0.0, a.lam}):
            variants.append(("modello tau %s lambda %g" % (t, lam), var_model(int(x) / int(y), lam)))
    print("| variante | gruppi OR dimostrati | primo figlio buono | lavoro sui cattivi prima del primo buono | "
          "gruppi AND confutati | primo figlio buono | lavoro sui cattivi prima del primo buono |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for name, fn in variants:
        res, _ = ordinamento(groups, jobs, fn)
        a1, b1 = res["OR dimostrato"], res["AND confutato"]
        print("| %s | %d | %.1f%% | %.1f%% | %d | %.1f%% | %.1f%% |" % (
            name, a1[0], 100 * a1[1] / max(1, a1[0]), 100 * a1[2] / max(1, a1[3]),
            b1[0], 100 * b1[1] / max(1, b1[0]), 100 * b1[2] / max(1, b1[3])))


if __name__ == "__main__":
    main()
