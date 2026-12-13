"""Tables of docs/worklog/X_MOVE_RACE.md from a job's runs.jsonl and root traces.

python3 tools/gara/analisi.py <job directory> [--json out.json]
Per (exit, move): runs, closed (verified), expansions of each run, median charged work (an open run charged its
cap). Per run, at 0.5, 1, 2, 3 G of tickets: pn and dn of the forced move (or of the leader's chosen move in a
free run), the factor by which its pn changed over the previous 0.5 G, and the share of the expansions of tasks
ended in that interval that ended open (threshold exit) or cancelled.
"""
import json
from pathlib import Path
import statistics
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gara import read_trace

MARKS = (0.5e9, 1e9, 2e9, 3e9)


def at(rows, spent):
    best = None
    for r in rows:
        if r["spent"] <= spent:
            best = r
    return best


def features(trace, child):
    children, rows = read_trace(trace)
    if not rows:
        return {}
    idx = children.index(child) if child in children else None
    out = {}
    for m in MARKS:
        r = at(rows, m)
        if r is None or rows[-1]["spent"] < m * 0.98:
            continue
        prev = at(rows, m - 0.5e9) or rows[0]
        i = idx if idx is not None else r["chosen"]
        if i is None or i < 0 or i >= len(r["kids"]):
            continue
        kind, pn, dn = r["kids"][i]
        kind0, pn0, _ = prev["kids"][i] if i < len(prev["kids"]) else ("A", pn, 0)
        live, live0 = r.get("lines", {}).get(0), prev.get("lines", {}).get(0)
        if live and live[0] == i:  # the leader's live numbers of the move it searches
            pn, dn = live[1], live[2]
            pn0 = live0[1] if live0 and live0[0] == i else pn0
        d = [a - b for a, b in zip(r["ends"], prev["ends"])]
        exp = d[7:]
        tot = sum(exp) or 1
        out[f"{m / 1e9:g}G"] = dict(kind=kind, pn=pn, dn=dn, pn_factor=(pn / pn0) if pn0 else None,
                                    open_share=exp[3] / tot, cancelled_share=exp[4] / tot,
                                    proved_share=exp[0] / tot, switches=r["switches"])
    return out


def main():
    d = Path(sys.argv[1])
    runs = [json.loads(l) for l in (d / "runs.jsonl").read_text().splitlines() if l.strip()]
    groups = {}
    for r in runs:
        if r["label"].startswith("probe-"):
            continue
        groups.setdefault((r["exit"], r.get("row") if r.get("move") == "-" else r.get("move")), []).append(r)
    table = []
    for (ex, mv), rs in sorted(groups.items()):
        closed = [r for r in rs if r.get("verified")]
        charged = [r["expansions"] if r.get("verified") else r.get("cap", 6e9) for r in rs if "expansions" in r]
        row = dict(exit=ex, move=mv, runs=len(rs), closed=len(closed),
                   expansions=[(round(r.get("expansions", 0) / 1e9, 2), r.get("outcome"), r.get("reason"))
                               for r in rs],
                   median_charged_G=round(statistics.median(charged) / 1e9, 2) if charged else None)
        table.append(row)
        print(f"{ex:4} {mv:10} closed {len(closed)}/{len(rs)} median {row['median_charged_G']} G  "
              + "  ".join(f"{e}G {o}{'(' + w + ')' if w and o == 'IGNOTO' else ''}" for e, o, w in row["expansions"]))
    print()
    feats = []
    for r in runs:
        t = d / (r["label"] + ".trace")
        if r["label"].startswith("probe-") or not t.exists():
            continue
        f = features(t, r.get("child"))
        feats.append(dict(label=r["label"], exit=r["exit"], move=r.get("move"), verified=r.get("verified"),
                          expansions=r.get("expansions"), marks=f))
        print(f"{r['label']:18} {'V' if r.get('verified') else '-'} {r.get('expansions', 0) / 1e9:5.2f}G  " +
              "  ".join(f"{k}: pn {v['pn']} x{v['pn_factor'] and round(v['pn_factor'], 2)} open {v['open_share']:.2f} "
                        f"canc {v['cancelled_share']:.2f}" for k, v in f.items()))
    if "--json" in sys.argv:
        Path(sys.argv[sys.argv.index("--json") + 1]).write_text(json.dumps(dict(table=table, features=feats), indent=1))


if __name__ == "__main__":
    main()
