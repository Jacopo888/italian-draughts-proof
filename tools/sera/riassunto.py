"""Medians per (target, version) of the tail items in sera.jsonl (tools/sera/sera_run.py).

usage: riassunto.py sera.jsonl [more.jsonl ...]
Labels are <kind><target>_<version>_r<n>, e.g. b061_c4_r2 (b = replay bench, s = real run).
Columns: steps between the marks of tratto.tsv (seconds), tail = squadra_fine -> file_finali,
peak RSS (GB), runs. Real runs also give wall and expansions.
"""
import json
import statistics
import sys
from collections import defaultdict

STEPS = [("merge", "squadra_fine", "fusione"), ("fold+team", "fusione", "ricerca_resa"),
         ("extraction", "ricerca_resa", "estrazione"), ("encode", "estrazione", "scrittura_codifica"),
         ("write", "scrittura_codifica", "scrittura_file"), ("reread", "scrittura_file", "autoverifica_rilettura"),
         ("selfcheck", "autoverifica_rilettura", "autoverifica"), ("after", "autoverifica", "figli"),
         ("files", "figli", "file_finali"), ("tail", "squadra_fine", "file_finali")]

groups = defaultdict(list)
for path in sys.argv[1:]:
    for line in open(path):
        r = json.loads(line)
        if r.get("error") or not r.get("tratto"):
            continue
        label = r["label"]
        key = label.rsplit("_r", 1)[0]
        t = {name: sec for name, sec, _, _ in r["tratto"]}
        row = {s: t[b] - t[a] for s, a, b in STEPS if a in t and b in t}
        row["peak_gb"] = r["peak_rss_bytes"] / 1e9
        row["wall"] = r["wall_s"]
        row["solver_wall"] = r["solver_wall_s"]
        row["exp_M"] = r["expansions"] / 1e6
        row["records_M"] = r.get("cert_records", 0) / 1e6
        row["verified"] = r["verified"]
        groups[key].append(row)
cols = [s for s, _, _ in STEPS] + ["peak_gb", "solver_wall", "wall", "exp_M", "records_M"]
print("group".ljust(14) + "".join(c.rjust(11) for c in cols) + "  runs verified")
for key in sorted(groups):
    rows = groups[key]
    med = [statistics.median(r[c] for r in rows if c in r) if any(c in r for r in rows) else float("nan") for c in cols]
    print(key.ljust(14) + "".join(f"{v:11.2f}" for v in med) + f"  {len(rows)} {sum(r['verified'] for r in rows)}")
