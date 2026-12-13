#!/usr/bin/env python3
"""docs/CAMPAIGN.md 18.1: ONE certificate for a whole fan closed in 37072 (single jobs AND manager),
leaves in BINARY form, accepted by the UNMODIFIED checker in a folder holding only its closure.
NOT the campaign.  If `componi` or the checker refuses, the reason is the result (kept in OUT).

Material (book-derived, git-ignored): <dir>/sotto.txt (the fan's sub-skeleton, root = an X node).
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
from libcampagna import certificati, config, durevole, registro, scheletro as SK  # noqa: E402
from libcampagna.misura import albero  # noqa: E402


def aiuto_controllo(st_dir, out, aiutanti, root):
    """docs/CAMPAIGN.md 26: stop the helpers; per job (guide, each helper) the live workers at once; every
    job folder launched once unless the launch was interrupted; claims left."""
    import re
    for h in aiutanti:
        if h.poll() is None:
            h.terminate()
        h.wait()
    logs = [st_dir / "lanci.log"] + sorted((st_dir / "aiuto").glob("lanci-*.log"))
    info = dict(codici_aiutanti=[h.returncode for h in aiutanti])
    avvii, interrotti = {}, {}
    for lg in logs:
        if not lg.exists():
            continue
        shutil.copyfile(lg, out / ("aiuto-" + lg.name if lg.parent.name == "aiuto" else lg.name))
        r = subprocess.run([sys.executable, "-I", "-B", str(root / "campagna/strumenti/vivi_insieme.py"), str(lg)],
                           stdout=subprocess.PIPE).stdout.decode()
        info["vivi_" + lg.name] = r.splitlines()[:3]
        for l in lg.read_text(errors="replace").splitlines():
            m = re.search(r"parallelo avvio (\S+) ", l)
            if m:
                avvii.setdefault(m.group(1), []).append(lg.name)
            m = re.search(r"(INTERROTTO: lavoro parallelo|lavoro interrotto|lavoro fermato|presa di un aiutante scomparso tolta:) ([^\s,]+)", l)
            if m:
                interrotti[m.group(2)] = interrotti.get(m.group(2), 0) + 1
    info["cartelle"] = len(avvii)
    info["per_lavoro"] = {n: sum(1 for v in avvii.values() for x in v if x == n) for n in {x for v in avvii.values() for x in v}}
    info["due_volte_senza_interruzione"] = sorted(c for c, v in avvii.items() if len(v) > 1 + interrotti.get(c, 0))
    info["prese_rimaste"] = sorted(os.listdir(st_dir / "aiuto" / "unita"))
    durevole.scrivi(str(out / "aiuto.json"), (json.dumps(info, indent=1) + "\n").encode())
    print(json.dumps(info), flush=True)


def disposizione(st_dir, out):
    """docs/CAMPAIGN.md 29: from the Cpus_allowed_list read back from every worker right after its start (lanci.log
    of guide and helpers; the same string is in each folder's affinita.txt) and the node's topology: guide teams
    only on socket 0, helper teams only on socket 1, no two live teams sharing a core, every team with exactly its
    size of cores."""
    import re
    from libcampagna import affinita
    topo = affinita.topologia(range(os.cpu_count()))
    sets = lambda p: {int(y) for x in p.split(",") for y in (range(int(x.split("-")[0]), int(x.split("-")[-1]) + 1))}
    squadre = []
    for lg in [st_dir / "lanci.log"] + sorted((st_dir / "aiuto").glob("lanci-*.log")):
        inizio, fine = {}, {}
        for r in lg.read_text(errors="replace").splitlines():
            m = re.search(r"parallelo avvio (\S+) .* core (\d+) .* cpu (\S+) pid (\d+) t ([0-9.]+)", r)
            if m:
                inizio[int(m.group(4))] = (float(m.group(5)), int(m.group(2)), sets(m.group(3)), m.group(1))
            m = re.search(r"parallelo uscito pid (\d+) t ([0-9.]+)", r)
            if m:
                fine[int(m.group(1))] = float(m.group(2))
        for pid, (t0, c, cpu, d) in inizio.items():
            squadre.append(dict(chi=lg.name, pid=pid, t0=t0, t1=fine.get(pid, 1e18), core=c, cpu=sorted(cpu), cartella=d,
                                socket=sorted({topo[x][0] for x in cpu if x in topo})))
    errori = []
    for q in squadre:
        atteso = 0 if q["chi"] == "lanci.log" else 1
        if q["socket"] != [atteso]:
            errori.append("%s pid %d sui socket %s" % (q["chi"], q["pid"], q["socket"]))
        if len(q["cpu"]) != q["core"]:
            errori.append("%s pid %d: %d cpu per %d core" % (q["chi"], q["pid"], len(q["cpu"]), q["core"]))
        f = st_dir / "parallelo" / q["cartella"] / "affinita.txt"
        if f.exists() and sets(f.read_text().split("permessi")[1].split()[0]) != set(q["cpu"]):
            errori.append("affinita.txt di %s diversa da lanci.log" % q["cartella"])
    for i, p in enumerate(squadre):
        for q in squadre[i + 1:]:
            if p["t0"] < q["t1"] and q["t0"] < p["t1"] and set(p["cpu"]) & set(q["cpu"]):
                errori.append("pid %d e %d vivi insieme sugli stessi core" % (p["pid"], q["pid"]))
    info = dict(squadre=len(squadre), per_taglia={c: sum(1 for q in squadre if q["core"] == c) for c in {q["core"] for q in squadre}},
                guida_socket=sorted({s for q in squadre if q["chi"] == "lanci.log" for s in q["socket"]}),
                aiutanti_socket=sorted({s for q in squadre if q["chi"] != "lanci.log" for s in q["socket"]}),
                errori=errori)
    durevole.scrivi(str(out / "disposizione.json"), (json.dumps(dict(info, elenco=squadre), indent=1) + "\n").encode())
    print(json.dumps(info), flush=True)


def main():
    p = argparse.ArgumentParser()
    for k in ("ventaglio", "lavoro", "out", "archivio", "bin", "db"):
        p.add_argument("--" + k, required=True)
    p.add_argument("--minuti2", type=float, default=60.0)
    p.add_argument("--parallelo", action="store_true", help="docs/CAMPAIGN.md 21: second stage = parallel worker")
    p.add_argument("--indice-db")
    p.add_argument("--core2p", default="13,13")
    p.add_argument("--soglia", type=float, default=0.0,
                   help="docs/CAMPAIGN.md 24: threshold rule with this soglia0 (minutes), campaign sizes and caps")
    p.add_argument("--giri", type=int, default=3, help="with --soglia: rounds esegui + planner")
    p.add_argument("--libro", help="with --soglia: the book copy for the planner (scheletro_W.txt inside)")
    p.add_argument("--sigterm", type=float, default=0.0,
                   help="with --soglia: SIGTERM to the guide's process group this many seconds after the first parallel result, then resume")
    p.add_argument("--aiutante", action="store_true",
                   help="docs/CAMPAIGN.md 26: with --soglia, a helper process (campagna.py aiuta) on the other half of "
                        "the job's cores; small sizes (2 lanes of 6 cores, one worker by memory, in each half)")
    p.add_argument("--sigterm-aiutante", type=float, default=0.0,
                   help="with --aiutante: SIGTERM to the helper this many seconds after its first start, then a new helper")
    p.add_argument("--soglie", help="docs/CAMPAIGN.md 28: order soglie with these thresholds (minutes, comma "
                   "separated) and three small sizes (6 cores; 2 lanes per half of the job)")
    p.add_argument("--soglie-dopo", help="docs/CAMPAIGN.md 28: after the rounds, an explicit CONFIG change "
                   "(campagna.py configura) to these thresholds, a new helper, then the rounds again")
    p.add_argument("--ripetizioni", help="docs/CAMPAIGN.md 30: attempts at each threshold of --soglie")
    p.add_argument("--ripetizioni-dopo", help="docs/CAMPAIGN.md 30: ripetizioni of the CONFIG change (--soglie-dopo)")
    p.add_argument("--espansioni2p", help="docs/CAMPAIGN.md 30: expansion cap of each size (0 = none)")
    p.add_argument("--per-socket", action="store_true",
                   help="docs/CAMPAIGN.md 29: guide on socket 0, helper on socket 1 (half of the job's cores each), "
                        "sizes 6 / 12 / 12 cores: the shape of 13 / 26 / 26 on a whole node")
    p.add_argument("--fine", type=float, required=True)
    a = p.parse_args()
    out, work, arch = pathlib.Path(a.out), pathlib.Path(a.lavoro), pathlib.Path(a.archivio)
    solver, verifier, egdb = [str(pathlib.Path(a.bin) / n) for n in ("dama_solver", "dama_verify", "egdb_tool")]
    gestore = "%s -I -B %s" % (sys.executable, ROOT / "manager/dama_gestore.py")
    cli = [sys.executable, "-I", "-B", str(ROOT / "campagna/campagna.py")]
    exe = ["--risolutore", solver, "--verificatore", verifier, "--gestore", gestore, "--egdb-tool", egdb, "--db", a.db]
    par_crea = []
    if a.parallelo:
        exe += ["--risolutore-par", str(pathlib.Path(a.bin) / "dama_solver_par"), "--core-totali",
                os.environ.get("NCPUS", "28")] + (["--indice-db", a.indice_db] if a.indice_db else [])
        par_crea = ["--stadio2", "parallelo", "--opzioni2p", config.OPZIONI2P + " --formato binario",
                    "--core2p", a.core2p, "--arresto-automatico", "1", "--memoria-libera-min-gb", "15"]
        exe += ["--core-lavoro", os.environ.get("NCPUS", "28")]
    if a.parallelo and a.soglia:
        # the campaign's own configuration (docs/CAMPAIGN.md 22.1), with a short first threshold
        i = par_crea.index("--core2p")
        del par_crea[i:i + 2]
        par_crea += ["--core2p", "13,13,13", "--tabella2p", "24576,49152,49152", "--archivio2p", "24576,40960,40960",
                     "--secondi2p", "900,1800,1800", "--picco2p-gb", "105,185,185", "--memoria2p-gb", "195",
                     "--ripiego", "soglia", "--soglia0", "%g" % a.soglia, "--giri", "0", "--minuti-fermo2", "30",
                     "--disco-max-gb", "400", "--disco-libero-min-gb", "200"]
    aiuto_argv = None
    if a.parallelo and a.soglia and a.aiutante:
        # docs/CAMPAIGN.md 26: guide and helper, each on half of the job's physical cores (balanced over
        # the sockets, disjoint: --salta-core), each with 2 lanes of 6 cores and its own memory plan
        # (85 GB: one worker alive at a time per job, memory is the limit; the PBS job has 200 GB)
        n = int(os.environ.get("NCPUS", "28"))
        i = par_crea.index("--core2p")
        del par_crea[i:]
        par_crea += ["--arresto-automatico", "1", "--memoria-libera-min-gb", "15",
                     "--core2p", "6,6,6", "--tabella2p", "8192,8192,8192", "--archivio2p", "8192,8192,8192",
                     "--secondi2p", "900,1800,1800", "--picco2p-gb", "80,80,80", "--memoria2p-gb", "85",
                     "--ripiego", "soglia", "--soglia0", "%g" % a.soglia, "--giri", "0", "--minuti-fermo2", "30",
                     "--disco-max-gb", "400", "--disco-libero-min-gb", "200"]
        i = exe.index("--core-totali")
        exe[i + 1] = str(n // 2)
        i = exe.index("--core-lavoro")
        exe[i + 1] = str(n // 2)
        exe += ["--con-aiuto"]
        aiuto_argv = cli + ["aiuta", None, "--risolutore-par", str(pathlib.Path(a.bin) / "dama_solver_par"),
                            "--db", a.db, "--core-totali", str(n // 2), "--core-lavoro", str(n // 2),
                            "--salta-core", str(n // 4), "--attesa-fine", "600"] + (
                                ["--indice-db", a.indice_db] if a.indice_db else [])
    if a.per_socket and aiuto_argv:
        # docs/CAMPAIGN.md 29: each job on one socket (n/2 physical cores there), not on half of both
        i = aiuto_argv.index("--salta-core")
        del aiuto_argv[i:i + 2]
        aiuto_argv += ["--socket", "1"]
        exe += ["--socket", "0"]
    if a.soglie:
        # docs/CAMPAIGN.md 28: the order soglie, three sizes (one per threshold), each half of the job (guide,
        # helper) with 2 lanes of 6 cores; declared peaks of the merged worker with 8-16 GiB tables
        def metti(k, v):
            if k in par_crea:
                par_crea[par_crea.index(k) + 1] = v
            else:
                par_crea.extend([k, v])
        for k, v in (("--ordine-ripiego", "soglie"), ("--soglie", a.soglie), ("--core2p", "6,6,6"),
                     ("--tabella2p", "8192,8192,16384"), ("--archivio2p", "4096,8192,8192"),
                     ("--secondi2p", "900,1800,1800"), ("--picco2p-gb", "40,45,50"), ("--memoria2p-gb", "85")):
            metti(k, v)
        if a.per_socket:
            # 14 cores per job on one socket, 2 of reserve: two lanes of 6 or one of 12 (as 13 / 26 on 28)
            for k, v in (("--core2p", "6,12,12"), ("--tabella2p", "8192,16384,16384"), ("--archivio2p", "4096,8192,8192"),
                         ("--picco2p-gb", "40,50,50")):
                metti(k, v)
        for k, v in (("--ripetizioni", a.ripetizioni), ("--espansioni2p", a.espansioni2p)):
            if v:
                metti(k, v)
    sk = SK.leggi(str(pathlib.Path(a.ventaglio) / "sotto.txt"))
    st_dir = work / "stato"
    aiutanti = []

    def nuovo_aiutante(nome):
        argv = [str(x) for x in aiuto_argv]
        argv[argv.index("aiuta") + 1] = str(st_dir)
        f = open(out / ("aiutante-%s.log" % nome), "wb")
        aiutanti.append(subprocess.Popen(argv + ["--chi", "aiutante-" + nome], stdout=f, stderr=subprocess.STDOUT,
                                         start_new_session=True))

    def run(argv, nome, ok=(0,)):
        t0, ru0 = time.time(), resource.getrusage(resource.RUSAGE_CHILDREN)
        argv = ["/usr/bin/time", "-v", "-o", str(out / (nome + ".time"))] + [str(x) for x in argv]
        with open(out / (nome + ".log"), "wb") as f:
            pr = subprocess.Popen(argv, stdout=f, stderr=subprocess.STDOUT)
            ultimo = 0
            while pr.poll() is None:
                if time.time() - ultimo >= 15:
                    with open(out / "memoria.jsonl", "a") as m:
                        m.write(json.dumps(dict(nome=nome, secondi=time.time() - t0, **albero(pr.pid))) + "\n")
                    ultimo = time.time()
                if time.time() > a.fine:
                    pr.terminate()
                    pr.wait()
                    raise RuntimeError("fine del lavoro durante %s" % nome)
                time.sleep(0.2)
        ru1 = resource.getrusage(resource.RUSAGE_CHILDREN)
        r = dict(nome=nome, codice=pr.returncode, secondi=time.time() - t0,
                 cpu_s=ru1.ru_utime + ru1.ru_stime - ru0.ru_utime - ru0.ru_stime, carico=list(os.getloadavg()))
        with open(out / "misure.jsonl", "a") as f:
            f.write(json.dumps(r) + "\n")
        print(json.dumps(r), flush=True)
        if pr.returncode not in ok:
            raise RuntimeError("fallito %s (codice %d): vedere %s.log" % (nome, pr.returncode, nome))
        return r

    run(cli + ["crea", st_dir, "--scheletro", pathlib.Path(a.ventaglio) / "sotto.txt",
               "--opzioni1", config.FASE1 + " --formato binario",
               "--lavoratore2", config.LAVORATORE2 + " --formato binario",
               "--minuti2", "%g" % a.minuti2, "--estensioni2", "0"] + par_crea, "crea")
    run(cli + ["esegui", st_dir, "--fase", "1", "--processi", "24"] + [x for x in exe if x != "--con-aiuto"],
        "fase1", (0, 1, 5))
    if aiuto_argv:
        nuovo_aiutante("a")
        if a.sigterm_aiutante:
            # docs/CAMPAIGN.md 26: the helper stopped in the middle of a job, then a new helper
            import signal
            import threading

            def ferma_aiutante():
                log = st_dir / "aiuto" / "lanci-aiutante-a.log"
                while aiutanti[0].poll() is None:
                    if log.exists() and "parallelo avvio" in log.read_text(errors="replace"):
                        time.sleep(a.sigterm_aiutante)
                        aiutanti[0].send_signal(signal.SIGTERM)
                        aiutanti[0].wait()
                        nuovo_aiutante("b")
                        return
                    time.sleep(1)
            threading.Thread(target=ferma_aiutante, daemon=True).start()
    if a.parallelo and a.soglia:
        L = a.libro
        ric = "%s -I -B %s --pieno %s/scheletro_W.txt --radice %s -- --cache %s/grafo_compatto.npz --succ %s/fuori.npz "               "--risultati %s/r36863_singoli_a.json %s/r36874_singoli_b.json --popolazione %s/uscite.tsv --obiettivo W" % (
                  sys.executable, ROOT / "campagna/strumenti/ricostruttore_sotto.py", L, sk.radice, L, L, L, L, L)
        if a.sigterm:
            # docs/CAMPAIGN.md 25: a qdel in the middle of stage 2 (SIGTERM to the WHOLE process group, as PBS
            # does), right after the first parallel result, while its background check runs; then resume
            import signal
            t0 = time.time()
            with open(out / "interrotta.log", "wb") as f:
                pr = subprocess.Popen([str(x) for x in cli + ["esegui", st_dir, "--fase", "12", "--processi", "24"] + exe],
                                      stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
                lanci = st_dir / "lanci.log"
                while pr.poll() is None:
                    if lanci.exists() and "parallelo fine" in lanci.read_text(errors="replace"):
                        time.sleep(a.sigterm)
                        os.killpg(pr.pid, signal.SIGTERM)
                        break
                    time.sleep(0.5)
                rc = pr.wait()
            reg = registro.Registro(str(st_dir)).rileggi()
            info = dict(codice=rc, secondi=time.time() - t0,
                        non_valido=[t[1] for t in reg if t[0] == "VERIFICA" and t[2] == "NON_VALIDO"],
                        arresto=(st_dir / "ARRESTO.txt").exists(),
                        da_verificare=sum(1 for u in sk.uscite if registro.Stato(reg).da_verificare(u)),
                        esiti_p=[t[3] for t in reg if t[0] == "ESITO" and t[2] == "P"],
                        interrotti=[l for l in lanci.read_text(errors="replace").splitlines() if "INTERROTTO" in l])
            durevole.scrivi(str(out / "interruzione.json"), (json.dumps(info, indent=1) + "\n").encode())
            print(json.dumps(info), flush=True)
        def giri(nome):
            for giro in range(a.giri):
                r = run(cli + ["esegui", st_dir, "--fase", "12", "--processi", "24"] + exe, "%s-giro%d" % (nome, giro),
                        (0, 1, 5))
                if r["codice"] in (0, 5):
                    return r["codice"]
                run(cli + ["soglia", st_dir, "--comando-mosse", ric + " --mosse {nodo} --uscita {uscita}",
                           "--comando-forza", ric + " --scelte {scelte} --forzate {forzate} --vietate {vietate} "
                           "--dimostrate {dimostrate} --uscita {uscita}"], "pianifica-%s-giro%d" % (nome, giro), (0, 1))
            return 1
        rc2 = giri("fase2")
        if a.soglie_dopo and rc2 == 1:
            # docs/CAMPAIGN.md 28: exits open beyond the last threshold are reported; then the coordinator's
            # explicit CONFIG change (one more threshold); the helper of the old CONFIG ends by itself
            run(cli + ["stato", st_dir, "--aperte"], "aperte-prima", (0,))
            if (st_dir / "aperte.tsv").exists():
                shutil.copyfile(st_dir / "aperte.tsv", out / "aperte-prima.tsv")
            run(cli + ["configura", st_dir, "--imposta", "soglie=" + a.soglie_dopo] + (
                ["--imposta", "ripetizioni=" + a.ripetizioni_dopo] if a.ripetizioni_dopo else []), "configura", (0,))
            for h in aiutanti:
                try:
                    h.wait(120)                      # it sees the new CONFIG and ends
                except subprocess.TimeoutExpired:
                    h.terminate()
                    h.wait()
            if aiuto_argv:
                nuovo_aiutante("c")
            giri("fase2-dopo")
        sk = SK.leggi(str(st_dir / "scheletri" / (registro.Stato(registro.Registro(str(st_dir)).rileggi()).scheletro + ".txt")))
        if aiuto_argv:
            aiuto_controllo(st_dir, out, aiutanti, ROOT)
            if a.per_socket:
                disposizione(st_dir, out)
    else:
        run(cli + ["esegui", st_dir, "--fase", "2"] + exe, "fase2", (0, 1, 5))
    shutil.copyfile(st_dir / "registro.log", out / "registro.log")
    if (st_dir / "lanci.log").exists():
        shutil.copyfile(st_dir / "lanci.log", out / "lanci.log")
        subprocess.run([sys.executable, "-I", "-B", str(ROOT / "campagna/strumenti/vivi_insieme.py"),
                        str(st_dir / "lanci.log")], stdout=open(out / "vivi_insieme.txt", "w"))
    for f in ("ARRESTO.txt", "rifiutati.txt", "aperte.tsv"):
        if (st_dir / f).exists():
            shutil.copyfile(st_dir / f, out / f)
    st = registro.Stato(registro.Registro(str(st_dir)).rileggi())
    conti = {}
    for u in sk.uscite:
        s = st.stato(u, 2)
        conti[s] = conti.get(s, 0) + 1
    riass = dict(uscite=len(sk.uscite), stati=conti, radice=sk.radice)
    if any(not st.prova(u) for u in sk.uscite):
        riass["esito"] = "uscite aperte: nessuna composizione"
        durevole.scrivi(str(out / "composizione.json"), (json.dumps(riass, indent=1) + "\n").encode())
        return 1
    # the composition, checked by the driver in a closure-only folder on the node's archive disk
    if arch.exists():
        raise RuntimeError("archivio gia' presente: %s" % arch)
    arch.parent.mkdir(parents=True, exist_ok=True)
    r = run(cli + ["componi", st_dir, "--verificatore", verifier, "--db", a.db, "--esporta", arch / "finale"],
            "componi", (0, 1))
    riass["componi_codice"] = r["codice"]
    st = registro.Stato(registro.Registro(str(st_dir)).rileggi())
    if not st.composizioni:
        riass["esito"] = "componi ha rifiutato (vedere componi.log)"
        durevole.scrivi(str(out / "composizione.json"), (json.dumps(riass, indent=1) + "\n").encode())
        return 1
    sha = st.composizioni[-1][0]
    fin = arch / "finale"
    files = sorted(fin.iterdir())
    riass.update(composizione=sha, file=len(files), byte=sum(f.stat().st_size for f in files),
                 binari=sum(1 for f in files if f.suffix == ".bin"), testo=sum(1 for f in files if f.suffix == ".txt"),
                 verdetto_driver=st.composizioni[-1][3])
    # the final check again, by hand, with the explicit request: what a reviewer would run
    r = run([verifier, "cert", "--richiesta", "NON_PERDE", sk.obiettivo, sk.radice, "--db", "kingsrow2", a.db,
             "--pacchetto", fin, fin / (sha + ".txt")], "controllo_finale", (0, 1))
    riass.update(controllo_codice=r["codice"], controllo_s=round(r["secondi"], 1),
                 controllo_prima_riga=open(out / "controllo_finale.log").readline().strip())
    for l in open(out / "controllo_finale.time"):
        if "Maximum resident" in l:
            riass["controllo_rss_kib"] = int(l.split()[-1])
    riass["chiusure_gestore"] = sorted(u for u in sk.uscite if st.prova(u)[0] == 2)
    riass["chiusure_parallelo"] = sorted(u for u in sk.uscite if st.prova(u)[0] == "P")
    riass["parallelo"] = {u: [list(x) for x in v] for u, v in st.parallelo.items()}
    riass["rifiutati"] = open(st_dir / "rifiutati.txt").read() if (st_dir / "rifiutati.txt").exists() else ""
    riass["esito"] = "VALIDO" if riass["controllo_prima_riga"] == "VALIDO" else "NON VALIDO"
    durevole.scrivi(str(out / "composizione.json"), (json.dumps(riass, indent=1) + "\n").encode())
    shutil.copyfile(st_dir / "registro.log", out / "registro.log")
    print(json.dumps(riass), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
