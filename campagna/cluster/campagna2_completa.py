#!/usr/bin/env python3
"""docs/CAMPAGNA.md 15.3: the targeted completion of measurement 37034. NOT the campaign.

What 37034 did not give: the packing comparison with the CORRECT worker options (37034 ran the
manager without the laboratory options: nothing closed), the one-target-per-job variant, the
composition with an exit closed by the manager, the time of its final check.  The format part of
37034 (singles, text vs binary) is complete and is NOT repeated.

Same eight targets as 37034 (campagna/_privati/bersagli.json, fixed before 37034), same node and
binaries for both variants, the repaired manager (CONFIG 8, `--consumo stima --linea dividi`).
Equal budget per target in core-minutes: solo = 28 x M minutes; ladder = 7 x 5 + 14 x 15 + 28 x R
with R = M - 8.75, so a target left open is censored at the same core budget in both variants.
Every step starts only if its worst case fits before the job's end; a skipped step is written in
`censura.json` (never a silent shorter list).
"""
import argparse
import json
import os
import pathlib
import resource
import shutil
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "campagna"))
from libcampagna import config, durevole, scheletro as SK  # noqa: E402
from libcampagna.esegui import Campagna, Eseguibili  # noqa: E402
from libcampagna.misura import albero  # noqa: E402


def main():
    p = argparse.ArgumentParser()
    for name in ("lavoro", "out", "archivio", "bin", "db"):
        p.add_argument("--" + name, required=True)
    p.add_argument("--minuti-solo", type=float, default=45.0)
    p.add_argument("--minuti-sorelle", type=float, default=3.0,
                   help="manager minutes per sibling exit in the composition test (37070: 3 were not enough)")
    p.add_argument("--solo-composizione", action="store_true",
                   help="only the composition test: close the chosen target, then compose (docs/CAMPAGNA.md 15.4)")
    p.add_argument("--fine", type=float, required=True, help="epoch seconds: no step may end after this")
    a = p.parse_args()
    work, out = pathlib.Path(a.lavoro), pathlib.Path(a.out)
    private = ROOT / "campagna/_privati"
    cases = json.loads((private / "bersagli.json").read_text())
    solver, verifier, egdb = [str(pathlib.Path(a.bin) / n) for n in ("dama_solver", "dama_verify", "egdb_tool")]
    manager = "%s -I -B %s" % (sys.executable, ROOT / "manager/dama_gestore.py")
    cli = [sys.executable, "-I", "-B", str(ROOT / "campagna/campagna.py")]
    scala = [sys.executable, "-I", "-B", str(ROOT / "campagna/scala.py")]
    extra = ["--risolutore", solver, "--verificatore", verifier, "--gestore", manager, "--egdb-tool", egdb, "--db", a.db]
    exe = Eseguibili(solver, verifier, manager, egdb, a.db)
    M = a.minuti_solo
    R = M - (7 * 5 + 14 * 15) / 28.0
    censura = []

    def resta(minuti, nome):
        ok = time.time() + minuti * 60 + 120 <= a.fine
        if not ok:
            censura.append(dict(passo=nome, caso_peggiore_min=minuti, restavano_min=(a.fine - time.time()) / 60))
            durevole.scrivi(str(out / "censura.json"), (json.dumps(censura, indent=1) + "\n").encode())
            print("saltato %s: caso peggiore %.0f min" % (nome, minuti), flush=True)
        return ok

    def run(argv, name, allowed=(0,)):
        t0, load = time.monotonic(), list(os.getloadavg())
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        argv = ["/usr/bin/time", "-v", "-o", str(out / (name + ".time"))] + list(map(str, argv))
        with open(out / (name + ".log"), "wb") as log:
            pr = subprocess.Popen(argv, stdout=log, stderr=subprocess.STDOUT)
            last = 0
            try:
                while pr.poll() is None:
                    now = time.monotonic()
                    if now - last >= 15:
                        with open(out / "memoria.jsonl", "a") as f:
                            f.write(json.dumps(dict(nome=name, secondi=now - t0, **albero(pr.pid))) + "\n")
                        last = now
                    if time.time() > a.fine:
                        raise RuntimeError("fine del lavoro raggiunta durante %s" % name)
                    time.sleep(0.05)
            finally:
                if pr.poll() is None:
                    pr.terminate()
                    try:
                        pr.wait(60)
                    except subprocess.TimeoutExpired:
                        pr.kill()
                        pr.wait()
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        obj = dict(nome=name, codice=pr.returncode, secondi=time.monotonic() - t0,
                   cpu_s=after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime,
                   carico_inizio=load, carico_fine=list(os.getloadavg()), nodo=os.uname().nodename)
        with open(out / "misure.jsonl", "a") as f:
            f.write(json.dumps(obj) + "\n")
        print(json.dumps(obj), flush=True)
        if pr.returncode not in allowed:
            raise RuntimeError("fallito %s; vedere il log" % name)
        return obj

    states = {}
    for mode in ("scala", "solo"):
        states[mode] = []
        for i, case in enumerate(cases):
            sk = SK.Scheletro("dama", case["obiettivo"], case["fen"])
            sk.uscite[case["fen"]] = {}
            path = work / "target-sk.txt"
            SK.scrivi(str(path), sk)
            dest = work / mode / case["nome"]
            run(cli + ["crea", dest, "--scheletro", path, "--campiona2", "60"], "%s-%d-crea" % (mode, i))
            states[mode].append(str(dest))
    # the worker options really used (the 37034 defect): one CONFIG line, before any search
    cfg = config.leggi(states["scala"][0])
    durevole.scrivi(str(out / "opzioni.json"), (json.dumps(dict(lavoratore2=cfg["lavoratore2"], crea2=cfg["crea2"]),
                                                          indent=1) + "\n").encode())
    lists = {}
    for mode in states:
        lists[mode] = work / (mode + ".txt")
        lists[mode].write_text("".join(s + "\n" for s in states[mode]))

    info = json.loads((private / "composizione.json").read_text())
    chosen = info["bersaglio"]
    proofstate = work / "scala" / chosen["nome"]
    composta = [False]

    def composizione(dopo):
        if composta[0]:
            return
        cp = Campagna(str(proofstate), config.leggi(proofstate), exe)
        if not cp.st.prova(chosen["fen"]) or not resta(10 + 7 * a.minuti_sorelle, "composizione-" + dopo):
            return
        composta[0] = True
        final = work / "composizione"
        run(cli + ["crea", final, "--scheletro", private / "sotto.txt"], "composizione-crea")
        run(cli + ["unisci", final, proofstate / "registro.log", "--pozzo", proofstate / "certificati",
                   "--verificatore", verifier, "--db", a.db], "composizione-importa")
        run(cli + ["esegui", final, "--fase", "1", "--processi", "8"] + extra, "composizione-singoli", (0, 1))
        c = Campagna(str(final), config.leggi(final), exe, ripara=True)
        c.cfg.update(minuti2=a.minuti_sorelle, estensioni2=0)
        for fen in c.bersagli():
            if not c.st.prova(fen):
                c.una_corsa(fen)
        os.close(c.reg._fd)
        rc = run(cli + ["componi", final, "--verificatore", verifier, "--db", a.db, "--esporta", work / "finale"],
                 "composizione-finale", (0, 1))["codice"]
        st = Campagna(str(final), config.leggi(final), exe).st
        aperte = [u for u in SK.leggi(str(private / "sotto.txt")).uscite if not st.prova(u)]
        durevole.scrivi(str(out / "composizione.json"), (json.dumps(dict(dopo=dopo, codice=rc, aperte=aperte,
                        uscite=info["uscite"]), indent=1) + "\n").encode())
        if rc != 0:
            return
        archive = pathlib.Path(a.archivio)
        parent_bytes = sum(q.stat().st_size for q in archive.parent.rglob("*") if q.is_file()) if archive.parent.exists() else 0
        new_bytes = sum(q.stat().st_size for q in (work / "finale").iterdir() if q.is_file())
        if parent_bytes + new_bytes + 10000000 >= 45000000000:
            raise RuntimeError("chiusura non archiviata: supererebbe il limite")
        archive.mkdir(parents=True, exist_ok=False)
        shutil.copytree(work / "finale", archive / "finale")
        shutil.copyfile(final / "registro.log", archive / "registro.log")
        (out / "archivio.txt").write_text(str(archive) + "\n")
        sha = st.composizioni[-1][0]
        root = SK.leggi(str(private / "sotto.txt")).radice
        run([verifier, "cert", "--richiesta", "NON_PERDE", "W", root, "--db", "kingsrow2", a.db,
             "--pacchetto", archive / "finale", archive / "finale" / (sha + ".txt")], "composizione-isolata")

    if a.solo_composizione:
        k = [c["nome"] for c in cases].index(chosen["nome"])
        uno = work / "uno-composizione.txt"
        uno.write_text(states["scala"][k] + "\n")
        run(scala + ["scala", uno, "--gradino", "28,1,30,160", "--out", out / "composizione-bersaglio"] + extra,
            "composizione-bersaglio", (0, 1))
        composizione("bersaglio")
        print("composizione conclusa", flush=True)
        return
    n = len(cases)
    if resta(10, "scala-0"):
        run(scala + ["scala", lists["scala"], "--gradino", "7,4,5,38", "--out", out / "scala-0"] + extra, "scala-0", (0, 1))
        composizione("gradino0")
    if resta(15 * ((n + 1) // 2), "scala-1"):
        run(scala + ["scala", lists["scala"], "--gradino", "14,2,15,78", "--out", out / "scala-1"] + extra, "scala-1", (0, 1))
        composizione("gradino1")
    # Then target by target, in list order: the last rung (only the minutes still allowed by the
    # equal core budget) and the one-target-per-job run of the SAME target, so that a job running
    # out of time censors both variants of the same trailing targets, never one variant only.
    for i, case in enumerate(cases):
        uno = work / ("uno-%d.txt" % i)
        st = Campagna(states["scala"][i], config.leggi(states["scala"][i]), exe).st
        if not st.prova(case["fen"]) and resta(R + 5, "scala-2-%d" % i):
            uno.write_text(states["scala"][i] + "\n")
            run(scala + ["scala", uno, "--gradino", "28,1,%g,160" % R, "--out", out / ("scala-2-%d" % i)] + extra,
                "scala-2-%d" % i, (0, 1))
            composizione("gradino2")
        if resta(M + 5, "solo-%d" % i):
            uno.write_text(states["solo"][i] + "\n")
            run(scala + ["scala", uno, "--gradino", "28,1,%g,160" % M, "--out", out / ("solo-%d" % i)] + extra,
                "solo-%d" % i, (0, 1))
    comparison = []
    for i, case in enumerate(cases):
        proofs = []
        for mode in ("scala", "solo"):
            st = Campagna(states[mode][i], config.leggi(states[mode][i]), exe).st
            proof = st.prova(case["fen"])
            proofs.append(proof[1] if proof else None)
        comparison.append(dict(nome=case["nome"], scala=proofs[0], solo=proofs[1],
                               identici=proofs[0] == proofs[1] and proofs[0] is not None))
    durevole.scrivi(str(out / "confronto.json"), (json.dumps(comparison, indent=2) + "\n").encode())
    print("completamento concluso", flush=True)


if __name__ == "__main__":
    main()
