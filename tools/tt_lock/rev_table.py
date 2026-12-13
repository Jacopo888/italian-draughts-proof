"""Table of the paired gate off/on runs of rev_pairs.py (docs/worklog/TABLE_LOCK.md, review).

python3 -IB tools/tt_lock/rev_table.py <runs.jsonl>

Per configuration: closures and verified closures per arm, median wall to verified closure (s, range), median
team rate (M expansions/s, range), median peak RSS (GB, range), and the per-pair rate gains (gate on / gate
off - 1). Then the declared criteria: no failed verification, no crash or hang, median rate gain over the hard
exits' pairs >= 10 %, and per configuration the gate-on median wall to verified closure not above the gate-off
median plus the gate-off range.
"""
import json
import statistics
import sys
from collections import defaultdict


def med(xs):
    return statistics.median(xs) if xs else None


def rng(xs):
    return f"{min(xs):.1f}-{max(xs):.1f}" if xs else "-"


def main():
    rows = [json.loads(l) for l in open(sys.argv[1]) if l.strip()]
    by = defaultdict(lambda: defaultdict(list))
    pairs = defaultdict(dict)
    for r in rows:
        by[r["config"]][r["gate"]].append(r)
        pairs[(r["config"], r["pair"])][r["gate"]] = r
    print("| Config | Arm | Runs | Closed | Verified | Wall to verified closure, median (range) s | "
          "Expansions to closure, median (G) | Rate median (range) M/s | Peak RSS median (range) GB |")
    print("|---|---|---:|---:|---:|---|---:|---|---|")
    ok = True
    walls = {}
    for cfg in ("h134", "h178", "hW18", "c117", "p117"):
        for gate in (0, 1):
            rs = by[cfg][gate]
            if not rs:
                continue
            closed = [r for r in rs if r.get("outcome") in ("NON_PERDE", "PERDE")]
            ver = [r for r in closed if r.get("verified")]
            bad = [r for r in rs if r.get("outcome") == "ERRORE" or (r in closed and not r.get("verified"))]
            ok &= not bad
            w = [r["wall_s"] for r in ver]
            walls[(cfg, gate)] = w
            rate = [r["rate_mps"] for r in rs if r.get("rate_mps")]
            rss = [r["peak_rss_gb"] for r in rs if r.get("peak_rss_gb")]
            ex = [r["expansions"] / 1e9 for r in ver]
            print(f"| {cfg} | {'on' if gate else 'off'} | {len(rs)} | {len(closed)} | {len(ver)} | "
                  f"{med(w) or float('nan'):.0f} ({rng(w)}) | {med(ex) or float('nan'):.2f} | "
                  f"{med(rate):.3f} ({min(rate):.3f}-{max(rate):.3f}) | {med(rss):.1f} ({rng(rss)}) |")
    print()
    print("| Config | Pair | Gate-off socket | Rate off | Rate on | Gain | Wall off s | Wall on s |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|")
    hard_gains, all_gains = [], []
    for (cfg, k), p in sorted(pairs.items(), key=lambda x: x[0][1]):
        if 0 not in p or 1 not in p:
            continue
        a, b = p[0], p[1]
        g = b["rate_mps"] / a["rate_mps"] - 1 if a.get("rate_mps") and b.get("rate_mps") else None
        if g is not None:
            all_gains.append(g)
            if cfg.startswith("h"):
                hard_gains.append(g)
        print(f"| {cfg} | {k} | {a['socket']} | {a.get('rate_mps', 0):.3f} | {b.get('rate_mps', 0):.3f} | "
              f"{g * 100:+.1f}% | {a.get('wall_s', 0):.0f} | {b.get('wall_s', 0):.0f} |")
    print()
    print(f"median rate gain, hard exits ({len(hard_gains)} pairs): {med(hard_gains) * 100:+.1f}%")
    print(f"median rate gain, all pairs ({len(all_gains)}): {med(all_gains) * 100:+.1f}%")
    print(f"no failed verification, crash or error: {ok}")
    for cfg in ("h134", "h178", "hW18", "c117", "p117"):
        off, on = walls.get((cfg, 0), []), walls.get((cfg, 1), [])
        if off and on:
            limit = med(off) + (max(off) - min(off))
            print(f"{cfg}: wall on median {med(on):.0f} s, off median {med(off):.0f} s, off range "
                  f"{max(off) - min(off):.0f} s -> {'within' if med(on) <= limit else 'WORSE THAN'} the spread")


if __name__ == "__main__":
    main()
