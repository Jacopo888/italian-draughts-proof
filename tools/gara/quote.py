"""Shares of the split from a root trace's 'shares' rows (docs/worklog/X_MOVE_RACE.md).

python3 tools/gara/quote.py <trace> [...]
Per trace: team rate, then over the rows where lines exist: idle helpers (median, mean), and per line its tasks
against its cap (median, share of rows below cap). Rows written by 30fb662 and later also carry free/parked helpers
and the per-line donation counters (calls, given, refused at share, no open reply, replies on offer); the last
row's counters are printed.
"""
import statistics
import sys
from pathlib import Path


def summary(path):
    rows, spent, t = [], 0, 0
    for line in Path(path).read_text().splitlines():
        r = line.split("\t")
        if r[0] == "row":
            t, spent = float(r[1]), int(r[2])
        elif r[0] == "shares":
            new = len(r) > 3 and "/" not in r[3]  # 30fb662: idle, free, parked
            idle = int(r[2])
            free, parked = (int(r[3]), int(r[4])) if new else (None, None)
            lines = {}
            for x in r[5 if new else 3:]:
                v = list(map(int, x.split("/")))
                lines[v[0]] = v[1:]
            rows.append(dict(idle=idle, free=free, parked=parked, lines=lines))
    out = dict(rate=spent / t / 1e6 if t else 0, rows=len(rows))
    if not rows:
        return out
    out["idle_median"] = statistics.median(x["idle"] for x in rows)
    out["idle_mean"] = round(statistics.mean(x["idle"] for x in rows), 1)
    if rows[0]["free"] is not None:
        out["free_mean"] = round(statistics.mean(x["free"] for x in rows), 1)
        out["parked_mean"] = round(statistics.mean(x["parked"] for x in rows), 1)
    for k in sorted({k for x in rows for k in x["lines"]}):
        act = [(x["lines"][k][0], x["lines"][k][1]) for x in rows if k in x["lines"]]
        out[f"line{k}"] = dict(rows=len(act), active_median=statistics.median(a for a, _ in act),
                               cap=act[-1][1], below_cap=round(sum(a < c for a, c in act) / len(act), 2),
                               counters=[x["lines"][k][2:] for x in rows if k in x["lines"]][-1])
    return out


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print(Path(p).name, summary(p))
