#!/usr/bin/env python3
"""docs/CAMPAIGN.md 16.6: the small fallback measurement.  NOT the campaign.

Material (book-derived, git-ignored, made on the laptop by campagna/strumenti/prepara_ripiego.py):
<elenco.json> and <dir>/<name>/sotto.txt: for a known hard exit, the sub-skeleton rooted at its X
parent with the rule's first fallback step (move 2).  Each sub-skeleton is ONE fan of the rule
(`crea --ventaglio`): stage 1 on every exit (24 single jobs at a time), then the repaired manager up to
the threshold on the exits beyond 10^8, the fan stopping at its first exit over the threshold.

Measured per fan: exits, closed by single jobs, beyond 10^8 ("new hard exits per fallback"), lost,
manager runs, closed under the threshold, first failure; fan RIUSCITA / FALLITA / censored.
Stage 1 of ALL fans first (cheap, the main number), then stage 2 fan by fan while time remains.
"""
import argparse
import glob
import json
import os
import resource
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "campagna"))
from libcampagna import config, durevole, registro, soglia as SO, scheletro as SK  # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--elenco", required=True)
    p.add_argument("--lavoro", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--bin", required=True)
    p.add_argument("--db", default="")
    p.add_argument("--soglia", type=float, default=15.0)
    p.add_argument("--processi", type=int, default=24)
    p.add_argument("--fine", type=float, required=True, help="epoch seconds: no step may end after this")
    p.add_argument("--opzioni-crea", default="", help="extra options of crea (local tests only)")
    p.add_argument("--margine1", type=float, default=20.0, help="minutes that a fan's stage 1 needs at least")
    a = p.parse_args()
    out, work = pathlib.Path(a.out), pathlib.Path(a.lavoro)
    elenco = [r for r in json.load(open(a.elenco)) if r.get("mossa")]
    base = pathlib.Path(a.elenco).parent
    solver, verifier, egdb = [str(pathlib.Path(a.bin) / n) for n in ("dama_solver", "dama_verify", "egdb_tool")]
    gestore = "%s -I -B %s" % (sys.executable, ROOT / "manager/dama_gestore.py")
    cli = [sys.executable, "-I", "-B", str(ROOT / "campagna/campagna.py")]
    exe = ["--risolutore", solver, "--verificatore", verifier, "--gestore", gestore]
    if a.db:
        exe += ["--egdb-tool", egdb, "--db", a.db]
    risultati = {}

    cpu = {}

    def run(argv, nome, log):
        t0 = time.time()
        ru0 = resource.getrusage(resource.RUSAGE_CHILDREN)
        with open(log, "ab") as f:
            pr = subprocess.Popen([str(x) for x in argv], stdout=f, stderr=subprocess.STDOUT)
            while pr.poll() is None:
                if time.time() > a.fine:
                    pr.terminate()
                    pr.wait()
                    raise RuntimeError("fine del lavoro durante %s" % nome)
                time.sleep(1)
        ru1 = resource.getrusage(resource.RUSAGE_CHILDREN)
        cpu["ultimo"] = ru1.ru_utime + ru1.ru_stime - ru0.ru_utime - ru0.ru_stime
        return pr.returncode, time.time() - t0

    def riassumi(r, st_dir):
        reg = registro.Registro(str(st_dir))
        st = registro.Stato(reg.rileggi())
        cfg = config.leggi(str(st_dir))
        sk = SK.leggi(str(st_dir / "scheletri" / (st.scheletro + ".txt")))
        stati = {}
        for u in sk.uscite:
            s = st.stato(u, cfg["max_errori"])
            stati[s] = stati.get(s, 0) + 1
        dure = sorted(u for u in sk.uscite if any(e[0] == 1 and e[1] == "IGNOTO" for e in st.esiti.get(u, [])))
        corse = {u: [(round(c[2], 2), c[4]) for c in st.corse2.get(u, [])] for u in dure if st.corse2.get(u)}
        chiuse2 = [u for u in dure if st.prova(u) and st.prova(u)[0] == 2]
        e, colpa = SO.esito_prova(sk, st, cfg, sk.radice) if sk.radice in st.prove else (None, None)
        r.update(uscite=len(sk.uscite), stati=stati, oltre_1e8=len(dure), corse_gestore=len(corse),
                 chiuse_gestore=len(chiuse2), corse=corse, esito_ventaglio=e or "in_corso_o_censurato",
                 prima_oltre_soglia=colpa)
        durevole.scrivi(str(out / "ripiego.json"), (json.dumps(risultati, indent=1) + "\n").encode())

    for r in elenco:
        d = work / r["nome"]
        log = out / (r["nome"] + ".log")
        rc, s = run(cli + ["crea", d, "--scheletro", base / r["nome"] / "sotto.txt", "--ripiego", "soglia", "--ordine-ripiego", "mosse",
                           "--soglia0", "%g" % a.soglia, "--giri", "1", "--ventaglio"] +
                    ([x for x in a.opzioni_crea.split()] if a.opzioni_crea else []), "crea", log)
        if rc:
            raise RuntimeError("crea fallito per %s" % r["nome"])
        risultati[r["nome"]] = dict(r, soglia=a.soglia)
    for r in elenco:                                     # stage 1 of every fan: the main number
        d = work / r["nome"]
        if time.time() + a.margine1 * 60 > a.fine:
            risultati[r["nome"]]["censura"] = "fase 1 non eseguita"
            durevole.scrivi(str(out / "ripiego.json"), (json.dumps(risultati, indent=1) + "\n").encode())
            continue
        rc, s = run(cli + ["esegui", d, "--fase", "1", "--processi", a.processi] + exe, "fase1", out / (r["nome"] + ".log"))
        risultati[r["nome"]]["fase1_s"] = round(s)
        # stage 1 as a whole: core-seconds used / (28 x wall) (the job has 28 cores; 24 single jobs)
        risultati[r["nome"]]["fase1_cpu_s"] = round(cpu["ultimo"])
        risultati[r["nome"]]["fase1_core_fermi"] = round(1 - cpu["ultimo"] / (28 * max(s, 1)), 3)
        riassumi(risultati[r["nome"]], d)
    for r in elenco:                                     # stage 2: the fan up to its first failure
        d = work / r["nome"]
        if "censura" in risultati[r["nome"]]:
            continue
        if time.time() + (a.soglia + 15) * 60 > a.fine:
            risultati[r["nome"]]["censura"] = "fase 2 non eseguita o interrotta"
            riassumi(risultati[r["nome"]], d)
            continue
        try:
            rc, s = run(cli + ["esegui", d, "--fase", "2"] + exe, "fase2", out / (r["nome"] + ".log"))
            risultati[r["nome"]]["fase2_s"] = round(s)
            risultati[r["nome"]]["fase2_cpu_s"] = round(cpu["ultimo"])
        except RuntimeError:
            risultati[r["nome"]]["censura"] = "fase 2 interrotta dalla fine del lavoro"
        riassumi(risultati[r["nome"]], d)
        # per exit: core-seconds of every manager run (cpu.tsv: exit, wall s, cpu s, workers) and the
        # `radice` trace lines along every run (to calibrate raddoppio_avanza, docs/CAMPAIGN.md 16.7)
        per_uscita = {}
        with open(out / (r["nome"] + ".radice.tsv"), "w") as rad:
            for cg in sorted(glob.glob(str(d / "gestori" / "*"))):
                righe = [l.split() for l in open(os.path.join(cg, "cpu.tsv"))] if os.path.exists(os.path.join(cg, "cpu.tsv")) else []
                for t in righe:
                    x = per_uscita.setdefault(t[0], dict(parete_s=0.0, cpu_s=0.0, disponibili=0.0))
                    x["parete_s"] += float(t[1])
                    x["cpu_s"] += float(t[2])
                    x["disponibili"] += float(t[1]) * int(t[3])
                u = righe[0][0] if righe else os.path.basename(cg)
                for tr in sorted(glob.glob(os.path.join(cg, "traccia.*.tsv"))):
                    for l in open(tr, errors="replace"):
                        t = l.split()
                        if len(t) >= 2 and t[1] in ("inizio", "radice"):
                            rad.write("%s %s %s" % (u, os.path.basename(tr), l if l.endswith("\n") else l + "\n"))
        for x in per_uscita.values():
            x["core_fermi"] = round(1 - x["cpu_s"] / x["disponibili"], 3) if x["disponibili"] else None
        risultati[r["nome"]]["gestore_per_uscita"] = per_uscita
        durevole.scrivi(str(out / "ripiego.json"), (json.dumps(risultati, indent=1) + "\n").encode())
        subprocess.run(cli + ["stato", d, "--uscite", "--soglie"], stdout=open(out / (r["nome"] + ".stato"), "wb"))
        for f in ("registro.log", "riassunto.txt", "lanci.log"):
            if (d / f).exists():
                (out / (r["nome"] + "." + f)).write_bytes((d / f).read_bytes())
    print("misura del ripiego conclusa", flush=True)


if __name__ == "__main__":
    main()
