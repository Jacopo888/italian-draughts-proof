#!/usr/bin/env python3
"""Cluster measurements only. One fixed list, same binaries/node; publish every result early."""
import argparse
import hashlib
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
from libcampagna import certificati, config, durevole, scheletro as SK
from libcampagna.esegui import Campagna, Eseguibili
from libcampagna.misura import albero


def main():
    p = argparse.ArgumentParser()
    for name in ("lavoro", "out", "archivio", "bin", "db"):
        p.add_argument("--" + name, required=True)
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
    started = time.monotonic()
    def run(argv, name, allowed=(0,), timeout=None):
        t0, load = time.monotonic(), list(os.getloadavg())
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        argv = list(map(str, argv))
        if os.path.exists("/usr/bin/time"):
            argv = ["/usr/bin/time", "-v", "-o", str(out / (name + ".time"))] + argv
        with open(out / (name + ".log"), "wb") as log:
            result = subprocess.Popen(argv, stdout=log, stderr=subprocess.STDOUT)
            last = 0
            try:
                while result.poll() is None:
                    now = time.monotonic()
                    if now - last >= 15:
                        sample = dict(nome=name, secondi=now-t0, **albero(result.pid))
                        with open(out / "memoria.jsonl", "a") as f:
                            f.write(json.dumps(sample) + "\n")
                        last = now
                    if timeout and now-t0 > timeout:
                        raise subprocess.TimeoutExpired(argv, timeout)
                    time.sleep(0.05)
            finally:
                if result.poll() is None:
                    result.terminate()
                    try:
                        result.wait(30)
                    except subprocess.TimeoutExpired:
                        result.kill()
                        result.wait()
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        obj = dict(nome=name, codice=result.returncode, secondi=time.monotonic()-t0,
                   cpu_s=after.ru_utime+after.ru_stime-before.ru_utime-before.ru_stime,
                   carico_inizio=load, carico_fine=list(os.getloadavg()), nodo=os.uname().nodename)
        with open(out / "misure.jsonl", "a") as f:
            f.write(json.dumps(obj) + "\n")
            f.flush()
            os.fsync(f.fileno())
        print(json.dumps(obj), flush=True)
        if result.returncode not in allowed:
            raise RuntimeError("fallito %s; vedere il log" % name)
        return obj

    # Matched text/binary measurements of the SAME proof, not different solver runs.
    singles = json.loads((private / "singoli.json").read_text())
    sizes = []
    for i, case in enumerate(singles):
        d = work / ("single%d" % i)
        sk = SK.Scheletro("dama", case["obiettivo"], case["fen"])
        sk.uscite[case["fen"]] = {}
        path = work / "single-sk.txt"
        SK.scrivi(str(path), sk)
        run(cli + ["crea", d, "--scheletro", path, "--opzioni1", config.FASE1 + " --formato testo"], "single%d-crea" % i)
        c = Campagna(str(d), config.leggi(d), exe)
        # Time tiny jobs separately: includes process startup and DB open.
        for dbmode in ("none", "full"):
            tiny = work / ("tiny%d-%s" % (i, dbmode))
            opts = [solver, "risolvi", "--fen", case["fen"], "--obiettivo", case["obiettivo"],
                    "--modo", "indizi", "--max-espansioni", "1", "--mib-tabella", "16", "--uscita", str(tiny)]
            if dbmode == "full":
                opts += ["--db", "kingsrow2", a.db]
            run(opts, "tiny%d-%s" % (i, dbmode), (0, 4))
        run(cli + ["esegui", d, "--fase", "1", "--processi", "1"] + extra, "single%d" % i)
        c = Campagna(str(d), config.leggi(d), exe)
        proof = c.st.prova(case["fen"])
        if proof is None:
            raise RuntimeError("singolo noto non chiuso")
        src = c.pozzo.trova(proof[1])
        binary = work / ("single%d.bin" % i)
        run([verifier, "converti", src, binary], "convert%d" % i)
        for rep in range(2):
            # Reverse order on the second pass to expose cache/order effects.
            for fmt, cert in (("text", src), ("binary", str(binary)))[::1 if rep == 0 else -1]:
                run([verifier, "cert", "--richiesta", "NON_PERDE", case["obiettivo"], case["fen"],
                     "--db", "kingsrow2", a.db, cert], "check%d-%s-%d" % (i, fmt, rep))
        sizes.append(dict(indice=i, esp_attese=case["esp"], testo=os.path.getsize(src), binario=binary.stat().st_size))
        durevole.scrivi(str(out / "formati.json"), (json.dumps(sizes, indent=2)+"\n").encode())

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
    lists = {}
    for mode in states:
        lists[mode] = work / (mode + ".txt")
        lists[mode].write_text("".join(s + "\n" for s in states[mode]))

    # First rung is cheap and yields the manager proof for the composition test early.
    rung0 = run(scala + ["scala", lists["scala"], "--gradino", "7,4,5,38", "--out", out / "scala-prima"] + extra,
                "scala-prima", (0, 1))
    info = json.loads((private / "composizione.json").read_text())
    chosen = info["bersaglio"]
    proofstate = work / "scala" / chosen["nome"]
    cp = Campagna(str(proofstate), config.leggi(proofstate), exe)
    if cp.st.prova(chosen["fen"]):
        final = work / "composizione"
        run(cli + ["crea", final, "--scheletro", private / "sotto.txt"], "composizione-crea")
        run(cli + ["unisci", final, proofstate / "registro.log", "--pozzo", proofstate / "certificati",
                   "--verificatore", verifier, "--db", a.db], "composizione-importa")
        run(cli + ["esegui", final, "--fase", "1", "--processi", "8"] + extra, "composizione-singoli", (0, 1))
        # Other hard siblings, if any: at most three minutes each. No campaign targets.
        c = Campagna(str(final), config.leggi(final), exe, ripara=True)
        c.cfg.update(minuti2=3.0, estensioni2=0)
        for fen in c.bersagli():
            if not c.st.prova(fen):
                c.una_corsa(fen)
        os.close(c.reg._fd)
        rc = run(cli + ["componi", final, "--verificatore", verifier, "--db", a.db,
                        "--esporta", work / "finale"], "composizione-finale", (0, 1))["codice"]
        if rc == 0:
            # Retain ONLY the final closure and tiny metadata, never the manager's work state.
            archive = pathlib.Path(a.archivio)
            parent_bytes = sum(p.stat().st_size for p in archive.parent.rglob("*") if p.is_file()) if archive.parent.exists() else 0
            new_bytes = sum(p.stat().st_size for p in (work / "finale").iterdir() if p.is_file())
            if parent_bytes + new_bytes + 10000000 >= 50000000000:
                raise RuntimeError("chiusura non archiviata: supererebbe il limite di 50 GB")
            archive.mkdir(parents=True, exist_ok=False)
            shutil.copytree(work / "finale", archive / "finale")
            shutil.copyfile(final / "registro.log", archive / "registro.log")
            (out / "archivio.txt").write_text(str(archive)+"\n")
            st = Campagna(str(final), config.leggi(final), exe).st
            sha = st.composizioni[-1][0]
            # Independent command with explicit root of the small book sub-skeleton.
            root = SK.leggi(str(private / "sotto.txt")).radice
            run([verifier, "cert", "--richiesta", "NON_PERDE", "W", root, "--db", "kingsrow2", a.db,
                 "--pacchetto", archive / "finale", archive / "finale" / (sha+".txt")], "composizione-isolata")

    # Resume the same states. Completed targets are skipped; only physical resources change.
    rung1 = run(scala + ["scala", lists["scala"], "--gradino", "14,2,15,78", "--gradino", "28,1,100,160",
                        "--out", out / "scala-promosse"] + extra, "scala-promosse", (0, 1))
    run(scala + ["scala", lists["solo"], "--gradino", "28,1,100,160", "--out", out / "solo"] + extra,
        "solo", (0, 1))
    # Compare root certificate identities target by target (stronger than comparing verdicts).
    comparison = []
    for i, case in enumerate(cases):
        proofs = []
        for mode in ("scala", "solo"):
            st = Campagna(states[mode][i], config.leggi(states[mode][i]), exe).st
            proof = st.prova(case["fen"])
            proofs.append(proof[1] if proof else None)
        comparison.append(dict(nome=case["nome"], scala=proofs[0], solo=proofs[1], identici=proofs[0] == proofs[1]))
    durevole.scrivi(str(out / "confronto.json"), (json.dumps(comparison, indent=2)+"\n").encode())
    print("misure concluse in", time.monotonic()-started, "secondi", flush=True)


if __name__ == "__main__":
    main()
