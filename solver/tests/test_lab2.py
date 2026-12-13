"""Laboratory 2: learned initial estimates (docs/worklog/LAB_2_LEARNED_ESTIMATES.md).

  L1  model files: the model of solver/lab2/ is accepted; malformed files, a wrong feature
      count and a model without the options of laboratory 1 it rests on are refused;
  L2  determinism: the same job with the learned estimates, run three times, gives the same
      result line, the same counters (statistiche.txt without times and memory), the same
      figli.txt and the same certificate bytes; every certificate is VALIDO for dama_verify;
  L3  the numbers applied are those of the model file: the factors written by --lab2-dump
      (what the solver applies) equal the exact integer evaluation of solver/lab2/modello.py
      on the same features, for two temperatures;
  L4  options off = the old search: a job with --lab2-dump and no model has the counters,
      figli.txt and certificate of the same job without it.
  L5  continuation: a paused `sessione` is continued by a request with the same options and
      refused (`configurazione_diversa`) by one that differs only in the model file's
      content (same path), in --lab2-tau, in --lab-pezzi or in --lab-pezzi-dn
      (configurazione.txt declares them: `lab2_modello <sha256> tau a/b`, `lab_pezzi`).
  L6  hostile model files (docs/worklog/GROWING_TABLE.md, review of the table pass): 128
      duplicate terms of 2^24 sum beyond int32 and must saturate the factor (the dump shows
      32767), a FIFO is refused without blocking, a file over 4 MiB and more than 4096 terms
      are refused. (Folded in from the reviewer's tab_lab2_repro.py.)

Positions: campiona-gioco (fixed seeds), without database and, with DAMA_EGDB_DIR, with the
2-8 database. Sizes scale with DAMA_SOLVER_SCALA.
"""

import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Report, Workdir, parse_args, run, scale, verify_many  # noqa: E402

A = parse_args()
R = Report("lab2")
sys.path.insert(0, os.path.join(A.root, "solver", "lab2"))
import numpy as np  # noqa: E402
import dati  # noqa: E402
import modello  # noqa: E402

MODEL = os.path.join(A.root, "solver", "lab2", "modello.txt")
LAB1 = ["--lab-mobilita", "entrambi", "--lab-valutazione", "quiete", "--lab-val-a", "32", "--lab-val-b", "4",
        "--epsilon", "1/4"]
DB = os.environ.get("DAMA_EGDB_DIR")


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


def job(w, tag, fen, goal, extra, budget, db):
    out = os.path.join(w, tag)
    cmd = [A.solver, "risolvi", "--fen", fen, "--obiettivo", goal, "--modo", "indizi", "--max-espansioni", str(budget),
           "--mib-tabella", "64", "--uscita", out] + LAB1 + extra
    if db:
        cmd += ["--db", "kingsrow2", db]
    rc, so, se = run(cmd, timeout=600)
    if rc not in (0, 4):
        R.error("%s: codice %d %s" % (tag, rc, se.strip()[-300:]))
        return None
    return dict(line=so.splitlines()[0] if so else "", stats=counters(os.path.join(out, "statistiche.txt")),
                files=files_of(out), dir=out)


def l1(w):
    rc, _, _ = run([A.solver, "risolvi", "--fen", "W:W21,22:B10", "--obiettivo", "W", "--max-espansioni", "100",
                    "--uscita", os.path.join(w, "m0"), "--lab2-modello", MODEL] + LAB1)
    R.count("L1 modello accettato") if rc in (0, 4) else R.error("L1: il modello di solver/lab2 non e' accettato")
    good = open(MODEL).read()
    bad = {
        "intestazione": good.replace("LAB2-MODELLO 1", "LAB2-MODELLO 2", 1),
        "nf": good.replace("\nnf ", "\nnf 1", 1),
        "senza fine": good.replace("\nfine", "\n"),
        "pesi mancanti": good.replace("\ntabella", "\ntabella 0 p 20 -2 2 1\ntabella", 1),
        "caratteristica": good.replace("\nlineare", "\nlineare 0 p 99 1\nlineare", 1),
        "riga sconosciuta": good.replace("\nfine", "\nqualcosa 1\nfine"),
    }
    for name, text in bad.items():
        p = os.path.join(w, "bad.txt")
        open(p, "w").write(text)
        rc, _, se = run([A.solver, "risolvi", "--fen", "W:W21,22:B10", "--obiettivo", "W", "--max-espansioni", "100",
                         "--uscita", os.path.join(w, "m1"), "--lab2-modello", p] + LAB1)
        R.count("L1 modelli rifiutati") if rc == 2 or "lab2" in se else R.error("L1: modello '%s' accettato (rc %d)" % (name, rc))
    rc, _, se = run([A.solver, "risolvi", "--fen", "W:W21,22:B10", "--obiettivo", "W", "--max-espansioni", "100",
                     "--uscita", os.path.join(w, "m2"), "--lab2-modello", MODEL])
    R.count("L1 senza laboratorio 1 rifiutato") if rc != 0 and "lab2" in se else R.error("L1: modello senza le opzioni del laboratorio 1 accettato")


def l5(w):
    import select
    fen = "W:W21,22,23,25,26,28:B5,6,7,9,10,12"
    a = os.path.join(w, "mA.txt")
    good = open(MODEL).read()
    other = good.replace("\nfine", "\nlineare 1 p 1 7\nfine")  # another model: one term more
    if other == good:
        R.error("L5: modello alternativo non costruito")
        return
    base = ["--fen", fen, "--obiettivo", "W", "--modo", "indizi", "--mib-tabella", "16",
            "--espansioni-tabella", "100000"] + LAB1

    def case(name, first, second, before_second=None, accepted=False):
        p = subprocess.Popen([A.solver, "servizio"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

        def line():
            r, _, _ = select.select([p.stdout], [], [], 120)
            return p.stdout.readline().split() if r else []

        def send(*f):
            p.stdin.write("\t".join(f) + "\n")
            p.stdin.flush()

        def until(words, tag):
            for _ in range(50):
                t = line()
                if not t:
                    return None
                if t[0] in words and len(t) > 1 and t[1] == tag:
                    return t
            return None
        try:
            t = line()
            if not t or t[0] != "pronto":
                R.error("L5 %s: servizio non pronto" % name)
                return
            d = os.path.join(w, "l5_" + name)
            send("sessione", "s", d + "1.so", d + "1.se", *(base + first + ["--max-espansioni", "3000", "--uscita", d + "1"]))
            if not until(("sospeso",), "s"):
                R.error("L5 %s: sessione non sospesa" % name)
                return
            if before_second:
                before_second()
            send("continua", "c", "s", d + "2.so", d + "2.se",
                 *(base + second + ["--max-espansioni", "6000", "--uscita", d + "2"]))
            t = until(("rifiutato", "fine", "sospeso"), "c")  # avviato comes first in both cases
            if accepted:
                ok = t is not None and t[0] in ("fine", "sospeso")
            else:
                ok = t is not None and t[0] == "rifiutato" and t[2] == "configurazione_diversa"
            R.count("L5 continuazioni giudicate bene") if ok else R.error("L5 %s: risposta %s" % (name, t))
        finally:
            p.stdin.close()
            try:
                p.wait(timeout=120)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()

    def write(text):
        open(a, "w").write(text)
    write(good)
    m = ["--lab2-modello", a, "--lab2-tau", "3/8"]
    case("uguale", m, m, accepted=True)
    case("contenuto", m, m, before_second=lambda: write(other))
    write(good)
    case("tau", m, ["--lab2-modello", a, "--lab2-tau", "1/4"])
    case("senza_modello", m, [])
    case("pezzi", ["--lab-pezzi", "3/2"], ["--lab-pezzi", "2/1"])
    case("pezzi_dn", ["--lab-pezzi-dn", "3/2"], [])


def l6(w):
    NL = "\n"
    model = os.path.join(w, "duplicate.txt")
    open(model, "w").write("LAB2-MODELLO 1" + NL + ("lineare 1 p 1 16777216" + NL) * 128 + "fine" + NL)
    dump = os.path.join(w, "l6.dump")
    cmd = [A.solver, "risolvi", "--fen", "W:W21,22:B10", "--obiettivo", "W", "--max-espansioni", "1",
           "--lab-mobilita", "entrambi", "--lab-valutazione", "quiete", "--lab2-modello", model,
           "--lab2-dump", dump, "--uscita", os.path.join(w, "l6")]
    rc, _, err = run(cmd, timeout=20)
    if rc in (0, 4) and os.path.isfile(dump):
        rows = dati.leggi(dump)[1]
        orn = rows["f"][:, 0] == 1
        if orn.any() and (rows["sp16"][orn] == 32767).all():
            R.count("L6 somma dei termini duplicati saturata")
        else:
            R.error("L6 somma dei duplicati: fattori %s" % sorted(set(rows["sp16"][orn].tolist())))
    else:
        R.error("L6 modello con termini duplicati: rc=%d %s" % (rc, err[-300:]))
    fifo = os.path.join(w, "fifo")
    os.mkfifo(fifo)
    cmd[cmd.index("--lab2-modello") + 1] = fifo
    try:
        rc, _, _ = run(cmd, timeout=5)
        R.count("L6 FIFO rifiutata") if rc == 2 else R.error("L6 FIFO: rc=%d" % rc)
    except subprocess.TimeoutExpired:
        R.error("L6 lettura bloccata su una FIFO")
    for name, text in (("grande", "LAB2-MODELLO 1" + NL * (4 << 20) + "fine" + NL),
                       ("termini", "LAB2-MODELLO 1" + NL + ("lineare 1 p 1 0" + NL) * 4097 + "fine" + NL)):
        path = os.path.join(w, name)
        open(path, "w").write(text)
        cmd[cmd.index("--lab2-modello") + 1] = path
        rc, _, _ = run(cmd, timeout=20)
        R.count("L6 modelli oltre i limiti rifiutati") if rc == 2 else R.error("L6 modello %s accettato: rc=%d" % (name, rc))
    path = os.path.join(w, "termini_ok")
    open(path, "w").write("LAB2-MODELLO 1" + NL + ("lineare 1 p 1 0" + NL) * 4096 + "fine" + NL)
    cmd[cmd.index("--lab2-modello") + 1] = path
    rc, _, _ = run(cmd, timeout=20)
    R.count("L6 modello di 4096 termini accettato") if rc in (0, 4) else R.error("L6 4096 termini rifiutati: rc=%d" % rc)


def main():
    sets = [("nessuno", None, sample(scale(4), 30, 140, 20261201, 5, 7), 200000)]
    if DB and os.path.isdir(DB):
        sets.append(("2-8", DB, sample(scale(4), 30, 100, 20261202, 10, 12), 300000))
    m = modello.Modello(MODEL)
    with Workdir("lab2") as w:
        l1(w)
        l5(w)
        l6(w)
        certs = []
        for name, db, fens, budget in sets:
            for i, fen in enumerate(fens):
                for goal in ("W", "B"):
                    tag = "%s_%d%s" % (name, i, goal)
                    runs = [job(w, "%s_r%d" % (tag, r), fen, goal, ["--lab2-modello", MODEL], budget, db) for r in range(3)]
                    if None in runs:
                        continue
                    if any(r["line"] != runs[0]["line"] or r["stats"] != runs[0]["stats"] or r["files"] != runs[0]["files"]
                           for r in runs[1:]):
                        R.error("L2 %s: tre esecuzioni diverse" % tag)
                    else:
                        R.count("L2 lavori identici su tre esecuzioni")
                    esito = runs[0]["line"].split()[0]
                    for cn in ("certificato.txt", "certificato.bin"):
                        if cn in runs[0]["files"] and esito in ("NON_PERDE", "PERDE"):
                            certs.append((esito, goal, fen, os.path.join(runs[0]["dir"], cn), None,
                                          ("kingsrow2", db) if db else None, None))
                    # L3: the factors written by the dump are the model's
                    for ta, tb in ((1, 1), (3, 8)):
                        dp = os.path.join(w, tag + "_%d_%d.dump" % (ta, tb))
                        r = job(w, tag + "_d%d" % ta, fen, goal, ["--lab2-modello", MODEL, "--lab2-tau", "%d/%d" % (ta, tb),
                                                               "--lab2-dump", dp, "--lab2-dump-gruppi", "50"], budget, db)
                        if r is None:
                            continue
                        h, rows = dati.leggi(dp)
                        sp, sd = m.factors(rows["f"].astype(np.int64))
                        ok = (modello.s16(modello.tau(sp, ta, tb)) == rows["sp16"]).all() and \
                             (modello.s16(modello.tau(sd, ta, tb)) == rows["sd16"]).all()
                        R.count("L3 righe con i fattori del modello", len(rows)) if ok else R.error("L3 %s: fattori diversi" % tag)
                    # L4: dump without a model = the old search
                    a = job(w, tag + "_v", fen, goal, [], budget, db)
                    b = job(w, tag + "_vd", fen, goal, ["--lab2-dump", os.path.join(w, tag + "_v.dump")], budget, db)
                    if a and b:
                        if a["line"] != b["line"] or a["stats"] != b["stats"] or a["files"] != b["files"]:
                            R.error("L4 %s: il resoconto per l'addestramento cambia la ricerca" % tag)
                        else:
                            R.count("L4 lavori identici con e senza resoconto")
        for (rc, line), c in zip(verify_many(A.verify, certs), certs):
            R.count("certificati VALIDO") if rc == 0 and line.startswith("VALIDO") else R.error("certificato rifiutato: %s %s" % (c[2], line))
    sys.exit(R.finish())


if __name__ == "__main__":
    main()
