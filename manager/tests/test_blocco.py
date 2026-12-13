"""docs/worklog/MANAGER_STALL.md.

Part 1, the trace lines of the stall diagnosis are measurement only.

`radice` (the root's proof and disproof numbers and the counts of the upper graph, on every
new logical state), `nessun_passo` (the policy has no step and waits) and, with
DAMA_GESTORE_DIAGNOSI=1, `diag_foglia` and `motivo_oltre`:

  - with and without --traccia, with and without DAMA_GESTORE_DIAGNOSI: the same decided jobs
    and the same root certificate (abstract graphs, pn with continuation, run-ahead);
  - nothing of the trace reaches the state folder (no file there names these events);
  - the lines are well formed: c <= n, c non-decreasing, numbers integers or inf, counts >= 0,
    one `radice` line per logical state (never two equal consecutive lines with the same c, n);
    every run writes at least one (also a root closed by the initial wave, with no job at all),
    and in a closed run the last one shows the root decided (pn 0 or dn 0).

Part 2, CONFIG version 8 (`crea --consumo stima`, `--linea dividi`): round trip, versions 1-7
still written and read as before, rejected combinations; then the properties of
test_continuazione through its `scenario` (reference with one process per job and no session;
sessions, costo, run-ahead, tiny memory, 0/1 sessions, random abandons, sessions dying or
answering out of protocol, one process; random SIGKILLs of the manager and of the server's
children: the same decided jobs and the same root certificate; the oracle's outcome) with
  - consumo stima: some scenario consumes in an order that is not the decision order (else the
    test proves nothing), and the order of the trace is the one rebuilt from the log alone;
  - linea dividi (dividi utile, budget-max 1 and 2): some node is split with its only open child
    in the same step (else the test proves nothing);
  - consumo stima and linea dividi together.
"""

import hashlib
import heapq
import os
import random
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune  # noqa: E402
from comune import Cartella, Rapporto, crea, esegui_fino_alla_fine, stato_finale  # noqa: E402

import generatore  # noqa: E402
import oracolo  # noqa: E402
import test_continuazione as tc  # noqa: E402
from gestore.config import Config, ErroreConfig  # noqa: E402
from gestore.principale import carica_stato  # noqa: E402

R = Rapporto("blocco")
tc.R = R
# This file sets policy and executor itself.  In the other modes of run_all.sh (DAMA_GESTORE_CREA
# or DAMA_GESTORE_ESEGUI set) the scenarios of part 2 would repeat identically: only the unit tests
# and part 1 run there; the default mode runs everything.
ALTRO_MODO = bool(os.environ.get("DAMA_GESTORE_CREA", "").split() or os.environ.get("DAMA_GESTORE_ESEGUI", "").split())
comune.CREA = []
comune.ESEGUI = []
PN = ["--politica", "pn", "--continuazione", "si", "--finestra", "4", "--resoconto", "leggero"]
SESS = ["--esecutore", "servizio", "--processi", "2", "--sessioni", "50", "--anticipa", "si",
        "--gestione-sessioni", "costo"]
EVENTI = ("radice", "nessun_passo", "diag_foglia", "motivo_oltre")


def grafo(base, seme, n, extra=()):
    rng = random.Random(seme)
    g = generatore.grafo_casuale(rng, n, p_db=0.0)
    p = os.path.join(base, "grafo_%d.txt" % seme)
    with open(p, "w") as f:
        f.write(g.testo())

    def raggiunti(q):
        vis, coda = {q}, [q]
        while coda:
            for s in g.succ[coda.pop()]:
                if s not in vis:
                    vis.add(s)
                    coda.append(s)
        return len(vis)
    q = max(g.ordine, key=raggiunti)
    return ["--grafo", p, "--radice", q, "--obiettivo", "W", "--profondita", "1", "--budget", "1",
            "--budget-max", "16"] + list(extra)


def eventi(traccia):
    out = []
    if not os.path.exists(traccia):
        return out
    for r in open(traccia):
        t = r.rstrip("\n").split("\t")
        if len(t) >= 2 and t[1] in EVENTI:
            out.append((t[1], t[2:]))
    return out


def numero(v):
    return v == "inf" or v.isdigit()   # 0 only for a decided root (checked below)


def controlla_righe(ev, tag, chiusa=False):
    rad = [c for e, c in ev if e == "radice"]
    R.controlla(rad, "%s: nessuna riga radice (ogni corsa ne scrive almeno una)" % tag)
    c_prec = 0
    prec = None
    for c in rad:
        ok = len(c) == 9 and numero(c[0]) and numero(c[1]) and all(x.isdigit() for x in c[2:])
        R.controlla(ok, "%s: riga radice malformata %s" % (tag, c))
        if not ok:
            continue
        cc, nn = int(c[7]), int(c[8])
        R.controlla(cc <= nn and cc >= c_prec, "%s: c non monotono o oltre n: %s" % (tag, c))
        R.controlla(c != prec, "%s: due righe radice uguali di seguito %s" % (tag, c))
        c_prec, prec = cc, c
    if rad and chiusa:
        # the state that closes the root is traced: pn 0 (NON_PERDE) or dn 0 (PERDE)
        R.controlla(rad[-1][0] == "0" or rad[-1][1] == "0",
                    "%s: radice chiusa ma l'ultima riga radice non ha pn o dn nullo: %s" % (tag, rad[-1]))
    for c in (c for e, c in ev if e == "nessun_passo"):
        R.controlla(len(c) == 10 and int(c[0]) < int(c[1]), "%s: riga nessun_passo malformata %s" % (tag, c))
    R.conta("%s: righe radice" % tag, len(rad))
    R.conta("%s: righe nessun_passo" % tag, sum(1 for e, _ in ev if e == "nessun_passo"))


def nella_cartella(stato):
    """Files of the state folder that name a trace event of this pass (there must be none)."""
    out = []
    for d, _, fs in os.walk(stato):
        for f in fs:
            p = os.path.join(d, f)
            try:
                b = open(p, "rb").read()
            except OSError:
                continue
            if any(("\t%s\t" % e).encode() in b for e in EVENTI):
                out.append(p)
    return out


def unitari():
    class U(unittest.TestCase):
        def base(self):
            c = Config()
            c.radice, c.politica, c.sequenza, c.finestra, c.budget_max = "W:W1:B32", "pn", "fissa", 4, 16
            c.continuazione, c.resoconto, c.dividi, c.perdite = "si", "leggero", "utile", "indizio"
            c.verificatore = c.risolutore = ("0" * 64, "/x")
            return c

        def giro(self, c, testo=None):
            with tempfile.TemporaryDirectory(dir=comune.TMP) as d:
                p = os.path.join(d, "CONFIG")
                with open(p, "w") as f:
                    f.write(testo or c.testo())
                return Config.leggi(p)

        def test_versioni(self):
            c = self.base()
            self.assertEqual(c.versione(), 4)
            self.assertNotIn("consumo", c.testo())
            c.ferma_anticipi = "si"
            self.assertEqual((c.versione(), self.giro(c).ferma_anticipi), (7, "si"))
            self.assertNotIn("consumo", c.testo())
            for consumo, linea in (("stima", "allunga"), ("decisione", "dividi"), ("stima", "dividi")):
                for ferma in ("no", "si"):
                    c.consumo, c.linea, c.ferma_anticipi = consumo, linea, ferma
                    r = self.giro(c)
                    self.assertEqual((r.versione(), r.consumo, r.linea, r.ferma_anticipi, r.catena_unica, r.libro),
                                     (8, consumo, linea, ferma, "no", None))
                    self.assertIn("libro -\n", c.testo())

        def test_rifiuti(self):
            c = self.base()
            c.consumo, c.sequenza = "stima", "libera"
            with self.assertRaises(ErroreConfig):
                self.giro(c)
            c.sequenza, c.consumo, c.linea, c.dividi = "fissa", "decisione", "dividi", "sempre"
            with self.assertRaises(ErroreConfig):
                self.giro(c)
            c.dividi = "utile"
            corpo = c.testo().replace("linea dividi", "linea allunga").rsplit("impronta", 1)[0]
            with self.assertRaises(ErroreConfig):   # version 8 with both fields at their default
                self.giro(c, corpo + "impronta %s\n" % hashlib.sha256(corpo.encode()).hexdigest())
            corpo = c.testo().replace("GESTORE-CONFIG 8", "GESTORE-CONFIG 7").replace(
                "consumo decisione\nlinea dividi\n", "").rsplit("impronta", 1)[0]
            with self.assertRaises(ErroreConfig):   # version 7 with ferma_anticipi no
                self.giro(c, corpo + "impronta %s\n" % hashlib.sha256(corpo.encode()).hexdigest())

    s = unittest.defaultTestLoader.loadTestsFromTestCase(U)
    r = unittest.TextTestRunner(verbosity=1).run(s)
    R.controlla(r.wasSuccessful(), "prove unitarie di CONFIG 8")
    R.conta("prove unitarie", r.testsRun)


def ordine_stimato(stato):
    """Consumption order of a consumo stima state folder rebuilt from the log alone."""
    st, _ = carica_stato(stato)
    coda, orologio, out = [], 0, []
    for i in st.ordine_lavori:
        while len(out) < st.c_lavoro.get(i, 0):
            v, _, j = heapq.heappop(coda)
            orologio = v
            out.append(j)
        l = st.lavori[i]
        p = st.lavori.get(l.prec) if l.prec else None
        heapq.heappush(coda, (orologio + max(1, l.budget - (p.budget if p else 0)), l.indice, i))
    while coda:
        out.append(heapq.heappop(coda)[2])
    return st, out


def linee_forzate(stato):
    """Nodes of a state folder split in the same step as their parent (two-level splits)."""
    st, _ = carica_stato(stato)
    figli, primo = {}, {}
    for nodo, g in st.nodi:
        if g is not None:
            figli.setdefault(g, set()).add(nodo)
            primo.setdefault(nodo, g)
    return sum(1 for g in figli if g in primo and primo[g] in figli and g in figli[primo[g]])


def parte_2(base, rng):
    w = ["--opzioni-lavoratore", "--tabella-crescente 4 --voci-tabella 16 --mib-tabella 1"]
    for nome_cfg, extra, tetti in (("stima", ["--consumo", "stima"], ("4", "16")),
                                   ("linea", ["--dividi", "utile", "--linea", "dividi"], ("1", "2")),
                                   ("entrambi", ["--consumo", "stima", "--dividi", "utile", "--linea", "dividi"],
                                    ("2", "4"))):
        riordini = forzate = 0
        tc.PN = ["--politica", "pn", "--continuazione", "si", "--finestra", "4", "--resoconto", "leggero"] + extra
        tc.PN_SENZA = ["--politica", "pn", "--finestra", "4"] + [x for x in extra if x not in ("--consumo", "stima")]
        for tetto in tetti:
            for seme in (2026, 7, 31)[:comune.scala(3)]:
                g, q, opz = tc.grafo(base, seme, 60)
                opz[opz.index("--budget-max") + 1] = tetto
                atteso = "NON_PERDE" if q in oracolo.np_set(g, "W") else "PERDE"
                nome = "%s%s_%d" % (nome_cfg, tetto, seme)
                tc.scenario(base, nome, opz + w, rng, atteso, controllo_copertura=lambda *a: None)
                rif = os.path.join(base, nome + "_rif")
                if "--consumo" in extra:
                    st, ordine = ordine_stimato(rif)
                    if ordine != st.ordine_lavori:
                        riordini += 1
                    var = os.path.join(base, nome + "_sessioni")
                    cons = [c[0] for c in tc.eventi(var + ".traccia", "consumo")]
                    _, ordine2 = ordine_stimato(var)
                    R.controlla(cons == [i[:16] for i in ordine2[:len(cons)]],
                                "%s: ordine di consumo della traccia diverso da quello ricostruito dal registro" % nome)
                if "--linea" in extra:
                    forzate += linee_forzate(rif)
        if "--consumo" in extra:
            R.controlla(riordini > 0, "%s: consumo sempre nell'ordine delle decisioni (la prova non prova nulla)"
                        % nome_cfg)
        if "--linea" in extra:
            R.controlla(forzate > 0, "%s: nessuna linea forzata divisa (la prova non prova nulla)" % nome_cfg)
        if "--consumo" in extra:
            R.conta("%s: scenari con consumo fuori dall'ordine delle decisioni" % nome_cfg, riordini)
        if "--linea" in extra:
            R.conta("%s: divisioni su due livelli" % nome_cfg, forzate)


def main():
    unitari()
    rng = random.Random(20261117)
    with Cartella("blocco") as base:
        if os.environ.get("DAMA_BLOCCO_PARTE") != "1" and not ALTRO_MODO:
            parte_2(base, rng)
        if os.environ.get("DAMA_BLOCCO_PARTE") == "2":
            return R.fine()
        for seme in (2026, 7, 31)[:comune.scala(3)]:
            for dividi in ([], ["--dividi", "utile"]):
                opz = grafo(base, seme, 30) + PN + dividi
                nome = "g%d%s" % (seme, "u" if dividi else "")
                rif = os.path.join(base, nome + "_rif")
                crea(rif, *opz)
                rc, _, err = esegui_fino_alla_fine(rif, extra=SESS)
                R.controlla(rc in (0, 4), "%s riferimento: %d %s" % (nome, rc, err[-300:]))
                fin_rif, lav_rif = stato_finale(rif), carica_stato(rif)[0].ordine_lavori
                for tag, env in (("traccia", None), ("diagnosi", {"DAMA_GESTORE_DIAGNOSI": "1"})):
                    s = os.path.join(base, "%s_%s" % (nome, tag))
                    crea(s, *opz)
                    tr = s + ".traccia"
                    rc, _, err = esegui_fino_alla_fine(s, env=env, extra=SESS + ["--traccia", tr])
                    R.controlla(rc in (0, 4), "%s %s: %d %s" % (nome, tag, rc, err[-300:]))
                    same = stato_finale(s) == fin_rif and carica_stato(s)[0].ordine_lavori == lav_rif
                    R.controlla(same, "%s %s: lavori o certificato diversi dal riferimento senza traccia" % (nome, tag))
                    if same:
                        R.conta("stessi lavori e certificato con %s" % tag)
                    controlla_righe(eventi(tr), "%s %s" % (nome, tag),
                                    chiusa=stato_finale(s)[0] in ("NON_PERDE", "PERDE"))
                    R.controlla(not nella_cartella(s), "%s %s: eventi di traccia nella cartella di stato %s"
                                % (nome, tag, nella_cartella(s)))
    return R.fine()


if __name__ == "__main__":
    sys.exit(main())
