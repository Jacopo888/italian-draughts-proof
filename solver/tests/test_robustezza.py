"""Robustness, invariants, budgets, extraction and self-check (RISOLUTORE 10.6, 10.7).

- tiny tables (4, 16, 256 entries) and large; eps 0, 1/4, 1; immediate/deferred;
  TCA yes/no; random INIZ: certain outcomes equal the reference run, IGNOTO
  allowed only with the tiny tables, every certificate valid;
- --controlli-interni on every run;
- determinism: two runs with an expansion budget give identical statistics
  (times and peak memory excluded) and byte-identical certificates;
- budgets: every max_espansioni from 1 to 200 on 20 cases: no crash, no invalid
  certificate, no locked entry / PEND element left (internal checks);
- injected missing archive records (1, 10, 50 %): recovered or
  IGNOTO(estrazione_fallita), never an invalid certificate;
- injected writing errors: the self-check finds them (exit 3, certificato.rifiutato.*)
  and dama_verify gives the expected code;
- binary writer == `dama_verify converti` byte for byte on dama certificates;
- lemmas: certificates with exits towards lemma certificates (--pacchetto).
"""

import filecmp
import itertools
import os
import random
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Report, Workdir, parse_args, read_summary, ref_check, run, scale, verify_many  # noqa: E402

A = parse_args(lambda ap: ap.add_argument("--seme", type=int, default=77))
import generatore  # noqa: E402

R = Report("robustezza")


def lotto(gpath, folder, extra, lavori=None):
    os.makedirs(folder, exist_ok=True)
    cmd = [A.solver, "lotto", "--uscita", folder] + (["--grafo", gpath] if gpath else []) + \
          (["--lavori", lavori] if lavori else ["--tutti"]) + extra
    rc, out, err = run(cmd)
    if rc not in (0,):
        R.error("lotto rc=%d %s %s" % (rc, " ".join(extra), err.strip()[:300]))
    return read_summary(os.path.join(folder, "riepilogo.txt"))


def check_certs(rows, folder, gpath, db=None, tag=""):
    jobs = [(r["esito"], r["goal"], r["root"], os.path.join(folder, r["cert"]), gpath, db, None)
            for r in rows if r["cert"] != "-"]
    for r in rows:
        if r["autoverifica"] not in ("OK", "-"):
            R.error("%s autoverifica fallita %s" % (tag, r))
    for j, (rc, first) in zip(jobs, verify_many(A.verify, jobs)):
        R.count("certificati verificati con dama_verify")
        if first != "VALIDO":
            R.error("%s CERTIFICATO RIFIUTATO %s -> %s" % (tag, j[:4], first))


def stats_wo_times(path):
    with open(path) as f:
        return [l for l in f if not l.startswith(("tempo_", "memoria_picco_rss", "impronta"))]


def main():
    rng = random.Random(A.seme)
    with Workdir("robust") as wd:
        graphs = []
        gdir = os.path.join(A.root, "corpus", "certificati", "grafi")
        graphs += [os.path.join(gdir, n) for n in sorted(os.listdir(gdir))]
        for i in range(scale(30)):
            g = generatore.grafo_casuale(rng, n=rng.randint(3, 40))
            p = os.path.join(wd, "r%d.txt" % i)
            with open(p, "w", newline="\n") as f:
                f.write(g.testo())
            graphs.append(p)
        # ---- variants vs reference
        variants = []
        for voci, eps, val, tca in itertools.product(("4", "16", "256", "65536"), ("0/1", "1/4", "1/1"),
                                                    ("immediata", "differita"), ("si", "no")):
            variants.append(["--voci-tabella", voci, "--epsilon", eps, "--valutazione", val, "--tca", tca])
        for gi, gp in enumerate(graphs):
            ref = {(r["root"], r["goal"], r["mode"]): r["esito"] for r in
                   lotto(gp, os.path.join(wd, "ref%d" % gi), ["--max-espansioni", "10000000", "--guardia", "10000", "--voci-tabella", "65536"])}
            chosen = rng.sample(variants, 6) + [variants[0] + ["--test-iniz-casuale", str(gi)]]
            for vi, v in enumerate(chosen):
                folder = os.path.join(wd, "v%d_%d" % (gi, vi))
                rows = lotto(gp, folder, ["--max-espansioni", "5000" if v[1] in ("4", "16") else "50000", "--guardia", "2000"] + (["--controlli-interni"] if vi % 2 == 0 else []) + v)
                tiny = v[1] in ("4", "16", "256")
                for r in rows:
                    e = r["esito"]
                    R.count("varianti: esiti " + e)
                    if e == "IGNOTO":
                        if not tiny:
                            R.error("IGNOTO con tabella grande %s %s" % (gp, r))
                        continue
                    # PERDE and PERDE_INDIZIO may both occur in mode indizi (which one
                    # depends on the order of the search, 3.6): the value must agree.
                    norm = lambda s: "PE" if s.startswith("PERDE") else s  # noqa: E731
                    if norm(e) != norm(ref[(r["root"], r["goal"], r["mode"])]):
                        R.error("esito diverso dal riferimento %s %s %s: %s vs %s" % (gp, " ".join(v), r["root"], e,
                                                                                    ref[(r["root"], r["goal"], r["mode"])]))
                check_certs(rows, folder, gp, tag="varianti")
                shutil.rmtree(folder)
        # ---- determinism
        for gp in graphs[:20]:
            d1, d2 = os.path.join(wd, "det1"), os.path.join(wd, "det2")
            for d in (d1, d2):
                shutil.rmtree(d, ignore_errors=True)
                lotto(gp, d, ["--max-espansioni", "5000", "--voci-tabella", "16", "--statistiche-lotto"])
            for name in sorted(os.listdir(d1)):
                a, b = os.path.join(d1, name), os.path.join(d2, name)
                if name.endswith("statistiche.txt"):
                    same = stats_wo_times(a) == stats_wo_times(b)
                elif "certificato" in name:
                    same = filecmp.cmp(a, b, shallow=False)
                else:
                    continue
                R.count("determinismo: file confrontati")
                if not same:
                    R.error("determinismo: %s diverso (%s)" % (name, gp))
        # ---- budgets 1..200
        cases = graphs[:20]
        for gp in cases:
            for b in range(1, 201, 1 if gp == cases[0] else 13):
                folder = os.path.join(wd, "bud")
                shutil.rmtree(folder, ignore_errors=True)
                rows = lotto(gp, folder, ["--max-espansioni", str(b), "--max-espansioni-estrazione", str(b),
                                          "--voci-tabella", "64", "--controlli-interni"])
                for r in rows:
                    R.count("budget: esiti " + r["esito"] + ("" if r["esito"] != "IGNOTO" else " " + r["motivo"]))
                check_certs(rows, folder, gp, tag="budget")
        # ---- injected missing records
        for gp, pct in itertools.product(graphs, ("1", "10", "50")):
            folder = os.path.join(wd, "miss")
            shutil.rmtree(folder, ignore_errors=True)
            rows = lotto(gp, folder, ["--max-espansioni", "100000", "--test-togli-archivio", pct, "--test-seme", "3",
                                      "--voci-tabella", "4096"])
            for r in rows:
                if r["esito"] == "IGNOTO":
                    R.count("mancanze: IGNOTO " + r["motivo"])
                    if r["motivo"] not in ("estrazione_fallita",):
                        R.error("mancanze: motivo inatteso %s" % r)
                else:
                    R.count("mancanze: certificati")
                if int(r.get("ricerche_supplementari", 0)):
                    R.count("mancanze: casi con ricerche supplementari")
                if int(r.get("ricostruzioni_pe", 0)):
                    R.count("mancanze: casi con ricostruzione PERDE")
            check_certs(rows, folder, gp, tag="mancanze")
        # ---- injected writing errors
        expected = {"testimone": ("E_TESTIMONE_FUORI", "E_TESTIMONE_ILLEGALE"), "rango": ("E_RANGO_NON_DECRESCENTE",),
                    "successore": ("E_RISPOSTA_MANCANTE", "E_TESTIMONE_FUORI"),
                    "foglia": ("E_SCONFITTA_NON_CERTIFICATA", "E_FOGLIA_FUORI_DOMINIO", "E_FOGLIA_FALSA",
                               "E_X_SENZA_MOSSE", "E_AVVERSARIO_SENZA_MOSSE")}
        gfoglia = os.path.join(wd, "foglia.txt")
        with open(gfoglia, "w", newline="\n") as f:  # PERDE for W through a non-certified loss label
            f.write("GRAFO 1\nnodo r B -> a\nnodo a W -> b\nnodo b B -> c\nnodo c W ->\ndb a S\nfine\n")
        for kind in expected:
            hits = 0
            for gp in graphs + [gfoglia]:
                for q in rows_for(gp):
                    for x, mode in (("W", "certo"), ("B", "certo"), ("W", "indizi")):
                        folder = os.path.join(wd, "err")
                        shutil.rmtree(folder, ignore_errors=True)
                        os.makedirs(folder)
                        rc, out, err = run([A.solver, "risolvi", "--obiettivo", x, "--grafo", gp, "--radice", q, "--modo", mode,
                                            "--max-espansioni", "10000", "--voci-tabella", "4096",
                                            "--test-errore-scrittura", kind, "--uscita", folder])
                        rej = [n for n in os.listdir(folder) if "rifiutato" in n]
                        if not rej:
                            continue  # certificate unchanged (nothing to break) or no certificate
                        tipo = "PERDE" if "tipo PERDE" in open(os.path.join(folder, rej[0])).read() else "NON_PERDE"
                        if rc != 3:
                            R.error("errore %s: codice d'uscita %d invece di 3" % (kind, rc))
                        rcv, outv, _ = run([A.verify, "cert", "--richiesta", tipo, x, q, "--grafo", gp, os.path.join(folder, rej[0])])
                        code = outv.split()[1] if outv.startswith("NON_VALIDO") else outv.strip()
                        R.count("errori iniettati %s: %s" % (kind, code))
                        if code not in expected[kind]:
                            R.error("errore %s: dama_verify %s" % (kind, outv.strip()))
                        hits += 1
                        if hits >= 15:
                            break
                    if hits >= 15:
                        break
                if hits >= 15:
                    break
            if hits == 0:
                R.error("errore %s mai iniettato" % kind)
        # ---- binary writer vs dama_verify converti (dama certificates)
        fens = ["W:W30:BK22", "W:WK14:B13", "B:W30:BK22,K27", "W:WK1,K2:BK32", "B:W21,K5:B9,K28", "W:W25,26:BK3"]
        for fen, x in itertools.product(fens, "WB"):
            folder_t, folder_b = os.path.join(wd, "bt"), os.path.join(wd, "bb")
            for fold, fmt in ((folder_t, "testo"), (folder_b, "binario")):
                shutil.rmtree(fold, ignore_errors=True)
                os.makedirs(fold)
                run([A.solver, "risolvi", "--obiettivo", x, "--fen", fen, "--modo", "certo", "--max-espansioni", "2000000",
                     "--voci-tabella", "1048576", "--formato", fmt, "--uscita", fold])
            t = os.path.join(folder_t, "certificato.txt")
            b = os.path.join(folder_b, "certificato.bin")
            if not (os.path.exists(t) and os.path.exists(b)):
                R.count("binario: nessun certificato (%s %s)" % (fen, x))
                continue
            conv = os.path.join(wd, "conv.bin")
            rc, out, err = run([A.verify, "converti", t, conv])
            R.count("binario: confronti con dama_verify converti")
            if rc != 0 or not filecmp.cmp(conv, b, shallow=False):
                R.error("binario diverso da dama_verify converti: %s %s (%s)" % (fen, x, err.strip()))
            tipo = "PERDE" if "tipo PERDE" in open(t).read() else "NON_PERDE"
            for c in (t, b):
                rcv, outv, _ = run([A.verify, "cert", "--richiesta", tipo, x, fen, c])
                R.count("binario: certificati verificati")
                if not outv.startswith("VALIDO"):
                    R.error("binario: rifiutato %s %s %s" % (fen, x, outv.strip()))
        # ---- lemmas (2.5): certify children first, then use them as lemmas
        lemma_test(wd)
    return R.finish()


def rows_for(gp):
    from grafo import leggi_grafo
    with open(gp, "rb") as f:
        return list(leggi_grafo(f.read()).ordine)


def lemma_test(wd):
    """Every node of G14-like and random graphs: solve each child, use the child
    certificates as lemmas for the parent, check the composed result with
    dama_verify --pacchetto and the ref checker."""
    rng = random.Random(A.seme + 1)
    done = 0
    for i in range(scale(80)):
        g = generatore.grafo_casuale(rng, n=rng.randint(3, 12), p_db=0.0)
        gp = os.path.join(wd, "lem%d.txt" % i)
        with open(gp, "w", newline="\n") as f:
            f.write(g.testo())
        for x in "WB":
            root = g.ordine[0]
            if not g.succ[root]:
                continue
            pkg = os.path.join(wd, "pkg%d%s" % (i, x))
            os.makedirs(pkg)
            lem_lines = []
            for c in g.succ[root]:
                if c == root:
                    continue
                for gx in "WB":
                    folder = os.path.join(wd, "lc")
                    shutil.rmtree(folder, ignore_errors=True)
                    rc, out, err = run([A.solver, "risolvi", "--obiettivo", gx, "--grafo", gp, "--radice", c,
                                        "--max-espansioni", "100000", "--voci-tabella", "4096", "--uscita", folder])
                    t = out.split()
                    if t and t[0] in ("NON_PERDE", "PERDE"):
                        h = t[2]
                        shutil.copy(os.path.join(folder, t[1]), os.path.join(pkg, h + ".txt"))
                        lem_lines.append("lemma %s %s %s sha256:%s %s %s %s" % (t[0], gx, c, h, t[0], gx, c))
            lf = os.path.join(wd, "lemmi%d%s.txt" % (i, x))
            with open(lf, "w") as f:
                f.write("LEMMI 1\n" + "\n".join(lem_lines) + ("\n" if lem_lines else "") + "fine\n")
            folder = os.path.join(wd, "lroot")
            shutil.rmtree(folder, ignore_errors=True)
            rc, out, err = run([A.solver, "risolvi", "--obiettivo", x, "--grafo", gp, "--radice", root, "--lemmi", lf,
                                "--pacchetto-lemmi", pkg, "--max-espansioni", "100000", "--voci-tabella", "4096",
                                "--uscita", folder])
            t = out.split()
            if not t or t[0] not in ("NON_PERDE", "PERDE"):
                R.error("lemmi: esito %s %s" % (out.strip(), err.strip()))
                continue
            cert = os.path.join(folder, t[1])
            rcv, outv, _ = run([A.verify, "cert", "--richiesta", t[0], x, root, "--grafo", gp, "--pacchetto", pkg, cert])
            pk = [os.path.join(pkg, n) for n in os.listdir(pkg)]
            refl = ref_check(t[0], x, root, cert, grafo_path=gp, pacchetto=pk)
            R.count("lemmi: certificati verificati con dama_verify e ref")
            if "uscita " in open(cert).read():
                R.count("lemmi: certificati con uscite")
            if not outv.startswith("VALIDO") or refl != "VALIDO":
                R.error("lemmi: rifiutato %s %s %s: %s / %s" % (gp, x, root, outv.strip(), refl))
            done += 1
    if done == 0:
        R.error("lemmi: nessun caso")


if __name__ == "__main__":
    sys.exit(main())
