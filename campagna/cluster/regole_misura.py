#!/usr/bin/env python3
"""docs/CAMPAGNA.md 19: fair comparison of three fallback rules on the SAME nodes.  NOT the campaign.

    S-libro     threshold rule of the owner, other moves of P in book-score order
    S-assaggio  the same, other moves ordered by stage 1 on their fans (fewest beyond 10^8 first)
    V           the previous rule: forbid the exit, rebuild with the book DP (only below P)

Per case (an X node P with >= 3 admissible moves, start sub-skeleton rooted at P):
1. BASE, shared and counted apart: stage 1 on the start sub-skeleton, then the manager with the
   threshold (30 min) until the first exits over it.  No exit over the threshold: the rules coincide
   there (case void, reported).
2. The base state is copied three times (ledger, pool, parked manager states): the three rules start
   from exactly the same knowledge.  Each rule runs in steps until the current sub-skeleton is fully
   proved (RESOLVED), or its budget is spent (declared before: BUDGET core-seconds and MINUTES of
   wall per rule and case), or nothing is left to do (STUCK).  Cases are run one by one, the three
   rules of a case one after the other, so the end of the job censors whole cases.
Measured per rule and case: resolved, core-seconds to resolution (everything: stage 1 including the
tasting and discarded work, manager runs, the planner and the reconstructor), wall minutes, new exits
generated (exits of any skeleton of the rule not in the start), new failures (stage-2 runs ending over
the threshold or stopped, lost exits), steps.  Results in regole.json after every step.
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
from libcampagna import config, durevole, registro, scheletro as SK  # noqa: E402

REGOLE = ("S-libro", "S-assaggio", "V")


def main():
    p = argparse.ArgumentParser()
    for k in ("casi", "lavoro", "out", "bin", "db", "libro"):
        p.add_argument("--" + k, required=True)
    p.add_argument("--soglia", type=float, default=30.0)
    p.add_argument("--budget", type=float, default=50000.0, help="core-seconds per rule and case")
    p.add_argument("--minuti", type=float, default=75.0, help="wall minutes per rule and case")
    p.add_argument("--minuti-base", type=float, default=60.0)
    p.add_argument("--fine", type=float, required=True)
    p.add_argument("--processi1", type=int, default=24)
    p.add_argument("--opzioni-crea", default="", help="local tests only")
    p.add_argument("--gestore", help="local tests only: the fake manager")
    p.add_argument("--solo", help="local tests only: one case")
    a = p.parse_args()
    out, work, L = pathlib.Path(a.out), pathlib.Path(a.lavoro), a.libro
    casi = [c for c in json.load(open(a.casi))["casi"] if not a.solo or c["nome"] == a.solo]
    base_dir = pathlib.Path(a.casi).parent
    solver, verifier, egdb = [str(pathlib.Path(a.bin) / n) for n in ("dama_solver", "dama_verify", "egdb_tool")]
    gestore = a.gestore or "%s -I -B %s" % (sys.executable, ROOT / "manager/dama_gestore.py")
    py = [sys.executable, "-I", "-B"]
    cli = py + [str(ROOT / "campagna/campagna.py")]
    exe = ["--risolutore", solver, "--verificatore", verifier, "--gestore", gestore]
    if a.db:
        exe += ["--egdb-tool", egdb, "--db", a.db]
    libro = ("--cache %s/grafo_compatto.npz --succ %s/fuori.npz --risultati %s/r36863_singoli_a.json "
             "%s/r36874_singoli_b.json --popolazione %s/uscite.tsv --obiettivo W" % (L, L, L, L, L))
    ris = {}

    def salva():
        durevole.scrivi(str(out / "regole.json"), (json.dumps(ris, indent=1) + "\n").encode())

    def run(argv, log, conto):
        """One step; its core-seconds and wall go to `conto` (whatever the exit code)."""
        t0, r0 = time.time(), resource.getrusage(resource.RUSAGE_CHILDREN)
        with open(log, "ab") as f:
            f.write(("\n$ %s\n" % " ".join(map(str, argv[:6]))).encode())
            f.flush()
            pr = subprocess.Popen([str(x) for x in argv], stdout=f, stderr=subprocess.STDOUT)
            while pr.poll() is None:
                if time.time() > a.fine:
                    pr.terminate()
                    pr.wait()
                    raise TimeoutError("fine del lavoro")
                time.sleep(0.5)
        r1 = resource.getrusage(resource.RUSAGE_CHILDREN)
        conto["cpu_s"] += r1.ru_utime + r1.ru_stime - r0.ru_utime - r0.ru_stime
        conto["parete_s"] += time.time() - t0
        conto["passi"] += 1
        return pr.returncode

    def stato(d):
        return registro.Stato(registro.Registro(str(d)).rileggi())

    def scheletro(d, st):
        return SK.leggi(str(d / "scheletri" / (st.scheletro + ".txt")))

    def risolto(d):
        st = stato(d)
        sk = scheletro(d, st)
        return all(st.prova(u) for u in sk.uscite)

    def ricostruttore(nodo):
        return ("%s %s --pieno %s/scheletro_W.txt --radice %s -- %s" % (
            " ".join(py), ROOT / "campagna/strumenti/ricostruttore_sotto.py", L, nodo, libro))

    def misura(d, inizio, conto, n_eventi0):
        st = stato(d)
        uscite = set()
        for t in registro.Registro(str(d)).rileggi():
            if t[0] == "SCHELETRO":
                uscite |= set(SK.leggi(str(d / "scheletri" / (t[1] + ".txt"))).uscite)
        righe = registro.Registro(str(d)).rileggi()[n_eventi0:]
        fall = sum(1 for t in righe if t[0] == "ESITO" and t[2] == "2" and t[3] in ("APERTA", "FERMA", "PERDE_INDIZIO"))
        fall += sum(1 for t in righe if t[0] == "ESITO" and t[2] == "1" and t[3] == "PERDE_INDIZIO")
        conto.update(uscite_nuove=len(uscite - set(inizio.uscite)), nuovi_fallimenti=fall,
                     uscite_finali=len(scheletro(d, st).uscite), generazione=st.gen)

    for caso in casi:
        nome, nodo = caso["nome"], caso["nodo"]
        if time.time() + (a.minuti_base + 3 * a.minuti) * 60 > a.fine:
            ris[nome] = dict(caso, censura="non iniziato: tempo del lavoro")
            salva()
            continue
        cd = work / nome
        b = cd / "base"
        park = cd / "park-base"
        log = out / (nome + ".log")
        inizio = SK.leggi(str(base_dir / nome / "inizio.txt"))
        base = dict(cpu_s=0.0, parete_s=0.0, passi=0)
        ris[nome] = dict(caso, base=base)
        try:
            run(cli + ["crea", b, "--scheletro", base_dir / nome / "inizio.txt", "--ripiego", "soglia", "--ordine-ripiego", "mosse",
                       "--soglia0", "%g" % a.soglia, "--giri", "0", "--minuti-fermo2", "0"] + a.opzioni_crea.split(),
                log, base)
            run(cli + ["esegui", b, "--fase", "1", "--processi", a.processi1] + exe, log, base)
            # the manager one exit at a time until the first exits over the threshold (or all closed)
            t_base = time.time()
            while time.time() - t_base < a.minuti_base * 60:
                prima = len(registro.Registro(str(b)).rileggi())
                run(cli + ["esegui", b, "--fase", "2", "--max-bersagli", "1", "--parcheggio", park] + exe, log, base)
                st = stato(b)
                if any(c and not st.prova(u) for u, c in st.corse2.items()):
                    break
                if len(registro.Registro(str(b)).rileggi()) == prima:
                    break
        except TimeoutError:
            ris[nome]["censura"] = "base interrotta"
            salva()
            break
        st = stato(b)
        oltre = sorted(u for u, c in st.corse2.items() if c and not st.prova(u))
        ris[nome].update(base_oltre_soglia=oltre, base_risolto=risolto(b))
        if not oltre:
            ris[nome]["vuoto"] = "nessuna uscita oltre la soglia nella base: le regole coincidono"
            salva()
            shutil.rmtree(cd, ignore_errors=True)
            continue
        n0 = len(registro.Registro(str(b)).rileggi())
        for regola in REGOLE:
            d, pk = cd / regola, cd / ("park-" + regola)
            shutil.copytree(b, d, symlinks=True)
            shutil.copytree(park, pk, symlinks=True) if park.exists() else pk.mkdir()
            os.unlink(d / "LOCK") if (d / "LOCK").exists() else None
            cfg = config.leggi(str(d))
            if regola == "V":
                cfg.update(ripiego="vieta", minuti2=a.soglia, estensioni2=0, insisti=1)
            else:
                cfg.update(ordine_mosse="assaggio" if regola == "S-assaggio" else "libro")
            durevole.scrivi(str(d / "CONFIG.json"), (json.dumps(cfg, indent=1, sort_keys=True) + "\n").encode())
            conto = dict(cpu_s=0.0, parete_s=0.0, passi=0)
            ris[nome][regola] = conto
            t_inizio = time.time()
            rl = out / ("%s.%s.log" % (nome, regola))
            rc_ric = ricostruttore(nodo)
            esito = None
            try:
                while True:
                    if risolto(d):
                        esito = "RISOLTO"
                        break
                    if conto["cpu_s"] >= a.budget or time.time() - t_inizio >= a.minuti * 60:
                        esito = "BUDGET"
                        break
                    prima = len(registro.Registro(str(d)).rileggi())
                    if regola == "V":
                        run(cli + ["politica", d, "--applica"], rl, conto)
                        run(cli + ["ripiega", d, "--comando", rc_ric + " --vietate {vietate} --dimostrate {dimostrate}"
                                   " --difficili {difficili} --locale {scheletro} --liberi {liberi} --solo-sotto "
                                   + nodo + " --uscita {uscita}"], rl, conto)
                    else:
                        run(cli + ["soglia", d, "--comando-mosse", rc_ric + " --mosse {nodo} --uscita {uscita}",
                                   "--comando-forza", rc_ric + " --scelte {scelte} --forzate {forzate} --vietate"
                                   " {vietate} --dimostrate {dimostrate} --uscita {uscita}"], rl, conto)
                    run(cli + ["esegui", d, "--fase", "1", "--processi", a.processi1] + exe, rl, conto)
                    if not risolto(d) and conto["cpu_s"] < a.budget:
                        run(cli + ["esegui", d, "--fase", "2", "--max-bersagli", "1", "--parcheggio", pk] + exe, rl, conto)
                    if len(registro.Registro(str(d)).rileggi()) == prima:
                        esito = "BLOCCATO"
                        break
            except TimeoutError:
                esito = "CENSURATO: fine del lavoro"
            conto["esito"] = esito
            misura(d, inizio, conto, n0)
            salva()
            print(json.dumps(dict(caso=nome, regola=regola, **conto)), flush=True)
            shutil.rmtree(pk, ignore_errors=True)
            if esito and esito.startswith("CENSURATO"):
                break
        shutil.rmtree(cd, ignore_errors=True)
        if any(str(ris[nome].get(r, {}).get("esito", "")).startswith("CENSURATO") for r in REGOLE):
            break
    print("confronto delle regole concluso", flush=True)


if __name__ == "__main__":
    main()
