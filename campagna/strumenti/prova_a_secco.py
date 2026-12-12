#!/usr/bin/env python3
"""docs/CAMPAGNA.md 22: dry run of a campaign state, on a COPY, without any solver, checker or
manager: the state loads, the ledger replays, the skeleton is checked, stage 1 is planned (which
exits, the exact command line of the first ones), stage 2 is planned for one exit (parallel command
line, sizes, threshold) and the lanes are computed on the topology of a cluster node.

    prova_a_secco.py <state> [--fen-esempio N]
"""
import argparse
import collections
import json
import os
import shlex
import shutil
import sys
import tempfile

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(QUI, ".."))
from libcampagna import affinita, config, scheletro as SK, soglia as SO  # noqa: E402
from libcampagna.esegui import Campagna, Eseguibili  # noqa: E402
from libcampagna.parallelo import Stadio, taglie  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stato")
    ap.add_argument("--quante", type=int, default=2)
    a = ap.parse_args()
    tmp = tempfile.mkdtemp(prefix="secco_")
    st_dir = os.path.join(tmp, "W")
    shutil.copytree(a.stato, st_dir)
    cfg = config.leggi(st_dir)
    exe = Eseguibili("/nodo/bin/dama_solver", "/nodo/bin/dama_verify", "python3 -I -B /nodo/src/manager/dama_gestore.py",
                     "/nodo/bin/egdb_tool", "/nodo/db_2_10")
    c = Campagna(st_dir, cfg, exe, ripara=True)
    sk = c.scheletro()
    print("scheletro %s: nodi di X %d, nodi dell'avversario %d, uscite %d, problemi %s" % (
        c.st.scheletro[:16], len(sk.x), len(sk.y), len(sk.uscite), SK.controlla(sk) or "nessuno"))
    print("radice %s, obiettivo %s" % (sk.radice, cfg["obiettivo"]))
    stati = collections.Counter(c.st.stato(u, cfg["max_errori"]) for u in c.bersagli())
    print("uscite per stato:", dict(stati))
    da_fare = [u for u in c.bersagli() if c.st.stato(u, cfg["max_errori"]) == "non_provata"]
    print("primo stadio: %d lavori singoli (%d alla volta, CONFIG processi1), budget %d espansioni, tabella %d MiB, %d s" % (
        len(da_fare), int(cfg.get("processi1", 24)), cfg["budget1"], cfg["tabella1"], cfg["secondi1"]))
    for u in da_fare[:a.quante]:
        print("  " + " ".join(shlex.quote(x) for x in c.argv1(u, "/nodo/lavori/<id>.tmp/u")))
    print("secondo stadio: %s, ripiego %s, soglia0 %g min, giri %d (0 = senza limite), soglia_max %g" % (
        cfg["stadio2"], cfg["ripiego"], cfg["soglia0"], cfg["giri"], cfg.get("soglia_max", 0)))
    print("  taglie (core, tabella MiB, secondi, picco GB):", taglie(cfg))
    c.risolutore_par = "/nodo/bin/dama_solver_par"
    s = Stadio(c, c.risolutore_par, 28, "/nodo/indice.img")
    u = (da_fare or sorted(c.bersagli()))[0]
    if SO.ordine_soglie(cfg):
        # docs/CAMPAGNA.md 28: the i-th threshold with the i-th size
        soglie = SO.lista_soglie(cfg)
        print("  ordine soglie %s (nessun cambio automatico della mossa); esempio alla prima soglia:" % cfg["soglie"])
        print("  " + " ".join(shlex.quote(x) for x in s.argv_par(u, 1, soglie[0] * 60, 1)))
        # docs/CAMPAGNA.md 30: each threshold with its size and its repetitions
        prove = [(k + 1, t, r) for k, (t, r) in enumerate(zip(soglie, SO.ripetizioni(cfg)))]
    else:
        print("  esempio, tentativo 1 a soglia %g min:" % cfg["soglia0"])
        print("  " + " ".join(shlex.quote(x) for x in s.argv_par(u, 1, cfg["soglia0"] * 60)))
        prove = [(k, (2 ** (k - 1)) * cfg["soglia0"], 1) for k in range(1, len(taglie(cfg)) + 1)]
    for k, minuti, rip in prove:
        argv = s.argv_par(u, k, minuti * 60, k if SO.ordine_soglie(cfg) else None)
        val = lambda o: argv[len(argv) - 1 - argv[::-1].index(o) + 1] if o in argv else "-"
        print("  tentativo %d (%g min, %d volte): --threads %s --mib-tabella %s --mib-archivio %s --max-secondi %s "
              "--max-espansioni %s --resoconto %s" % (
                  k, minuti, rip, val("--threads"), val("--mib-tabella"), val("--mib-archivio"), val("--max-secondi"),
                  val("--max-espansioni"), val("--resoconto")))
    # docs/CAMPAGNA.md 31: replacement lever and Kingsrow attempts
    kt = int(cfg.get("kr_tentativo", 0))
    print("cancello della tabella (DAMA_TT_BUCKET_GATE): %s" % ("si" if int(cfg.get("cancello2p", 0)) else "no"))
    print("leva di rimpiazzo (DAMA_SATURA_RIMPIAZZO): %s; Kingsrow dal tentativo %s: profondita' per taglia %s, mosse per livello %s, "
          "mosse saltate per taglia %s, %g s per posizione, "
          "condivisione %s, riesame %d, attesa massima %g s" % (
              "si" if int(cfg.get("rimpiazzo2p", 0)) else "no", kt or "mai", str(cfg.get("kr_livelli", "1")), cfg.get("kr_linee", "2"),
              str(cfg.get("kr_salta", "0")),
              float(cfg.get("kr_secondi", 1)), "morbida" if int(cfg.get("kr_morbide", 1)) else "rigida",
              int(cfg.get("kr_riesame", 1000000)), float(cfg.get("kr_attesa", 300))))
    # docs/CAMPAGNA.md 42
    print("traccia della radice (DAMA_GARA_TRACCIA) per taglia: %s, ogni %g s" % (
        str(cfg.get("kr_traccia", "0")), float(cfg.get("kr_traccia_passo", 10.0))))
    if kt:
        from libcampagna import kingsrow
        kids = kingsrow.figli(u) if cfg["istanza"] == "dama" else []
        print("  esempio %s: %d mosse alla radice, %s" % (u, len(kids), "muove X" if u[0] == cfg["obiettivo"] else
                                                          "muove l'avversario (nessuna divisione)"))
        if "2" in str(cfg.get("kr_livelli", "1")):
            pos = [c for m in kids[:2] for _, kk in kingsrow.candidati_livello2(m, u[0]) for c in kk]
            print("  secondo livello sotto le prime 2 mosse (ordine del generatore): %d posizioni da valutare" % len(set(pos)))
    topo = {}
    for so in (0, 1):                    # cpu04-like: 2 sockets x 28 cores x 2 threads, sockets alternated
        for core in range(28):
            topo[2 * core + so] = (so, core)
            topo[56 + 2 * core + so] = (so, core)
    # docs/CAMPAGNA.md 29: guide on socket 0 (--socket 0), helper on socket 1 (--socket 1), 28 physical cores each
    for chi, so in (("guida", 0), ("aiutante", 1)):
        ins = affinita.insieme_socket(28, topo, so)
        lanes, riserva = affinita.corsie_per_taglia(ins, [t[0] for t in taglie(cfg)], topo)
        print("affinita' su un nodo 2 x 28 x 2 (socket alternati): %s sul socket %d: %s" % (chi, so, ",".join(map(str, ins))))
        for i, (nc, l) in enumerate(lanes):
            print("  corsia %d, %d core (socket %s): %s" % (i, nc, sorted({topo[x][0] for x in l}), ",".join(map(str, l))))
        print("  riserva delle verifiche: %s" % ",".join(map(str, riserva)))
    t = taglie(cfg)
    db = cfg["db_pagine_gb"]
    for i in range(len(t)):
        for j in range(i, len(t)):
            mem = db + (t[i][3] - db) + (t[j][3] - db)
            print("  tentativi %d e %d insieme, caso peggiore: %.0f GB (tetto %g): %s" % (
                i + 1, j + 1, mem, cfg["memoria2p_gb"], "ammessi" if mem <= cfg["memoria2p_gb"] else "uno alla volta"))
    print("arresto automatico %s; disco_max_gb %g, disco_libero_min_gb %g, memoria_libera_min_gb %g" % (
        cfg["arresto_automatico"], cfg["disco_max_gb"], cfg["disco_libero_min_gb"], cfg["memoria_libera_min_gb"]))
    os.close(c.reg._fd)
    shutil.rmtree(tmp)
    print("prova a secco conclusa: nessun file dello stato originale toccato")
    return 0


if __name__ == "__main__":
    sys.exit(main())
