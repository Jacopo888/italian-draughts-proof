#!/usr/bin/env python3
"""Extract the proof X-nodes of every closed run (docs/worklog/MOVE_ORDERING.md).

    python -I -B tools/ordine_mosse/estrai.py [--uscita DIR] [--forza] [RADICE ...]

RADICE: a cluster job folder (e.g. .../_cluster/gestore5/36952); each sub-folder
<etichetta>/<bersaglio>/registro.log.gz is one run.  Without RADICE the folders of the study
are used (RADICI below).  One JSON per run in DIR (default _libro_carico/ordine_mosse/estratti,
git-ignored: the pilots' positions come from the opening book).  Incremental: a run whose JSON
exists is skipped unless --forza.  Open runs are listed and skipped.  Read only on the data.
"""

import argparse
import glob
import json
import os
import sys
import time

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, QUI)
import caratteristiche  # noqa: E402
import corsa  # noqa: E402

BASE = os.path.normpath(os.path.join(QUI, "..", ".."))
USCITA = os.path.join(BASE, "_libro_carico", "ordine_mosse", "estratti")
U = os.path.expanduser("~")
RADICI = [os.path.join(U, *p.split("/")) for p in (
    "dama-sol-gestore2/_cluster/gestore5/36952", "dama-sol-gestore2/_cluster/gestore5/36896",
    "dama-blocco/_cluster/gestore6/36983", "dama-blocco/_cluster/gestore6/36993",
    "dama-blocco/_cluster/gestore6/37014", "dama-blocco/_cluster/gestore6b/37016",
    "dama-uscite/_cluster/uscite/36957", "dama-uscite/_cluster/uscite/36912",
    "dama-uscite/_cluster/uscite/36927", "dama-uscite/_cluster/uscite/36947",
    "dama-uscite/_cluster/uscite2/36962", "dama-uscite/_cluster/uscite/36991")]


def gruppo(job, etichetta):
    suf = etichetta.rsplit("-", 1)[1] if "-" in etichetta else ""
    if "uscite" in job:
        return "pilota"
    if suf in ("B1", "B2", "base", "V0") or etichetta == "base":
        return "B"
    if suf.startswith("SL") and suf not in ("SLU", "SLR"):
        return "SL"
    return suf or "?"


def corse(radici):
    for r in radici:
        job = os.path.basename(os.path.normpath(r))
        famiglia = os.path.basename(os.path.dirname(os.path.normpath(r)))
        for reg in sorted(glob.glob(os.path.join(r, "*", "*", "registro.log.gz"))):
            d = os.path.dirname(reg)
            et = os.path.basename(os.path.dirname(d))
            bers = os.path.basename(d)
            yield d, "%s_%s_%s_%s" % (famiglia, job, et, bers) if et != bers else "%s_%s_%s" % (famiglia, job, bers), \
                gruppo(famiglia, et if et != "base" else "x-base"), bers


def estrai(d, nome, gr, bers):
    try:
        c = corsa.Corsa(d, nome)
    except ValueError:      # no final snapshot: the run was stopped open
        return None
    if not c.chiusa:
        return None
    c.ricostruisci()
    xs = c.nodi_x()
    for rec in xs:
        rec["x_cattura"] = caratteristiche.x_cattura(rec["nodo"])
        for f in rec["figli"]:
            f.update(caratteristiche.caratteristiche(f["nodo"], c.x))
    dec = os.path.join(d, "decisioni.txt.gz")
    import gzip
    import hashlib
    h = hashlib.sha256(gzip.open(dec, "rb").read()).hexdigest()[:16] if os.path.exists(dec) else None
    return {"riepilogo": dict(c.riepilogo(), gruppo=gr, bersaglio=bers, decisioni=h, x=c.x,
                              config={k: c.cfg.get(k) for k in ("GESTORE-CONFIG", "finestra", "budget", "budget_max",
                                                                 "processi", "opzioni_lavoratore", "consumo", "linea")}),
            "nodi_x": xs}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("radici", nargs="*")
    ap.add_argument("--uscita", default=USCITA)
    ap.add_argument("--forza", action="store_true")
    a = ap.parse_args(argv)
    os.makedirs(a.uscita, exist_ok=True)
    for d, nome, gr, bers in corse(a.radici or RADICI):
        out = os.path.join(a.uscita, nome + ".json")
        if os.path.exists(out) and not a.forza:
            continue
        t = time.time()
        try:
            r = estrai(d, nome, gr, bers)
        except Exception as e:   # report and go on: one damaged run must not stop the others
            print("%s: ERRORE %s: %s" % (nome, type(e).__name__, e), flush=True)
            continue
        if r is None:
            print("%s: aperta, saltata" % nome, flush=True)
            continue
        with open(out + ".tmp", "w") as f:
            json.dump(r, f)
        os.replace(out + ".tmp", out)
        rr = r["riepilogo"]
        print("%s: %s valida=%s nodi_x=%d scelte=%d %.1f s" % (nome, gr, rr["valida"], len(r["nodi_x"]), rr["scelte"],
                                                              time.time() - t), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
