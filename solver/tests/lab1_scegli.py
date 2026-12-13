"""Builds the evaluation set of laboratory 1 (tests/lab1_insieme.txt).

Step 1 (exploration list): every candidate position of `dama_solver
campiona-gioco` (files A, M, V, X) for both goals, budget 10^7.

  python3 -I -B solver/tests/lab1_scegli.py --candidati A=a.txt M=m.txt V=v.txt X=x.txt \
      --esplorazione-lista expl.txt

Step 2 (selection): from the exploration runs (lab1_banco.py JSON, variants
`base` and `mobilita`), keep the candidates in sampler order, drop the trivial
ones (both goals solved by both variants in fewer than 25,000 expansions), take
the first N of each stratum, add the near-database and ablation positions of
tests/benchmark_realistico_3.txt (4 GiB lines) with both goals, and assign the
halves alternately (T = tuning, V = held-out) by position, in order, so that
both goals of a position are always in the same half.

  python3 -I -B solver/tests/lab1_scegli.py --candidati ... --esplorazione expl.json \
      --vecchio solver/tests/benchmark_realistico_3.txt --uscita lab1_insieme.txt

Strata: A opening (6-12 plies, 20-24 pieces, balanced), M middle game (16-20
pieces, balanced), V just above the 2-8 database (9-12 pieces, difference at
most one piece), X ablation (7-9 pieces, database limited to 6). Modes: A, M, V
`indizi` (the campaign default); X `certo`; old positions keep their mode.
"""

import argparse
import json
import sys

N = dict(A=10, M=10, V=16, X=10)
MODE = dict(A="indizi", M="indizi", V="indizi", X="certo")
ABL = dict(A="-", M="-", V="-", X="6")
GROUP = dict(A="apertura", M="medio", V="vicino", X="ablazione")
TRIVIAL = 25000


def read_candidates(spec):
    out = {}
    for s in spec:
        k, path = s.split("=", 1)
        out[k] = [line.split()[0] for line in open(path) if line.strip()]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidati", nargs="+", required=True)
    ap.add_argument("--esplorazione-lista")
    ap.add_argument("--esplorazione")
    ap.add_argument("--vecchio")
    ap.add_argument("--uscita")
    ap.add_argument("--budget", default="100000000")
    a = ap.parse_args()
    cand = read_candidates(a.candidati)
    if a.esplorazione_lista:
        with open(a.esplorazione_lista, "w") as f:
            for s, fens in cand.items():
                for i, fen in enumerate(fens):
                    for g in "WB":
                        f.write("%s%02d%s %s %s %s kingsrow2 %s 10000000 tabella=4096 secondi=300 gruppo=%s\n" % (
                            s, i, g, fen, g, MODE[s], ABL[s], GROUP[s]))
        return 0
    rows = json.load(open(a.esplorazione))["rows"]
    res = {}
    for r in rows:
        res[(r["job"], r["variant"])] = r
    lines = ["# Evaluation set of laboratory 1 (docs/worklog/LAB_1_INITIAL_ESTIMATES.md), built by",
             "# tests/lab1_scegli.py from dama_solver campiona-gioco (commands in cluster_jobs/lab1_01_diagnosi.sh)",
             "# and the 4 GiB near-database and ablation lines of benchmark_realistico_3.txt, both goals.",
             "# parte=T: tuning half; parte=V: held-out half (never used to choose a device).",
             "# <id> <fen> <goal> <mode> <db> <ablation|-> <max_espansioni> tabella=MiB secondi=S gruppo=G parte=T|V"]
    for s in "AMVX":
        kept = 0
        for i, fen in enumerate(cand.get(s, [])):
            if kept >= N[s]:
                break
            ids = ["%s%02d%s" % (s, i, g) for g in "WB"]
            trivial = True
            for jid in ids:
                for v in ("base", "mobilita"):
                    r = res.get((jid, v))
                    if r is None or r["esito"] not in ("NON_PERDE", "PERDE", "PERDE_INDIZIO") or \
                            float(r["stats"]["espansioni"]) >= TRIVIAL:
                        trivial = False
            if trivial:
                continue
            part = "T" if kept % 2 == 0 else "V"
            for g, jid in zip("WB", ids):
                lines.append("%s %s %s %s kingsrow2 %s %s tabella=4096 secondi=600 gruppo=%s parte=%s" % (
                    jid, fen, g, MODE[s], ABL[s], a.budget, GROUP[s], part))
            kept += 1
        print("strato %s: %d posizioni" % (s, kept), file=sys.stderr)
    if a.vecchio:
        k = 0
        seen = set()
        for line in open(a.vecchio):
            t = line.split("#")[0].split()
            if not t or not t[0].endswith("g"):
                continue
            extra = dict(x.split("=", 1) for x in t[7:])
            if extra.get("gruppo") not in ("vicino4g", "ablazione4g") or t[1] in seen:
                continue
            seen.add(t[1])  # v06W and v06B are the same position
            part = "T" if k % 2 == 0 else "V"
            grp = "r3vicino" if extra["gruppo"] == "vicino4g" else "r3ablazione"
            for g in "WB":
                lines.append("R%s%s %s %s %s %s %s %s tabella=4096 secondi=600 gruppo=%s parte=%s" % (
                    t[0][:-1].rstrip("WB"), g, t[1], g, t[3], t[4], t[5], a.budget, grp, part))
            k += 1
        print("vecchie posizioni: %d" % k, file=sys.stderr)
    with open(a.uscita, "w", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
