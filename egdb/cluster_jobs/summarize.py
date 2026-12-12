"""Summarise returned TSVs; reads logs only, never database files."""
import csv
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

root = Path(sys.argv[1])
pattern = sys.argv[2] if len(sys.argv) > 2 else "*.tsv"
groups = defaultdict(list)
for path in sorted(root.glob(pattern)):
    name = re.sub(r"-\d+$", "", path.stem)
    if name.startswith("process-"):
        name = name.rsplit("-", 1)[0]
    if name.startswith("other-"):
        name = name.rsplit("-", 1)[0] if name.rsplit("-", 1)[-1].isdigit() else name
    with path.open() as stream:
        for row in csv.DictReader((s for s in stream if not s.startswith("#")), delimiter="\t"):
            if row["rep"] == "median":
                groups[name, row["workload"], row["impl"]].append(row)
print("candidate\tworkload\timpl\tn\tcpu_ns\twall_ns\tMops\twall_min\twall_max")
for (name, work, impl), rows in sorted(groups.items()):
    cpu = [float(r["cpu_ns_per_op"]) for r in rows]
    wall = [float(r["ns_per_op"]) for r in rows]
    rate = [float(r["ops_per_s"]) / 1e6 for r in rows]
    print(f"{name}\t{work}\t{impl}\t{len(rows)}\t{statistics.median(cpu):.2f}\t"
          f"{statistics.median(wall):.2f}\t{statistics.median(rate):.2f}\t{min(wall):.2f}\t{max(wall):.2f}")
rss = defaultdict(list)
for path in root.glob("rss-*.txt"):
    match = re.search(r"Maximum resident set size \(kbytes\):\s*(\d+)", path.read_text())
    if match:
        rss[path.name.split("-")[1]].append(int(match[1]) / 1024)
for name, values in sorted(rss.items()):
    print(f"# RSS {name}: median {statistics.median(values):.1f} MiB, min {min(values):.1f}, max {max(values):.1f}")
