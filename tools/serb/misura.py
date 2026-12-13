"""Measurements of docs/worklog/VERIFICATION_AND_STARTUP.md: the verifier's time on large certificates, verification
in pieces, start and end of the parallel worker. Every verdict quoted comes from the unmodified
`dama_verify`; the tools of this folder only prepare inputs and take times.

usage (on a cluster node, from the source root):
  misura.py produci OUT SOLVER DB JOB.json DEST THREADS [--sovrapponi VERIFIER] [-- extra worker args]
  misura.py verifica OUT VERIFIER DB CERT LABEL REPS [verifier options...]
  misura.py pezzi OUT VERIFIER SPEZZA DB CERT N WORKDIR REPS [glue] [seeds=K]
  misura.py profilo OUT PROFILO DB CERT CACHE_MIB
  misura.py avvio OUT SOLVER DB JOB.json DEST THREADS REPS LABEL [extra worker args]
  misura.py tocco OUT TOCCO GIB THREADS MODE END
Results are appended as JSON lines to OUT/serb.jsonl and printed.
"""
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import time

FULL_AFFINITY = sorted(os.sched_getaffinity(0))


def physical_cpus():
    physical = {}
    for cpu_id in FULL_AFFINITY:
        topo = Path(f"/sys/devices/system/cpu/cpu{cpu_id}/topology")
        key = tuple(int((topo / f).read_text()) for f in ("physical_package_id", "core_id"))
        physical.setdefault(key, cpu_id)
    return [physical[k] for k in sorted(physical)]


def emit(out, rec):
    rec["host"] = os.uname().nodename
    rec["load"] = os.getloadavg()
    with open(Path(out) / "serb.jsonl", "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(json.dumps(rec), flush=True)


def fen(key):
    side, white, black, kings = struct.unpack(">BIII", key)

    def pieces(mask):
        return ",".join(("K" if kings & (1 << i) else "") + str(i + 1) for i in range(32) if mask & (1 << i))
    return "WB"[side] + ":W" + pieces(white) + ":B" + pieces(black)


def identity(cert):
    with open(cert, "rb") as f:
        h = f.read(256)
    assert h[:8] == b"DAMACERT", cert
    return ("NON_PERDE", "PERDE")[h[11] - 1], "WB"[h[12]], fen(h[16:29])


def fields(path):
    return dict(line.split(" ", 1) for line in Path(path).read_text().splitlines() if " " in line)


def spawn(cmd, cpus, **kw):
    def pin():
        os.sched_setaffinity(0, cpus)
    return subprocess.Popen([str(c) for c in cmd], preexec_fn=pin, **kw)


def wait(p):
    """(exit code, rusage, wall end) of a child started with spawn."""
    _, status, ru = os.wait4(p.pid, 0)
    p.returncode = os.waitstatus_to_exitcode(status)
    return p.returncode, dict(user_s=ru.ru_utime, sys_s=ru.ru_stime, maxrss_kib=ru.ru_maxrss,
                              majflt=ru.ru_majflt, minflt=ru.ru_minflt), time.monotonic()


def verify_cmd(verifier, db, cert, opts=(), package=None):
    kind, goal, root = identity(cert)
    cmd = [verifier, "cert", "--richiesta", kind, goal, root, "--db", "kingsrow2", db, *opts]
    if package:
        cmd += ["--pacchetto", package]
    return cmd + [cert]


def run_verify(verifier, db, cert, cpus, opts=(), package=None):
    t0 = time.monotonic()
    p = spawn(verify_cmd(verifier, db, cert, opts, package), cpus, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    stdout = p.stdout.read().decode()
    p.stderr.read()
    rc, ru, t1 = wait(p)
    return dict(rc=rc, verdict=(stdout.splitlines() or ["-"])[0], wall_s=t1 - t0, **ru)


def smaps(pid):
    try:
        out = {}
        for line in Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines():
            k, *v = line.split()
            if k in ("Rss:", "Anonymous:", "AnonHugePages:"):
                out[k[:-1].lower() + "_gib"] = int(v[0]) / 2**20
        return out
    except OSError:
        return {}


def worker_cmd(solver, db, job, dest, threads, extra):
    return [solver, "risolvi", "--fen", job["root"], "--obiettivo", job["goal"], "--modo", job["mode"],
            "--max-espansioni", str(job["budget"]), "--espansioni-tabella", str(job["table_budget"]),
            "--resoconto", "leggero", "--db", "kingsrow2", db, *job["options"], *extra,
            "--threads", str(threads), "--uscita", dest]


def run_worker(solver, db, job, dest, threads, extra, overlap_verifier=None):
    """Worker run; the job is "done" when esito.txt (written last, fsynced, renamed) appears."""
    dest = Path(dest)
    if dest.exists():
        shutil.rmtree(dest)
    cpus = physical_cpus()
    t0 = time.monotonic()
    p = spawn(worker_cmd(solver, db, job, dest, threads, extra), cpus[:threads],
              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    t_esito, mem, ver = None, {}, None
    while p.poll() is None:
        if t_esito is None and (dest / "esito.txt").exists():
            t_esito = time.monotonic()
            mem = smaps(p.pid)
            if overlap_verifier:
                out = fields(dest / "esito.txt")
                if out.get("esito") in ("NON_PERDE", "PERDE"):
                    cert = dest / out["certificato"].split()[0]
                    # one physical core outside the team's first ones would be wrong here: the
                    # team is gone; the main thread tears down on its own core.
                    ver = (time.monotonic(), spawn(verify_cmd(overlap_verifier, db, cert), [cpus[-1]],
                                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL))
        time.sleep(0.002)
    stdout = p.stdout.read().decode()
    t_exit = time.monotonic()
    if t_esito is None:
        t_esito = t_exit
    stats = fields(dest / "statistiche.txt") if (dest / "statistiche.txt").exists() else {}
    out = fields(dest / "esito.txt") if (dest / "esito.txt").exists() else {}
    rec = dict(rc=p.returncode, stdout=stdout.strip(), esito=out.get("esito"), motivo=out.get("motivo"),
               spawn_to_esito_s=t_esito - t0, esito_to_exit_s=t_exit - t_esito, wall_s=t_exit - t0,
               tempo_totale_s=int(stats.get("tempo_totale", 0)) / 1e6,
               tempo_ricerca_s=int(stats.get("tempo_ricerca", 0)) / 1e6,
               expansions=int(stats.get("espansioni", 0)), tt_byte=int(stats.get("tt_byte", 0)),
               peak_rss=int(stats.get("memoria_picco_rss", 0)),
               worker_times={k: int(v) / 1e6 for k, v in stats.items() if k.startswith("tempo_")},
               mem_at_esito=mem, certificate=out.get("certificato"),
               tt_popola=os.environ.get("DAMA_SOLVER_TT_POPOLA", "1"))
    rec["before_session_s"] = rec["spawn_to_esito_s"] - rec["tempo_totale_s"]
    if ver:
        t_v0, vp = ver
        stdout_v = vp.stdout.read().decode()
        rc, ru, t_v1 = wait(vp)
        rec["overlap_verify"] = dict(rc=rc, verdict=(stdout_v.splitlines() or ["-"])[0], wall_s=t_v1 - t_v0,
                                     done_after_spawn_s=t_v1 - t0, **ru)
    return rec


def main(argv):
    cmd, out = argv[0], argv[1]
    Path(out).mkdir(parents=True, exist_ok=True)
    cpus = physical_cpus()
    if cmd == "produci":
        solver, db, job, dest, threads = argv[2], argv[3], json.loads(Path(argv[4]).read_text()), argv[5], int(argv[6])
        rest = argv[7:]
        overlap = None
        if rest[:1] == ["--sovrapponi"]:
            overlap, rest = rest[1], rest[2:]
        extra = rest[1:] if rest[:1] == ["--"] else rest
        rec = run_worker(solver, db, job, dest, threads, extra, overlap)
        rec.update(what="produci", target=job["target"], threads=threads, extra=extra)
        emit(out, rec)
    elif cmd == "verifica":
        verifier, db, cert, label, reps, opts = argv[2], argv[3], argv[4], argv[5], int(argv[6]), argv[7:]
        for r in range(reps):
            rec = run_verify(verifier, db, cert, [cpus[0]], opts)
            rec.update(what="verifica", label=label, cert=Path(cert).name, bytes=os.path.getsize(cert),
                       opts=opts, rep=r)
            emit(out, rec)
    elif cmd == "pezzi":
        verifier, spezza, db, cert, n, work, reps = argv[2], argv[3], argv[4], argv[5], int(argv[6]), Path(argv[7]), int(argv[8])
        glue = "glue" in argv[9:]
        seeds = next((a.split("=")[1] for a in argv[9:] if a.startswith("seeds=")), "64")
        if work.exists():
            shutil.rmtree(work)
        work.mkdir(parents=True)
        t0 = time.monotonic()
        sp = subprocess.run([spezza, cert, str(n), work, seeds, "28"], capture_output=True, text=True)
        split_s = time.monotonic() - t0
        if sp.returncode:
            emit(out, dict(what="pezzi", error=sp.stderr[-2000:], cert=Path(cert).name, n=n))
            return
        info = {}
        pieces = []
        for line in (work / "pezzi.tsv").read_text().splitlines():
            t = line.split()
            if t[0] == "piece":
                pieces.append((t[1], int(t[2])))
            elif t[0] == "info":
                info[t[1]] = float(t[2])
        for r in range(reps):
            t0 = time.monotonic()
            procs = []
            for i, (name, _) in enumerate(pieces):
                procs.append(spawn(verify_cmd(verifier, db, work / name), [cpus[i % len(cpus)]],
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL))
            res = []
            for (name, size), p in zip(pieces, procs):
                v = (p.stdout.read().decode().splitlines() or ["-"])[0]
                rc, ru, t1 = wait(p)
                res.append(dict(piece=name, records=size, rc=rc, verdict=v, end_s=t1 - t0, **ru))
            wall = max(x["end_s"] for x in res)
            emit(out, dict(what="pezzi", cert=Path(cert).name, n=n, rep=r, seeds_per_piece=int(seeds), pieces=len(pieces), wall_s=wall,
                           all_valid=all(x["rc"] == 0 and x["verdict"] == "VALIDO" for x in res),
                           cpu_s=sum(x["user_s"] + x["sys_s"] for x in res), split_s=split_s, info=info,
                           detail=res, glue_tsv=[l for l in (work / "pezzi.tsv").read_text().splitlines()
                                                 if l.startswith("glue")]))
        if glue:
            rec = run_verify(verifier, db, work / "glue.bin", [cpus[0]], package=work)
            rec.update(what="glue", cert=Path(cert).name, n=n)
            emit(out, rec)
        shutil.rmtree(work)
    elif cmd == "profilo":
        profilo, db, cert, cache = argv[2], argv[3], argv[4], argv[5]
        t0 = time.monotonic()
        p = subprocess.run([profilo, cert, db, cache], capture_output=True, text=True,
                           preexec_fn=lambda: os.sched_setaffinity(0, [cpus[0]]))
        emit(out, dict(what="profilo", cert=Path(cert).name, cache_mib=int(cache), rc=p.returncode,
                       wall_s=time.monotonic() - t0, stdout=p.stdout, stderr=p.stderr[-1000:]))
    elif cmd == "avvio":
        solver, db, job, dest, threads, reps, label = (argv[2], argv[3], json.loads(Path(argv[4]).read_text()),
                                                      argv[5], int(argv[6]), int(argv[7]), argv[8])
        extra = argv[9:]
        # start and end only: a 2 M expansion cap; the table (size, huge pages) stays as declared
        job = dict(job, budget=2_000_000)
        for r in range(reps):
            rec = run_worker(solver, db, job, dest, threads, extra)
            rec.update(what="avvio", label=label, rep=r, threads=threads, extra=extra)
            emit(out, rec)
    elif cmd == "tocco":
        tocco, gib, threads, mode, end = argv[2:7]
        t0 = time.monotonic()
        p = spawn([tocco, gib, threads, mode, end], cpus[:int(threads)], stdout=subprocess.PIPE)
        stdout = p.stdout.read().decode()
        rc, ru, t1 = wait(p)
        emit(out, dict(what="tocco", rc=rc, stdout=stdout.strip(), process_wall_s=t1 - t0, **ru))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
