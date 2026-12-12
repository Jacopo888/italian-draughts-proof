"""Investigation of the parallel time floor (docs/INDAGINE_PAVIMENTO_PARALLELA.md).

Replays Astra's frozen L20 job (tools/par/_privati/job.json) with pilot.trial, so every
closing run is checked by the unmodified verifier, for several binaries / DAMA_IND_EXP
flags and core counts. Then a hardware control: N independent single-thread legacy
solvers at once, each on its own physical core, capped at a fixed number of expansions.

usage: ind_ablation.py ORIG_PAR EXP_PAR LEGACY VERIFIER DB OUT SCRATCH
"""
import collections
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pilot  # noqa: E402

FULL_AFFINITY = sorted(os.sched_getaffinity(0))  # before any run narrows it


def physical_cpus():
    physical = {}
    for cpu_id in FULL_AFFINITY:
        topo = Path(f"/sys/devices/system/cpu/cpu{cpu_id}/topology")
        key = tuple(int((topo / f).read_text()) for f in ("physical_package_id", "core_id"))
        physical.setdefault(key, cpu_id)
    return [physical[k] for k in sorted(physical)], sorted(physical)


def timeline(tsv):
    """Per-second aggregate expansion rate and mean exclusive CPU per sampled expansion."""
    period, team_ns = 256, 0
    workers, samples = [], []
    for line in tsv.decode().splitlines():
        r = line.split("\t")
        if r[0] == "worker":
            workers.append(list(map(int, r[1:])))
        elif r[0] == "sample":
            samples.append((int(r[3]), int(r[4])))
        elif r[0] == "sample_period":
            period = int(r[1])
        elif r[0] == "team_ns":
            team_ns = int(r[1])
    if not samples:
        return {}
    t0 = min(s[0] for s in samples)
    bins = collections.defaultdict(lambda: [0, 0])
    for t, c in samples:
        b = bins[int((t - t0) // 1_000_000_000)]
        b[0] += 1
        b[1] += c
    ex = sorted(c for _, c in samples)
    n = len(ex)
    return dict(team_s=team_ns / 1e9, sampled=n, period=period,
                excl_cpu_us_mean=sum(ex) / n / 1e3, excl_cpu_us_median=ex[n // 2] / 1e3,
                excl_cpu_s_est=sum(ex) * period / 1e9,
                worker_cpu_s=sum(w[-1] for w in workers) / 1e9,
                per_second=[[k, round(v[0] * period / 1e6, 3), round(v[1] / v[0] / 1e3, 2)]
                            for k, v in sorted(bins.items())])


def lane_files(state, label):
    lane = state / label
    sha = (lane / "COMMIT").read_text().strip()
    manifest = json.loads((lane / (sha + ".json")).read_bytes())
    def get(name):
        ref = manifest["files"].get(name)
        return gzip.decompress((state / "objects" / (ref + ".gz")).read_bytes()) if ref else None
    return get


def ablation(job, variants, verifier, db, out, scratch):
    cpus, topo = physical_cpus()
    print(json.dumps(dict(physical_cpus=cpus[:28], topology=topo[:28])), flush=True)
    state = pilot.directory(Path(scratch) / "state")
    summ = out / "ablation.jsonl"
    for label, binary, flags, cores in variants:
        os.environ["DAMA_IND_EXP"] = str(flags)
        os.sched_setaffinity(0, cpus[:cores])
        try:
            r = pilot.trial(job, label, cores, binary, verifier, db, state, Path(scratch))
        except Exception as e:  # report and continue: a failed variant is data too
            r = dict(label=label, error=repr(e)[:2000])
        r["ind_flags"], r["binary"] = flags, Path(binary).name
        if "error" not in r and cores > 1:
            get = lane_files(state, label)
            r["timeline"] = timeline(get("parallel.tsv"))
            (out / (label + "_statistiche.txt")).write_bytes(get("statistiche.txt"))
            if cores == 28:
                (out / (label + "_parallel.tsv.gz")).write_bytes(gzip.compress(get("parallel.tsv"), 6))
        with summ.open("a") as f:
            f.write(json.dumps(r) + "\n")
        brief = {k: r.get(k) for k in ("label", "outcome", "verified", "wall_s", "solver_wall_s", "cpu_s",
                                       "expansions", "idle_share", "error")}
        if "timeline" in r:
            brief["excl_us"] = round(r["timeline"]["excl_cpu_us_mean"], 2)
        print(json.dumps(brief), flush=True)
    os.environ.pop("DAMA_IND_EXP", None)


def control(job, legacy, db, out, scratch, counts, cap):
    """N concurrent independent legacy solvers, same options, expansion cap `cap`."""
    cpus, _ = physical_cpus()
    for n in counts:
        procs = []
        for i in range(n):
            dest = Path(scratch) / f"ctl_{n}_{i}"
            args = [legacy, "risolvi", "--fen", job["root"], "--obiettivo", job["goal"], "--modo", job["mode"],
                    "--max-espansioni", str(cap), "--espansioni-tabella", str(job["table_budget"]), "--resoconto", "leggero",
                    "--db", "kingsrow2", db, *job["options"], "--uscita", str(dest)]
            cpu = cpus[i]
            procs.append((dest, subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                                 preexec_fn=lambda c=cpu: os.sched_setaffinity(0, [c]))))
        t0 = time.monotonic()
        rates = []
        for dest, p in procs:
            p.wait()
            st = pilot.fields(dest / "statistiche.txt")
            rates.append(dict(exp=int(st["espansioni"]), search_s=int(st["tempo_ricerca"]) / 1e6,
                              rate_M=int(st["espansioni"]) / (int(st["tempo_ricerca"]) / 1e6) / 1e6,
                              rss=int(st["memoria_picco_rss"])))
        wall = time.monotonic() - t0
        agg = sum(r["rate_M"] for r in rates)
        res = dict(control_processes=n, cap=cap, wall_s=wall, aggregate_Mexp_s=agg,
                   per_process_Mexp_s=[round(r["rate_M"], 3) for r in rates],
                   mean_per_process=agg / n, max_rss=max(r["rss"] for r in rates))
        with (out / "control.jsonl").open("a") as f:
            f.write(json.dumps(res) + "\n")
        print(json.dumps(res), flush=True)
        for dest, _ in procs:
            subprocess.run(["rm", "-rf", str(dest)])


if __name__ == "__main__" and sys.argv[1] == "control":
    legacy, db, out, scratch = sys.argv[2:6]
    job = json.loads((Path(__file__).parent / "_privati" / "job.json").read_text())
    control(job, legacy, db, Path(out), scratch, (1, 7, 14), 12_000_000)
elif __name__ == "__main__":
    orig, exp, legacy, verifier, db, out, scratch = sys.argv[1:8]
    out = Path(out)
    job = json.loads((Path(__file__).parent / "_privati" / "job.json").read_text())
    variants = []
    for cores in (28, 14, 7):
        variants += [(f"orig_{cores}", orig, 0, cores),
                     (f"pad_{cores}", exp, 0, cores),
                     (f"padbatch_{cores}", exp, 1, cores),
                     (f"padbatchnoocc_{cores}", exp, 3, cores)]
    variants.append(("padbatchnoocc_1", exp, 3, 1))
    ablation(job, variants, verifier, db, out, scratch)
    control(job, legacy, db, out, scratch, (1, 7, 14), 12_000_000)
