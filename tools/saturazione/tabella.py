"""Table of a saturation job (docs/worklog/TABLE_SATURATION.md): one line per team run, from satura.jsonl and the
runs' saturazione.tsv; then the redo share per 0.5 G stretch, and group means.

usage: tabella.py OUTDIR [OUTDIR ...]
"""
import json
from pathlib import Path
import statistics
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from riassunto import read, shares, median_log2  # noqa: E402


def main():
    rows = []
    for d in map(Path, sys.argv[1:]):
        for line in (d / "satura.jsonl").read_text().splitlines():
            r = json.loads(line)
            if "error" in r:
                print("ERROR", r["label"], r["error"][:300])
                continue
            f = d / f"{r['label']}_saturazione.tsv"
            if not f.exists():
                continue
            s = read(f)
            r["tt_gib"] = round(s["total"]["tt_capacity"] * 40 / 2**30)  # entries of 40 bytes
            r["s"] = s
            rows.append(r)
    print("run | exit | TT GiB | outcome | expansions | first | kept | REDO | other | open evictions/exp | "
          "stored work lost per eviction (mean, median) | evicted while active | write-backs lost/exp")
    for r in rows:
        sh = shares(r["s"]["sum"])
        closed = r["outcome"] in ("NON_PERDE", "PERDE") and r["verified"]
        r["closed"] = closed
        r["sh"] = sh
        print(f"{r['label']} | {r['man'].split('_')[1]} | {r['tt_gib']} | {'CLOSED' if closed else 'open'} | "
              f"{r['expansions'] / 1e9:.2f} G | {sh['first']:.3f} | {sh['kept']:.3f} | {sh['redo']:.3f} | "
              f"{sh['other']:.3f} | {sh['evict_per_exp']:.3f} | {sh['lost_per_evict']:.0f}, 2^{median_log2(r['s']['hist'])} | "
              f"{sh['active_share']:.3f} | {sh['exit_lost']:.4f}")
    print("\nredo share per 0.5 G stretch")
    for r in rows:
        b = r["s"]["bins"]
        print(r["label"], r["tt_gib"], "C" if r["closed"] else "o",
              " ".join(f"{shares(b[i])['redo']:.3f}" for i in sorted(b)))
    print("\nlong-run reading (§6): R5 = redo share over the last 5 G, slope = last 2.5 G minus the 2.5 G before;"
          " other_active / other_stale shares over the whole run and the last 5 G")
    for r in rows:
        s = r["s"]
        b = [s["bins"][i] for i in sorted(s["bins"])]
        per = max(1, round(2.5e9 / s["width"]))

        def share(bs, key="redo_evict"):
            e = sum(x["exp"] for x in bs)
            return sum(x.get(key, 0) for x in bs) / max(1, e)
        last5, last, before = b[-2 * per:], b[-per:], b[-2 * per:-per]
        print(f"{r['label']} {r['man']} TT {r['tt_gib']} {'C' if r['closed'] else 'o'} {r['expansions'] / 1e9:.2f} G "
              f"stop {r.get('reason')}: R5 {share(last5):.3f} slope {share(last) - share(before):+.3f} | other_active "
              f"{share(b, 'other_active'):.3f}/{share(last5, 'other_active'):.3f} other_stale "
              f"{share(b, 'other_stale'):.3f}/{share(last5, 'other_stale'):.3f} | redo+stale last 5 G "
              f"{share(last5) + share(last5, 'other_stale'):.3f}")
    print("\ngroup means of the redo share")
    groups = {}
    for r in rows:
        groups.setdefault((r["man"].split("_")[1], r["tt_gib"], r["closed"]), []).append(r["sh"]["redo"])
    for k in sorted(groups, key=str):
        v = groups[k]
        print(k, len(v), f"{statistics.mean(v):.3f}", [round(x, 3) for x in v])
    print("\nkeys by redo count (all runs together): redo count, keys, their expansions, redone")
    agg = {}
    for r in rows:
        for k, v in r["s"]["redo_per_key"].items():
            a = agg.setdefault(k, [0, 0, 0])
            for i in range(3):
                a[i] += v[i]
    for k in sorted(agg):
        print(k, *agg[k])


if __name__ == "__main__":
    main()
