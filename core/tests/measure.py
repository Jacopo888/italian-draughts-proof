#!/usr/bin/env python3
"""Alternate old/new single-thread benchmarks; preserve raw TSV and medians."""
import argparse
import csv
import io
import statistics
import subprocess
from pathlib import Path


def main():
    ap = argparse.ArgumentParser(__doc__)
    ap.add_argument("--old", required=True)
    ap.add_argument("--new", required=True)
    ap.add_argument("--out", required=True, help="output prefix, parent must exist")
    ap.add_argument("--pairs", type=int, default=5)
    ap.add_argument("--rounds", type=int, default=512)
    ap.add_argument("--only", choices=["list", "capture", "count", "perft", "mobility", "either"])
    args = ap.parse_args()
    if args.pairs < 1 or args.rounds < 1:
        ap.error("pairs and rounds must be positive")
    rows, metadata, checks = [], None, {}
    for pair in range(args.pairs):
        order = ["old", "new"] if pair % 2 == 0 else ["new", "old"]
        for version in order:
            command = [getattr(args, version), "--repeats", "1", "--rounds", str(args.rounds)]
            if args.only:
                command += ["--only", args.only]
            run = subprocess.run(command, text=True, capture_output=True, check=True)
            meta = [line for line in run.stdout.splitlines() if line.startswith("#")]
            if metadata is None:
                metadata = meta
            if meta != metadata:
                raise RuntimeError("different benchmark corpora")
            data = "\n".join(line for line in run.stdout.splitlines() if not line.startswith("#"))
            for row in csv.DictReader(io.StringIO(data), delimiter="\t"):
                key = row["dataset"], row["action"]
                result = row["operations"], row["checksum"]
                if checks.setdefault(key, result) != result:
                    raise RuntimeError(f"different results: {key}")
                rows.append(dict(version=version, pair=pair, **row))
            print(f"pair {pair + 1}/{args.pairs}: {version}", flush=True)
    with Path(args.out + ".raw.tsv").open("w") as f:
        f.write("\n".join(metadata) + "\n")
        writer = csv.DictWriter(f, rows[0].keys(), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    with Path(args.out + ".tsv").open("w") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow(["dataset", "action", "old_cpu_s", "new_cpu_s", "speedup_cpu", "old_wall_s", "new_wall_s"])
        for key in checks:
            groups = [[r for r in rows if (r["dataset"], r["action"]) == key and r["version"] == v]
                      for v in ["old", "new"]]
            cpu = [statistics.median(float(r["cpu_s"]) for r in g) for g in groups]
            wall = [statistics.median(float(r["wall_s"]) for r in g) for g in groups]
            result = [*key, *cpu, cpu[0] / cpu[1], *wall]
            writer.writerow(result)
            print("\t".join(map(str, result)))


if __name__ == "__main__":
    main()
