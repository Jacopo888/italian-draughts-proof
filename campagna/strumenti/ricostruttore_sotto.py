#!/usr/bin/env python3
"""docs/CAMPAIGN.md 19: the book reconstructor for a campaign whose skeleton is the SUB-skeleton
rooted at a node P of the full skeleton (the fallback-rule comparison works node by node).

    ricostruttore_sotto.py --pieno FULL --radice P -- <arguments of scheletro_libro.py>

- `--locale SUB` (rule vieta): SUB is spliced into FULL at P (everything not below P comes from FULL);
- `--scelte F` (threshold rule): FULL's X moves come first, F's lines override them;
- `--uscita OUT`: the rebuilt FULL skeleton is cut at P (sub-skeleton rooted at P) into OUT;
- `--mosse NODE`: passed through unchanged.
Untrusted like every reconstructor: the campaign checks what it installs.
"""
import os
import sys
import tempfile

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(QUI, ".."))
from libcampagna import scheletro as SK  # noqa: E402


def fuori_da(sk, p):
    """Nodes and exits reachable from the root without passing through p (p itself excluded)."""
    vis, pila = set(), [sk.radice]
    while pila:
        n = pila.pop()
        if n in vis or n == p:
            continue
        vis.add(n)
        pila.extend(sk.successori(n))
    return vis


def innesta(pieno, sotto, p):
    keep = fuori_da(pieno, p)
    m = SK.Scheletro(pieno.istanza, pieno.obiettivo, pieno.radice, "innesto")
    m.x = {n: c for n, c in pieno.x.items() if n in keep}
    m.y = {n: list(c) for n, c in pieno.y.items() if n in keep}
    m.x.update(sotto.x)
    m.y.update({n: list(c) for n, c in sotto.y.items()})
    for src in (pieno, sotto):
        for u, d in src.uscite.items():
            m.uscite.setdefault(u, dict(d))
    SK.taglia_nodi_uscita(m)
    r = SK.raggiungibili(m)
    m.x = {n: c for n, c in m.x.items() if n in r}
    m.y = {n: c for n, c in m.y.items() if n in r}
    m.uscite = {n: d for n, d in m.uscite.items() if n in r}
    problemi = SK.controlla(m)
    if problemi:
        raise SystemExit("innesto incoerente: %s" % problemi[:3])
    return m


def main():
    argv = sys.argv[1:]
    if "--" not in argv:
        raise SystemExit(__doc__)
    k = argv.index("--")
    mio, resto = argv[:k], argv[k + 1:]
    pieno_p = mio[mio.index("--pieno") + 1]
    p = mio[mio.index("--radice") + 1]
    pieno = SK.leggi(pieno_p)
    tmp = tempfile.mkdtemp(prefix="ricsotto_")
    import scheletro_libro as SL
    if "--mosse" in resto:
        return SL.main(resto)
    if "--locale" in resto:
        i = resto.index("--locale") + 1
        m = innesta(pieno, SK.leggi(resto[i]), p)
        resto[i] = os.path.join(tmp, "innesto.txt")
        SK.scrivi(resto[i], m)
    if "--scelte" in resto:
        i = resto.index("--scelte") + 1
        f = os.path.join(tmp, "scelte.txt")
        with open(f, "w") as o:
            o.write("".join("%s %s\n" % (n, pieno.x[n]) for n in sorted(pieno.x)))
            o.write(open(resto[i]).read())
        resto[i] = f
    i = resto.index("--uscita") + 1
    out = resto[i]
    resto[i] = os.path.join(tmp, "pieno.txt")
    rc = SL.main(resto)
    if rc:
        return rc
    nuovo = SK.leggi(resto[i])
    if p not in nuovo.nodi():
        raise SystemExit("il nodo %s non e' piu' nello scheletro ricostruito" % p)
    SK.scrivi(out, SK.sotto(nuovo, p, "sotto %s" % p))
    return 0


if __name__ == "__main__":
    sys.exit(main())
