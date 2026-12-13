"""Cost of each root move of X taken alone, and runs of the conditional split (docs/worklog/X_MOVE_RACE.md).

python3 -IB tools/gara/gara.py <dama_solver_par> <dama_verify> <db> <out> <scratch> <plan> [--lanes s0:28,s1:28]

Plan lines: `<label> <exit> <move> <reps> [cap=N] [cores=N] [lane=N] [secs=N] [env=NAME=VALUE ...] [threads=N]`
  exit: 178 134 W18 W17 117 L20 (manifests below)
  move: `-` (every move: the ordinary search), a move in a-b notation (also for captures: from-to of the
        mover's piece), or `rankK` (the K-th move by proof number at the end of the exit's probe).
Each lane is one team pinned to the physical cores of one socket; the lanes take the runs in plan order.
Before the first run that names a move of an exit, its probe runs once: the ordinary search with a
200 M expansion cap and the root trace, giving the root's children and their numbers (probe-<exit>.json).
Results: <out>/runs.jsonl, one line per run; <out>/<label>_r<rep>.trace (root trace, DAMA_GARA_TRACCIA).
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time

LAB = ["--lab-mobilita", "entrambi", "--lab-valutazione", "quiete", "--lab-val-a", "32", "--lab-val-b", "4",
       "--epsilon", "1/4", "--lab-pezzi", "3/2", "--lab-pezzi-dn", "3/2"]
BIG = LAB + ["--mib-tabella", "49152", "--mib-archivio", "49152", "--sample-period", "65536",
             "--max-secondi", "2400", "--max-secondi-totali", "2580", "--chiusura-finale", "no"]
EXITS = {
    # c178_dist.json / whole_134_tt48.json of tools/par/_privati (Astra), 48 GiB table and archive.
    "178": dict(root="B:W19,21,22,24,25,26,27,28,29,30,31:B1,2,3,4,5,6,8,10,11,16,17", goal="B",
                budget=6_000_000_000, table_budget=200_000_000_000, options=BIG),
    "134": dict(root="B:W10,15,21,22,24,26,29,30,31,32:B1,2,3,4,6,7,9,13,16,23", goal="B",
                budget=6_000_000_000, table_budget=200_000_000_000, options=BIG),
    # The two open exits of White's campaign, with the same settings.
    "W18": dict(root="W:W18,21,24,25,26,27,28,29,30,31,32:B1,2,3,4,6,7,8,9,11,12,19", goal="W",
                budget=6_000_000_000, table_budget=200_000_000_000, options=BIG),
    "W17": dict(root="W:W17,24,25,28,29,30,31,32:B1,2,3,4,6,7,9,14", goal="W",
                budget=6_000_000_000, table_budget=200_000_000_000, options=BIG),
    # Out-of-sample exits of White's campaign (section 7), never used to design or tune the split.
    "F1": dict(root="W:W15,18,21,22,25,27,28,29,30,31,32:B1,2,3,4,6,7,8,9,10,16,17", goal="W", budget=6_000_000_000, table_budget=200_000_000_000, options=BIG),
    "F2": dict(root="W:W15,19,23,25,28,29,30,31,32:B1,2,3,4,5,6,8,13,16", goal="W", budget=6_000_000_000, table_budget=200_000_000_000, options=BIG),
    "F3": dict(root="W:W15,18,22,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,13,20", goal="W", budget=6_000_000_000, table_budget=200_000_000_000, options=BIG),
    "F4": dict(root="W:W15,18,21,22,25,27,28,29,30,31,32:B1,3,4,5,6,7,8,9,10,13,16", goal="W", budget=6_000_000_000, table_budget=200_000_000_000, options=BIG),
    "F5": dict(root="W:W15,19,21,23,28,29,30,31,32:B1,2,3,6,7,8,9,10,16", goal="W", budget=6_000_000_000, table_budget=200_000_000_000, options=BIG),
    "F6": dict(root="W:W15,21,22,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,20", goal="W", budget=6_000_000_000, table_budget=200_000_000_000, options=BIG),
    "F7": dict(root="W:W15,17,22,25,26,27,28,29,30,31,32:B1,2,3,4,6,7,8,9,10,13,16", goal="W", budget=6_000_000_000, table_budget=200_000_000_000, options=BIG),
    "F8": dict(root="W:W22,24,25,26,27,28,29,30,31,32:B1,3,4,5,7,8,9,11,12,13", goal="W", budget=6_000_000_000, table_budget=200_000_000_000, options=BIG),
    # Checks where the worker already closes (whole.json, job_cap128.json).
    "117": dict(root="B:W17,20,22,24,25,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,11,19", goal="B",
                budget=12_000_000_000, table_budget=12_000_000_000,
                options=LAB + ["--mib-tabella", "32768", "--mib-archivio", "40960", "--sample-period", "65536",
                               "--max-secondi", "2100", "--max-secondi-totali", "2280", "--chiusura-finale", "no"]),
    "L20": dict(root="B:W17,21,22,23,24,25,26,27,30,32:B1,3,4,5,6,7,9,10,12,15", goal="B",
                budget=128_000_000, table_budget=256_000_000,
                options=LAB[:10] + ["--mib-archivio", "2048", "--mib-tabella-max", "4096"] + LAB[10:]),
}
PROBE_CAP = 200_000_000


def squares(fen, side):
    part = fen.split(":")[1 if side == "W" else 2]
    return {s.lstrip("K") for s in part[1:].split(",") if s}


def move(root, child):
    side = root[0]
    a, b = squares(root, side), squares(child, side)
    if len(a - b) != 1 or len(b - a) != 1:
        return "?"
    return next(iter(a - b)) + "-" + next(iter(b - a))


def fields(path):
    out = {}
    for line in Path(path).read_text().splitlines():
        k, _, v = line.partition(" ")
        out[k] = v
    return out


def read_trace(path):
    children, rows = [], []
    for line in Path(path).read_text().splitlines():
        r = line.split("\t")
        if r[0] == "children":
            children = r[1:]
        elif r[0] == "row":
            t, spent, archive, iters, switches, chosen = float(r[1]), *map(int, r[2:7])
            ends = list(map(int, r[7:21]))
            kids = []
            for k in r[21:]:
                kind, pn, dn = k.split("/")
                kids.append((kind, int(pn), int(dn)))
            rows.append(dict(t=t, spent=spent, archive=archive, iterations=iters, switches=switches,
                             chosen=chosen, ends=ends, kids=kids))
        elif r[0] == "lines" and rows:
            # live numbers of the moves being searched: slot (0 = the leader's) -> (move index, pn, dn)
            rows[-1]["lines"] = {int(x.split("/")[0]): tuple(map(int, x.split("/")[1:])) for x in r[2:]}
    return children, rows


def sockets():
    cores = {}
    for c in sorted(os.sched_getaffinity(0)):
        d = Path(f"/sys/devices/system/cpu/cpu{c}/topology")
        key = (int((d / "physical_package_id").read_text()), int((d / "core_id").read_text()))
        cores.setdefault(key, []).append(c)
    out = {}
    for (s, _), cpus in sorted(cores.items()):
        out.setdefault(s, []).append(cpus[0])
    return out


class Runner:
    def __init__(self, a):
        self.a = a
        self.out = Path(a.out)
        self.scratch = Path(a.scratch)
        self.lock = threading.Lock()
        self.probes, self.probe_locks = {}, {}

    def record(self, row):
        with self.lock:
            with open(self.out / "runs.jsonl", "a") as f:
                f.write(json.dumps(row, sort_keys=True) + "\n")
        print(json.dumps({k: row.get(k) for k in ("label", "exit", "move", "lane", "outcome", "reason",
                                                   "expansions", "verified", "wall_s")}), flush=True)

    def solve(self, exit_name, label, cpus, cap=None, env=None, threads=None, secs=None):
        job = dict(EXITS[exit_name])
        if secs:  # secs=N: the attempt's time cap in search seconds (total N + 180)
            o = list(job["options"])
            o[o.index("--max-secondi") + 1] = str(secs)
            o[o.index("--max-secondi-totali") + 1] = str(secs + 180)
            job["options"] = o
        dest = self.scratch / label
        shutil.rmtree(dest, ignore_errors=True)
        trace = self.out / (label + ".trace")
        threads = threads or len(cpus)
        args = ["risolvi", "--fen", job["root"], "--obiettivo", job["goal"], "--modo", "indizi",
                "--max-espansioni", str(cap or job["budget"]), "--espansioni-tabella", str(job["table_budget"]),
                "--resoconto", "leggero", "--db", "kingsrow2", self.a.db, *job["options"],
                "--threads", str(threads), "--uscita", str(dest)]
        e = dict(os.environ, DAMA_GARA_TRACCIA=str(trace), DAMA_GARA_PASSO=str(self.a.step), **(env or {}))
        t0 = time.monotonic()
        run = subprocess.run(["taskset", "-c", ",".join(map(str, cpus)), self.a.solver, *args],
                             text=True, capture_output=True, env=e)
        wall = time.monotonic() - t0
        row = dict(label=label, exit=exit_name, cpus=cpus, threads=threads, cap=cap or job["budget"],
                   env=env or {}, rc=run.returncode, solver_wall_s=wall, host=os.uname().nodename)
        if run.returncode not in (0, 4):
            row.update(outcome="ERRORE", stderr=run.stderr[-2000:], stdout=run.stdout[-2000:])
            return row, trace
        outcome, stats = fields(dest / "esito.txt"), fields(dest / "statistiche.txt")
        row.update(outcome=outcome["esito"], reason=outcome.get("motivo"), expansions=int(stats["espansioni"]),
                   peak_rss_gb=int(stats.get("memoria_picco_rss", 0)) / 1e9)
        row["verified"] = False
        if outcome["esito"] in ("NON_PERDE", "PERDE"):
            name = outcome["certificato"].split()[0]
            check = subprocess.run([self.a.verify, "cert", "--richiesta", outcome["esito"], job["goal"], job["root"],
                                    "--db", "kingsrow2", self.a.db, str(dest / name)], text=True, capture_output=True)
            row["verified"] = check.returncode == 0 and check.stdout.splitlines()[:1] == ["VALIDO"]
            row["verify_out"] = check.stdout[-500:] + check.stderr[-500:]
            # Keep the verified certificates of campaign exits on the node's local disk (outside the job's
            # scratch, which is deleted; /work has a shared quota): <keep>/<label>/ with esito.txt.
            if row["verified"] and self.a.keep_certs and exit_name not in ("117", "L20"):
                keep = Path(self.a.keep_certs) / label
                keep.mkdir(parents=True, exist_ok=True)
                for f in (name, "esito.txt", "statistiche.txt", "configurazione.txt"):
                    if (dest / f).exists():
                        shutil.copy(dest / f, keep / f)
                row["kept_certificate"] = f"{os.uname().nodename}:{keep}"
                row["certificate_bytes"] = (dest / name).stat().st_size
        if (dest / "parallel.tsv").exists():  # split lines: move, tickets at start and end, how they ended
            row["lines"] = [l.split("\t")[1:] for l in (dest / "parallel.tsv").read_text().splitlines()
                            if l.startswith("line\t")]
            proved = [l for l in row["lines"] if l[-1] == "proved"]
            if proved and row["verified"]:
                row["line_proved_move"] = move(job["root"], proved[0][1])
        if row["verified"] and trace.exists():  # root moves proved in the leader's last root frame
            children, trows = read_trace(trace)
            if trows and len(trows[-1]["kids"]) == len(children):
                row["root_proved_moves"] = [move(job["root"], c) for c, k in zip(children, trows[-1]["kids"]) if k[0] == "D"]
        row["wall_s"] = time.monotonic() - t0
        for f in ("parallel.tsv",):
            if (dest / f).exists() and self.a.keep_tsv:
                shutil.copy(dest / f, self.out / f"{label}.{f}")
        shutil.rmtree(dest, ignore_errors=True)
        return row, trace

    def probe(self, exit_name, cpus):
        with self.lock:
            lk = self.probe_locks.setdefault(exit_name, threading.Lock())
        with lk:
            if exit_name in self.probes:
                return self.probes[exit_name]
            row, trace = self.solve(exit_name, f"probe-{exit_name}", cpus, cap=PROBE_CAP)
            children, rows = read_trace(trace)
            root = EXITS[exit_name]["root"]
            last = rows[-1]["kids"] if rows else []
            first = rows[0]["kids"] if rows else []
            moves = [dict(move=move(root, c), child=c, first=list(first[i]) if i < len(first) else None,
                          last=list(last[i]) if i < len(last) else None) for i, c in enumerate(children)]
            open_moves = [m for m in moves if m["last"] and m["last"][0] == "A"]
            ranked = sorted(open_moves, key=lambda m: m["last"][1])
            for k, m in enumerate(ranked):
                m["rank"] = k + 1
            info = dict(exit=exit_name, run=row, moves=moves)
            (self.out / f"probe-{exit_name}.json").write_text(json.dumps(info, indent=1))
            row.update(label=f"probe-{exit_name}", move="-", child=None, rep=0)
            self.record(row)
            self.probes[exit_name] = info
            return info

    def lane(self, index, cpus, queue):
        while True:
            with self.lock:
                # lane=N in the plan pins a run to one lane (socket); others go to the first free lane
                mine = [q for q in queue if q[4].get("lane") in (None, index)]
                if not mine:
                    return
                item = mine[0]
                queue.remove(item)
            label, exit_name, mv, rep, opts = item
            env = dict(opts.get("env", {}))
            child = None
            if mv != "-":
                info = self.probe(exit_name, cpus)
                pick = [m for m in info["moves"] if (m.get("rank") == int(mv[4:]) if mv.startswith("rank") else m["move"] == mv)]
                if len(pick) != 1:
                    self.record(dict(label=f"{label}_r{rep}", exit=exit_name, move=mv, outcome="SALTATA",
                                     reason="mossa non trovata", lane=index))
                    continue
                child = pick[0]["child"]
                mv_name = pick[0]["move"]
                env["DAMA_GARA_RADICE"] = child
            else:
                mv_name = "-"
            use = cpus[:opts["cores"]] if opts.get("cores") else cpus  # cores=N: the lane's first N cores
            row, _ = self.solve(exit_name, f"{label}_r{rep}", use, cap=opts.get("cap"), env=env,
                                threads=opts.get("threads"), secs=opts.get("secs"))
            row.update(move=mv_name, spec=mv, child=child, rep=rep, lane=index, row=label)
            self.record(row)


def parse_plan(path):
    queue = []
    rows = []
    for line in Path(path).read_text().splitlines():
        line = line.split("#")[0].strip()
        if not line:
            continue
        label, exit_name, mv, reps, *rest = line.split()
        opts = {"env": {}}
        for r in rest:
            k, _, v = r.partition("=")
            if k == "env":
                n, _, x = v.partition("=")
                opts["env"][n] = os.path.expandvars(x)  # e.g. $SRC/tools/gara/kr_ordine_178.txt
            else:
                opts[k] = int(v)
        assert exit_name in EXITS, exit_name
        rows.append((label, exit_name, mv, int(reps), opts))
    # Interleave: first repetition of every row, then the second, ...
    for rep in range(1, max(r[3] for r in rows) + 1):
        for label, exit_name, mv, reps, opts in rows:
            if rep <= reps:
                queue.append((label, exit_name, mv, rep, opts))
    return queue


def main():
    p = argparse.ArgumentParser()
    for n in ("solver", "verify", "db", "out", "scratch", "plan"):
        p.add_argument(n)
    p.add_argument("--lanes", default="s0:28,s1:28")
    p.add_argument("--step", type=float, default=5)
    p.add_argument("--keep-tsv", action="store_true")
    p.add_argument("--keep-certs", default=None)  # default: /scratch_local/$DAMA_CLUSTER_USER/gara_certificati
    a = p.parse_args()
    if a.keep_certs is None:
        a.keep_certs = "/scratch_local/%s/gara_certificati" % (os.environ.get("DAMA_CLUSTER_USER") or sys.exit(
            "gara.py: set DAMA_CLUSTER_USER (cluster account name, see PUBLIC_SNAPSHOT.md) or pass --keep-certs"))
    Path(a.out).mkdir(parents=True, exist_ok=True)
    Path(a.scratch).mkdir(parents=True, exist_ok=True)
    topo = sockets()
    lanes = []
    used = {}
    for spec in a.lanes.split(","):  # lanes on one socket get disjoint cores, in order
        s, n = spec[1:].split(":")
        start = used.get(int(s), 0)
        if start + int(n) > len(topo[int(s)]):
            raise SystemExit(f"socket {s} has no {n} free cores")
        lanes.append(topo[int(s)][start:start + int(n)])
        used[int(s)] = start + int(n)
    queue = parse_plan(a.plan)
    print(json.dumps(dict(lanes=lanes, runs=len(queue))), flush=True)
    runner = Runner(a)
    threads = [threading.Thread(target=runner.lane, args=(i, cpus, queue)) for i, cpus in enumerate(lanes)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()


if __name__ == "__main__":
    main()
