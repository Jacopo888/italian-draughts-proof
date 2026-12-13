"""How much work do the jobs of a target repeat? (docs/worklog/ENGINE_DIAGNOSIS.md, measurement)

The manager splits a target into jobs on the nodes two plies below the root; every job
searches alone, with its own table and archive, and nothing a job proves below its root
reaches the others.  This tool measures what sharing would save, with the solver's
experimental options --archivio-scrivi / --archivio-leggi (the NON_PERDE archive records
and the hint positions of a job, loaded by a later job before its search):

  for every target, the nodes D plies below the root (transpositions merged), in the
  order of the trusted generator; every node is ONE job with the same budget;
    senza:  every job alone (as the manager runs them);
    con:    the jobs one after the other, each loading the files written by all the
            jobs before it and writing its own.
  Reported per target: jobs, solved jobs and expansions in the two regimes; every
  certificate of the `con` regime is checked by dama_verify (the loaded records enter it).

    python3 -I -B condivisione.py --lista minipilota_scala.txt --solo a,b --solver S --verify V \
        --db DIR --budget 8000000 --profondita 2 --processi 28 --tmp $SCRATCH/cond --uscita $OUT/cond.json

With --verticale BP the question is the one of a split: the target itself is searched by one
job of BP expansions (unsolved, as the last attempt of a node that the manager then
splits), which writes its file; then every successor of the target is one job of --budget
expansions, alone (`senza`) and loading the parent's file (`con`).

Untrusted measurement tool.  The `con` regime of a target is sequential (a job needs the
files of those before it); targets run in parallel.
"""

import argparse
import concurrent.futures as cf
import json
import os
import shutil
import subprocess
import sys

RACC = ("--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4").split()


class Generatore:
    def __init__(self, verify):
        self.p = subprocess.Popen([verify, "batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)

    def succ(self, fen):
        self.p.stdin.write("succ %s\n" % fen)
        self.p.stdin.flush()
        out = []
        while True:
            r = self.p.stdout.readline()
            if not r:
                raise RuntimeError("dama_verify batch terminato")
            r = r.strip()
            if r == ".":
                return out
            if r.startswith("ERRORE"):
                raise RuntimeError("%s (%s)" % (r, fen))
            out.append(r)

    def chiudi(self):
        self.p.stdin.close()
        self.p.wait()


def foglie(gen, radice, profondita):
    livello = [radice]
    for _ in range(profondita):
        nuovi = []
        for n in livello:
            for c in gen.succ(n):
                if c not in nuovi:
                    nuovi.append(c)
        livello = nuovi
    return livello


def lavoro(a, fen, x, uscita, leggi, scrivi, extra):
    db = ["--db", "kingsrow2", a.db] if a.db else []
    cmd = [a.solver, "risolvi", "--fen", fen, "--obiettivo", x, "--modo", "indizi"] + db + [
        "--max-espansioni", str(a.budget), "--mib-tabella-max", "4096", "--mib-archivio", str(a.mib_archivio),
        "--uscita", uscita] + RACC + extra
    if leggi:
        cmd += ["--archivio-leggi", ",".join(leggi)]
    if scrivi:
        cmd += ["--archivio-scrivi", scrivi]
    p = subprocess.run(cmd, capture_output=True, text=True)
    st = {}
    try:
        for r in open(os.path.join(uscita, "statistiche.txt")):
            t = r.split()
            if len(t) == 2:
                st[t[0]] = t[1]
    except OSError:
        pass
    esito = (p.stdout.split() or ["?"])[0]
    ris = {"fen": fen, "esito": esito, "codice": p.returncode, "espansioni": int(st.get("espansioni", 0)),
           "archivio_np": int(st.get("archivio_np", 0)), "tempo": int(st.get("tempo_totale", 0)) / 1e6,
           "cpu": (int(st.get("tempo_cpu_utente", 0)) + int(st.get("tempo_cpu_sistema", 0))) / 1e6,
           "stderr": p.stderr.strip()[-200:]}
    if leggi is not None and esito in ("NON_PERDE", "PERDE"):
        cert = [f for f in os.listdir(uscita) if f in ("certificato.txt", "certificato.bin")]
        v = subprocess.run([a.verify, "cert", "--richiesta", esito, x, fen] + db + [os.path.join(uscita, cert[0])],
                           capture_output=True, text=True)
        ris["verifica"] = (v.stdout.splitlines() or ["-"])[0]
    shutil.rmtree(uscita, ignore_errors=True)
    return ris


def verticale(a, nome, fen, x, figli, extra):
    """The parent's job, then its children with and without the parent's file."""
    f = os.path.join(a.tmp, "%s_padre.arch" % nome)
    vecchio = a.budget
    padre = dict(vars(a))
    padre["budget"] = a.verticale
    pa = argparse.Namespace(**padre)
    r = {"padre": lavoro(pa, fen, x, os.path.join(a.tmp, "%s_padre" % nome), [], f, extra), "senza": [], "con": []}
    r["padre"]["file_byte"] = os.path.getsize(f) if os.path.exists(f) else 0
    assert a.budget == vecchio
    for i, c in enumerate(figli):
        r["senza"].append(lavoro(a, c, x, os.path.join(a.tmp, "%s_vs%d" % (nome, i)), None, None, extra))
        r["con"].append(lavoro(a, c, x, os.path.join(a.tmp, "%s_vc%d" % (nome, i)), [f] if os.path.exists(f) else [], None, extra))
    if os.path.exists(f):
        os.unlink(f)
    return r


def con(a, nome, x, nodi, extra):
    out, file = [], []
    for i, fen in enumerate(nodi):
        f = os.path.join(a.tmp, "%s_c%d.arch" % (nome, i))
        out.append(lavoro(a, fen, x, os.path.join(a.tmp, "%s_c%d" % (nome, i)), list(file), f, extra))
        if os.path.exists(f):
            out[-1]["file_byte"] = os.path.getsize(f)
            file.append(f)
    for f in file:
        os.unlink(f)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lista", required=True)
    ap.add_argument("--solo")
    ap.add_argument("--solver", required=True)
    ap.add_argument("--verify", required=True)
    ap.add_argument("--db", help="kingsrow2 folder (none: positions solved without a database)")
    ap.add_argument("--budget", type=int, default=8000000)
    ap.add_argument("--profondita", type=int, default=2)
    ap.add_argument("--mib-archivio", type=int, default=12288)
    ap.add_argument("--processi", type=int, default=28)
    ap.add_argument("--opzioni", default="", help="more solver options for every job")
    ap.add_argument("--verticale", type=int, default=0, metavar="BP",
                    help="the split of a node: the target with BP expansions, then its successors with and "
                         "without the parent's file")
    ap.add_argument("--tmp", required=True)
    ap.add_argument("--uscita", required=True)
    a = ap.parse_args()
    os.makedirs(a.tmp, exist_ok=True)
    solo = set(a.solo.split(",")) if a.solo else None
    extra = a.opzioni.split()
    gen = Generatore(a.verify)
    bersagli = []
    for riga in open(a.lista):
        t = riga.split("#", 1)[0].split()
        if not t or (solo is not None and t[0] not in solo):
            continue
        bersagli.append((t[0], t[1], t[2], foglie(gen, t[1], a.profondita)))
    if a.verticale:
        figli = {nome: gen.succ(fen) for nome, fen, _, _ in bersagli}
        gen.chiudi()
        ris = {}
        with cf.ThreadPoolExecutor(max_workers=a.processi) as ex:
            fs = {ex.submit(verticale, a, nome, fen, x, figli[nome], extra): nome for nome, fen, x, _ in bersagli}
            for f in cf.as_completed(fs):
                ris[fs[f]] = f.result()
                json.dump(ris, open(a.uscita, "w"), indent=0)
        risolto = ("NON_PERDE", "PERDE", "PERDE_INDIZIO")
        print("bersaglio padre(esito espansioni(M) record_NP file(MB)) figli | senza: risolti espansioni(M) | "
              "con: risolti espansioni(M) | rapporto espansioni | certificati con: validi/prodotti")
        for nome, _, _, _ in bersagli:
            r = ris[nome]
            p_, s, c = r["padre"], r["senza"], r["con"]
            es, ec = sum(j["espansioni"] for j in s), sum(j["espansioni"] for j in c)
            cert = [j for j in c if "verifica" in j]
            print(nome, p_["esito"], "%.1f" % (p_["espansioni"] / 1e6), p_["archivio_np"], "%.0f" % (p_["file_byte"] / 1e6),
                  len(s), "|", sum(j["esito"] in risolto for j in s), "%.1f" % (es / 1e6),
                  "|", sum(j["esito"] in risolto for j in c), "%.1f" % (ec / 1e6), "| %.2f" % (es / ec if ec else 0.0),
                  "| %d/%d" % (sum(j["verifica"] == "VALIDO" for j in cert), len(cert)))
        return 0
    gen.chiudi()
    ris = {}
    with cf.ThreadPoolExecutor(max_workers=a.processi) as ex:
        # every job of the `senza` regime is independent: one task per job; one task per target for `con`
        fs = {}
        for nome, fen, x, nodi in bersagli:
            ris[nome] = {"fen": fen, "obiettivo": x, "nodi": len(nodi), "senza": [None] * len(nodi), "con": None}
            fs[ex.submit(con, a, nome, x, nodi, extra)] = (nome, "con", None)
        for nome, fen, x, nodi in bersagli:
            for i, n in enumerate(nodi):
                fs[ex.submit(lavoro, a, n, x, os.path.join(a.tmp, "%s_s%d" % (nome, i)), None, None, extra)] = (nome, "senza", i)
        for f in cf.as_completed(fs):
            nome, regime, i = fs[f]
            if regime == "con":
                ris[nome]["con"] = f.result()
            else:
                ris[nome]["senza"][i] = f.result()
            json.dump(ris, open(a.uscita, "w"), indent=0)
    risolto = ("NON_PERDE", "PERDE", "PERDE_INDIZIO")
    print("bersaglio nodi | senza: risolti espansioni(M) cpu(s) | con: risolti espansioni(M) cpu(s) | rapporto espansioni | "
          "certificati con: validi/prodotti | byte dei file (M)")
    for nome, _, _, _ in bersagli:
        r = ris[nome]
        s, c = r["senza"], r["con"]
        es, ec = sum(j["espansioni"] for j in s), sum(j["espansioni"] for j in c)
        cert = [j for j in c if "verifica" in j]
        print(nome, r["nodi"], "|", sum(j["esito"] in risolto for j in s), "%.1f" % (es / 1e6), "%.0f" % sum(j["cpu"] for j in s),
              "|", sum(j["esito"] in risolto for j in c), "%.1f" % (ec / 1e6), "%.0f" % sum(j["cpu"] for j in c),
              "| %.2f" % (es / ec if ec else 0.0), "| %d/%d" % (sum(j["verifica"] == "VALIDO" for j in cert), len(cert)),
              "| %.0f" % (sum(j.get("file_byte", 0) for j in c) / 1e6))
        errori = [j for j in s + c if j["codice"] not in (0, 4)]
        if errori:
            print("  ERRORI:", len(errori), errori[0]["stderr"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
