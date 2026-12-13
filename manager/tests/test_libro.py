"""Book hints as untrusted guidance of the manager (docs/worklog/BOOK_AS_GUIDE.md, gestore/libro_guida.py).

1. `crea --libro F` (policy pn, dama): CONFIG version 5 with the line
   `libro <sha256> passo T fattore F livelli K lavoratore si|no`, the file copied as libro.txt
   with that hash; CONFIG reads back; a malformed hint file, --libro with the policy onde and
   out-of-range parameters are refused (exit code 2).
2. Real positions without database, small budgets (the manager splits): with hints right
   (and, for the one-sided files, seed lines `--libro-seme 4` and `--libro-semplifica 40`),
   wrong and mixed, the outcome is the run without hints' (NON_PERDE against NON_PERDE,
   a refutation against a refutation); a run with hints twice in fresh folders decides the
   same jobs in the same order and closes the root with the same certificate; every final
   certificate is VALIDO elsewhere; a second `esegui` decides nothing more.
3. With `--libro-lavoratore si` the jobs' configurazione.txt declares the hint file
   (libro_suggerimenti <sha>); with `no` it does not.
4. libro.txt changed after `crea`: `esegui` refuses to run (exit code != 0, no job).
5. The pure functions: ordering of a split (book move first at an X node, likely refutation
   first at the other) and the estimate scaling (finite stays finite, INF untouched).

Hint files are made here from the successors (ref/ generator) of the roots: no book data.
"""

import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune  # noqa: E402
from comune import Cartella, Rapporto, crea, esegui_fino_alla_fine, scala, stato_finale, verifica_altrove  # noqa: E402

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(QUI, "..", "..", "ref"))
import fen as rf  # noqa: E402
import rules  # noqa: E402
from gestore import libro_guida  # noqa: E402
from gestore.config import Config, Libro  # noqa: E402
from gestore.politica import INF  # noqa: E402
from gestore.principale import carica_stato  # noqa: E402

R = Rapporto("libro")
POSIZIONI = [          # small enough to be settled without database (to positions without moves)
    "W:W21,22:B5",
    "B:W26,27:B6",
    "W:W22:B5,9",
    "W:W17,22:B10",
]


def successori(f):
    return [rf.to_fen(s) for s in rules.successors(rf.parse_fen(f))]


def suggerimenti(percorso, radice, modo, seme):
    """modo: misti (signs by hash), nero (all good for Black), bianco (all good for White)."""
    voci = {}
    for c in successori(radice):
        for g in [c] + successori(c):
            h = int(hashlib.sha256(("%s %d" % (g, seme)).encode()).hexdigest()[:8], 16)
            s = {"nero": 1, "bianco": -1}.get(modo, 1 if h & 1 else -1)
            voci[g] = s * (30 + h % 300)
    with open(percorso, "w") as f:
        f.write("SUGGERIMENTI 1\nfonte prova\nvalore kingsrow_nero_positivo\n")
        for g in sorted(voci):
            f.write("pos %s %d\n" % (g, voci[g]))
        f.write("fine\n")


def decisi(stato):
    st, _ = carica_stato(stato)
    return [(st.lavori[i].nodo, st.lavori[i].modo, st.lavori[i].budget, st.lavori[i].tentativo)
            for i in st.ordine_lavori]


def opzioni(radice, x):
    return ["--fen", radice, "--obiettivo", x, "--profondita", "1", "--budget", "500", "--tentativi", "2",
            "--processi", "2", "--politica", "pn", "--budget-max", "2000", "--modo", "indizi"]


def parte1(base):
    radice = POSIZIONI[0]
    f = os.path.join(base, "s.txt")
    suggerimenti(f, radice, "misti", 1)
    st = os.path.join(base, "c1")
    crea(st, *(opzioni(radice, "W") + ["--libro", f, "--libro-fattore", "8"]))
    testo = open(os.path.join(st, "CONFIG")).read()
    sha = hashlib.sha256(open(f, "rb").read()).hexdigest()
    R.controlla(testo.startswith("GESTORE-CONFIG 5\n"), "CONFIG non in versione 5")
    R.controlla("\nlibro %s passo 30 fattore 8 livelli 3 lavoratore si seme 0 semplifica 0\n" % sha in testo,
                "riga libro assente o sbagliata")
    R.controlla(open(os.path.join(st, "libro.txt"), "rb").read() == open(f, "rb").read(), "libro.txt diverso")
    c = Config.leggi(os.path.join(st, "CONFIG"))
    R.controlla(c.libro == Libro(sha, 30, 8, 3, "si", 0, 0), "CONFIG riletto: %r" % (c.libro.testo(),))
    R.conta("CONFIG versione 5")
    cattivi = {
        "intestazione": open(f).read().replace("SUGGERIMENTI 1", "SUGGERIMENTI 9"),
        "senza fine": open(f).read().replace("fine\n", ""),
        "valore": open(f).read().replace("\nfine", "\npos W:W21:B5 x\nfine"),
    }
    for nome, t in cattivi.items():
        g = os.path.join(base, "cattivo.txt")
        open(g, "w").write(t)
        rc, _, _ = comune.gestore("crea", os.path.join(base, "x_" + nome.replace(" ", "_")), "--verificatore",
                                  comune.VERIFY, "--risolutore", comune.SOLVER, *(opzioni(radice, "W") + ["--libro", g]))
        R.controlla(rc == 2, "file '%s' accettato (rc %d)" % (nome, rc))
        R.conta("file rifiutati")
    o = opzioni(radice, "W")
    o[o.index("pn")] = "onde"
    rc, _, _ = comune.gestore("crea", os.path.join(base, "x_onde"), "--verificatore", comune.VERIFY,
                              "--risolutore", comune.SOLVER, *(o + ["--libro", f]))
    R.controlla(rc == 2, "--libro con la politica onde accettato")
    rc, _, _ = comune.gestore("crea", os.path.join(base, "x_par"), "--verificatore", comune.VERIFY,
                              "--risolutore", comune.SOLVER, *(opzioni(radice, "W") + ["--libro", f, "--libro-passo", "0"]))
    R.controlla(rc == 2, "--libro-passo 0 accettato")
    # 4. libro.txt changed after crea
    with open(os.path.join(st, "libro.txt"), "a") as h:
        h.write("# cambiato\n")
    rc, _, err = esegui_fino_alla_fine(st)
    R.controlla(rc not in (0, 4) and not decisi(st), "libro.txt cambiato: esegui ha lavorato (rc %d)" % rc)
    R.conta("libro.txt alterato rifiutato")


def parte2(base):
    n = min(len(POSIZIONI), scala(2))   # the other two need thousands of jobs: DAMA_GESTORE_SCALA=2
    for i, radice in enumerate(POSIZIONI[:n]):
        for x in "WB":
            tag = "p%d%s" % (i, x)
            senza = os.path.join(base, tag + "_0")
            crea(senza, *opzioni(radice, x))
            rc, _, err = esegui_fino_alla_fine(senza)
            if not R.controlla(rc in (0, 4), "%s senza: codice %d %s" % (tag, rc, err.strip()[-300:])):
                continue
            e0, sha0 = stato_finale(senza)
            for modo in ("misti", "nero", "bianco"):
                f = os.path.join(base, "%s_%s.txt" % (tag, modo))
                suggerimenti(f, radice, modo, i)
                esiti = []
                for r in (1, 2):
                    st = os.path.join(base, "%s_%s_%d" % (tag, modo, r))
                    extra = ["--libro-seme", "4", "--libro-semplifica", "40"] if modo != "misti" else []
                    crea(st, *(opzioni(radice, x) + ["--libro", f, "--libro-fattore", "8"] + extra))
                    rc, _, err = esegui_fino_alla_fine(st)
                    if not R.controlla(rc in (0, 4), "%s %s: codice %d %s" % (tag, modo, rc, err.strip()[-300:])):
                        break
                    e, sha = stato_finale(st)
                    esiti.append((e, sha, decisi(st), st))
                if len(esiti) != 2:
                    continue
                (e1, s1, d1, st1), (e2, s2, d2, _) = esiti
                R.controlla(d1 == d2 and s1 == s2 and e1 == e2, "%s %s: due corse diverse" % (tag, modo))
                R.conta("corse ripetute identiche")
                rif = {"NON_PERDE": "si", "PERDE": "no", "PERDE_INDIZIO": "no"}
                if e0 in rif and e1 in rif:
                    R.controlla(rif[e0] == rif[e1], "%s %s: esito %s senza, %s con i suggerimenti" % (tag, modo, e0, e1))
                    R.conta("esiti uguali con e senza suggerimenti")
                if e1 in ("NON_PERDE", "PERDE"):
                    v = verifica_altrove(st1, e1, s1, os.path.join(base, "altrove"))
                    R.controlla(v == "VALIDO", "%s %s: certificato altrove: %s" % (tag, modo, v))
                    R.conta("certificati VALIDO altrove")
                if d1 != decisi(senza):
                    R.conta("corse con lavori diversi da quelle senza suggerimenti")
                # 3. the jobs got the hints
                conf = ""
                ld = os.path.join(st1, "lavori")
                for d in sorted(os.listdir(ld)) if os.path.isdir(ld) else []:
                    p = os.path.join(ld, d, "configurazione.txt")
                    if os.path.exists(p):
                        conf = open(p).read()
                        break
                if not conf:
                    st_, _ = carica_stato(st1)
                    if st_.ordine_lavori:
                        conf = comune.leggi_file_lavoro(st1, st_.ordine_lavori[0], "configurazione.txt") or ""
                sha = hashlib.sha256(open(f, "rb").read()).hexdigest()
                R.controlla(("libro_suggerimenti %s" % sha) in conf, "%s %s: il lavoro non dichiara i suggerimenti" % (tag, modo))
                # a second esegui decides nothing more
                prima = decisi(st1)
                rc, _, _ = esegui_fino_alla_fine(st1)
                R.controlla(decisi(st1) == prima and stato_finale(st1)[0] == e1, "%s %s: secondo esegui diverso" % (tag, modo))
            R.conta("posizioni e obiettivi")
    # lavoratore no: jobs without hints
    radice = POSIZIONI[0]
    f = os.path.join(base, "no.txt")
    suggerimenti(f, radice, "misti", 9)
    st = os.path.join(base, "lavoratore_no")
    crea(st, *(opzioni(radice, "W") + ["--libro", f, "--libro-lavoratore", "no"]))
    rc, _, _ = esegui_fino_alla_fine(st)
    s_, _ = carica_stato(st)
    conf = comune.leggi_file_lavoro(st, s_.ordine_lavori[0], "configurazione.txt") if s_.ordine_lavori else None
    R.controlla(conf is not None and "libro_suggerimenti" not in conf, "lavoratore no: il lavoro ha i suggerimenti")
    R.conta("lavoratore no senza suggerimenti")


def parte5(base):
    f = os.path.join(base, "f.txt")
    with open(f, "w") as h:
        h.write("SUGGERIMENTI 1\npos B:W21:B5,9 120\npos B:W22:B5,9 -200\npos B:W17:B5,9 1\nfine\n")
    g = libro_guida.Guida(f, "W", 30, 4, 3)
    figli = ["B:W17:B5,9", "B:W21:B5,9", "B:W22:B5,9", "B:W25:B5,9"]
    # seen from X = White: W22 +200, W25 unknown (0), W17 -1, W21 -120; White to move: best first
    R.controlla(g.ordina("W:W26:B5,9", figli) == ["B:W22:B5,9", "B:W25:B5,9", "B:W17:B5,9", "B:W21:B5,9"],
                "ordine al nodo di X: %r" % g.ordina("W:W26:B5,9", figli))
    R.controlla(g.ordina("B:W26:B5,9", figli) == ["B:W21:B5,9", "B:W17:B5,9", "B:W25:B5,9", "B:W22:B5,9"],
                "ordine all'altro nodo: %r" % g.ordina("B:W26:B5,9", figli))
    R.controlla(g.applica("B:W21:B5,9", 3, 5) == (3 * 64, 5), "stima: %r" % (g.applica("B:W21:B5,9", 3, 5),))
    R.controlla(g.applica("B:W22:B5,9", 3, 5) == (3, 5 * 64), "stima 2")
    R.controlla(g.applica("B:W17:B5,9", 3, 5) == (3, 5), "stima 3")
    R.controlla(g.applica("B:W21:B5,9", INF, 5) == (INF, 5), "stima INF")
    R.controlla(g.applica("B:W21:B5,9", INF - 2, 5) == (INF - 1, 5), "stima finita resta finita")
    R.conta("funzioni pure")


def main():
    with Cartella("libro") as base:
        parte5(base)
        parte1(base)
        parte2(base)
    return R.fine()


if __name__ == "__main__":
    sys.exit(main())
