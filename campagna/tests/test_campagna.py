#!/usr/bin/env python3
"""docs/CAMPAIGN.md 7.1: laptop tests of the campaign driver, no database.

Hand-made skeletons on abstract graphs (CERTIFICATE_SPEC 5.2) with the REAL worker, the REAL manager
and the REAL unmodified checker; fakes only where a failure must be forced (a manager that never
closes, a slow worker to be killed half-way).

    DAMA_SOLVER=~/dama-build/campagna-solver/dama_solver DAMA_VERIFY=~/dama-build/campagna-verify/dama_verify \
        nice -n 19 python3 -I -B campagna/tests/test_campagna.py [-v] [Classe.test]
"""

import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE_REPO = os.path.abspath(os.path.join(QUI, "..", ".."))
sys.path.insert(0, os.path.join(QUI, ".."))
from libcampagna import certificati, registro, scheletro as SK  # noqa: E402

CAMPAGNA = os.path.join(QUI, "..", "campagna.py")
SOLVER = os.path.expanduser(os.environ.get("DAMA_SOLVER", "~/dama-build/campagna-solver/dama_solver"))
VERIFY = os.path.expanduser(os.environ.get("DAMA_VERIFY", "~/dama-build/campagna-verify/dama_verify"))
GESTORE = "%s -I -B %s" % (sys.executable, os.path.join(RADICE_REPO, "manager", "dama_gestore.py"))
FINTO = "%s -I -B %s" % (sys.executable, os.path.join(QUI, "gestore_finto.py"))
RICOSTRUTTORE = os.path.join(QUI, "ricostruttore_finto.py")
TMP = os.environ.get("DAMA_CAMPAGNA_TMP", os.path.expanduser("~/dama-build/campagna-test"))

# ---------------------------------------------------------------- the abstract game


def sottogioco_buono(nome):
    """W to move, W does not lose (every line ends with Black to move and no move)."""
    return ["nodo %s W -> %sf" % (nome, nome), "nodo %sf B -> %sg1 %sg2" % (nome, nome, nome),
            "nodo %sg1 W -> %sh1" % (nome, nome), "nodo %sh1 B ->" % nome,
            "nodo %sg2 W -> %sh2" % (nome, nome), "nodo %sh2 B ->" % nome]


def sottogioco_perso(nome):
    """W to move, W loses (Black forces White to a position without moves)."""
    return ["nodo %s W -> %sm" % (nome, nome), "nodo %sm B -> %sn" % (nome, nome), "nodo %sn W ->" % nome]


def sottogioco_profondo(nome, prof=10):
    """W does not lose, but only after a search deeper than a tiny single job."""
    prof += 1 - prof % 2                   # the last level is Black's, without moves
    larg = lambda k: min(2 ** k, 16)
    n = lambda k, i: nome if k == 0 else "%sd%d_%d" % (nome, k, i)
    r = ["nodo %sl B -> %sm" % (nome, nome), "nodo %sm W ->" % nome]     # the line W must avoid
    for k in range(prof + 1):
        for i in range(larg(k)) if k else [0]:
            if k == prof:
                r.append("nodo %s B ->" % n(k, i))
                continue
            w = larg(k + 1)
            figli = [n(k + 1, (2 * i) % w), n(k + 1, (2 * i + 1) % w)]
            if k % 2 == 0:
                figli.append("%sl" % nome)
            r.append("nodo %s %s -> %s" % (n(k, i), "B" if k % 2 else "W", " ".join(figli)))
    return r


def grafo_prova():
    r = ["GRAFO 1",
         "nodo r W -> a1 a2",
         "nodo a1 B -> b1 e3",
         "nodo b1 W -> c1 c2",
         "nodo c1 B -> e1 el",
         "nodo c2 B -> e1 e4",
         "nodo a2 B -> e5 e6"]
    for e in ("e1", "e5", "e6"):
        r += sottogioco_buono(e)
    r += sottogioco_perso("el")
    r += sottogioco_perso("e4")          # the second failure: the fallback must leave a1
    r += sottogioco_profondo("e3")
    r.append("fine")
    return "\n".join(r) + "\n"


CANDIDATI = """CANDIDATI 1
istanza astratta
obiettivo W
radice r
x r a1 a2
y a1 b1 e3
x b1 c1 c2
y c1 e1 el
y c2 e1 e4
y a2 e5 e6
u e1 1
u el 1
u e3 1
u e4 1
u e5 5
u e6 5
fine
"""


def esegui(*argv, ok=(0,), **k):
    r = subprocess.run([sys.executable, "-I", "-B", CAMPAGNA] + [str(a) for a in argv],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **k)
    out = r.stdout.decode(errors="replace")
    if ok is not None and r.returncode not in ok:
        raise AssertionError("campagna.py %s -> %d\n%s" % (" ".join(map(str, argv)), r.returncode, out))
    return r.returncode, out


def stato_di(d):
    reg = registro.Registro(d)
    reg.rileggi()
    return registro.Stato(reg.righe)


def lanci(d):
    """exit -> number of worker launches (lanci.log)."""
    c = {}
    if os.path.exists(os.path.join(d, "lanci.log")):
        for r in open(os.path.join(d, "lanci.log")):
            t = r.split()
            if len(t) >= 5 and t[2] == "avvio":
                c[t[4]] = c.get(t[4], 0) + 1
    return c


class Base(unittest.TestCase):
    def setUp(self):
        os.makedirs(TMP, exist_ok=True)
        self.d = tempfile.mkdtemp(prefix="t_", dir=TMP)
        self.grafo = os.path.join(self.d, "grafo.txt")
        open(self.grafo, "w").write(grafo_prova())
        self.cand = os.path.join(self.d, "candidati.txt")
        open(self.cand, "w").write(CANDIDATI)
        self.sk0 = os.path.join(self.d, "s0.txt")
        subprocess.run([sys.executable, "-I", "-B", RICOSTRUTTORE, self.cand, "--uscita", self.sk0], check=True,
                       stdout=subprocess.DEVNULL)
        self.st = os.path.join(self.d, "stato")

    def tearDown(self):
        if not os.environ.get("DAMA_CAMPAGNA_TIENI"):
            shutil.rmtree(self.d, ignore_errors=True)

    def crea(self, *extra, scheletro=None):
        return esegui("crea", self.st, "--scheletro", scheletro or self.sk0, "--grafo", self.grafo,
                      "--budget1", 1000, "--tabella1", 16, "--secondi1", 0, "--opzioni1", "",
                      "--b0", 8, "--fattore-max", 4, "--processi2", 2,
                      "--crea2", "--politica pn --finestra 4 --continuazione si --resoconto leggero --perdite indizio --dividi utile",
                      "--lavoratore2", "--mib-tabella 16", "--esegui2", "--esecutore servizio --sessioni 20",
                      "--campiona2", 1.0, *extra)

    def esegui(self, *extra, gestore=GESTORE, solver=SOLVER, ok=(0, 1), **k):
        return esegui("esegui", self.st, "--risolutore", solver, "--verificatore", VERIFY, "--gestore", gestore,
                      "--processi", 2, *extra, ok=ok, **k)

    def componi(self, ok=(0,)):
        return esegui("componi", self.st, "--verificatore", VERIFY, ok=ok)

    def verifica_isolata(self, radice="r"):
        """The final check again, by hand: closure-only folder, unmodified checker."""
        st = stato_di(self.st)
        sha = st.composizioni[-1][0]
        dest = os.path.join(self.d, "isolata")
        shutil.rmtree(dest, ignore_errors=True)
        poz = certificati.Pozzo(os.path.join(self.st, "certificati"))
        ch = poz.chiusura(sha)
        certificati.esporta_chiusura(ch, dest)
        r = subprocess.run([VERIFY, "cert", "--richiesta", "NON_PERDE", "W", radice, "--grafo", self.grafo,
                            "--pacchetto", dest, os.path.join(dest, sha + ".txt")], stdout=subprocess.PIPE)
        return r.returncode, r.stdout.decode(), ch


# ---------------------------------------------------------------- pure units


class Unita(unittest.TestCase):
    def setUp(self):
        os.makedirs(TMP, exist_ok=True)

    def test_registro_coda_rotta_e_danno(self):
        d = tempfile.mkdtemp(prefix="reg_", dir=TMP)
        r = registro.Registro(d)
        r.scrivi("SCHELETRO", "a" * 64, 1)
        r.scrivi("ESITO", "e1", 1, "IGNOTO", "-", 10, "1.0", "-")
        with open(r.percorso, "a") as f:
            f.write("2 ESITO e1 1 NON_PER")          # killed in the middle of a write
        r2 = registro.Registro(d)
        self.assertEqual(len(r2.rileggi()), 2)
        r2.scrivi("VIETATA", "e1", "persa")          # the torn tail is cut first
        r3 = registro.Registro(d)
        self.assertEqual([t[0] for t in r3.rileggi()], ["SCHELETRO", "ESITO", "VIETATA"])
        dati = open(r.percorso).read().replace("IGNOTO", "IGNOTA")
        open(r.percorso, "w").write(dati)
        with self.assertRaises(registro.RegistroDanneggiato):
            registro.Registro(d).rileggi()
        shutil.rmtree(d)

    def test_stati(self):
        st = registro.Stato([["ESITO", "u1", "1", "IGNOTO", "-", "5", "1", "-"],
                             ["ESITO", "u2", "1", "PERDE_INDIZIO", "-", "5", "1", "-"],
                             ["VERIFICA", "s" * 64, "VALIDO", "-", "x"],
                             ["ESITO", "u3", "1", "NON_PERDE", "s" * 64, "5", "1", "h:/p"],
                             ["ESITO", "u4", "1", "IGNOTO", "-", "5", "1", "-"],
                             ["ESITO", "u4", "2", "APERTA", "-", "5", "1", "-"],
                             ["ESITO", "u5", "1", "NON_PERDE", "t" * 64, "5", "1", "h:/p"]])
        self.assertEqual(st.stato("u1"), "da_gestore")
        self.assertEqual(st.stato("u2"), "persa")
        self.assertEqual(st.stato("u3"), "risolta_singolo")
        self.assertEqual(st.stato("u4"), "aperta")
        self.assertEqual(st.stato("u5"), "non_provata")      # a certificate never accepted is no proof
        self.assertEqual(st.stato("u0"), "non_provata")

    def test_scheletro_sotto_e_controllo(self):
        d = tempfile.mkdtemp(prefix="sk_", dir=TMP)
        c = os.path.join(d, "c.txt")
        open(c, "w").write(CANDIDATI)
        s = os.path.join(d, "s.txt")
        subprocess.run([sys.executable, "-I", "-B", RICOSTRUTTORE, c, "--uscita", s], check=True, stdout=subprocess.DEVNULL)
        sk = SK.leggi(s)
        self.assertEqual(SK.controlla(sk), [])
        self.assertEqual(set(sk.uscite), {"e1", "el", "e3"})
        sb = SK.sotto(sk, "b1")
        self.assertEqual((sb.radice, set(sb.uscite)), ("b1", {"e1", "el"}))
        sk.uscite["c1"] = dict(tipo="A", pezzi=None)
        self.assertTrue(SK.controlla(sk))
        SK.taglia_nodi_uscita(sk)
        self.assertNotIn("c1", sk.uscite)
        shutil.rmtree(d)


# ---------------------------------------------------------------- with the real programs


class Reale(Base):
    def test_fasi_ripiego_e_certificato_unico(self):
        """Stage 1, stage 2 (real manager), two fallbacks, ONE certificate checked alone."""
        self.crea("--budget1", 20)              # e3 needs more than 20 expansions: stage 2
        self.esegui("--fase", "1")
        st = stato_di(self.st)
        self.assertEqual(st.stato("e1"), "risolta_singolo")
        self.assertEqual(st.stato("el"), "persa")
        self.assertEqual(st.stato("e3"), "da_gestore")
        self.esegui("--fase", "2")
        st = stato_di(self.st)
        self.assertEqual(st.stato("e3"), "risolta_gestore", open(os.path.join(self.st, "lanci.log")).read())
        rc, out = self.componi(ok=(1,))
        self.assertIn("senza certificato accettato", out)
        # fallback 1: el is lost -> b1 plays c2 instead of c1; e1 and e3 stay, e4 is new
        rc, out = esegui("politica", self.st, "--applica")
        self.assertIn("abbandona el persa", out)
        rc, out = esegui("ripiega", self.st, "--comando",
                         "%s -I -B %s %s --vietate {vietate} --dimostrate {dimostrate} --uscita {uscita}" % (
                             sys.executable, RICOSTRUTTORE, self.cand))
        self.assertIn("mossa cambiata in b1: c1 -> c2", out)
        st = stato_di(self.st)
        sk = SK.leggi(os.path.join(self.st, "scheletri", st.scheletro + ".txt"))
        self.assertEqual(set(sk.uscite), {"e1", "e3", "e4"})
        self.esegui("--fase", "12")
        # fallback 2: e4 is lost too -> b1 and a1 cannot be held; r plays a2; e1, e3 leave the proof
        esegui("politica", self.st, "--applica")
        rc, out = esegui("ripiega", self.st, "--comando",
                         "%s -I -B %s %s --vietate {vietate} --dimostrate {dimostrate} --uscita {uscita}" % (
                             sys.executable, RICOSTRUTTORE, self.cand))
        self.assertIn("mossa cambiata in r: a1 -> a2", out)
        self.assertIn("certificati non piu' nella prova 2", out)
        self.esegui("--fase", "12")
        rc, out = self.componi()
        self.assertIn("verifica VALIDO", out)
        rc, out, ch = self.verifica_isolata()
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith("VALIDO"))
        st = stato_di(self.st)
        dentro = {certificati.leggi_testa(p).radice for p in ch.values()}
        self.assertEqual(dentro, {"r", "e5", "e6"})       # e1 and e3 were proved, but are not in the proof
        # nothing proved was ever run twice
        n = lanci(self.st)
        for u in ("e1", "e3", "e5", "e6"):
            self.assertEqual(n.get(u), 1, n)

    def test_certificato_con_gestore(self):
        """A manager closure inside the final certificate: the skeleton cites the manager's root
        certificate, whose own references come along in the closure-only folder."""
        open(self.grafo, "w").write(grafo_prova().replace(
            "\n".join(sottogioco_perso("e4")), "\n".join(sottogioco_buono("e4"))))
        viet = os.path.join(self.d, "v.txt")
        open(viet, "w").write("el\n")
        subprocess.run([sys.executable, "-I", "-B", RICOSTRUTTORE, self.cand, "--vietate", viet, "--uscita", self.sk0],
                       check=True, stdout=subprocess.DEVNULL)
        self.crea("--budget1", 20)
        self.esegui("--fase", "12")
        st = stato_di(self.st)
        self.assertEqual(st.stato("e3"), "risolta_gestore")
        rc, out = self.componi()
        self.assertIn("verifica VALIDO", out)
        rc, out, ch = self.verifica_isolata()
        self.assertEqual(rc, 0, out)
        sha_e3 = st.prova("e3")[1]
        self.assertIn(sha_e3, ch)
        self.assertGreater(len(ch), 4)          # r + e1 + e4 + e3's root + e3's own references
        self.assertTrue(certificati.leggi_testa(ch[sha_e3]).riferimenti)

    def test_dama_binario(self):
        """Real positions without database: exit certificates in BINARY form (header, root key and
        rules hash read by the composer), skeleton of two plies, one text certificate on top."""
        sys.path.insert(0, os.path.join(RADICE_REPO, "tools", "libro"))
        import libro as L
        r = "W:W27,28:B5"
        sk = SK.Scheletro("dama", "W", r, "prova dama")
        c = sorted(L.tratti_ref(r)[1])[0]
        sk.x[r] = c
        sk.y[c] = sorted(L.tratti_ref(c)[1])
        for u in sk.y[c]:
            sk.uscite[u] = dict(tipo="A", pezzi=L.pezzi_fen(u))
        SK.scrivi(self.sk0, sk)
        esegui("crea", self.st, "--scheletro", self.sk0, "--budget1", 1000000, "--tabella1", 64, "--secondi1", 0,
               "--opzioni1", "--formato binario")
        esegui("esegui", self.st, "--fase", "1", "--risolutore", SOLVER, "--verificatore", VERIFY)
        st = stato_di(self.st)
        poz = certificati.Pozzo(os.path.join(self.st, "certificati"))
        for u in sk.uscite:
            p = poz.trova(st.prova(u)[1])
            self.assertTrue(p.endswith(".bin"), p)
            t = certificati.leggi_testa(p)
            self.assertEqual((t.radice, t.obiettivo, t.tipo), (u, "W", "NON_PERDE"))
        rc, out = self.componi()
        self.assertIn("verifica VALIDO", out)
        sha = stato_di(self.st).composizioni[-1][0]
        testo = open(poz.trova(sha)).read()
        self.assertIn("scelta %s %s" % (r, c), testo)
        self.assertIn("tutte %s" % c, testo)
        self.assertIn("regole ", testo)

    def test_uccisione_e_ripresa(self):
        """SIGKILL of the driver in the middle of stage 1: nothing with a checked certificate is
        run again, the in-flight jobs are, the final certificate is the same."""
        lento = os.path.join(self.d, "lento.sh")
        open(lento, "w").write("#!/bin/sh\nsleep 1\nexec %s \"$@\"\n" % SOLVER)
        os.chmod(lento, 0o755)
        sk = SK.leggi(self.sk0)
        # a wider skeleton: r -> a2 with many good exits
        sk = SK.Scheletro("astratta", "W", "r", "largo")
        g = ["GRAFO 1", "nodo r W -> a", "nodo a B -> %s" % " ".join("u%d" % i for i in range(12))]
        for i in range(12):
            g += sottogioco_buono("u%d" % i)
        g.append("fine")
        open(self.grafo, "w").write("\n".join(g) + "\n")
        sk.x["r"] = "a"
        sk.y["a"] = ["u%d" % i for i in range(12)]
        for i in range(12):
            sk.uscite["u%d" % i] = dict(tipo="A", pezzi=None)
        SK.scrivi(self.sk0, sk)
        self.crea()
        p = subprocess.Popen([sys.executable, "-I", "-B", CAMPAGNA, "esegui", self.st, "--fase", "1",
                              "--risolutore", lento, "--verificatore", VERIFY, "--processi", "2"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        while True:
            time.sleep(0.2)
            st = stato_di(self.st)
            if sum(1 for e in st.esiti.values() for x in e if x[1] == "NON_PERDE") >= 5:
                break
        p.send_signal(signal.SIGKILL)
        p.wait()
        prima = {u for u in st.esiti if st.prova(u)}
        time.sleep(1.5)
        self.assertFalse(subprocess.run(["pgrep", "-f", lento], stdout=subprocess.DEVNULL).returncode == 0,
                         "lavoratori orfani")
        self.esegui("--fase", "1", solver=lento)
        n = lanci(self.st)
        for u in prima:
            self.assertEqual(n[u], 1, (u, n))
        st = stato_di(self.st)
        self.assertEqual(sum(1 for u in st.esiti if st.prova(u)), 12)
        self.assertEqual(len([e for v in st.esiti.values() for e in v if e[1] == "NON_PERDE"]), 12)
        rc, out = self.componi()
        self.assertIn("verifica VALIDO", out)
        self.assertEqual(self.verifica_isolata()[0], 0)

    def test_frammenti_e_unione(self):
        """Stage 1 in two shards (two PBS jobs), ledgers and pools merged twice (idempotent)."""
        self.crea()
        esegui("frammenta", self.st, "--frammenti", 2, "--dest", os.path.join(self.d, "fr"))
        for j in (0, 1):
            f = os.path.join(self.d, "fr", "frammento_%02d" % j)
            esegui("esegui", f, "--fase", "1", "--risolutore", SOLVER, "--verificatore", VERIFY, ok=(0, 1))
            esegui("unisci", self.st, os.path.join(f, "registro.log"), "--pozzo", os.path.join(f, "certificati"), "--verificatore", VERIFY)
            esegui("unisci", self.st, os.path.join(f, "registro.log"), "--pozzo", os.path.join(f, "certificati"), "--verificatore", VERIFY)
        st = stato_di(self.st)
        self.assertEqual(st.stato("e1"), "risolta_singolo")
        self.assertEqual(st.stato("e3"), "risolta_singolo")
        self.assertEqual(st.stato("el"), "persa")
        self.assertEqual(len([1 for t in registro.Registro(self.st).rileggi() if t[0] == "ESITO"]), 3)  # idempotent

    def test_frammento_del_gestore(self):
        """Stage 2 in a shard (a PBS job on another node): the manager's closure comes back with
        `unisci --pozzo`, the main state composes and the checker accepts."""
        open(self.grafo, "w").write(grafo_prova().replace(
            "\n".join(sottogioco_perso("e4")), "\n".join(sottogioco_buono("e4"))))
        viet = os.path.join(self.d, "v.txt")
        open(viet, "w").write("el\n")
        subprocess.run([sys.executable, "-I", "-B", RICOSTRUTTORE, self.cand, "--vietate", viet, "--uscita", self.sk0],
                       check=True, stdout=subprocess.DEVNULL)
        self.crea("--budget1", 20)
        self.esegui("--fase", "1")
        rc, out = esegui("frammenta", self.st, "--frammenti", 3, "--fase", 2, "--dest", os.path.join(self.d, "fr2"))
        self.assertIn("frammento_00: 1 uscite", out)
        f = os.path.join(self.d, "fr2", "frammento_00")
        self.assertEqual(stato_di(f).stato("e3"), "da_gestore")
        esegui("esegui", f, "--fase", "2", "--risolutore", SOLVER, "--verificatore", VERIFY, "--gestore", GESTORE)
        for _ in range(2):
            esegui("unisci", self.st, os.path.join(f, "registro.log"), "--pozzo", os.path.join(f, "certificati"), "--verificatore", VERIFY)
        st = stato_di(self.st)
        self.assertEqual(st.stato("e3"), "risolta_gestore")
        self.assertEqual(sum(1 for e in st.esiti["e3"] if e[0] == 2), 1)
        rc, out = self.componi()
        self.assertIn("verifica VALIDO", out)
        self.assertEqual(self.verifica_isolata()[0], 0)

    def test_gestore_fermo_e_aperto(self):
        """Stage-2 policy with a manager that never closes: not moving -> FERMA at the budget;
        moving -> extended once, then APERTA; `insisti` runs before the exit is given up."""
        self.crea("--budget1", 20, "--minuti2", 0.08, "--estensioni2", 1, "--insisti", 2)
        self.esegui("--fase", "1")
        env = dict(os.environ, DAMA_FINTO="fermo")
        self.esegui("--fase", "2", gestore=FINTO, env=env)
        self.assertEqual(stato_di(self.st).stato("e3"), "ferma")
        rc, out = esegui("politica", self.st)
        self.assertIn("abbandona e3 ferma", out)
        rc, out = esegui("pulisci", self.st)
        self.assertIn("tolto lo stato del gestore di e3 (ferma", out)
        shutil.rmtree(self.st)
        self.crea("--budget1", 20, "--minuti2", 0.08, "--estensioni2", 1, "--insisti", 2)
        self.esegui("--fase", "1")
        env = dict(os.environ, DAMA_FINTO="muove")
        self.esegui("--fase", "2", gestore=FINTO, env=env)
        st = stato_di(self.st)
        self.assertEqual(st.stato("e3"), "aperta")
        self.assertIn("esteso", open(os.path.join(self.st, "lanci.log")).read())
        rc, out = esegui("politica", self.st)
        self.assertNotIn("abbandona e3", out)                # one run of two allowed
        self.esegui("--fase", "2", gestore=FINTO, env=env)   # the same manager state, a new window
        st = stato_di(self.st)
        self.assertEqual(st.corse_gestore("e3"), 2)
        rc, out = esegui("politica", self.st)
        self.assertIn("abbandona e3 aperta_2_corse", out)


if __name__ == "__main__":
    for x in (SOLVER, VERIFY):
        if not os.access(x, os.X_OK):
            sys.exit("manca %s (DAMA_SOLVER / DAMA_VERIFY)" % x)
    unittest.main()
