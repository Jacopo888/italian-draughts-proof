#!/usr/bin/env python3
"""Reference fixed-point oracle of docs/CERTIFICATI.md section 6.

    python3 ref/oracolo.py <grafo>
    python3 ref/oracolo.py <grafo> --certificato <NON_PERDE|PERDE> <W|B> <radice>

Deliberately obvious.  For a goal G_X (Y = opponent of X) and a set Z:

    F(Z) = {q : tratto X and succ(q) meets Z} | {q : tratto Y and succ(q) <= Z}
    H(Z) = {q : tratto X and succ(q) <= Z}    | {q : tratto Y and succ(q) meets Z}

NP_X = greatest fixed point of F, PE_X = least fixed point of H (with ranks).
With database leaves (6.5) F_c, H_c add the nodes that are valid supporting
leaves; NPc_X, PEc_X are the sets of nodes that admit a certificate.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from grafo import GrafoMalformato, leggi_grafo  # noqa: E402


def altro(x):
    return "B" if x == "W" else "W"


# ---- 1.4 labels -----------------------------------------------------------

def non_perde(tratto, v, x):
    return (tratto == x and v in ("V", "P")) or (tratto != x and v in ("P", "S"))


def perde(tratto, v, x):
    return (tratto == x and v == "S") or (tratto != x and v == "V")


def foglia_np(g, q, x):
    """6.5: succ(q) not empty, foglia(q) = FOGLIA(v, .) and non_perde_X(q)."""
    d = g.db.get(q)
    return bool(g.succ[q]) and isinstance(d, tuple) and non_perde(g.tratto[q], d[0], x)


def foglia_pe(g, q, x):
    """6.5: succ(q) not empty, foglia(q) = FOGLIA(v, yes) and perde_X(q)."""
    d = g.db.get(q)
    return bool(g.succ[q]) and isinstance(d, tuple) and d[1] and perde(g.tratto[q], d[0], x)


# ---- 6.1 operators ----------------------------------------------------------

def F(g, x, Z, foglie=False):
    out = set()
    for q in g.ordine:
        s = g.succ[q]
        if g.tratto[q] == x:
            ok = any(t in Z for t in s)
        else:
            ok = all(t in Z for t in s)
        if ok or (foglie and foglia_np(g, q, x)):
            out.add(q)
    return out


def H(g, x, Z, foglie=False):
    out = set()
    for q in g.ordine:
        s = g.succ[q]
        if g.tratto[q] == x:
            ok = all(t in Z for t in s)
        else:
            ok = any(t in Z for t in s)
        if ok or (foglie and foglia_pe(g, q, x)):
            out.add(q)
    return out


# ---- 6.2 greatest fixed point, 6.3 least fixed point with ranks -----------

def massimo_punto_fisso(g, x, foglie=False):
    Z = set(g.ordine)
    while True:
        Z2 = Z & F(g, x, Z, foglie)        # remove every q not in F(Z)
        if Z2 == Z:
            return Z
        Z = Z2


def minimo_punto_fisso(g, x, foglie=False):
    """Return (Z, rank) where rank[q] is the stage at which q entered Z."""
    Z, rango, k = set(), {}, 0
    while True:
        N = H(g, x, Z, foglie) - Z
        if not N:
            return Z, rango
        for q in N:
            rango[q] = k
        Z |= N
        k += 1


def np_set(g, x):
    return massimo_punto_fisso(g, x, False)


def pe_set(g, x):
    return minimo_punto_fisso(g, x, False)


def npc_set(g, x):
    return massimo_punto_fisso(g, x, True)


def pec_set(g, x):
    return minimo_punto_fisso(g, x, True)


# ---- 6.4 duality -----------------------------------------------------------

def controlla_dualita(g):
    """Every node is exactly one of NP_X, PE_X, for both goals; and the two
    'wins' are disjoint.  Raise AssertionError otherwise."""
    tutti = set(g.ordine)
    for x in ("W", "B"):
        np_ = np_set(g, x)
        pe_, _ = pe_set(g, x)
        assert np_ & pe_ == set(), "NP and PE overlap for G_%s: %r" % (x, np_ & pe_)
        assert np_ | pe_ == tutti, "NP and PE do not cover G_%s: %r" % (x, tutti - (np_ | pe_))
    assert pe_set(g, "W")[0] & pe_set(g, "B")[0] == set()


def valori_veri(g):
    """id -> (value VW|VB|P, state of G_W, state of G_B) with NP|PE (6.4)."""
    npw, npb = np_set(g, "W"), np_set(g, "B")
    pew, peb = pe_set(g, "W")[0], pe_set(g, "B")[0]
    out = {}
    for q in g.ordine:
        if q in peb:
            v = "VW"
        elif q in pew:
            v = "VB"
        else:
            assert q in npw and q in npb
            v = "P"
        out[q] = (v, "NP" if q in npw else "PE", "NP" if q in npb else "PE")
    return out


def valori_certificabili(g):
    """id -> (state of G_W, state of G_B) with NP | PE | IG | NP+PE (6.5, 6.6)."""
    res = {}
    sets = {x: (npc_set(g, x), pec_set(g, x)[0]) for x in ("W", "B")}
    for q in g.ordine:
        row = []
        for x in ("W", "B"):
            n, p = q in sets[x][0], q in sets[x][1]
            row.append("NP+PE" if n and p else "NP" if n else "PE" if p else "IG")
        res[q] = tuple(row)
    return res


def stampa(g):
    lines = []
    vv = valori_veri(g)
    for q in g.ordine:
        lines.append("%s %s %s" % (q, vv[q][1], vv[q][2]))
    lines.append(".")
    vc = valori_certificabili(g)
    for q in g.ordine:
        lines.append("%s %s %s" % (q, vc[q][0], vc[q][1]))
    lines.append(".")
    return lines


# ---- certificates built as in 6.2 / 6.3 -----------------------------------

def certificato(g, tipo, x, radice, nome="oracolo"):
    """Text certificate for (tipo, x, radice) built from the certifiable sets,
    with only the nodes reachable from the root along the strategy; None if
    the root is not in the set."""
    if tipo == "NON_PERDE":
        Z = npc_set(g, x)
        if radice not in Z:
            return None
        rec = {}
        for q in Z:
            s = g.succ[q]
            if g.tratto[q] == x:
                inside = [t for t in s if t in Z]
                rec[q] = ("scelta", inside[0]) if inside else ("foglia", None)
            else:
                rec[q] = ("tutte", None) if all(t in Z for t in s) else ("foglia", None)
        rango = None
    else:
        Z, rango = pec_set(g, x)
        if radice not in Z:
            return None
        rec = {}
        for q in Z:
            s, k = g.succ[q], rango[q]
            if g.tratto[q] == x and all(t in Z and rango[t] < k for t in s):
                rec[q] = ("tutte", None)
            elif g.tratto[q] != x and any(t in Z and rango[t] < k for t in s):
                rec[q] = ("scelta", [t for t in s if t in Z and rango[t] < k][0])
            else:
                rec[q] = ("foglia", None)
    # Nodes reachable from the root following the strategy.
    order, seen, stack = [], {radice}, [radice]
    while stack:
        q = stack.pop(0)
        order.append(q)
        gen, w = rec[q]
        nxt = [w] if gen == "scelta" else list(g.succ[q]) if gen == "tutte" else []
        for t in nxt:
            if t not in seen:
                seen.add(t)
                stack.append(t)
    uses_db = any(rec[q][0] == "foglia" and g.succ[q] for q in order)
    out = ["CERTIFICATO 1", "nome " + nome, "istanza astratta", "tipo " + tipo,
           "obiettivo " + x, "radice " + radice,
           "database " + ("grafo" if uses_db else "nessuno")]
    for q in order:
        gen, w = rec[q]
        line = gen + " " + q + ((" " + w) if w else "")
        if rango is not None:
            line += " rango %d" % rango[q]
        out.append(line)
    out.append("fine")
    return "\n".join(out) + "\n"


def main(argv):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(newline="\n")
    if len(argv) not in (1, 5) or (len(argv) == 5 and argv[1] != "--certificato"):
        sys.stderr.write(__doc__)
        return 2
    try:
        with open(argv[0], "rb") as f:
            g = leggi_grafo(f.read())
    except OSError as e:
        sys.stderr.write("errore: %s\n" % e)
        return 2
    except GrafoMalformato as e:
        sys.stderr.write("E_GRAFO_MALFORMATO %s\n" % e)
        return 2
    if len(argv) == 1:
        for line in stampa(g):
            sys.stdout.write(line + "\n")
        return 0
    tipo, x, radice = argv[2], argv[3], argv[4]
    if tipo not in ("NON_PERDE", "PERDE") or x not in ("W", "B") or radice not in g.tratto:
        sys.stderr.write("errore: bad request\n")
        return 2
    text = certificato(g, tipo, x, radice)
    sys.stdout.write(text if text is not None else "NESSUNO\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
