"""Book hints as untrusted guidance (docs/worklog/BOOK_AS_GUIDE.md, solver/src/libro_guida.*).

  B1  hint files: a good file is accepted; a wrong header, a missing `fine`, a FEN not in
      canonical form, a repeated position, an unknown line, text after `fine` and the
      parameters without a file are refused (exit code 2);
  B2  determinism: the same job with hints, run twice, gives the same result line, counters
      (statistiche.txt without times and memory), figli.txt and certificate bytes; every
      certificate is VALIDO for the unmodified dama_verify;
  B3  hints that do not apply = the old search: a file whose positions are never met (fewer
      pieces filter and far positions) and a file that is met but with --libro-livelli 0 give
      the counters, figli.txt and certificate of the job without hints;
  B4  hints that apply change only the order: on positions the search solves within its
      budget the outcome is the same with and without hints (with large hints in both
      directions, right and wrong), and the expansions differ for some of them;
  B5  configurazione.txt declares the file by content: `libro_suggerimenti <sha256> voci n
      passo T fattore F livelli K`.

Hint files are made here from the successors (ref/ generator) of positions of campiona-gioco
(fixed seeds): no book data. Without database (fast); sizes scale with DAMA_SOLVER_SCALA.
"""

import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Report, Workdir, parse_args, run, scale, verify_many  # noqa: E402

A = parse_args()
R = Report("libro")
import fen as rf  # noqa: E402  (ref/, put on the path by parse_args)
import rules  # noqa: E402

LAB1 = ["--lab-mobilita", "entrambi", "--lab-valutazione", "quiete", "--lab-val-a", "32", "--lab-val-b", "4",
        "--epsilon", "1/4"]


def sample(n, lo, hi, seed, pmin, pmax):
    rc, out, err = run([A.solver, "campiona-gioco", str(n), str(lo), str(hi), str(seed), str(pmin), str(pmax), "4", "1"])
    if rc != 0:
        R.error("campiona-gioco: " + err.strip())
        return []
    return [l.split()[0] for l in out.splitlines() if l.strip()]


def counters(path):
    out = {}
    for l in open(path):
        t = l.split()
        if len(t) == 2 and not any(s in t[0] for s in ("tempo", "memoria", "cpu", "byte", "velocita", "secondi", "impronta")):
            out[t[0]] = t[1]
    return out


def files_of(d):
    res = {}
    for name in ("figli.txt", "certificato.txt", "certificato.bin"):
        p = os.path.join(d, name)
        if os.path.exists(p):
            res[name] = open(p, "rb").read()
    return res


def job(w, tag, fen, goal, extra, budget):
    out = os.path.join(w, tag)
    cmd = [A.solver, "risolvi", "--fen", fen, "--obiettivo", goal, "--modo", "indizi", "--max-espansioni", str(budget),
           "--mib-tabella", "64", "--uscita", out] + LAB1 + extra
    rc, so, se = run(cmd, timeout=600)
    if rc not in (0, 4):
        R.error("%s: codice %d %s" % (tag, rc, se.strip()[-300:]))
        return None
    conf = open(os.path.join(out, "configurazione.txt")).read()
    return dict(line=so.splitlines()[0] if so else "", stats=counters(os.path.join(out, "statistiche.txt")),
                files=files_of(out), dir=out, conf=conf)


def successors(fen):
    return [rf.to_fen(s) for s in rules.successors(rf.parse_fen(fen))]


def write_hints(path, entries, header="SUGGERIMENTI 1"):
    with open(path, "w") as f:
        f.write(header + "\nfonte prova\nvalore kingsrow_nero_positivo\n")
        for fen, v in entries:
            f.write("pos %s %d\n" % (fen, v))
        f.write("fine\n")


def hints_near(fen, sign, seed):
    """Children and grandchildren of fen with deterministic large scores of the given sign
    (sign 0: mixed by hash)."""
    out = {}
    for c in successors(fen):
        for g in [c] + successors(c):
            h = int(hashlib.sha256(("%s %d" % (g, seed)).encode()).hexdigest()[:8], 16)
            s = sign if sign else (1 if h & 1 else -1)
            out[g] = s * (30 + h % 300)
    return sorted(out.items())


def b1(w):
    fen = "W:W21,22,23,25,26,28:B5,6,7,9,10,12"
    good = os.path.join(w, "buono.txt")
    write_hints(good, hints_near(fen, 0, 1))
    base = [A.solver, "risolvi", "--fen", fen, "--obiettivo", "W", "--max-espansioni", "1000", "--mib-tabella", "16"]
    rc, _, se = run(base + ["--uscita", os.path.join(w, "b1g"), "--libro-suggerimenti", good])
    R.count("B1 file buono accettato") if rc in (0, 4) else R.error("B1: file buono rifiutato: " + se.strip()[-200:])
    text = open(good).read()
    first = text.splitlines()[3]
    bad = {
        "intestazione": text.replace("SUGGERIMENTI 1", "SUGGERIMENTI 2", 1),
        "senza fine": text.replace("\nfine\n", "\n"),
        "fen non canonico": text.replace(first, "pos W:W28,26,25,23,22,21:B5,6,7,9,10,12 40", 1),
        "ripetuta": text.replace("\nfine", "\n" + first + "\nfine"),
        "riga sconosciuta": text.replace("\nfine", "\nqualcosa 1\nfine"),
        "dopo fine": text + "pos W:W21:B5 3\n",
        "valore": text.replace("\nfine", "\npos W:W21:B5 1x\nfine"),
    }
    for name, t in bad.items():
        p = os.path.join(w, "cattivo.txt")
        open(p, "w").write(t)
        rc, _, se = run(base + ["--uscita", os.path.join(w, "b1b"), "--libro-suggerimenti", p])
        R.count("B1 file rifiutati") if rc == 2 and "libro" in se else R.error("B1: file '%s' accettato (rc %d)" % (name, rc))
    rc, _, se = run(base + ["--uscita", os.path.join(w, "b1c"), "--libro-fattore", "8"])
    R.count("B1 parametri senza file rifiutati") if rc == 2 else R.error("B1: --libro-fattore senza file accettato")


def main():
    with Workdir("libro") as w:
        b1(w)
        n = scale(6)
        fens = sample(n, 10, 40, 20261115, 10, 12) + sample(n, 10, 40, 20261116, 13, 14)
        certs = []
        changed = same = 0
        for i, fen in enumerate(fens):
            for goal in "WB":
                tag = "p%d%s" % (i, goal)
                budget = 2000000
                plain = job(w, tag + "_0", fen, goal, [], budget)
                if plain is None:
                    continue
                # B3: hints never met (positions with more pieces than any node of the search)
                far = os.path.join(w, tag + "_lontano.txt")
                write_hints(far, [("W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12", 500),
                                  ("B:W17,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12", -500)])
                near = os.path.join(w, tag + "_vicino.txt")
                write_hints(near, hints_near(fen, 0, i))
                for name, extra in (("lontano", ["--libro-suggerimenti", far]),
                                    ("livelli0", ["--libro-suggerimenti", near, "--libro-livelli", "0"])):
                    r = job(w, tag + "_" + name, fen, goal, extra, budget)
                    if r is None:
                        continue
                    if r["line"] != plain["line"] or r["stats"] != plain["stats"] or r["files"] != plain["files"]:
                        R.error("B3 %s %s: suggerimenti che non agiscono cambiano la ricerca" % (tag, name))
                    else:
                        R.count("B3 lavori identici a quelli senza suggerimenti")
                # B2 / B4 / B5: hints that apply, in three flavours
                for sign, name in ((0, "misti"), (1, "nero"), (-1, "bianco")):
                    p = os.path.join(w, "%s_%s.txt" % (tag, name))
                    write_hints(p, hints_near(fen, sign, i))
                    runs = [job(w, "%s_%s_r%d" % (tag, name, r), fen, goal,
                                ["--libro-suggerimenti", p, "--libro-fattore", "8"], budget) for r in range(2)]
                    if None in runs:
                        continue
                    a, b = runs
                    if a["line"] != b["line"] or a["stats"] != b["stats"] or a["files"] != b["files"]:
                        R.error("B2 %s %s: due esecuzioni diverse" % (tag, name))
                    else:
                        R.count("B2 lavori identici su due esecuzioni")
                    sha = hashlib.sha256(open(p, "rb").read()).hexdigest()
                    if "libro_suggerimenti %s voci " % sha in a["conf"] and " fattore 8 livelli 3" in a["conf"]:
                        R.count("B5 configurazione con il file per contenuto")
                    else:
                        R.error("B5 %s: configurazione.txt senza la riga libro_suggerimenti giusta" % tag)
                    e0, e1 = plain["line"].split()[0], a["line"].split()[0]
                    if e0 in ("NON_PERDE", "PERDE_INDIZIO") and e1 in ("NON_PERDE", "PERDE_INDIZIO") and e0 != e1:
                        R.error("B4 %s %s: esito diverso %s / %s" % (tag, name, e0, e1))
                    elif e0 != "IGNOTO" and e1 != "IGNOTO":
                        R.count("B4 esiti uguali con e senza suggerimenti")
                    if a["stats"] != plain["stats"] or a["files"] != plain["files"]:
                        changed += 1
                    else:
                        same += 1
                    for cn in ("certificato.txt", "certificato.bin"):
                        if cn in a["files"] and e1 in ("NON_PERDE", "PERDE"):
                            certs.append((e1, goal, fen, os.path.join(a["dir"], cn), None, None, None))
                for cn in ("certificato.txt", "certificato.bin"):
                    e0 = plain["line"].split()[0]
                    if cn in plain["files"] and e0 in ("NON_PERDE", "PERDE"):
                        certs.append((e0, goal, fen, os.path.join(plain["dir"], cn), None, None, None))
        R.count("B4 lavori con ricerca cambiata", changed)
        R.count("B4 lavori con ricerca uguale", same)
        if changed == 0:
            R.error("B4: i suggerimenti non cambiano mai la ricerca")
        for (rc, line), c in zip(verify_many(A.verify, certs), certs):
            R.count("certificati VALIDO") if rc == 0 and line.startswith("VALIDO") else R.error("certificato rifiutato: %s %s" % (c[2], line))
    sys.exit(R.finish())


if __name__ == "__main__":
    main()
