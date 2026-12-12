#!/usr/bin/env python3
"""docs/CAMPAGNA.md 28: peak memory of the MERGED parallel worker (compact team archive) at the sizes
proposed for the 15 / 30 / 60 minute thresholds, on exits of the White campaign that did not close in 15
minutes.  NOT the campaign: it runs `dama_solver_par risolvi` directly, the same command line as the
guide, one lane per socket (13 cores), and samples every process (smaps_rollup) and the node.

    misura_soglie.py --bin B --db D --indice-db F --out O --lavoro W --fase "<fen>|<tabella MiB>|<archivio MiB>|<secondi>" ...

Each --fase is a group of runs started TOGETHER (separated by ';' inside the argument, at most 2: one per
lane); groups run one after the other.  A NON_PERDE is checked by the unmodified checker (--memoria 4096).
Results: misure.jsonl (one line per run), campioni.jsonl (every 10 s), the worker's small files per run.
"""
import argparse
import json
import os
import pathlib
import shlex
import shutil
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "campagna"))
from libcampagna import affinita, config  # noqa: E402


def mem(pid):
    out = dict(rss=0, pss=0, anon=0)
    try:
        for line in open("/proc/%d/smaps_rollup" % pid):
            t = line.split()
            if t[0] == "Rss:":
                out["rss"] = int(t[1]) * 1024
            elif t[0] == "Pss:":
                out["pss"] = int(t[1]) * 1024
            elif t[0] == "Anonymous:":
                out["anon"] = int(t[1]) * 1024
    except OSError:
        pass
    return out


def nodo():
    kv = {}
    for l in open("/proc/meminfo"):
        t = l.split()
        kv[t[0].rstrip(":")] = int(t[1]) * 1024
    cg = None
    for p in ("/sys/fs/cgroup/memory.current", "/sys/fs/cgroup/memory/memory.usage_in_bytes"):
        try:
            cg = int(open(p).read())
            break
        except (OSError, ValueError):
            pass
    try:
        for l in open("/proc/self/cgroup"):
            rel = l.strip().split(":", 2)[2]
            for base in ("/sys/fs/cgroup", "/sys/fs/cgroup/memory"):
                for f in ("memory.current", "memory.usage_in_bytes"):
                    q = base + rel + "/" + f
                    if os.path.exists(q):
                        cg = int(open(q).read())
    except (OSError, ValueError, IndexError):
        pass
    return dict(disponibile=kv.get("MemAvailable", 0), cache=kv.get("Cached", 0), cgroup=cg)


def main():
    p = argparse.ArgumentParser()
    for k in ("bin", "db", "indice_db", "out", "lavoro"):
        p.add_argument("--" + k.replace("_", "-"), required=True)
    p.add_argument("--fase", action="append", required=True)
    p.add_argument("--core", type=int, default=13)
    p.add_argument("--socket", type=int, default=None,
                   help="docs/CAMPAGNA.md 30: lanes of --core cores inside this socket (a 26-core team: one lane)")
    a = p.parse_args()
    out, work = pathlib.Path(a.out), pathlib.Path(a.lavoro)
    work.mkdir(parents=True, exist_ok=True)
    par, ver = str(pathlib.Path(a.bin) / "dama_solver_par"), str(pathlib.Path(a.bin) / "dama_verify")
    topo = affinita.topologia()
    if a.socket is not None:
        ins = affinita.insieme_socket(int(os.environ.get("NCPUS", "28")), topo, a.socket)
        lanes, riserva = affinita.corsie_per_taglia(ins, [a.core], topo)
        lanes = [l for _, l in lanes]
    else:
        ins = affinita.insieme(int(os.environ.get("NCPUS", "28")), topo)
        lanes, riserva = affinita.corsie(ins, 2, a.core, topo)
    print("corsie", lanes, "riserva", riserva, flush=True)
    opz = shlex.split(config.OPZIONI2P + " --formato binario")
    n = 0
    for g, fase in enumerate(a.fase):
        runs = []
        for j, spec in enumerate(fase.split(";")):
            fen, tab, arch, sec, *resto = spec.split("|")
            cap = int(float(resto[0])) if resto else 0
            n += 1
            d = work / ("r%02d" % n)
            shutil.rmtree(d, ignore_errors=True)
            d.mkdir()
            argv = [par, "risolvi", "--obiettivo", "W", "--fen", fen, "--db", "kingsrow2", a.db, "--modo", "indizi",
                    "--threads", str(a.core), "--mib-tabella", tab, "--max-secondi", sec,
                    "--max-secondi-totali", str(int(sec) + 600), "--indice-db", a.indice_db] + (
                    opz if not cap else [x for i, x in enumerate(opz) if not (
                        x in ("--max-espansioni", "--resoconto") or (i and opz[i - 1] in ("--max-espansioni", "--resoconto")))]
                    + ["--max-espansioni", str(cap), "--resoconto", "finale"]) + [
                    "--mib-archivio", arch, "--uscita", str(d / "u")]
            cpus = lanes[j]
            pr = subprocess.Popen(argv, stdout=open(d / "stdout", "wb"), stderr=open(d / "stderr", "wb"),
                                  preexec_fn=lambda c=cpus: os.sched_setaffinity(0, c))
            runs.append(dict(n=n, d=d, pr=pr, t0=time.time(), fen=fen, tabella=int(tab), archivio=int(arch),
                             secondi_tetto=int(sec), corsia=j, picco=dict(rss=0, pss=0, anon=0), fase=g))
            print("avvio r%02d fase %d corsia %d %s" % (n, g, j, " ".join(shlex.quote(x) for x in argv)), flush=True)
        picco_nodo = dict(cgroup=0, min_disponibile=1 << 62, rss_somma=0)
        while any(r["pr"].poll() is None for r in runs):
            somma = 0
            camp = dict(t=time.time(), fase=g)
            for r in runs:
                if r["pr"].poll() is None:
                    m = mem(r["pr"].pid)
                    somma += m["rss"]
                    for k in m:
                        r["picco"][k] = max(r["picco"][k], m[k])
                    camp["r%02d" % r["n"]] = m
            nd = nodo()
            camp.update(nd)
            picco_nodo["cgroup"] = max(picco_nodo["cgroup"], nd["cgroup"] or 0)
            picco_nodo["min_disponibile"] = min(picco_nodo["min_disponibile"], nd["disponibile"])
            picco_nodo["rss_somma"] = max(picco_nodo["rss_somma"], somma)
            with open(out / "campioni.jsonl", "a") as f:
                f.write(json.dumps(camp) + "\n")
            time.sleep(10)
        for r in runs:
            d = r["d"]
            kv, st = {}, {}
            for f, dest in (("esito.txt", kv), ("statistiche.txt", st)):
                try:
                    for l in open(d / "u" / f):
                        k, _, v = l.strip().partition(" ")
                        dest.setdefault(k, v)
                except OSError:
                    pass
            ris = dict(n=r["n"], fase=g, corsia=r["corsia"], fen=r["fen"], tabella=r["tabella"], archivio=r["archivio"],
                       secondi_tetto=r["secondi_tetto"], codice=r["pr"].returncode, secondi=time.time() - r["t0"],
                       esito=kv.get("esito"), motivo=kv.get("motivo"), picco_campionato=r["picco"],
                       picco_nodo_fase=picco_nodo)
            for k in ("espansioni", "memoria_picco_rss", "tt_byte", "archivio_byte_picco", "memoria_archivio_allocata",
                      "archivio_np", "archivio_pe", "tempo_ricerca", "tempo_totale", "letture_database"):
                if k in st:
                    ris[k] = st[k]
            tsv = d / "u" / "parallel.tsv"
            if tsv.exists():
                ris["parallel_tsv_byte"] = tsv.stat().st_size
                t0 = time.time()
                z = subprocess.run(["zstd", "-q", "-3", "-T1", "-f", "--rm", str(tsv)])
                ris["zstd"] = dict(codice=z.returncode, secondi=round(time.time() - t0, 1),
                                   byte=(tsv.parent / "parallel.tsv.zst").stat().st_size
                                   if (tsv.parent / "parallel.tsv.zst").exists() else None)
            if kv.get("esito") == "NON_PERDE" and kv.get("certificato"):
                cert = d / "u" / kv["certificato"].split()[0]
                t0 = time.time()
                v = subprocess.run([ver, "cert", "--richiesta", "NON_PERDE", "W", r["fen"], "--db", "kingsrow2", a.db,
                                    "--memoria", "4096", str(cert)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   preexec_fn=lambda: os.sched_setaffinity(0, riserva))
                ris["verifica"] = dict(codice=v.returncode, prima_riga=(v.stdout.decode(errors="replace").splitlines() or [""])[0],
                                       secondi=round(time.time() - t0, 1), certificato_byte=cert.stat().st_size)
            dest = out / ("r%02d" % r["n"])
            dest.mkdir(exist_ok=True)
            for f in ("esito.txt", "statistiche.txt", "configurazione.txt", "figli.txt", "tratto.tsv", "fasi.txt"):
                if (d / "u" / f).exists():
                    shutil.copyfile(d / "u" / f, dest / f)
            for f in ("stdout", "stderr"):
                shutil.copyfile(d / f, dest / f)
            with open(out / "misure.jsonl", "a") as f:
                f.write(json.dumps(ris) + "\n")
            print(json.dumps(ris), flush=True)
            shutil.rmtree(d, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
