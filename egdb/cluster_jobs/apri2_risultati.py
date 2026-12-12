"""Summarise returned logs, never reads a database. Usage: python3 -B FILE JOB_DIR."""
import collections
import pathlib
import re
import statistics
import sys

root = pathlib.Path(sys.argv[1])
samples = collections.defaultdict(list)
for file in sorted(root.glob("bench_*.tsv")):
    variant = re.fullmatch(r"bench_(.+)_\d+", file.stem)[1]
    for line in file.read_text().splitlines():
        cols = line.split("\t")
        if len(cols) >= 12 and cols[4] == "median" and cols[1] in ("egdb_single", "egdb_batch16", "egdb_batch_node"):
            samples[(variant, cols[0], cols[1])].append(float(cols[11]))
for key, values in sorted(samples.items()):
    print(*key, f"CPU_ns={statistics.median(values):.1f}", f"range={min(values):.1f}..{max(values):.1f}")

phases = collections.defaultdict(list)
variant = pending = ""
raw_count = 0
k = ""
for line in (root / "job.log").read_text().splitlines():
    if match := re.match(r"variante (.+)", line):
        variant = match[1]
        raw_count = 0
    if match := re.match(r"fette (\d+)", line):
        k = match[1]
    if match := re.match(r"fase apertura\s+wall_s ([\d.]+)", line):
        if "index_bytes" in line:
            state = re.search(r"immagine (\d)", line)[1]
            pending = "image_" + state
        else:
            raw_count += 1
            pending = "raw_lazy_" + k if raw_count <= 3 else "raw_eager"
        phases[(variant, pending + "_open")].append(float(match[1]))
    if match := re.match(r"fase letture\s+wall_s ([\d.]+)", line):
        if pending.startswith("raw_lazy"):
            phases[(variant, pending + "_first")].append(float(match[1]))
for key, values in sorted(phases.items()):
    print(*key, f"wall_s={statistics.median(values):.4f}", f"n={len(values)}")
