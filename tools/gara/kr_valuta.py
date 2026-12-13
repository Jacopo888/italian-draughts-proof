#!/usr/bin/env python3
"""docs/worklog/X_MOVE_RACE.md (copied from tools/fatti, opus/fatti-aperte): Kingsrow's score of a list of positions at several time budgets, through the
existing driver (tools/ordine_mosse/kingsrow_guida.py, host under Wine, unmodified engine).  It reuses the
driver's own pieces (validated conventions, settings, one child per engine, log of every call); the only
difference from `kingsrow_guida.py posizioni` is the budget, which there is fixed at 1 s.

    kr_valuta.py --eseguo-kingsrow --posizioni F --tempi 1,10 --paralleli N --comando JSON --app DIR \
        --db 'Z:\\kr\\db' --cartella DIR --cwd DIR --convenzioni FILE [--max-pezzi 8] > tabella.tsv

Output: fen, budget, score for WHITE (positive = good for White; Kingsrow units, 100 = one man), relation
(= exact, or a bound / database draw), the engine's raw string.  The engine's answers are hints only.
"""

import argparse
import os
import sys

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(QUI, "..", "ordine_mosse"))
import kingsrow_guida as G  # noqa: E402
import kingsrow_lettura as L  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--eseguo-kingsrow", dest="eseguo", action="store_true")
    ap.add_argument("--posizioni", required=True)
    ap.add_argument("--tempi", type=lambda s: [float(x) for x in s.split(",")], default=[1.0, 10.0])
    ap.add_argument("--paralleli", type=int, default=1)
    ap.add_argument("--comando", dest="comando_ospite", required=True)
    ap.add_argument("--app", required=True)
    ap.add_argument("--db", required=True)
    ap.add_argument("--cartella", required=True)
    ap.add_argument("--cwd", required=True)
    ap.add_argument("--convenzioni", required=True)
    ap.add_argument("--max-pezzi", type=int, default=8)
    ap.add_argument("--hash", type=int, default=256)
    ap.add_argument("--dbmb", type=int, default=256)
    ap.add_argument("--info", type=int, default=0)
    ap.add_argument("--cpu", type=int, default=1)
    ap.add_argument("--wld", default="si")
    a = ap.parse_args(argv)
    a.motore, a.motore_finto = "ospite", None
    if not a.eseguo:
        print("RIFIUTO: serve --eseguo-kingsrow", file=sys.stderr)
        return 2
    perche = G.controlla_impronte(a.app)
    if perche:
        print("RIFIUTO: %s" % perche, file=sys.stderr)
        return 2
    conv = G._conv_validate(a)
    if not conv:
        return 2
    fens = [x for x in open(a.posizioni).read().split() if x]
    base = G.base_spec(a, G.imposta_predefinita(a))
    logp = os.path.join(a.cartella, "fatti.jsonl")
    richieste = []
    for t in a.tempi:
        richieste += G._mosse(fens, conv["mappatura"], t, "fatti", 1000000 + len(richieste))
    fare = L.da_fare(richieste, L.leggi_log(logp))
    if fare:
        G.esegui_parallelo(fare, base, logp, a.cwd, a.paralleli)
    risposte = {}
    for r in L.leggi_log(logp):
        if r.get("tipo") == "mossa" and r.get("ok") and r.get("scopo") == "fatti":
            risposte[(r["fen"], r["maxtime"])] = r
    print("fen\tsecondi\tbianco\trelazione\tstringa")
    for t in a.tempi:
        for f in fens:
            r = risposte.get((f, t))
            if r is None:
                print("%s\t%g\t-\tmanca\t-" % (f, t))
                continue
            p = L.leggi_punteggio(r.get("str"))
            v = L.per_chi_muove(f, p.get("valore"), conv["segno"])
            b = None if v is None else (v if f[0] == "W" else -v)
            print("%s\t%g\t%s\t%s\t%s" % (f, t, "-" if b is None else b, p.get("relazione"),
                                          (r.get("str") or "").replace("\t", " ")[:200]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
