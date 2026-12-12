"""Set V1 and cycle tests on abstract graphs (RISOLUTORE 10.1, 10.4, 10.6 in part, 10.4 C7).

--insieme obbligatori : C1 (review counter-example, all listed variants), C2, C3 (trap
                        of 4.6 case 5, with the mutation that must be rejected), C4
                        (mutation without lowering, must be rejected on some graph)
--insieme corpus      : the 15 graphs of corpus/certificati/grafi, every node, both
                        goals, both modes, with the guard/closure variants of C7
--insieme casuali     : seeded random graphs of ref/generatore.py (>= 3000 with 1-12
                        nodes, >= 500 cyclic with 13-200 nodes; DAMA_SOLVER_SCALA scales)

Truth: ref/oracolo.py. Every certificate: dama_verify cert --grafo AND the ref checker.
"""

import itertools
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Report, Workdir, parse_args, read_summary, ref_check, run, scale, verify_many

A = parse_args(lambda ap: (ap.add_argument("--insieme", required=True), ap.add_argument("--seme", type=int, default=20261113)))

import oracolo  # noqa: E402  (ref/, path set by parse_args)
import generatore  # noqa: E402
from grafo import leggi_grafo  # noqa: E402

R = Report("grafi_" + A.insieme)
BASE = ["--max-espansioni", "10000000", "--voci-tabella", "65536"]


def labels_true(g):
    vv = oracolo.valori_veri(g)
    for q, d in g.db.items():
        if d == "fuori":
            continue
        v, _cert = d
        side = g.tratto[q]
        true = "P" if vv[q][0] == "P" else ("V" if (vv[q][0] == "VW") == (side == "W") else "S")
        if v != true:
            return False
    return True


def expectations(g, row, sets, has_db, true_labels):
    """Checks of 10.1 on one result row; returns an error string or None."""
    q, x, mode, e = row["root"], row["goal"], row["mode"], row["esito"]
    NP, PE, NPc, PEc = sets[x]
    if e == "IGNOTO":
        return "IGNOTO (%s)" % row["motivo"]
    if not has_db:
        if (e == "NON_PERDE") != (q in NP) or (e == "PERDE") != (q in PE):
            return "esito %s, oracolo %s" % (e, "NP" if q in NP else "PE")
        return None
    if e == "NON_PERDE" and q not in NPc:
        return "NON_PERDE fuori da NPc"
    if e == "PERDE" and q not in PEc:
        return "PERDE fuori da PEc"
    if mode == "certo":
        if e == "PERDE_INDIZIO":
            return "PERDE_INDIZIO in modo certo"
        if q in NPc and q not in PEc and e != "NON_PERDE":
            return "nodo in NPc\\PEc ma esito %s" % e
        if q in PEc and q not in NPc and e != "PERDE":
            return "nodo in PEc\\NPc ma esito %s" % e
    else:
        if true_labels:
            if (e == "NON_PERDE") != (q in NP):
                return "etichette vere: esito %s, oracolo %s" % (e, "NP" if q in NP else "PE")
            if (e in ("PERDE", "PERDE_INDIZIO")) != (q in PE):
                return "etichette vere: esito %s, oracolo PE" % e
    return None


class Checker:
    """Collects certificates and verifies them in batches with both checkers."""

    def __init__(self):
        self.jobs = []
        self.seen = set()

    def add(self, row, folder, grafo, expect_valid=True, tag=""):
        if row["cert"] == "-":
            return
        if row["autoverifica"] != "OK":
            R.error("%s autoverifica fallita: %s" % (tag, row))
            return
        tipo = row["esito"]
        key = (row["hash"], tipo, row["goal"], row["root"], grafo)
        if key in self.seen:
            R.count("certificati duplicati (gia' verificati)")
            return
        self.seen.add(key)
        self.jobs.append((tipo, row["goal"], row["root"], os.path.join(folder, row["cert"]), grafo, expect_valid, tag))

    def flush(self):
        if not self.jobs:
            return
        res = verify_many(A.verify, [(t, g, r, c, gr, None, None) for (t, g, r, c, gr, _, _) in self.jobs])
        for (tipo, goal, root, cert, grafo, ev, tag), (rc, first) in zip(self.jobs, res):
            R.count("certificati verificati con dama_verify")
            refline = ref_check(tipo, goal, root, cert, grafo_path=grafo)
            R.count("certificati verificati con ref")
            ok_v = first == "VALIDO"
            ok_r = refline == "VALIDO"
            if ok_v != ok_r:
                R.error("%s verdetti diversi: dama_verify '%s', ref '%s' (%s)" % (tag, first, refline, cert))
            if ev and not ok_v:
                R.error("%s CERTIFICATO RIFIUTATO: %s %s %s -> %s (%s)" % (tag, tipo, goal, root, first, cert))
                with open(cert) as f:
                    print(f.read())
            if not ev and ok_v:
                R.error("%s certificato errato accettato (%s)" % (tag, cert))
        self.jobs = []


CHK = Checker()


def oracle_sets(g):
    return {x: (oracolo.np_set(g, x), oracolo.pe_set(g, x)[0], oracolo.npc_set(g, x), oracolo.pec_set(g, x)[0])
            for x in "WB"}


def solve_graph(gpath, folder, extra, g=None, tag="", check_expect=True):
    os.makedirs(folder, exist_ok=True)
    rc, out, err = run([A.solver, "lotto", "--grafo", gpath, "--tutti", "--uscita", folder] + BASE + extra)
    if rc not in (0,):
        R.error("%s lotto rc=%d %s" % (tag, rc, err.strip()[:300]))
    rows = read_summary(os.path.join(folder, "riepilogo.txt"))
    if g is None:
        with open(gpath, "rb") as f:
            g = leggi_grafo(f.read())
    if check_expect:
        sets = oracle_sets(g)
        has_db = any(d != "fuori" for d in g.db.values())
        tl = labels_true(g)
        for row in rows:
            R.count("esiti " + row["esito"])
            msg = expectations(g, row, sets, has_db, tl)
            if msg:
                R.error("%s %s %s %s %s: %s" % (tag, gpath, row["root"], row["goal"], row["mode"], msg))
    for row in rows:
        CHK.add(row, folder, gpath, tag=tag)
    return rows


def write_graph(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


# ---------------------------------------------------------------- mandatory graphs
def mandatory(wd):
    # C1: counter-example of the review, all permutations of the successor order,
    # immediate/deferred, TCA yes/no, eps 0 and 1/4, table of 4 and 2^16 entries.
    for order in (("b", "t"), ("t", "b")):
        gtext = "GRAFO 1\nnodo a B -> %s %s\nnodo b W -> a\nnodo t W ->\nfine\n" % order
        gpath = os.path.join(wd, "c1_%s%s.txt" % order)
        write_graph(gpath, gtext)
        for val, tca, eps, voci in itertools.product(("immediata", "differita"), ("si", "no"), ("0/1", "1/4"), ("4", "65536")):
            folder = os.path.join(wd, "c1_%s%s_%s_%s_%s_%s" % (order + (val, tca, eps.replace("/", "_"), voci)))
            extra = ["--valutazione", val, "--tca", tca, "--epsilon", eps, "--voci-tabella", voci,
                     "--controlli-interni", "--statistiche-lotto"]
            rows = solve_graph(gpath, folder, extra, tag="C1")
            for row in rows:
                st = read_stats(os.path.join(folder, "j%d_statistiche.txt" % row["i"]))
                if row["goal"] == "W":
                    R.count("C1 esiti PERDE per G_W" if row["esito"] == "PERDE" else "C1 esiti diversi da PERDE")
                    if row["esito"] != "PERDE":
                        R.error("C1 %s %s: esito %s" % (order, row["root"], row["esito"]))
                    if st["archivio_np"] != 0:
                        R.error("C1: record NON_PERDE in archivio per G_W (%s)" % row)
                if (order == ("b", "t") and val == "differita" and row["root"] == "a" and row["goal"] == "W"):
                    R.count("C1 (B,T) differita: condizionali_scartati >= 1")
                    if st["condizionali_scartati"] < 1:
                        R.error("C1: condizionali_scartati = 0 nell'ordine (B, T) differito")
    CHK.flush()
    # C5 (in place of the figures of the papers, not transcribed): an 8-node random
    # graph on which df-pn without TCA cycles forever (n0, goal W, mode certo);
    # with TCA off it must be solved through STALLO + CHIUSURA, with TCA on directly.
    gpath = os.path.join(os.path.dirname(os.path.abspath(__file__)), "grafi", "c5_ciclo_senza_tca.txt")
    for tca in ("no", "si"):
        folder = os.path.join(wd, "c5_" + tca)
        rows = solve_graph(gpath, folder, ["--tca", tca, "--guardia", "100000", "--statistiche-lotto"], tag="C5")
        for row in rows:
            if row["root"] == "n0" and row["goal"] == "W" and row["mode"] == "certo":
                st = read_stats(os.path.join(folder, "j%d_statistiche.txt" % row["i"]))
                print("  C5 tca %s: esito %s, espansioni %d, stalli %d" % (tca, row["esito"], st["espansioni"], st["stalli"]))
                if tca == "no":
                    R.count("C5 risolto tramite stallo e chiusura" if st["stalli"] >= 1 else "C5 senza stalli")
                    if st["stalli"] < 1:
                        R.error("C5: atteso almeno uno stallo con TCA spento")
    CHK.flush()
    # C2: variant without exit (case 4): NON_PERDE with component {A, B}
    gpath = os.path.join(wd, "c2.txt")
    write_graph(gpath, "GRAFO 1\nnodo a B -> b t\nnodo b W -> a\nnodo t B ->\nfine\n")
    for val in ("immediata", "differita"):
        rows = solve_graph(gpath, os.path.join(wd, "c2_" + val), ["--valutazione", val, "--controlli-interni"], tag="C2")
        for row in rows:
            if row["goal"] == "W" and row["root"] == "a":
                with open(os.path.join(wd, "c2_" + val, row["cert"])) as f:
                    text = f.read()
                ok = row["esito"] == "NON_PERDE" and "tutte a" in text and "scelta b a" in text
                R.count("C2 componente {A, B}")
                if not ok:
                    R.error("C2: atteso NON_PERDE con tutte a, scelta b a: %s" % text)
    CHK.flush()
    # C3: the trap of case 5 (m before t in the line of b), deferred evaluation
    gpath = os.path.join(wd, "c3.txt")
    write_graph(gpath, "GRAFO 1\nnodo a W -> b m\nnodo b B -> m t\nnodo m B -> a b\nnodo t W ->\nfine\n")
    for val, tca in itertools.product(("immediata", "differita"), ("si", "no")):
        solve_graph(gpath, os.path.join(wd, "c3_%s_%s" % (val, tca)),
                    ["--valutazione", val, "--tca", tca, "--controlli-interni"], tag="C3")
    CHK.flush()
    # C3 mutation: keep the elements with cond < d at truncation -> the checker must refuse.
    # With INIZ = (1, 1) the thresholds of 3.6 make b exit at once (pn(b) = 2 >= th_p = 2),
    # so the order of the walk-through of 4.6 case 5 is not the one df-pn follows;
    # seeded random INIZ values are tried until that order (or another failing one) occurs.
    out, err, cert = "", "", ""
    for seed in ["base"] + [str(s) for s in range(200)]:
        folder = os.path.join(wd, "c3_mut_" + seed)
        os.makedirs(folder)
        rc, out, err = run([A.solver, "risolvi", "--obiettivo", "W", "--grafo", gpath, "--radice", "a",
                            "--valutazione", "differita", "--max-espansioni", "1000", "--voci-tabella", "64",
                            "--test-mutazione", "conserva", "--estrazione-ingenua", "--uscita", folder] +
                           ([] if seed == "base" else ["--test-iniz-casuale", seed]))
        cert = os.path.join(folder, "certificato.rifiutato.txt")
        if os.path.exists(cert):
            print("  C3 mutazione sul grafo di 4.6 caso 5: INIZ %s" % seed)
            break
    R.count("C3 mutazione 'conserva' eseguita")
    if out.split()[0:1] == ["PERDE"] or not os.path.exists(cert):
        R.error("C3: la mutazione non ha prodotto il certificato sbagliato atteso (%s %s)" % (out.strip(), err.strip()))
    else:
        rcv, outv, _ = run([A.verify, "cert", "--richiesta", "NON_PERDE", "W", "a", "--grafo", gpath, cert])
        first = outv.splitlines()[0] if outv else ""
        print("  C3 mutazione: risolutore '%s', dama_verify: %s" % (out.strip(), first))
        refl = ref_check("NON_PERDE", "W", "a", cert, grafo_path=gpath)
        if not first.startswith("NON_VALIDO") or not refl.startswith("NON_VALIDO"):
            R.error("C3: il certificato della mutazione non e' stato rifiutato: %s / %s" % (first, refl))
        else:
            R.count("C3 mutazione rifiutata da dama_verify e ref")
            if "E_RISPOSTA_MANCANTE" in first:
                R.count("C3 mutazione rifiutata con E_RISPOSTA_MANCANTE (come previsto in 4.6)")
    # C3 variants: chains of 2-6 ancestors with crossed back edges and losing exits
    rng = random.Random(A.seme)
    for i in range(scale(150)):
        k = rng.randint(2, 6)
        g = chain_graph(rng, k)
        gpath = os.path.join(wd, "c3v_%d.txt" % i)
        write_graph(gpath, g.testo())
        solve_graph(gpath, os.path.join(wd, "c3v_%d" % i),
                    ["--valutazione", rng.choice(["immediata", "differita"]), "--controlli-interni"], g=g, tag="C3v")
        if len(CHK.jobs) > 400:
            CHK.flush()
    CHK.flush()
    # C3/C4 mutations on generated graphs: each must be refused on at least one graph.
    # The mutated solver writes its (wrong) certificate as certificato.rifiutato.*
    # when its own self-check catches it; dama_verify must refuse that file.
    # C3: random graphs and chains; C4: the family below (a sibling proved inside
    # the subtree of a conditional node, then an ancestor truncated; RISOLUTORE
    # 4.4.2 rule 4, second case), with seeded random INIZ to vary the order.
    c4 = ("GRAFO 1\nnodo r0 W -> r s\nnodo r B -> p u\nnodo p W -> q w\nnodo q B -> x r\nnodo x B -> q w\n"
          "nodo w B ->\nnodo u W -> u2\nnodo u2 B -> u3\nnodo u3 W ->\nnodo s B -> x\nfine\n")
    c4path = os.path.join(wd, "c4.txt")
    write_graph(c4path, c4)
    for seed in range(40):  # the correct solver on the C4 family
        solve_graph(c4path, os.path.join(wd, "c4_%d" % seed), ["--valutazione", "differita", "--test-iniz-casuale",
                                                                 str(seed), "--controlli-interni"], tag="C4")
    CHK.flush()
    for mut in ("conserva", "senza-abbassamento"):
        found = None
        rng = random.Random(A.seme + 7)
        tried = 0
        for i in range(600):
            if mut == "senza-abbassamento":
                gpath, seed = c4path, i
            else:
                g = chain_graph(rng, rng.randint(2, 6)) if i % 2 else generatore.grafo_casuale(rng, p_db=0.0)
                gpath, seed = os.path.join(wd, "mut_%s_%d.txt" % (mut, i)), i
                write_graph(gpath, g.testo())
            folder = os.path.join(wd, "mut_%s_%d" % (mut, i))
            os.makedirs(folder)
            run([A.solver, "lotto", "--grafo", gpath, "--tutti", "--modi", "indizi", "--obiettivi", "W", "--uscita", folder,
                 "--valutazione", "differita", "--test-mutazione", mut, "--estrazione-ingenua",
                 "--test-iniz-casuale", str(seed)] + BASE)
            tried += 1
            for row in read_summary(os.path.join(folder, "riepilogo.txt")):
                if row["autoverifica"] != "FALLITA":
                    continue
                cert = os.path.join(folder, row["cert"])
                tipo = "PERDE" if "tipo PERDE" in open(cert).read() else "NON_PERDE"
                rcv, outv, _ = run([A.verify, "cert", "--richiesta", tipo, row["goal"], row["root"], "--grafo", gpath, cert])
                refl = ref_check(tipo, row["goal"], row["root"], cert, grafo_path=gpath)
                if outv.startswith("NON_VALIDO") and refl.startswith("NON_VALIDO"):
                    found = (gpath, row, outv.splitlines()[0], seed)
                    break
                R.error("mutazione %s: autoverifica fallita ma dama_verify '%s', ref '%s'" % (mut, outv.strip(), refl))
            if found:
                break
        if not found:
            R.error("mutazione %s: nessun certificato rifiutato su %d prove" % (mut, tried))
        else:
            R.count("mutazione %s: certificato rifiutato da dama_verify e ref" % mut)
            print("  mutazione %s (prova %d, seme INIZ %d): %s %s -> %s" % (mut, tried, found[3], found[0], found[1]["root"], found[2]))


def chain_graph(rng, k):
    """C3-like variant: a path of k+1 ancestors, back edges to random ancestors
    (crossed dependencies), some losing exits for X (W)."""
    g = generatore.Grafo()
    names = ["c%d" % i for i in range(k + 1)] + ["t%d" % i for i in range(k + 1)]
    sides = {}
    succ = {}
    for i in range(k + 1):
        sides["c%d" % i] = rng.choice("WB")
        s = []
        if i < k:
            s.append("c%d" % (i + 1))
        for _ in range(rng.randint(1, 2)):
            s.append("c%d" % rng.randint(0, i))  # back edge (or self-loop)
        if rng.random() < 0.6:
            s.append("t%d" % i)
        rng.shuffle(s)
        succ["c%d" % i] = list(dict.fromkeys(s))
        sides["t%d" % i] = rng.choice("WB")
        succ["t%d" % i] = []
    for q in names:
        g.aggiungi(q, sides[q], succ[q])
    return g


def read_stats(path):
    d = {}
    with open(path) as f:
        for line in f:
            t = line.split()
            if len(t) == 2 and t[1].isdigit():
                d[t[0]] = int(t[1])
    return d


# ---------------------------------------------------------------- corpus graphs
def corpus(wd):
    gdir = os.path.join(A.root, "corpus", "certificati", "grafi")
    for name in sorted(os.listdir(gdir)):
        gpath = os.path.join(gdir, name)
        for L, Q in itertools.product(("1", "10", "1000000"), ("1", "64")):
            for val in ("immediata", "differita"):
                folder = os.path.join(wd, "%s_%s_%s_%s" % (name, L, Q, val))
                extra = ["--guardia", L, "--espansioni-forzate", Q, "--valutazione", val, "--controlli-interni",
                         "--statistiche-lotto"]
                rows = solve_graph(gpath, folder, extra, tag="corpus")
                if L == "1":
                    for row in rows:
                        st = read_stats(os.path.join(folder, "j%d_statistiche.txt" % row["i"]))
                        R.count("C7 L=1 casi" )
                        if st["chiusure"] >= 1:
                            R.count("C7 L=1 casi passati per la chiusura")
        CHK.flush()


# ---------------------------------------------------------------- random graphs
VARIANTS = [
    [],
    ["--valutazione", "differita"],
    ["--tca", "no"],
    ["--epsilon", "1/4"],
    ["--epsilon", "1/1", "--valutazione", "differita"],
    ["--test-iniz-casuale", "{seed}"],
    ["--guardia", "1", "--espansioni-forzate", "1"],
    ["--guardia", "10", "--espansioni-forzate", "64", "--tca", "no"],
    ["--controlli-interni"],
]


def random_graphs(wd):
    rng = random.Random(A.seme)
    n_small, n_big = scale(3000), scale(500)
    for i in range(n_small + n_big):
        if i < n_small:
            g = generatore.grafo_casuale(rng)
        else:
            g = generatore.grafo_casuale(rng, n=rng.randint(13, 200))
        gpath = os.path.join(wd, "g%05d.txt" % i)
        write_graph(gpath, g.testo())
        extra = [v.replace("{seed}", str(i)) for v in VARIANTS[i % len(VARIANTS)]]
        folder = os.path.join(wd, "g%05d" % i)
        solve_graph(gpath, folder, extra, g=g, tag="casuale[%s]" % " ".join(extra))
        R.count("grafi 1-12 nodi" if i < n_small else "grafi 13-200 nodi")
        if len(CHK.jobs) >= 2000:
            CHK.flush()
            cleanup(wd, keep=i)
            print("  ... %d grafi" % (i + 1), flush=True)
    CHK.flush()


def cleanup(wd, keep):
    import shutil
    for name in os.listdir(wd):
        shutil.rmtree(os.path.join(wd, name), ignore_errors=True) if os.path.isdir(os.path.join(wd, name)) else os.remove(os.path.join(wd, name))


def main():
    with Workdir("grafi_" + A.insieme) as wd:
        if A.insieme == "obbligatori":
            mandatory(wd)
        elif A.insieme == "corpus":
            corpus(wd)
        elif A.insieme == "casuali":
            random_graphs(wd)
        else:
            print("insieme sconosciuto")
            return 2
    return R.finish()


if __name__ == "__main__":
    sys.exit(main())
