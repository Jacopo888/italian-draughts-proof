"""Gate off against gate on, side by side on the two sockets of one node (docs/worklog/TABLE_LOCK.md, review).

python3 -IB tools/tt_lock/rev_pairs.py <dama_solver_par> <dama_verify> <db> <out> <scratch> [--cores 26]
    [--pairs 3] [--keep-certs DIR] [--only EXIT,...]

Each pair runs the same exit twice at the same time, gate off (DAMA_TT_BUCKET_GATE=0) on one socket and gate
on (=1) on the other, and waits for both before the next pair; the side of the gate-off run alternates from
one pair to the next (pair k: gate off on socket k mod 2). Runs and verification use tools/gara/gara.py
(Runner.solve): same options, wall to verified closure (`wall_s`, solver start to verifier verdict), peak RSS
from statistiche.txt. Added here: the team rate (sum of the workers' expansions over team_ns, parallel.tsv).
Pairs are interleaved over the exits (134, 178, W18, then 117 with the campaign switches, then plain 117).
"""
import argparse
import json
import os
from pathlib import Path
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gara"))
import gara  # noqa: E402

CAMPAIGN = {"DAMA_SATURA_RIMPIAZZO": "1", "DAMA_GARA_DIVISA": "1", "DAMA_GARA_KR": "2", "DAMA_GARA_MORBIDE": "1",
            "DAMA_GARA_RIESAME": "1000000"}
LISTS = Path(__file__).resolve().parents[1] / "gara"
CAP = 12_000_000_000


def configs():
    out = []
    for e in ("134", "178", "W18"):
        out.append((e, f"h{e}", CAP, dict(CAMPAIGN, DAMA_GARA_ELENCO=str(LISTS / f"kr_ordine_{e}_1s.txt"))))
    # 117 has no Kingsrow root list: the campaign switches without the list (conditional split, soft shares,
    # saturation lever); DAMA_GARA_KR needs a list and is left out.
    camp117 = {k: v for k, v in CAMPAIGN.items() if k != "DAMA_GARA_KR"}
    out.append(("117", "c117", None, camp117))
    out.append(("117", "p117", None, {}))
    return out


class Pairs(gara.Runner):
    def __init__(self, a):
        super().__init__(a)
        self.real_out = Path(a.out)
        self.tsv_dir = Path(a.scratch) / "tsv"
        self.tsv_dir.mkdir(parents=True, exist_ok=True)
        self.out = self.tsv_dir  # gara.Runner.solve copies parallel.tsv here (keep_tsv)

    def record(self, row):
        with self.lock:
            with open(self.real_out / "runs.jsonl", "a") as f:
                f.write(json.dumps(row, sort_keys=True) + "\n")
        print(json.dumps({k: row.get(k) for k in ("label", "gate", "socket", "outcome", "reason", "expansions",
                                                   "verified", "wall_s", "rate_mps", "peak_rss_gb")}), flush=True)

    def one(self, exit_name, label, cpus, cap, env, gate, socket, pair, results):
        e = dict(env, DAMA_TT_BUCKET_GATE=str(gate))
        row, trace = self.solve(exit_name, label, cpus, cap=cap, env=e, secs=self.a.secs or None)
        tsv = self.tsv_dir / f"{label}.parallel.tsv"
        if tsv.exists():
            ex, team_ns, tl = 0, 0, [0, 0]
            for line in tsv.read_text().splitlines():
                f = line.split("\t")
                if f[0] == "worker":
                    ex += int(f[2])
                elif f[0] == "team_ns":
                    team_ns = int(f[1])
                elif f[0] == "table_lock":
                    tl[0] += int(f[1])
            row["team_s"] = team_ns / 1e9
            row["worker_expansions"] = ex
            row["rate_mps"] = ex / team_ns * 1e3 if team_ns else None
            row["table_lock_calls_per_exp"] = tl[0] / ex if ex else None
            tsv.unlink()
        if trace.exists():
            trace.unlink()
        row.update(gate=gate, socket=socket, pair=pair, exit=exit_name, config=label.split("_")[0])
        results[gate] = row
        self.record(row)


def main():
    p = argparse.ArgumentParser()
    for n in ("solver", "verify", "db", "out", "scratch"):
        p.add_argument(n)
    p.add_argument("--cores", type=int, default=26)
    p.add_argument("--pairs", type=int, default=3)
    p.add_argument("--step", type=float, default=5)
    p.add_argument("--keep-certs", default="")
    p.add_argument("--only", default="")
    # Campaign-shaped attempts: --secs N caps the search at N s (gara.py secs=N); --mib-archivio overrides the
    # exits' archive size; --first-pair K numbers the pairs from K; --first-side S puts the first gate-off run on socket S.
    p.add_argument("--secs", type=int, default=0)
    p.add_argument("--mib-archivio", type=int, default=0)
    p.add_argument("--first-pair", type=int, default=1)
    p.add_argument("--first-side", type=int, default=0, help="socket of the first pair's gate-off run")
    a = p.parse_args()
    a.keep_tsv = True
    Path(a.out).mkdir(parents=True, exist_ok=True)
    Path(a.scratch).mkdir(parents=True, exist_ok=True)
    topo = gara.sockets()
    lanes = [topo[s][:a.cores] for s in sorted(topo)[:2]]
    assert len(lanes) == 2 and all(len(l) == a.cores for l in lanes), topo
    print(json.dumps(dict(lanes=lanes)), flush=True)
    if a.mib_archivio:
        for job in gara.EXITS.values():
            o = list(job["options"])
            o[o.index("--mib-archivio") + 1] = str(a.mib_archivio)
            job["options"] = o
    runner = Pairs(a)
    only = set(filter(None, a.only.split(",")))
    order = []
    cfgs = [c for c in configs() if not only or c[1] in only]
    for rep in range(a.pairs):
        order += [(c, rep) for c in cfgs]
    for k, ((exit_name, name, cap, env), rep) in enumerate(order):
        off_socket = (k + a.first_side) % 2
        results = {}
        ts = []
        for gate in (0, 1):
            socket = off_socket if gate == 0 else 1 - off_socket
            label = f"{name}_p{rep + a.first_pair}_g{gate}"
            ts.append(threading.Thread(target=runner.one, args=(exit_name, label, lanes[socket], cap, env, gate,
                                                                 socket, k + a.first_pair - 1, results)))
        for t in ts:
            t.start()
        for t in ts:
            t.join()


if __name__ == "__main__":
    main()
