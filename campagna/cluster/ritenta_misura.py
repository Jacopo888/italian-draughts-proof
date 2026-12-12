#!/usr/bin/env python3
"""docs/CAMPAGNA.md 18.2: the exits over the threshold, run again with the threshold rule's own
mechanism: one manager state per exit, parked, RESUMED (not restarted) up to cumulative 15, then 30,
then 60 minutes, round by round (all exits to 15, all to 30, all to 60).  NOT the campaign.

The states of 37072/37074 were in SCRATCH and are gone: the first round rebuilds them to 15 minutes
(the deterministic manager decides the same jobs), the next rounds are the resumes being measured.
Per exit and round: closed or not, cumulative minutes, CPU (cpu.tsv), parked bytes, whether the run
resumed (minutes already spent > 0, manager state created once), `radice` trace lines.
"""
import argparse
import glob
import json
import os
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "campagna"))
from libcampagna import config, durevole, scheletro as SK  # noqa: E402
from libcampagna.esegui import Campagna, Eseguibili  # noqa: E402


def main():
    p = argparse.ArgumentParser()
    for k in ("uscite", "lavoro", "out", "bin", "db"):
        p.add_argument("--" + k, required=True)
    p.add_argument("--soglie", default="15,30,60")
    p.add_argument("--gestore", help="manager command (local tests: the fake one)")
    p.add_argument("--fine", type=float, required=True)
    a = p.parse_args()
    out, work = pathlib.Path(a.out), pathlib.Path(a.lavoro)
    elenco = json.load(open(a.uscite))
    solver, verifier, egdb = [str(pathlib.Path(a.bin) / n) for n in ("dama_solver", "dama_verify", "egdb_tool")]
    gestore = a.gestore or "%s -I -B %s" % (sys.executable, ROOT / "manager/dama_gestore.py")
    exe = Eseguibili(solver, verifier, gestore, egdb if a.db else None, a.db or None)
    park = work / "parcheggio"
    park.mkdir(parents=True, exist_ok=True)
    cli = [sys.executable, "-I", "-B", str(ROOT / "campagna/campagna.py")]
    import subprocess
    stati = {}
    for x in elenco:
        sk = SK.Scheletro("dama", "W", x["fen"])
        sk.uscite[x["fen"]] = {}
        f = work / (x["nome"] + "-sk.txt")
        SK.scrivi(str(f), sk)
        d = work / x["nome"]
        subprocess.run(cli + ["crea", str(d), "--scheletro", str(f), "--ripiego", "soglia", "--ordine-ripiego", "mosse", "--minuti-fermo2", "0",
                              "--campiona2", "60"], check=True, stdout=subprocess.DEVNULL)
        stati[x["nome"]] = d
    risultati = {x["nome"]: dict(x, corse=[]) for x in elenco}
    for t in [float(v) for v in a.soglie.split(",")]:
        for x in elenco:
            r = risultati[x["nome"]]
            if r.get("chiusa"):
                continue
            gia = r["corse"][-1]["minuti"] if r["corse"] else 0.0
            if gia >= t:
                continue
            if time.time() + (t - gia + 5) * 60 > a.fine:
                r.setdefault("censura", []).append("soglia %g non eseguita: tempo del lavoro" % t)
                continue
            c = Campagna(str(stati[x["nome"]]), config.leggi(str(stati[x["nome"]])), exe, ripara=True)
            c.parcheggio = str(park)
            cg = c.cartella_gestore(c.id2(x["fen"]))
            prima = os.path.isfile(os.path.join(cg, "stato", "CONFIG"))   # parked state there: a resume
            t0 = time.time()
            c.una_corsa(x["fen"], soglia=t)
            c2 = c.st.corse2.get(x["fen"], [])
            cpu = [l.split() for l in open(os.path.join(cg, "cpu.tsv"))] if os.path.exists(os.path.join(cg, "cpu.tsv")) else []
            corsa = dict(soglia=t, parete_s=round(time.time() - t0), minuti=c2[-1][2] if c2 else None,
                         esito=c2[-1][4] if c2 else None, cpu_s=float(cpu[-1][2]) if cpu else None,
                         ripresa_da_min=round(gia, 2), stato_ripreso=prima,
                         parcheggio_byte=c.st.parcheggi.get(x["fen"], (None, None))[1])
            prova = c.st.prova(x["fen"])
            if prova:
                r["chiusa"] = True
                corsa.update(esito="NON_PERDE", certificato=prova[1], minuti=gia + corsa["parete_s"] / 60.0)
            r["corse"].append(corsa)
            os.close(c.reg._fd)
            with open(out / (x["nome"] + ".radice.tsv"), "w") as rad:
                for tr in sorted(glob.glob(os.path.join(cg, "traccia.*.tsv"))):
                    for l in open(tr, errors="replace"):
                        s = l.split()
                        if len(s) >= 2 and s[1] in ("inizio", "radice"):
                            rad.write("%s %s" % (os.path.basename(tr), l if l.endswith("\n") else l + "\n"))
            for f in ("lanci.log",):
                if (stati[x["nome"]] / f).exists():
                    (out / (x["nome"] + "." + f)).write_bytes((stati[x["nome"]] / f).read_bytes())
            durevole.scrivi(str(out / "ritenta.json"), (json.dumps(risultati, indent=1) + "\n").encode())
            print(json.dumps(dict(nome=x["nome"], **corsa)), flush=True)
    print("ritenta concluso", flush=True)


if __name__ == "__main__":
    main()
