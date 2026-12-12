"""Tests of the certificate oracle and reference checker (docs/CERTIFICATI.md).
Run by `dama_ref.py selftest`.

Sizes of the random tests can be scaled with the environment variable
REF_CERT_SCALA (default 1.0; e.g. 5 for a longer run).
"""

import io
import os
import random
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import corpus  # noqa: E402
import estrai_corpus  # noqa: E402
import generatore as gen  # noqa: E402
import oracolo  # noqa: E402
from certificati import (IstanzaAstratta, IstanzaDama, TabellaFinta,  # noqa: E402
                         impronta_regole, impronta_testo, verifica)
from grafo import GrafoMalformato, leggi_grafo  # noqa: E402

SCALA = float(os.environ.get("REF_CERT_SCALA", "1"))


def n_(k):
    return max(1, int(k * SCALA))


def check(g, caso_or_cert, richiesta=None, pacchetto=()):
    if isinstance(caso_or_cert, gen.Caso):
        k = caso_or_cert
        return verifica(IstanzaAstratta(k.grafo), k.richiesta, k.principale.testo().encode(),
                        [p.testo().encode() for p in k.pacchetto])
    c = caso_or_cert
    return verifica(IstanzaAstratta(g), richiesta or (c.tipo, c.x, c.radice),
                    c.testo().encode(), [p.testo().encode() for p in pacchetto])


# ---------------------------------------------------------------------------
# Corpus files and true values of section 8
# ---------------------------------------------------------------------------

class TestCorpusFiles(unittest.TestCase):

    def test_corpus_on_disk_matches_specification(self):
        old = sys.stdout
        try:
            sys.stdout = io.StringIO()
            rc = estrai_corpus.main(["--controlla"])
            diff = sys.stdout.getvalue()
        finally:
            sys.stdout = old
        self.assertEqual(rc, 0, "corpus/certificati differs from CERTIFICATI.md:\n" + diff)

    def test_manifest_shape(self):
        rows = corpus.manifesto()
        self.assertGreaterEqual(len(rows), 120)
        ids = [r["caso"] for r in rows]
        self.assertEqual(len(ids), len(set(ids)))
        graphs = {r["grafo"] for r in rows if r["grafo"] != "-"}
        self.assertEqual(len(graphs), 15)


def valori_tsv():
    lines = corpus.leggi("VALORI.tsv").decode().split("\n")[1:]
    out = {}
    for line in lines:
        if line:
            g, q, side, v, gw, gb = line.split("\t")
            out.setdefault(g, {})[q] = (side, v, gw, gb)
    return out


class TestOracolo(unittest.TestCase):

    def grafo(self, name):
        return leggi_grafo(corpus.leggi("grafi/%s.txt" % name))

    def test_true_values_of_section_8(self):
        tab = valori_tsv()
        self.assertEqual(len(tab), 15)
        for name, rows in sorted(tab.items()):
            g = self.grafo(name)
            oracolo.controlla_dualita(g)
            vv = oracolo.valori_veri(g)
            self.assertEqual(set(rows), set(g.ordine), name)
            for q, (side, v, gw, gb) in rows.items():
                self.assertEqual(g.tratto[q], side, (name, q))
                self.assertEqual(vv[q], (v, gw, gb), (name, q))

    def test_certifiable_sets_stated_in_prose(self):
        # G04: "G_W: p, q NP (per espansione); G_B: p, q NP. Nessun nodo PE"
        vc = oracolo.valori_certificabili(self.grafo("g04"))
        self.assertEqual(vc, {"p": ("NP", "NP"), "q": ("NP", "NP")})
        # G10: "Insiemi certificabili per G_W: u, v NP+PE; w PE"
        vc = oracolo.valori_certificabili(self.grafo("g10"))
        self.assertEqual({q: vc[q][0] for q in vc}, {"u": "NP+PE", "v": "NP+PE", "w": "PE"})

    def test_ranks_of_g08(self):
        # "Ranghi dell'oracolo (6.3) per PERDE G_B: t 0; c 1; d 1; e 2; b 3; r 4; a 5."
        Z, rank = oracolo.pe_set(self.grafo("g08"), "B")
        self.assertEqual(rank, {"t": 0, "c": 1, "d": 1, "e": 2, "b": 3, "r": 4, "a": 5})

    def test_oracle_certificates_pass(self):
        # 6.5: for every node of NPc (PEc) the certificate built as in 6.2 (6.3) passes;
        # otherwise the oracle answers NESSUNO.
        for i in range(1, 16):
            g = self.grafo("g%02d" % i)
            for tipo in ("NON_PERDE", "PERDE"):
                for x in "WB":
                    Z = oracolo.npc_set(g, x) if tipo == "NON_PERDE" else oracolo.pec_set(g, x)[0]
                    for q in g.ordine:
                        t = oracolo.certificato(g, tipo, x, q)
                        self.assertEqual(t is not None, q in Z)
                        if t is not None:
                            e = verifica(IstanzaAstratta(g), (tipo, x, q), t.encode())
                            self.assertTrue(e.valido, (i, tipo, x, q, e.riga(), t))

    def test_output_format_6_6(self):
        lines = oracolo.stampa(self.grafo("g10"))
        self.assertEqual(lines, ["u PE NP", "v PE NP", "w PE NP", ".",
                                 "u NP+PE NP", "v NP+PE NP", "w PE NP", "."])


# ---------------------------------------------------------------------------
# Reference checker on the corpus
# ---------------------------------------------------------------------------

class TestCorpus(unittest.TestCase):

    def test_every_case(self):
        sub = corpus.sostituzioni()
        known = {r["caso"] for r in corpus.manifesto() if r["discrepanza"] != "-"}
        for row in corpus.manifesto():
            with self.subTest(caso=row["caso"]):
                e = corpus.esegui(row, sub=sub)
                got = (e.riga(), e.premesse)
                exp = corpus.atteso(row, sub)
                if row["caso"] in known:
                    # Known discrepancy: the entry is kept as written; the checker
                    # follows the normative definitions (see ref/README.md).
                    self.assertNotEqual(got, exp, "discrepancy no longer present")
                else:
                    self.assertEqual(got, exp)

    def test_placeholders_are_not_accepted(self):
        row = [r for r in corpus.manifesto() if r["caso"] == "R1-1"][0]
        e = corpus.esegui(row, sub={})
        self.assertFalse(e.valido)

    def test_cli_cert_and_corpus(self):
        import cli_certificati
        base = corpus.CORPUS
        out, err = io.StringIO(), io.StringIO()
        rc = cli_certificati.main("cert", ["--richiesta", "NON_PERDE", "W", "a",
                                           "--grafo", os.path.join(base, "grafi/g03.txt"),
                                           "--pacchetto", os.path.join(base, "cert/g03y.txt"),
                                           os.path.join(base, "cert/g03x.txt")], out, err)
        self.assertEqual(rc, 1)
        self.assertTrue(out.getvalue().startswith("NON_VALIDO E_USCITA_NON_COPERTA g03x l"))
        out = io.StringIO()
        rc = cli_certificati.main("cert", ["--richiesta", "NON_PERDE", "W", "r",
                                           "--grafo", os.path.join(base, "grafi/g09.txt"),
                                           os.path.join(base, "cert/g09c1.txt")], out, err)
        self.assertEqual((rc, out.getvalue()), (0, "VALIDO\nPREMESSA COERENZA grafo obiettivo W\n"))
        with tempfile.TemporaryDirectory() as d:
            bad = os.path.join(d, "g.txt")
            with open(bad, "w") as f:
                f.write("GRAFO 1\nnodo a W -> b\nfine\n")
            out = io.StringIO()
            rc = cli_certificati.main("cert", ["--richiesta", "NON_PERDE", "W", "a", "--grafo",
                                               bad, os.path.join(base, "cert/g01c1.txt")],
                                      out, err)
            self.assertEqual(rc, 2)
            self.assertTrue(out.getvalue().startswith("NON_VALIDO E_GRAFO_MALFORMATO"))
        out = io.StringIO()
        self.assertEqual(cli_certificati.main("corpus", [], out, err), 0, out.getvalue())


# ---------------------------------------------------------------------------
# Real positions (8.3)
# ---------------------------------------------------------------------------

class TestPosizioniReali(unittest.TestCase):

    def test_successors_stated_in_8_3(self):
        ist = IstanzaDama(None)
        stated = {
            "W:W30:BK26,K27": [],
            "W:W30:BK22": ["B:W26:BK22", "B:W27:BK22"],
            "B:W26:BK22": ["W:W:BK29"], "B:W27:BK22": ["W:W:BK31"],
            "W:W:BK29": [], "W:W:BK31": [],
            "W:WK14:B13": ["B:WK10:B13", "B:WK11:B13", "B:WK18:B13", "B:WK19:B13"],
            "B:WK18:B13": ["W:WK18:B17"],
            "W:WK18:B17": ["B:WK13:B17", "B:WK14:B17", "B:WK21:B17", "B:WK22:B17"],
            "B:WK21:B17": [],
            "B:WK14:B10": ["W:WK14:B13"],
        }
        for k, v in stated.items():
            self.assertEqual(ist.succ(k), v, k)      # "in quest'ordine di chiave"
        self.assertEqual(sorted(ist.succ("B:W30:BK22,K27")),
                         sorted(["W:W30:BK18,K27", "W:W30:BK19,K27", "W:W30:BK22,K23",
                                 "W:W30:BK22,K31", "W:W30:BK26,K27"]))

    def test_fake_table_domain_statements(self):
        tab = TabellaFinta(corpus.leggi("tabelle/t1.txt"))
        ist = IstanzaDama(None, tab)
        self.assertEqual(ist.foglia("B:WK14:B10"),
                         ("NON_FOGLIA", "l'altro giocatore avrebbe una presa"))
        self.assertEqual(ist.foglia("B:W30:BK22,K27"), ("NON_FOGLIA", "materiale non coperto"))
        self.assertEqual(ist.foglia("W:WK14:B13"), ("FOGLIA", "V", True))

    def test_true_values_by_oracle_on_reachable_graph(self):
        stated = {  # "G_W ..., G_B ..." of 8.3
            "W:W30:BK26,K27": ("PE", "NP"), "W:W30:BK22": ("PE", "NP"),
            "W:WK14:B13": ("NP", "PE"), "B:WK14:B10": ("NP", "PE"),
            "B:W30:BK22,K27": ("PE", "NP"),
        }
        for fen, (gw, gb) in stated.items():
            g, _, ids = gen.grafo_raggiungibile(fen)
            vv = oracolo.valori_veri(g)
            self.assertEqual(vv["n0"][1:], (gw, gb), fen)
            oracolo.controlla_dualita(g)


# ---------------------------------------------------------------------------
# Format details (5.2, 5.3, 7)
# ---------------------------------------------------------------------------

G = leggi_grafo("GRAFO 1\nnodo a W -> b\nnodo b B -> a c\nnodo c W ->\ndb b P\nfine\n")


def txt(body, tipo="NON_PERDE", x="B", radice="b", db="grafo", nome="t", header=None):
    head = header if header is not None else (
        "CERTIFICATO 1\nnome %s\nistanza astratta\ntipo %s\nobiettivo %s\nradice %s\n"
        "database %s\n" % (nome, tipo, x, radice, db))
    return (head + body).encode()


class TestFormato(unittest.TestCase):

    def run1(self, data, req=("NON_PERDE", "B", "b"), pac=(), g=G):
        return verifica(IstanzaAstratta(g), req, data, list(pac)).riga()

    def test_valid_base_and_line_ends_and_comments(self):
        good = txt("scelta b c   # comment\n\ttutte c\nfine\n")
        self.assertEqual(self.run1(good), "VALIDO")
        self.assertEqual(self.run1(good.replace(b"\n", b"\r\n")), "VALIDO")
        self.assertEqual(impronta_testo(good), impronta_testo(good.replace(b"\n", b"\r\n")))

    def test_header_errors(self):
        self.assertEqual(self.run1(txt("fine\n", header="CERTIFICATO 2\n")),
                         "NON_VALIDO E_VERSIONE %s -" % impronta_testo(b"CERTIFICATO 2\nfine\n"))
        self.assertTrue(self.run1(b"CERTIFICATO 1\nfine\n").startswith("NON_VALIDO E_FORMATO"))
        self.assertTrue(self.run1(txt("scelta b c\ntutte c\n")).startswith("NON_VALIDO E_FORMATO"))
        self.assertTrue(self.run1(txt("scelta b c\ntutte c\nfine\nx\n"))
                        .startswith("NON_VALIDO E_FORMATO"))
        self.assertTrue(self.run1(txt("tutte c\nrif 1 nome:z NON_PERDE B b\nscelta b c\nfine\n"))
                        .startswith("NON_VALIDO E_FORMATO"))
        # instance-specific lines (SCELTA: E_FORMATO)
        self.assertTrue(self.run1(txt("fine\n", db="finta " + "0" * 64))
                        .startswith("NON_VALIDO E_FORMATO"))

    def test_records(self):
        self.assertEqual(self.run1(txt("scelta b c rango 0\ntutte c\nfine\n")),
                         "NON_VALIDO E_RECORD_MALFORMATO t b")
        self.assertEqual(self.run1(txt("tutte c b\nscelta b c\nfine\n")),
                         "NON_VALIDO E_RECORD_MALFORMATO t c")
        req = ("PERDE", "W", "b")
        for k in ("01", "-1", "4294967296", "x"):
            self.assertEqual(self.run1(txt("scelta b c rango %s\ntutte c rango 0\nfine\n" % k,
                                           tipo="PERDE", x="W"), req),
                             "NON_VALIDO E_RECORD_MALFORMATO t b", k)
        self.assertEqual(self.run1(txt("scelta b c rango 4294967295\ntutte c rango 4294967294\n"
                                       "fine\n", tipo="PERDE", x="W"), req), "VALIDO")
        self.assertEqual(self.run1(txt("scelta b zz\nfine\n")), "NON_VALIDO E_NODO_NON_VALIDO t zz")
        self.assertEqual(self.run1(txt("uscita c 1\nscelta b c\nfine\n")),
                         "NON_VALIDO E_RECORD_MALFORMATO t c")

    def test_database_identity(self):
        self.assertEqual(self.run1(txt("foglia b\nfine\n")), "VALIDO")
        tab = corpus.leggi("tabelle/t1.txt")
        ist = IstanzaDama(impronta_regole(), TabellaFinta(tab))
        head = ("CERTIFICATO 1\nnome r\nistanza dama\ntipo NON_PERDE\nobiettivo B\n"
                "radice W:W30:BK26,K27\nregole %s\ndatabase finta %s\ntutte W:W30:BK26,K27\n"
                "fine\n")
        req = ("NON_PERDE", "B", "W:W30:BK26,K27")
        ok = (head % (impronta_regole(), impronta_testo(tab))).encode()
        self.assertEqual(verifica(ist, req, ok).riga(), "VALIDO")
        wrong = (head % (impronta_regole(), "1" * 64)).encode()
        self.assertEqual(verifica(ist, req, wrong).riga(), "NON_VALIDO E_DATABASE r -")
        self.assertEqual(verifica(IstanzaDama(impronta_regole()), req, ok).riga(),
                         "NON_VALIDO E_DATABASE r -")

    def test_references(self):
        a = txt("rif 1 nome:u NON_PERDE B a\nscelta b c\ntutte c\nfine\n")
        u = txt("tutte a\nscelta b c\ntutte c\nfine\n", radice="a", nome="u")
        self.assertEqual(self.run1(a, pac=[u]), "VALIDO")
        self.assertEqual(self.run1(a, pac=[u, u.replace(b"\n", b"\r\n")]), "VALIDO")
        u2 = u.replace(b"fine", b"# other\nfine")
        # 9.4 (f): reported on the duplicated name
        self.assertEqual(self.run1(a, pac=[u, u2]), "NON_VALIDO E_DUPLICATO u -")
        h = impronta_testo(u)
        a2 = txt("rif 1 sha256:%s NON_PERDE B a\nscelta b c\ntutte c\nuscita a 1\nfine\n" % h)
        self.assertEqual(self.run1(a2, pac=[u]), "VALIDO")      # unused exit: warning only
        a3 = txt("rif 1 sha256:%s NON_PERDE B a\nuscita a 1\nscelta b a\nfine\n" % h)
        self.assertEqual(self.run1(a3, pac=[u]), "VALIDO")
        a4 = txt("rif 1 nome:u NON_PERDE B a\nrif 2 nome:u NON_PERDE B a\nscelta b c\ntutte c\n"
                 "fine\n")
        self.assertEqual(self.run1(a4, pac=[u]), "NON_VALIDO E_DUPLICATO t -")
        a5 = txt("rif 2 nome:u NON_PERDE B a\nscelta b c\ntutte c\nfine\n")
        self.assertTrue(self.run1(a5, pac=[u]).startswith("NON_VALIDO E_FORMATO"))
        # PERDE referring to itself is a cycle (4.4)
        gp = leggi_grafo("GRAFO 1\nnodo a W ->\nfine\n")
        s = txt("rif 1 nome:s PERDE W a\ntutte a rango 0\nfine\n", tipo="PERDE", x="W",
                radice="a", nome="s", db="nessuno")
        self.assertEqual(self.run1(s, ("PERDE", "W", "a"), g=gp), "NON_VALIDO E_CICLO_PERDE s -")
        # NON_PERDE referring to itself is allowed
        s = txt("rif 1 nome:s NON_PERDE B a\ntutte a\nfine\n", x="B", radice="a", nome="s")
        self.assertEqual(self.run1(s, ("NON_PERDE", "B", "a"), g=gp), "VALIDO")

    def test_graph_format(self):
        bad = ["", "GRAFO 2\nfine\n", "GRAFO 1\nnodo a W -> b\nfine\n",
               "GRAFO 1\nnodo a W -> a a\nfine\n", "GRAFO 1\nnodo a W ->\nnodo a B ->\nfine\n",
               "GRAFO 1\nnodo A W ->\nfine\n", "GRAFO 1\nnodo a W ->\ndb a P\ndb a S\nfine\n",
               "GRAFO 1\nnodo a W ->\nfine\nnodo b W ->\n", "GRAFO 1\nnodo a W ->\n",
               "GRAFO 1\nnodo a X ->\nfine\n", "GRAFO 1\nnodo a W\nfine\n",
               "GRAFO 1\nnodo a W ->\ndb b P\nfine\n", "GRAFO 1\nnodo a W ->\ndb a Q\nfine\n",
               "GRAFO 1\nnodo %s W ->\nfine\n" % ("a" * 33)]
        for t in bad:
            with self.assertRaises(GrafoMalformato, msg=t):
                leggi_grafo(t)
        g = leggi_grafo("GRAFO 1   # c\n\nnodo a W -> b a\nnodo b B ->\r\ndb b V cert\n"
                        "db a fuori\nfine\n")
        self.assertEqual(g.succ["a"], ["b", "a"])
        self.assertEqual(g.db, {"b": ("V", True), "a": "fuori"})


# ---------------------------------------------------------------------------
# Random graphs (8.4 points 2 and 3)
# ---------------------------------------------------------------------------

TIPI = ("NON_PERDE", "PERDE")


def insieme(g, tipo, x):
    return oracolo.npc_set(g, x) if tipo == "NON_PERDE" else oracolo.pec_set(g, x)[0]


class TestCasuali(unittest.TestCase):

    def test_generated_certificates_and_candidates(self):
        """Every node of NPc / PEc admits an accepted certificate (several
        variants); for every other node no natural candidate is accepted."""
        rng = random.Random(20261112)
        stats = dict(grafi=0, accettati=0, rifiutati=0)
        for _ in range(n_(3000)):
            g = gen.grafo_casuale(rng)
            stats["grafi"] += 1
            oracolo.controlla_dualita(g)
            for tipo in TIPI:
                for x in "WB":
                    Z = insieme(g, tipo, x)
                    for q in g.ordine:
                        if q in Z:
                            for modo in ("espandi", "foglie", "caso"):
                                for tutti in (False, True):
                                    c = gen.genera(g, tipo, x, q, rng, modo=modo, tutti=tutti)
                                    self.assertTrue(gen.condizioni_locali(g, c))
                                    k = gen.Caso("x", g, c, [], (tipo, x, q), "VALIDO")
                                    e = check(g, k)
                                    self.assertEqual(e.riga(), "VALIDO", (g.testo(), c.testo()))
                                    self.assertEqual(e.premesse, gen.premesse_attese(k))
                                    stats["accettati"] += 1
                        else:
                            self.assertIsNone(gen.genera(g, tipo, x, q))
                            for c in gen.candidati_naturali(g, tipo, x, q):
                                self.assertFalse(gen.condizioni_locali(g, c))
                                e = check(g, c)
                                self.assertFalse(e.valido, (g.testo(), c.testo()))
                                stats["rifiutati"] += 1
        self.assertGreater(stats["rifiutati"], 1000)

    def test_mutations_with_expected_code(self):
        rng = random.Random(7)
        n = 0
        kinds = set()
        for _ in range(n_(800)):
            g = gen.grafo_casuale(rng)
            for tipo in TIPI:
                for x in "WB":
                    q = rng.choice(g.ordine)
                    c = gen.genera(g, tipo, x, q, rng, modo="caso", tutti=rng.random() < 0.3)
                    if c is None:
                        continue
                    for k in gen.mutazioni(g, c, rng):
                        e = check(g, k)
                        self.assertEqual(e.riga(), k.atteso,
                                         (k.nome, k.grafo.testo(), k.principale.testo(),
                                          [p.testo() for p in k.pacchetto], k.richiesta))
                        if k.atteso == "VALIDO":
                            self.assertEqual(e.premesse, gen.premesse_attese(k))
                        n += 1
                        kinds.add(k.nome)
        self.assertGreater(n, 5000)
        for must in ("togli_risposta", "testimone_illegale", "testimone_fuori", "rango_rotto",
                     "inverti_obiettivo", "rietichetta_falsa", "rietichetta_fuori",
                     "rietichetta_nocert", "togli_radice", "duplica", "spezza",
                     "ciclo_perde", "ciclo_senza_chiusura", "spezza_rif_mancante",
                     "uscita_e_record", "x_senza_mosse", "avversario_senza_mosse",
                     "foglia_al_posto", "foglia_senza_db", "richiesta_radice"):
            self.assertIn(must, kinds)

    def test_random_mutations_against_local_conditions(self):
        """8.4.2: a mutated certificate is accepted iff all its records satisfy
        the local conditions (computed independently); an accepted one has all
        its nodes in the certifiable set (6.5)."""
        rng = random.Random(99)
        acc = rej = 0
        for _ in range(n_(1500)):
            g = gen.grafo_casuale(rng)
            tipo, x = rng.choice(TIPI), rng.choice("WB")
            q = rng.choice(g.ordine)
            c = gen.genera(g, tipo, x, q, rng, modo="caso", tutti=rng.random() < 0.5)
            if c is None:
                continue
            for _m in range(6):
                m = c.copia()
                for _step in range(rng.randint(1, 2)):
                    op = rng.randrange(5)
                    r = rng.choice(m.record) if m.record else None
                    if op == 0 and r is not None:
                        m.record.remove(r)
                    elif op == 1 and r is not None:
                        r[0] = "scelta"
                        r[2] = rng.choice(g.ordine)
                    elif op == 2 and r is not None:
                        r[0] = rng.choice(["scelta", "tutte", "foglia"])
                        r[2] = rng.choice(g.ordine) if r[0] == "scelta" else None
                    elif op == 3 and r is not None and tipo == "PERDE":
                        r[3] = rng.randint(0, r[3])
                    elif op == 4:
                        m.x = oracolo.altro(m.x)
                rng.shuffle(m.record)
                e = check(g, m)
                self.assertEqual(e.valido, gen.condizioni_locali(g, m), (g.testo(), m.testo()))
                if e.valido:
                    acc += 1
                    self.assertTrue(set(m.nodi()) <= insieme(g, tipo, m.x))
                else:
                    rej += 1
        self.assertGreater(acc, 100)
        self.assertGreater(rej, 1000)

    def test_composition_with_lemmas(self):
        """D8: NON_PERDE for G_X citing PERDE for G_Y is valid; the forbidden
        combinations of 4.2 give E_RIF_INCOMPATIBILE."""
        rng = random.Random(5)
        done = bad = 0
        for _ in range(n_(1500)):
            g = gen.grafo_casuale(rng)
            x = rng.choice("WB")
            q = rng.choice(g.ordine)
            c = gen.genera(g, "NON_PERDE", x, q, rng, modo="caso")
            if c is None:
                continue
            r = gen.lemma_avversario(g, c)
            if r is not None:
                main, lem = r
                self.assertEqual(check(g, main, pacchetto=[lem]).riga(), "VALIDO",
                                 (g.testo(), main.testo(), lem.testo()))
                done += 1
            # NON_PERDE citing NON_PERDE of the other goal, PERDE citing NON_PERDE
            y = oracolo.altro(x)
            for tipo2, x2 in (("NON_PERDE", y), ("PERDE", x)):
                for q2 in g.ordine:
                    other = gen.genera(g, "NON_PERDE", x2 if tipo2 == "NON_PERDE" else y, q2,
                                       nome="o")
                    if other is None:
                        continue
                    src = c if tipo2 == "NON_PERDE" else gen.genera(g, "PERDE", x, q, nome="c")
                    if src is None:
                        break
                    m = src.copia()
                    m.rif.append(["nome:o", other.tipo, other.x, other.radice])
                    self.assertEqual(check(g, m, pacchetto=[other]).riga(),
                                     "NON_VALIDO E_RIF_INCOMPATIBILE %s -" % m.nome)
                    bad += 1
                    break
        self.assertGreater(done, 50)
        self.assertGreater(bad, 50)

    def test_exhaustive_on_tiny_graphs(self):
        """Every certificate over small node sets: accepted ones contain only
        certifiable nodes; a root has an accepted certificate iff certifiable."""
        rng = random.Random(3)
        graphs = 0
        while graphs < n_(60):
            g = gen.grafo_casuale(rng, n=rng.randint(1, 3), p_db=0.5)
            graphs += 1
            for tipo in TIPI:
                for x in "WB":
                    Z = insieme(g, tipo, x)
                    for q in g.ordine:
                        found = False
                        for c in gen.enumerazione(g, tipo, x, q):
                            e = check(g, c)
                            self.assertEqual(e.valido, gen.condizioni_locali(g, c))
                            if e.valido:
                                found = True
                                self.assertTrue(set(c.nodi()) <= Z, (g.testo(), c.testo()))
                        self.assertEqual(found, q in Z, (g.testo(), tipo, x, q))


if __name__ == "__main__":
    unittest.main()
