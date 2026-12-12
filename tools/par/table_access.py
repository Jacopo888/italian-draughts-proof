"""Three independent attempts per row, using the investigation's timing and certificate checks."""
import collections
import json
import os
from pathlib import Path
import socket
import statistics
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pilot
from ind_ablation import lane_files, physical_cpus, timeline


def check_node():
    host = socket.gethostname().split(".")[0]
    listing = subprocess.check_output(["bash", "-lc", "pbsnodes -aSj"], text=True)
    row, = [line.split() for line in listing.splitlines() if line.split()[:1] == [host]]
    if int(row[2]) != 1 or row[-1].split(".")[0] != os.environ["PBS_JOBID"].split(".")[0]:
        raise RuntimeError("timing requires sole occupancy: " + " ".join(row))


def main(solver, verifier):
    out, scratch = Path(os.environ["OUT"]), Path(os.environ["SCRATCH"])
    private = Path(__file__).parent / "_privati"
    cpus, topology = physical_cpus()
    sockets = collections.defaultdict(list)
    for (package, core), cpu in zip(topology, cpus):
        sockets[package].append(cpu)
    socket_cpus = next(group for group in sockets.values() if len(group) >= 28)
    # Independent rep labels inside a durable experiment namespace. The same
    # experiment can resume committed trials with the same executable and inputs.
    jobs = {target: json.loads((private / filename).read_bytes()) for target, filename in
            (("L20", "job_cap128.json"), ("SAB_21_22_117", "whole.json"))}
    assert jobs["L20"]["budget"] == 128000000
    sab = jobs["SAB_21_22_117"]
    assert sab["target"] == "SAB_21_22_117" and sab["options"][sab["options"].index("--mib-tabella") + 1] == "32768"
    identity = [jobs, pilot.durevole.sha256_file(solver), pilot.durevole.sha256_file(verifier),
                os.environ["DAMA_EGDB_FULL"], socket.gethostname(), socket_cpus[:28]]
    state = pilot.directory(pilot.directory(Path(os.environ["BUILD"]) / "table-access") / pilot.digest(pilot.encoded(identity)))
    print("committed bundles", state, "physical CPUs", socket_cpus[:28], flush=True)
    rows = []
    for target, job in jobs.items():
        for rep in range(1, 4):
            for cores in ((14, 28) if rep % 2 else (28, 14)):
                label = f"{target}_{cores}_r{rep}"
                check_node()
                os.sched_setaffinity(0, socket_cpus[:cores])
                r = pilot.trial(job, label, cores, solver, verifier, os.environ["DAMA_EGDB_FULL"], state, scratch)
                check_node()
                times = timeline(lane_files(state, label)("parallel.tsv"))
                row = dict(target=target, cores=cores, rep=rep, verdict=r["worker_outcome"], verified=r["verified"],
                           expansions=r["expansions"], wall_s=r["wall_s"], team_s=times["team_s"],
                           rate_Ms=r["expansions"] / times["team_s"] / 1e6, cpu_us=times["excl_cpu_us_mean"],
                           locks_per_exp=r["diagnostics"]["table_lock"][0] / r["expansions"],
                           bundle=(state / label / "COMMIT").read_text().strip())
                rows.append(row)
                pilot.durevole.scrivi_durevole(str(out / "trials.json"), pilot.encoded(rows))
                print(json.dumps(row), flush=True)
    summary = []
    for target in jobs:
        for cores in (14, 28):
            group = [r for r in rows if (r["target"], r["cores"]) == (target, cores)]
            verified = [r for r in group if r["verified"]]
            median = statistics.median
            summary.append(dict(target=target, cores=cores, runs=len(group), closed=len(verified),
                                rate_Ms=median(r["rate_Ms"] for r in group), cpu_us=median(r["cpu_us"] for r in group),
                                locks_per_exp=median(r["locks_per_exp"] for r in group),
                                verified_wall_s=median(r["wall_s"] for r in verified) if verified else None))
    pilot.durevole.scrivi_durevole(str(out / "medians.json"), pilot.encoded(summary))
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
