"""Root-only against second-level table of a plan13 job (docs/worklog/X_MOVE_RACE.md §7).

python3 tools/gara/tabella_l2.py <job out dir>
Per exit and arm (R = K2 root only, L2 = K2 + second level): closed/runs, closed within 900 s, median solver s of
the closed runs, median team rate (M expansions/s), mean idle helpers and refused donation calls per run (trace
'shares'), root move of the certificate with its rank in the 1 s list, second-level lines that proved their move.
"""
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gara import EXITS, move  # noqa: E402

d = Path(sys.argv[1])
runs = [json.loads(l) for l in (d / "runs.jsonl").read_text().splitlines() if l.strip()]


def rank(exit_name, mv):
    for p in (d / "kr" / f"kr_ordine_{exit_name}_1s.txt", Path(__file__).parent / f"kr_ordine_{exit_name}_1s.txt"):
        if p.exists():
            kids = [l.strip() for l in p.read_text().splitlines() if l.strip() and not l.startswith("#")]
            names = [move(EXITS[exit_name]["root"], c) for c in kids]
            return names.index(mv) + 1 if mv in names else "?"
    return "?"


def shares(label):
    t = d / f"{label}.trace"
    idle, refused, last = [], 0, None
    if not t.exists():
        return None, None
    for line in t.read_text().splitlines():
        r = line.split("\t")
        if r[0] == "shares":
            idle.append(int(r[2]))
            last = r
    if last:
        for x in last[5:]:
            v = x.split("/")
            if len(v) >= 6:
                refused += int(v[5])
    return (round(statistics.mean(idle), 2) if idle else None), refused


groups = {}
for r in runs:
    arm = "L2" if "_L2" in r["label"] else "R"
    groups.setdefault((r["exit"], arm), []).append(r)
print("exit arm closed within900 median_s median_rate idle_mean refused_M root_moves(rank) l2_proved")
for (ex, arm), rs in sorted(groups.items()):
    closed = [r for r in rs if r.get("verified")]
    within = [r for r in closed if r["solver_wall_s"] <= 900]
    rates = [r["expansions"] / r["solver_wall_s"] / 1e6 for r in rs if r.get("solver_wall_s")]
    sh = [shares(r["label"]) for r in rs]
    idles = [s[0] for s in sh if s[0] is not None]
    refs = [s[1] for s in sh if s[1] is not None]
    moves = {}
    for r in closed:
        for m in r.get("root_proved_moves", []) or ["?"]:
            moves[m] = moves.get(m, 0) + 1
    l2 = sum(1 for r in rs for x in r.get("lines", []) if int(x[0]) >= 2 and x[-1] == "proved")  # K2: lines 2, 3 are second-level
    print(ex, arm, f"{len(closed)}/{len(rs)}", len(within),
          round(statistics.median([r["solver_wall_s"] for r in closed])) if closed else "-",
          round(statistics.median(rates), 2) if rates else "-",
          round(statistics.mean(idles), 2) if idles else "-",
          round(statistics.mean(refs) / 1e6, 1) if refs else "-",
          ",".join(f"{m}({rank(ex, m)})x{n}" for m, n in moves.items()) or "-", l2)
