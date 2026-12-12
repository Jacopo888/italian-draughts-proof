"""Summarise fix.jsonl files: per row (prefix without _rN) medians of wall, expansions,
team rate, exclusive CPU per expansion, serial frame, shares; plus the profile split.

usage: ind_summary.py fix.jsonl [more.jsonl ...]
"""
import collections
import json
import re
import statistics
import sys


def stats_of(r):
    d = r.get("diagnostics", {})
    w = r.get("worker_stats", {})
    team = d.get("team_ns", 0) / 1e9
    tr, tt = w.get("tempo_ricerca", 0) / 1e6, w.get("tempo_totale", 0) / 1e6
    out = dict(wall=r["wall_s"], exp=r["expansions"] / 1e6, team=team,
               rate=r["expansions"] / team / 1e6 if team else None,
               excl=r.get("timeline", {}).get("excl_cpu_us_mean"),
               merge=d.get("archive_merge_ns", 0) / 1e9, post=tt - tr if tt else None,
               start_exit=r["solver_wall_s"] - tt if tt else None,
               verify=r["wall_s"] - r["solver_wall_s"], idle=r.get("idle_share"),
               sys=w.get("tempo_cpu_sistema", 0) / 1e6,
               closed=r.get("verified", False))
    sh = r.get("shares") or {}
    out.update(dup=sh.get("duplicated"), disc=sh.get("discarded"))
    if out["post"] is not None:
        out["serial"] = out["wall"] - team
    return out


def med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


rows = collections.OrderedDict()
profiles = {}
for path in sys.argv[1:]:
    for line in open(path):
        r = json.loads(line)
        if r.get("error"):
            print("ERROR", r["label"], r["error"][:200])
            continue
        key = re.sub(r"_r\d+$", "", r["label"])
        rows.setdefault(key, []).append(stats_of(r))
        if r.get("profile"):
            profiles[r["label"]] = r["profile"]

cols = ["wall", "exp", "team", "rate", "excl", "serial", "merge", "post", "start_exit", "verify", "idle", "dup", "disc", "sys"]
print("row".ljust(22), "n", "closed", *[c.rjust(8) for c in cols])
for key, runs in rows.items():
    closed = [x for x in runs if x["closed"]]
    use = closed or runs
    vals = []
    for c in cols:
        v = med([x[c] for x in (runs if c in ("rate", "excl", "sys") else use)])
        vals.append(("%8.2f" % v) if v is not None else "       -")
    print(key.ljust(22), len(runs), f"{len(closed):6d}", *vals)
if profiles:
    cats = list(next(iter(profiles.values()))["share"])
    print()
    print("profile".ljust(22), *[c[:10].rjust(10) for c in cats])
    for k, p in profiles.items():
        print(k.ljust(22), *["%10.3f" % p["share"][c] for c in cats])
