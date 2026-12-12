"""Compact summary of a job's runs.jsonl (small output, readable over a poor link): one line per run.

python3 tools/gara/riassunto.py <runs.jsonl>
label lane outcome expansions(G) solver_wall_s verified lines(tag:end@G) proved-root-moves
"""
import json
import sys

for line in open(sys.argv[1]):
    r = json.loads(line)
    lines = ",".join(f"{x[0]}:{x[-1]}@{int(x[3]) / 1e9:.2f}" for x in r.get("lines", []))
    print(r["label"], r.get("lane"), r.get("outcome"), r.get("reason") or "-", f"{r.get('expansions', 0) / 1e9:.2f}",
          round(r.get("solver_wall_s", 0)), int(bool(r.get("verified"))), lines or "-",
          "/".join(r.get("root_proved_moves", [])) or "-", r.get("line_proved_move") or "-")
