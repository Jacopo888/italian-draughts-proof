"""Measure the corrections one by one (docs/INDAGINE_PAVIMENTO_PARALLELA.md).

usage: ind_fix.py OUT SCRATCH VERIFIER DB PLAN
PLAN lines: label binary cores manifest [extra solver options...]
  manifest = job.json (L20 replay) or a whole-exit manifest in tools/par/_privati.
Every run goes through pilot.trial (closing runs checked by the unmodified verifier).
"""
import gzip
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pilot  # noqa: E402
from ind_ablation import physical_cpus, timeline, lane_files  # noqa: E402


def profile(tsv):
    ticks, rows = 0, []
    for line in tsv.decode().splitlines():
        r = line.split("\t")
        if r[0] == "tsc_ticks":
            ticks = int(r[1])
        elif r[0] == "prof":
            rows.append({k: int(v) for k, v in (x.split("=") for x in r[2:])})
    if not rows:
        return None
    rows = [r for r in rows if sum(r.values())]  # relief contexts are charged to their thread
    total = {k: sum(r[k] for r in rows) for k in rows[0]}
    return dict(ticks=ticks, threads=len(rows), share={k: v / (ticks * len(rows)) for k, v in total.items()})


def negative(binary, db, scratch):
    """A certificate damaged before writing must fail the self-check identically at 1 and 7 threads."""
    import subprocess
    job = json.loads((Path(__file__).parent / "_privati" / "job.json").read_bytes())
    seen = {}
    for threads in (1, 7):
        dest = Path(scratch) / f"neg_{threads}"
        args = [binary, "risolvi", "--fen", job["root"], "--obiettivo", job["goal"], "--modo", job["mode"],
                "--max-espansioni", str(job["budget"]), "--espansioni-tabella", str(job["table_budget"]),
                "--db", "kingsrow2", db, *job["options"], "--threads", str(threads),
                "--test-errore-scrittura", "testimone", "--uscita", str(dest)]
        run = subprocess.run(args, capture_output=True, text=True)
        esito = (dest / "esito.txt").read_text() if (dest / "esito.txt").exists() else ""
        line = [x for x in esito.splitlines() if x.startswith(("autoverifica", "esito", "motivo"))]
        seen[threads] = line
        print(json.dumps(dict(negative_threads=threads, rc=run.returncode, lines=line)), flush=True)
    print(json.dumps(dict(negative_both_rejected=all(any("FALLITA" in x for x in v) for v in seen.values()))),
          flush=True)


if __name__ == "__main__" and sys.argv[1] == "negative":
    negative(*sys.argv[2:5])
elif __name__ == "__main__":
    out, scratch, verifier, db, plan = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5]
    here = Path(__file__).parent / "_privati"
    cpus, topo = physical_cpus()
    state = pilot.directory(scratch / "fix-state")
    for line in Path(plan).read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        label, binary, cores, manifest, *extra = line.split()
        cores = int(cores)
        job = json.loads((here / manifest).read_bytes())
        split = "@split" in extra  # half the threads on each socket instead of one socket
        os.environ.pop("DAMA_PAR_HUGE", None)
        if "@huge" in extra:  # table on huge pages before the team (default since correction 8)
            os.environ["DAMA_PAR_HUGE"] = "1"
        if "@nohuge" in extra:
            os.environ["DAMA_PAR_HUGE"] = "0"
        if "@interleave" in extra:  # memory interleaved over both NUMA nodes (numactl)
            os.environ["IND_SOLVER"] = binary
            binary = str(Path(__file__).parent / "ind_interleave.sh")
        extra = [x for x in extra if x not in ("@split", "@interleave", "@huge", "@nohuge")]
        job["options"] = job["options"] + extra
        os.environ["DAMA_PAR_TRACE"] = str(out / (label + "_trace.csv"))
        if split:
            sockets = {}
            for key, cpu in zip(topo, cpus):
                sockets.setdefault(key[0], []).append(cpu)
            a, b = list(sockets.values())[:2]
            os.sched_setaffinity(0, a[:(cores + 1) // 2] + b[:cores // 2])
        else:
            os.sched_setaffinity(0, cpus[:cores])
        try:
            r = pilot.trial(job, label, cores, binary, verifier, db, state, scratch)
            get = lane_files(state, label)
            tsv = get("parallel.tsv")
            r["timeline"] = timeline(tsv)
            r["profile"] = profile(tsv)
            (out / (label + "_statistiche.txt")).write_bytes(get("statistiche.txt"))
            (out / (label + "_esito.txt")).write_bytes(get("esito.txt"))
            fasi = get("fasi.txt")
            if fasi:
                (out / (label + "_fasi.txt")).write_bytes(fasi)
            if cores == 28 and manifest.startswith("job"):
                (out / (label + "_parallel.tsv.gz")).write_bytes(gzip.compress(tsv, 6))
        except Exception as e:
            r = dict(label=label, error=repr(e)[:3000])
        r.update(binary=binary, manifest=manifest, extra=extra)
        with (out / "fix.jsonl").open("a") as f:
            f.write(json.dumps(r) + "\n")
        print(json.dumps({k: r.get(k) for k in ("label", "outcome", "verified", "wall_s", "solver_wall_s",
                                                "expansions", "error")}), flush=True)
