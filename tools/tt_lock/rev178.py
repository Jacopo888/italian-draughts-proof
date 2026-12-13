"""178 over all pairs (docs/worklog/TABLE_LOCK.md, "178 settled").

python3 -IB tools/tt_lock/rev178.py <runs.jsonl> [<runs.jsonl> ...]

A run counts as closed when the verifier accepted its certificate and its team searched at most 900 s (the
campaign's attempt cap; the pairs of job 37591 had no time cap, so this rule is applied to them afterwards).
"""
import json
import statistics
import sys

LIMIT = 900


def main():
    rows = [json.loads(l) for f in sys.argv[1:] for l in open(f) if l.strip()]
    rows = [r for r in rows if r.get("config") == "h178"]
    pairs = {}
    for r in rows:
        pairs.setdefault(int(r["label"].split("_p")[1].split("_")[0]), {})[r["gate"]] = r
    closed = lambda r: r.get("verified") and r.get("team_s", 1e9) <= LIMIT
    print("| Pair | Gate-off socket | Off: closed, wall s, G exp, M/s, shard calls/exp | On: closed, wall s, G exp, M/s, shard calls/exp |")
    print("|---:|---:|---|---|")
    for k in sorted(pairs):
        p = pairs[k]
        if 0 not in p or 1 not in p:
            continue
        cell = lambda r: (f"{'yes' if closed(r) else 'no (' + (r.get('reason') or r['outcome']) + ')'}, "
                          f"{r['wall_s']:.0f}, {r['expansions'] / 1e9:.2f}, {r['rate_mps']:.3f}, "
                          f"{r['table_lock_calls_per_exp']:.3f}")
        print(f"| {k} | {p[0]['socket']} | {cell(p[0])} | {cell(p[1])} |")
    print()
    for gate in (0, 1):
        rs = [p[gate] for p in pairs.values() if 0 in p and 1 in p]
        c = [r for r in rs if closed(r)]
        med = lambda xs: statistics.median(xs) if xs else float("nan")
        print(f"gate {'on ' if gate else 'off'}: closed within {LIMIT} s {len(c)}/{len(rs)}; "
              f"median wall of closures {med([r['wall_s'] for r in c]):.0f} s "
              f"(range {min([r['wall_s'] for r in c], default=0):.0f}-{max([r['wall_s'] for r in c], default=0):.0f}); "
              f"median expansions to closure {med([r['expansions'] / 1e9 for r in c]):.2f} G; "
              f"median rate {med([r['rate_mps'] for r in rs]):.3f} M/s; "
              f"median shard calls per expansion {med([r['table_lock_calls_per_exp'] for r in rs]):.3f}")
    gains = [p[1]["rate_mps"] / p[0]["rate_mps"] - 1 for p in pairs.values() if 0 in p and 1 in p]
    print(f"median rate gain {statistics.median(gains) * 100:+.1f}% over {len(gains)} pairs")


if __name__ == "__main__":
    main()
