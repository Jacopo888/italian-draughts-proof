"""Read returned TSVs; no database access, no timing on the laptop."""
import csv
import glob
import pathlib
import re
import statistics
import sys
from collections import defaultdict

root = pathlib.Path(sys.argv[1])
patterns = sys.argv[2:] or ['bench-*.tsv', 'thread-*.tsv', 'leaves-*.tsv', 'only-men-*.tsv', '*numa-*.tsv']
groups = defaultdict(list)
checksums = {}
for path in sorted({pathlib.Path(p) for pattern in patterns for p in glob.glob(str(root / pattern))}):
    stem = re.sub(r'-\d+$', '', path.stem)
    with path.open() as f:
        rows = csv.DictReader((line for line in f if not line.startswith('#')), delimiter='\t')
        for row in rows:
            if row.get('rep') != 'median':
                continue
            key = stem, row['workload'], row['impl'], int(row['threads'])
            groups[key].append((float(row['cpu_ns_per_op']), float(row['ns_per_op']), float(row['ops_per_s'])))
            if row['impl'] == 'egdb_if_cheap':
                continue
            # Both baseline and candidates generate the same fixed input.
            dataset = re.sub(r'^(bench|thread)-(dense[12]|compact|men|mencompact)-', r'\1-', stem)
            dataset = re.sub(r'-(baseline|direct32|direct128|direct64|dense[12]|men|mencompact|compact)(?=-|$)', '', dataset)
            key = dataset, row['workload'], int(row['ops'])
            value = int(row['checksum'])
            old = checksums.setdefault(key, value)
            if old != value:
                raise SystemExit(f'CHECKSUM MISMATCH {path.name} {key}: {old} != {value}')
print('series\tworkload\timpl\tthreads\tcpu_ns\twall_ns\tMops_s\twall_min\twall_max')
for key, values in sorted(groups.items()):
    cpu, wall, ops = zip(*values)
    print(*key, f'{statistics.median(cpu):.1f}', f'{statistics.median(wall):.1f}',
          f'{statistics.median(ops)/1e6:.2f}', f'{min(wall):.1f}', f'{max(wall):.1f}', sep='\t')
