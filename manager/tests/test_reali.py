"""End to end on real positions (RISOLUTORE 11.5, phase-4 exit; forced splitting).

Sets (truth = `dama_solver banale`, the trivial fixed-point solver of RISOLUTORE
10.5, on the same instance):
  due      a seeded sample of the positions with one piece per side, both goals,
           no database
  tre4     seeded 3- and 4-piece positions without database whose reachable
           graph has at most 20000 positions, both goals
  db       (only with DAMA_EGDB_DIR) seeded 3-piece positions with the real
           Kingsrow database under ablation 2 (leaves only with 2 pieces), mode
           `indizi`: hints must be escalated to `certo` when the root needs them
Budgets are small (B0 = 512..2048 expansions, R = 3..6): the root is often not solved
by one job, so the manager splits, escalates and composes.  Every final
certificate is checked again with only certificati/ copied to a fresh folder.
"""

import itertools
import os
import random
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from comune import (EGDB_DIR, EGDB_TOOL, SOLVER, Cartella, Rapporto, crea, esegui_fino_alla_fine,  # noqa: E402
                    scala, stato_finale, verifica_altrove)

R = Rapporto("reali")


def due_pezzi():
    out = []
    for s1, s2 in itertools.permutations(range(1, 33), 2):
        for kw, kb in itertools.product((False, True), repeat=2):
            if (not kw and s1 <= 4) or (not kb and s2 >= 29):
                continue
            for lato in "WB":
                out.append("%s:W%s%d:B%s%d" % (lato, "K" if kw else "", s1, "K" if kb else "", s2))
    return out


def posizione_casuale(rng, n):
    while True:
        caselle = rng.sample(range(1, 33), n)
        nw = rng.randint(1, n - 1)
        w, b = [], []
        for i, s in enumerate(caselle):
            dama = rng.random() < 0.4
            if i < nw:
                dama = dama or s <= 4
                w.append(("K" if dama else "") + str(s))
            else:
                dama = dama or s >= 29
                b.append(("K" if dama else "") + str(s))
        return "%s:W%s:B%s" % (rng.choice("WB"), ",".join(w), ",".join(b))


def banale(fens, db=()):
    cmd = [SOLVER, "banale"] + list(db)
    for f in fens:
        cmd += ["--fen", f]
    p = subprocess.run(cmd, capture_output=True, text=True, check=True)
    out = {}
    for r, f in zip(p.stdout.splitlines(), fens):
        t = r.split()
        out[f] = {kv.split("=")[0]: kv.split("=")[1] for kv in t[1:]}
    return out


def piccola(f, massimo=20000):
    p = subprocess.run([SOLVER, "raggiungibili", f, "--max", str(massimo)], capture_output=True, text=True)
    return p.returncode == 0 and ">" not in p.stdout.split()[-1]


def caso(base, fen, x, atteso, opzioni, tag):
    with Cartella("r") as b:
        stato = os.path.join(b, "s")
        crea(stato, "--fen", fen, "--obiettivo", x, *opzioni)
        rc, out, err = esegui_fino_alla_fine(stato)
        e, sha = stato_finale(stato)
        print("%s: codice %d esito %s atteso %s" % (tag, rc, e, atteso), flush=True)
        R.conta("esecuzioni")
        if not R.controlla(rc in (0, 4), "%s: codice %d: %s" % (tag, rc, err.strip()[-400:])):
            return
        R.controlla(e == atteso, "%s: esito %s, atteso %s" % (tag, e, atteso))
        R.conta("esito %s" % e)
        if e in ("NON_PERDE", "PERDE"):
            prima = verifica_altrove(stato, e, sha, os.path.join(b, "altrove"))
            R.controlla(prima == "VALIDO", "%s: certificato finale altrove: %s" % (tag, prima))
            if os.listdir(os.path.join(stato, "composizione")):
                R.conta("radice chiusa da composizione")
            onde = int([r for r in open(os.path.join(stato, "rapporto.txt")).read().splitlines()
                        if r.startswith("onde ")][0].split()[1])
            if onde >= 3:
                R.conta("con divisione o nuovo tentativo (>= 3 onde)")


def main():
    rng = random.Random(int(os.environ.get("DAMA_GESTORE_SEME", "3")))
    insiemi = os.environ.get("DAMA_GESTORE_INSIEMI", "due,tre4,db").split(",")
    with Cartella("reali") as base:
        if "due" in insiemi:
            fens = rng.sample(due_pezzi(), scala(24))
            verita = banale(fens)
            for i, f in enumerate(fens):
                x = "WB"[i % 2]
                # Budgets far below one job's need make the manager split cyclic
                # NON_PERDE strategies of king endings into thousands of upper
                # nodes (see README, limits): keep R >= 3.
                conf = [("--profondita", "1", "--budget", "1024", "--tentativi", "3"),
                        ("--profondita", "0", "--budget", "512", "--tentativi", "4"),
                        ("--profondita", "2", "--budget", "1024", "--tentativi", "3", "--modo", "certo")][i % 3]
                caso(base, f, x, verita[f][x + "c"], conf, "due/%s/%s" % (f, x))
        if "tre4" in insiemi:
            fens = []
            while len(fens) < scala(12):
                f = posizione_casuale(rng, rng.choice((3, 4)))
                if f not in fens and piccola(f):
                    fens.append(f)
            verita = banale(fens)
            for i, f in enumerate(fens):
                x = "WB"[i % 2]
                conf = [("--profondita", "1", "--budget", "512", "--tentativi", "6"),
                        ("--profondita", "2", "--budget", "2048", "--tentativi", "4")][i % 2]
                caso(base, f, x, verita[f][x + "c"], conf, "tre4/%s/%s" % (f, x))
        if "db" in insiemi:
            if not EGDB_DIR:
                print("db: SALTATO (DAMA_EGDB_DIR non impostato)")
            else:
                dbo = ["--db", "kingsrow2", EGDB_DIR, "--ablazione", "2"]
                fens = []
                while len(fens) < scala(6):
                    f = posizione_casuale(rng, 3)
                    if f not in fens and piccola(f, 5000):
                        fens.append(f)
                verita = banale(fens, ["--db", "kingsrow2", EGDB_DIR, "--ablazione", "2"])
                for i, f in enumerate(fens):
                    x = "WB"[i % 2]
                    # bigger budget: every job opens the database (seconds), keep the job count low
                    conf = ["--egdb-tool", EGDB_TOOL, "--profondita", "1", "--budget", "1000",
                            "--tentativi", "2"] + dbo
                    caso(base, f, x, verita[f][x + "c"], conf, "db/%s/%s" % (f, x))
    return R.fine()


if __name__ == "__main__":
    sys.exit(main())
