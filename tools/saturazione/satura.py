"""Saturation runs (docs/worklog/TABLE_SATURATION.md): parallel teams side by side, each bound to its own CPUs, with the
saturation registry on (DAMA_SATURA=1) and the 10 s trace. Copy of tools/portata/portata.py (docs/PORTATA_PER_NODO.md)
that also keeps each team's saturazione.tsv and trace.

usage: satura.py OUT SCRATCH VERIFIER DB PLAN --bin NAME=PATH [--bin ...] [--reps N]

PLAN lines (blank and # lines ignored):
    label  lanes  [key=value ...]  [-- solver options ...]
  lanes: comma-separated teams, each `sS:N` (N physical cores of socket S) or `sS:Nht` (the same cores
         with their hyperthread twins: 2N threads). Teams on one socket get disjoint cores, in order.
  keys:  bin=NAME (default rel), man=MANIFEST (tools/par/_privati, default whole.json),
         reps=N (default --reps), campiona=1 (LD_PRELOAD tools/portata/campiona.so), any other
         KEY=VALUE goes to the solver's environment (e.g. DAMA_PORTATA_BIGLIETTI=64).
  solver options after `--` replace the manifest's value of the same option (or are appended).
Rows are repeated rep-major (row 1..n, then again), so slow drifts of the node hit every row alike.
Every team goes through tools/par/pilot.trial: a team that closes is checked by the unmodified verifier.
Out: satura.jsonl (one line per team run), righe.jsonl (one per row run), mediane.json.
"""
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "par"))
import pilot  # noqa: E402
from ind_ablation import lane_files  # noqa: E402

FULL = sorted(os.sched_getaffinity(0))


def topology():
    """{socket: [(core_id, [cpu, twin...]) in core order]} over the CPUs this process may use."""
    cores = {}
    for c in FULL:
        d = Path(f"/sys/devices/system/cpu/cpu{c}/topology")
        key = (int((d / "physical_package_id").read_text()), int((d / "core_id").read_text()))
        cores.setdefault(key, []).append(c)
    out = {}
    for (s, core), cpus in sorted(cores.items()):
        out.setdefault(s, []).append((core, sorted(cpus)))
    return out


def lanes(spec, topo):
    """[(socket, physical cores, cpu list)] for a lane spec; also the cpus left free."""
    used = {s: 0 for s in topo}
    out = []
    for part in spec.split(","):
        s, n = part[1:].split(":")
        s, ht = int(s), n.endswith("ht")
        n = int(n[:-2] if ht else n)
        cores = topo[s][used[s]:used[s] + n]
        if len(cores) < n:
            raise ValueError(f"{spec}: socket {s} has no {n} free cores")
        used[s] += n
        cpus = [c for _, twins in cores for c in (twins if ht else twins[:1])]
        out.append((s, n, cpus))
    taken = {c for _, _, cpus in out for c in cpus}
    spare = [twins[0] for s in topo for _, twins in topo[s][used[s]:] if twins[0] not in taken]
    return out, spare


def options(base, override):
    opts = list(base)
    i = 0
    while i < len(override):
        k = override[i]
        v = override[i + 1] if i + 1 < len(override) and not override[i + 1].startswith("--") else None
        if k in opts:
            j = opts.index(k)
            if v is None:
                raise ValueError("flag override " + k)
            opts[j + 1] = v
        else:
            opts += [k] + ([v] if v is not None else [])
        i += 2 if v is not None else 1
    return opts


def proc_mem(pid):
    out = {}
    try:
        for line in open(f"/proc/{pid}/status"):
            k = line.split(":")[0]
            if k in ("VmRSS", "RssAnon", "RssFile", "VmHWM"):
                out[k] = int(line.split()[1]) // 1024
        for line in open(f"/proc/{pid}/smaps_rollup"):
            if line.startswith("AnonHugePages:"):
                out["AnonHuge"] = int(line.split()[1]) // 1024
    except OSError:
        pass
    return out


def node_jobs():
    """Jobs on this node per PBS (timing needs sole occupancy: recorded with every row)."""
    try:
        host = os.uname().nodename.split(".")[0]
        listing = subprocess.run(["bash", "-lc", "pbsnodes -aSj"], capture_output=True, text=True, timeout=60).stdout
        row = [line.split() for line in listing.splitlines() if line.split()[:1] == [host]]
        return row[0][-1] if row else "?"
    except Exception as e:
        return repr(e)[:100]


def run_row(row, rep, topo, bins, verifier, db, state, scratch, out):
    team_specs, spare = lanes(row["lanes"], topo)
    jobs_before = node_jobs()
    os.sched_setaffinity(0, spare or FULL)
    # man=A.json+B.json: lane i runs manifest i mod 2 (several exits in one row)
    jobs = []
    for name in row["man"].split("+"):
        job = json.loads((HERE.parent / "par" / "_privati" / name).read_bytes())
        job["options"] = options(job["options"], row["opts"])
        if row.get("budget"):  # --max-espansioni of the job (key budget=N)
            job["budget"] = int(row["budget"])
        jobs.append(job)
    results = [None] * len(team_specs)
    pids = [None] * len(team_specs)
    mem = [dict() for _ in team_specs]
    stop = threading.Event()

    def team(i):
        socket, cores, cpus = team_specs[i]
        label = f"{row['label']}_r{rep}_L{i}"
        wrapper = scratch / f"w_{label}.sh"
        pidfile = scratch / f"w_{label}.pid"
        env = dict(row["env"])
        # per-team environment: E<i>=KEY:VALUE[,KEY:VALUE]
        env.update(kv.split(":", 1) for kv in row["lane_env"].get(i, "").split(",") if kv)
        env.setdefault("DAMA_SATURA", "1")
        env["DAMA_PAR_TRACE"] = str(out / f"trace_{label}.csv")
        if row.get("campiona"):
            env["LD_PRELOAD"] = str(bins["campiona"])
            env["CAMPIONA_OUT"] = str(out / f"campione_{label}")
        lines = ["#!/bin/sh", f"echo $$ > {pidfile}"]
        lines += [f"export {k}='{v}'" for k, v in sorted(env.items())]
        lines += [f"exec taskset -c {','.join(map(str, cpus))} {bins[row['bin'].split('+')[i % len(row['bin'].split('+'))]]} \"$@\""]
        wrapper.write_text("\n".join(lines) + "\n")
        wrapper.chmod(0o755)
        threads = len(cpus)
        t0 = time.time()
        try:
            # per-team option overrides: L<i>=--option:value[,--option:value]
            job = jobs[i % len(jobs)]
            mine = job
            if row["lane_opts"].get(i):
                mine = dict(job, options=options(job["options"], [x for kv in row["lane_opts"][i].split(",")
                                                                   for x in kv.split(":", 1)]))
            r = pilot.trial(mine, label, threads, str(wrapper), verifier, db, state, scratch)
            get = lane_files(state, label)
            stats = dict(x.split(" ", 1) for x in get("statistiche.txt").decode().splitlines())
            (out / f"{label}_statistiche.txt").write_bytes(get("statistiche.txt"))
            if get("saturazione.tsv") is not None:
                (out / f"{label}_saturazione.tsv").write_bytes(get("saturazione.tsv"))
            # A closure's root certificate (and its outcome) is kept: it may close a campaign exit.
            if r["verified"] and os.environ.get("SATURA_CERTIFICATI", "1") == "1":  # 0: not kept (control runs)
                esito = get("esito.txt")
                name = dict(x.split(" ", 1) for x in esito.decode().splitlines())["certificato"].split()[0]
                (out / "certificati").mkdir(exist_ok=True)
                (out / "certificati" / f"{label}_esito.txt").write_bytes(esito)
                cert = get(name)
                if len(cert) <= 2 << 30:  # /work has a small shared quota
                    (out / "certificati" / f"{label}_{name}").write_bytes(cert)
                else:
                    (out / "certificati" / f"{label}_{name}.troppo_grande").write_text(f"{len(cert)} bytes, not kept\n")
            tsv = get("parallel.tsv").decode()
            (out / f"{label}_parallel.tsv").write_text(
                "".join(l + "\n" for l in tsv.splitlines() if not l.startswith(("sample\t", "task\t", "cancelled\t"))))
            team_ns = int(next(l.split("\t")[1] for l in tsv.splitlines() if l.startswith("team_ns\t")))
            res = dict(label=label, row=row["label"], rep=rep, lane=i, socket=socket, cores=cores, threads=threads,
                       cpus=cpus, outcome=r["worker_outcome"], reason=r.get("reason"), verified=r["verified"],
                       expansions=r["expansions"], team_s=team_ns / 1e9, rate_Ms=r["expansions"] / team_ns * 1e3,
                       wall_s=r["wall_s"], solver_wall_s=r["solver_wall_s"], peak_rss_gb=r["peak_rss_bytes"] / 1e9,
                       table_locks_per_exp=r["diagnostics"]["table_lock"][0] / max(1, r["expansions"]),
                       cpu_s=r["cpu_s"], start=t0,
                       stats={k: int(v) for k, v in stats.items() if v.strip().lstrip("-").isdigit() and k in KEEP})
        except Exception as e:  # a failed team is data too
            res = dict(label=label, row=row["label"], rep=rep, lane=i, error=repr(e)[:3000])
        res.update(env=env, opts=row["opts"], bin=row["bin"].split("+")[i % len(row["bin"].split("+"))], man=row["man"].split("+")[i % len(row["man"].split("+"))])
        results[i] = res

    freq = [[] for _ in team_specs]

    def mhz():
        out, cpu = {}, None
        for line in open("/proc/cpuinfo"):
            if line.startswith("processor"):
                cpu = int(line.split(":")[1])
            elif line.startswith("cpu MHz"):
                out[cpu] = float(line.split(":")[1])
        return out

    def monitor():
        while not stop.wait(15):
            try:
                m = mhz()
                for i, (_, _, cpus) in enumerate(team_specs):
                    freq[i].append(sum(m.get(c, 0) for c in cpus) / len(cpus))
            except OSError:
                pass
            for i, sp in enumerate(team_specs):
                pf = scratch / f"w_{row['label']}_r{rep}_L{i}.pid"
                if pids[i] is None and pf.exists():
                    pids[i] = int(pf.read_text())
                if pids[i]:
                    m = proc_mem(pids[i])
                    for k, v in m.items():
                        mem[i][k] = max(mem[i].get(k, 0), v)

    mon = threading.Thread(target=monitor, daemon=True)
    mon.start()
    th = [threading.Thread(target=team, args=(i,)) for i in range(len(team_specs))]
    t0 = time.time()
    for t in th:
        t.start()
    for t in th:
        t.join()
    stop.set()
    mon.join()
    for i, r in enumerate(results):
        r["mem_max_mib"] = mem[i]
        r["mhz"] = round(statistics.median(freq[i][1:-1] or freq[i] or [0]))
        with (out / "satura.jsonl").open("a") as f:
            f.write(json.dumps(r) + "\n")
    ok = [r for r in results if "error" not in r]
    summary = dict(row=row["label"], rep=rep, lanes=row["lanes"], env=row["env"], opts=row["opts"], bin=row["bin"],
                   node_jobs=[jobs_before, node_jobs()], load=os.getloadavg(),
                   wall_s=time.time() - t0, teams=len(results), ok=len(ok),
                   rate_sum_Ms=sum(r["rate_Ms"] for r in ok), rates=[round(r["rate_Ms"], 3) for r in ok],
                   threads=sum(r["threads"] for r in ok), cores=sum(r["cores"] for r in ok),
                   peak_rss_gb=[round(r["peak_rss_gb"], 1) for r in ok], mhz=[r.get("mhz") for r in results],
                   outcomes=[r["outcome"] for r in ok], errors=[r["error"][:300] for r in results if "error" in r])
    with (out / "righe.jsonl").open("a") as f:
        f.write(json.dumps(summary) + "\n")
    print(json.dumps(summary), flush=True)
    return summary


KEEP = {"espansioni", "riespansioni", "tempo_ricerca", "tempo_totale", "tt_ricerche", "tt_inserimenti",
        "iterazioni_mid", "classificazioni", "attivazioni", "tt_sostituzioni_aperte", "tt_sostituzioni_copie",
        "tt_sostituzioni_terminali", "archivio_np", "archivio_pe", "memoria_picco_rss", "tt_occupazione_finale"}


def parse_plan(path, reps):
    rows = []
    for line in Path(path).read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        w = line.split()
        opts = w[w.index("--") + 1:] if "--" in w else []
        kv = dict(x.split("=", 1) for x in (w[2:w.index("--")] if "--" in w else w[2:]))
        row = dict(label=w[0], lanes=w[1], bin=kv.pop("bin", "rel"), man=kv.pop("man", "whole.json"),
                   reps=int(kv.pop("reps", reps)), campiona=kv.pop("campiona", "0") == "1", budget=kv.pop("budget", None),
                   lane_opts={int(k[1:]): kv.pop(k) for k in list(kv) if k[:1] == "L" and k[1:].isdigit()},
                   lane_env={int(k[1:]): kv.pop(k) for k in list(kv) if k[:1] == "E" and k[1:].isdigit()},
                   env=kv, opts=opts)
        rows.append(row)
    return rows


def main():
    out, scratch, verifier, db, plan = (Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5])
    bins = {}
    reps = 3
    args = sys.argv[6:]
    for i, a in enumerate(args):
        if a == "--bin":
            k, v = args[i + 1].split("=", 1)
            bins[k] = v
        if a == "--reps":
            reps = int(args[i + 1])
    topo = topology()
    print(json.dumps({"sockets": {s: len(c) for s, c in topo.items()}, "socket0": topo[min(topo)][:3]}), flush=True)
    state = pilot.directory(scratch / "portata-state")
    rows = parse_plan(plan, reps)
    done = []
    for rep in range(1, max(r["reps"] for r in rows) + 1):
        for row in rows:
            if rep <= row["reps"]:
                done.append(run_row(row, rep, topo, bins, verifier, db, state, scratch, out))
    med = {}
    for row in rows:
        g = [d for d in done if d["row"] == row["label"] and d["ok"] == d["teams"]]
        if g:
            med[row["label"]] = dict(lanes=row["lanes"], env=row["env"], opts=row["opts"], bin=row["bin"], runs=len(g),
                                     rate_sum_Ms=statistics.median(d["rate_sum_Ms"] for d in g),
                                     rate_sum_all=[round(d["rate_sum_Ms"], 3) for d in g])
    (out / "mediane.json").write_text(json.dumps(med, indent=1))
    print(json.dumps(med), flush=True)


if __name__ == "__main__":
    main()
