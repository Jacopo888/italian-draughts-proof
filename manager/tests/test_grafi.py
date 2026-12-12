"""End to end on abstract graphs: corpus/certificati/grafi, solver/tests/grafi, random graphs.

For each (graph, node, goal, configuration) a fresh state folder, `esegui`
to the end, then:
  - without database lines: the outcome equals the ref/ oracle (NON_PERDE iff
    the node is in NP_X, PERDE iff in PE_X), never IGNOTO;
  - with database lines: NON_PERDE only in NPc, PERDE only in PEc; a node in
    NPc \\ PEc must end NON_PERDE, one in PEc \\ NPc must end PERDE (the
    manager escalates hints to mode `certo`), IG may end IGNOTO; a node in
    NPc and PEc (lying database) may also stop with the M5 alarm (exit 6);
  - the final certificate passes `dama_verify cert` on a copy of
    certificati/ alone (11.5, last point).
Configurations rotate depth D in {0, 1, 2, 3}, budgets 1..1000 expansions and
R in {1, 2}: with budget 1 the root is never solved by one job and the manager
must split, escalate and compose.
"""

import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from comune import RADICE, Cartella, Rapporto, crea, esegui_fino_alla_fine, scala, stato_finale, verifica_altrove  # noqa: E402

import oracolo  # noqa: E402
import generatore  # noqa: E402
from grafo import leggi_grafo  # noqa: E402

R = Rapporto("grafi")
CONFIG = [  # (D, B0, R, modo)
    (0, 1000, 1, "indizi"), (1, 1, 1, "indizi"), (2, 1, 2, "indizi"), (1, 2, 1, "certo"),
    (3, 1, 1, "indizi"), (0, 1, 1, "certo"), (2, 5, 1, "certo"), (1, 1000, 2, "indizi"),
]


def insiemi(g):
    out = {}
    for x in "WB":
        out[x] = (oracolo.np_set(g, x), oracolo.pe_set(g, x), oracolo.npc_set(g, x), oracolo.pec_set(g, x)[0])
    return out


def caso(base, percorso, g, sets, q, x, conf, tag):
    D, B0, Rt, modo = conf
    NP, PE, NPc, PEc = sets[x]
    stato = os.path.join(base, "s")
    crea(stato, "--obiettivo", x, "--grafo", percorso, "--radice", q, "--profondita", D, "--budget", B0,
         "--tentativi", Rt, "--modo", modo, "--processi", 2)
    rc, out, err = esegui_fino_alla_fine(stato)
    e, sha = stato_finale(stato)
    R.conta("esecuzioni")
    ha_db = any(d != "fuori" for d in g.db.values())
    if rc == 6:
        R.controlla(q in NPc and q in PEc or "conflitto" not in err, "%s: allarme inatteso: %s" % (tag, err.strip()))
        R.conta("allarmi M5 (database bugiardo)")
        return
    if not R.controlla(rc in (0, 4), "%s: codice %d: %s" % (tag, rc, err.strip()[-500:])):
        return
    R.conta("esito %s" % e)
    if not ha_db:
        atteso = "NON_PERDE" if q in NP else "PERDE"
        R.controlla(e == atteso, "%s: esito %s, oracolo %s" % (tag, e, atteso))
    else:
        if e == "NON_PERDE":
            R.controlla(q in NPc, "%s: NON_PERDE fuori da NPc" % tag)
        if e == "PERDE":
            R.controlla(q in PEc, "%s: PERDE fuori da PEc" % tag)
        if q in NPc and q not in PEc:
            R.controlla(e == "NON_PERDE", "%s: nodo in NPc\\PEc, esito %s" % (tag, e))
        if q in PEc and q not in NPc:
            R.controlla(e == "PERDE", "%s: nodo in PEc\\NPc, esito %s" % (tag, e))
    if e in ("NON_PERDE", "PERDE"):
        prima = verifica_altrove(stato, e, sha, os.path.join(base, "altrove"))
        R.controlla(prima == "VALIDO", "%s: certificato finale altrove: %s" % (tag, prima))
        R.conta("certificati finali VALIDO altrove")
        if os.path.exists(os.path.join(stato, "composizione", sha + ".txt")):
            R.conta("radice chiusa da composizione")


def main():
    rng = random.Random(7)
    grafi = []
    for d in (os.path.join(RADICE, "corpus", "certificati", "grafi"), os.path.join(RADICE, "solver", "tests", "grafi")):
        for f in sorted(os.listdir(d)):
            if f.endswith(".txt"):
                grafi.append(os.path.join(d, f))
    k = 0
    with Cartella("grafi") as base:
        for percorso in grafi:
            g = leggi_grafo(open(percorso, "rb").read())
            sets = insiemi(g)
            for q in g.ordine:
                for x in "WB":
                    conf = CONFIG[k % len(CONFIG)]
                    k += 1
                    with Cartella("c") as b:
                        caso(b, percorso, g, sets, q, x, conf, "%s/%s/%s/%s" % (os.path.basename(percorso), q, x, conf))
        for i in range(scala(60)):
            g = generatore.grafo_casuale(rng, rng.randint(3, 25))
            percorso = os.path.join(base, "casuale_%d.txt" % i)
            with open(percorso, "w") as f:
                f.write(g.testo())
            sets = insiemi(g)
            q = rng.choice(g.ordine)
            x = rng.choice("WB")
            conf = CONFIG[i % len(CONFIG)]
            with Cartella("c") as b:
                caso(b, percorso, g, sets, q, x, conf, "casuale_%d/%s/%s/%s" % (i, q, x, conf))
    return R.fine()


if __name__ == "__main__":
    sys.exit(main())
