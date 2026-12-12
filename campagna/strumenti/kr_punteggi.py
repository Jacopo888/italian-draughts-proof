#!/usr/bin/env python3
"""docs/CAMPAGNA.md 31: Kingsrow's score of a batch of positions for the campaign (the order of X's moves of a hard exit).

    kr_punteggi.py --config K/config.json <positions file> <seconds> <scores tsv> <engines>

The same steps as tools/gara/kr_valuta.py (branch opus/gara-satura), on the existing driver of tools/ordine_mosse
(kingsrow_guida.py: host under Wine, unmodified engine, validated conventions, one engine per CPU, every call in the
log K/fatti.jsonl, answers already in the log reused).  config.json is written by campagna/cluster/kingsrow_nero.sh
after `valida` passed: {"comando", "app", "db", "cartella", "cwd", "convenzioni", "max_pezzi"}.  The tsv (written to
a temporary name, renamed when complete): fen, seconds, score for WHITE (Kingsrow units, 100 = one man), relation,
engine string.  The engine's answers are hints only: they order moves, they never enter a proof.
"""
import argparse
import json
import os
import sys

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(QUI, "..", "..", "tools", "ordine_mosse"))
import kingsrow_guida as G  # noqa: E402
import kingsrow_lettura as L  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("posizioni")
    ap.add_argument("secondi", type=float)
    ap.add_argument("uscita")
    ap.add_argument("motori", type=int, nargs="?", default=2)
    a = ap.parse_args(argv)
    k = json.load(open(a.config))
    b = argparse.Namespace(comando_ospite=k["comando"], app=k["app"], db=k["db"], cartella=k["cartella"], cwd=k["cwd"],
                           convenzioni=k["convenzioni"], max_pezzi=int(k.get("max_pezzi", 8)), hash=256, dbmb=256,
                           info=0, cpu=1, wld="si", motore="ospite", motore_finto=None)
    perche = G.controlla_impronte(b.app)
    if perche:
        print("RIFIUTO: %s" % perche, file=sys.stderr)
        return 2
    conv = G._conv_validate(b)
    if not conv:
        return 2
    fens = [x for x in open(a.posizioni).read().split() if x]
    base = G.base_spec(b, G.imposta_predefinita(b))
    logp = os.path.join(b.cartella, "fatti.jsonl")
    richieste = G._mosse(fens, conv["mappatura"], a.secondi, "campagna", 1000000)
    fare = L.da_fare(richieste, L.leggi_log(logp))
    if fare:
        G.esegui_parallelo(fare, base, logp, b.cwd, max(1, min(a.motori, len(fare))))
    risposte = {}
    for r in L.leggi_log(logp):
        if r.get("tipo") == "mossa" and r.get("ok") and r.get("scopo") == "campagna":
            risposte[(r["fen"], r["maxtime"])] = r
    tmp = a.uscita + ".parziale"
    with open(tmp, "w") as f:
        f.write("fen\tsecondi\tbianco\trelazione\tstringa\n")
        for x in fens:
            r = risposte.get((x, a.secondi))
            if r is None:
                f.write("%s\t%g\t-\tmanca\t-\n" % (x, a.secondi))
                continue
            p = L.leggi_punteggio(r.get("str"))
            v = L.per_chi_muove(x, p.get("valore"), conv["segno"])
            w = None if v is None else (v if x[0] == "W" else -v)
            f.write("%s\t%g\t%s\t%s\t%s\n" % (x, a.secondi, "-" if w is None else w, p.get("relazione"),
                                              (r.get("str") or "").replace("\t", " ")[:200]))
    os.replace(tmp, a.uscita)
    return 0


if __name__ == "__main__":
    sys.exit(main())
