"""Alternate best baseline consumer and fused consumers, pinned by caller."""
import csv
import statistics
import subprocess
import sys
from pathlib import Path
exe, out = sys.argv[1:3]
oldexe = sys.argv[3] if len(sys.argv) > 3 else exe
modes = ['old', 'legacy', 'incremental', 'root', 'facts-old', 'facts-new']
rows = []
checks = {}
for pair in range(7):
    for mode in (modes if pair % 2 == 0 else list(reversed(modes))):
        run = subprocess.run([oldexe if mode in ['old','facts-old'] else exe, mode, '2048'], text=True, capture_output=True, check=True)
        for line in run.stdout.splitlines():
            dataset, action, calls, elapsed, check, hashes = line.split('\t')
            group = 'facts' if mode.startswith('facts-') else 'keys'
            k = dataset, group
            if checks.setdefault(k, check) != check:
                raise RuntimeError(f'checksum mismatch {mode} {dataset}')
            if mode in ['old', 'legacy']:
                k = dataset, 'legacy-hash'
                if checks.setdefault(k, hashes) != hashes:
                    raise RuntimeError('legacy hashes differ')
            rows.append([pair, dataset, action, int(calls), float(elapsed), check, hashes])
    print('solver pair', pair+1, flush=True)
with Path(out+'.raw.tsv').open('w') as f:
    w=csv.writer(f,delimiter='\t',lineterminator='\n')
    w.writerow(['pair','dataset','mode','calls','cpu_s','checksum','hashes']); w.writerows(rows)
with Path(out+'.tsv').open('w') as f:
    w=csv.writer(f,delimiter='\t',lineterminator='\n')
    w.writerow(['dataset','mode','ns_per_position'])
    for dataset in dict.fromkeys(r[1] for r in rows):
        for mode in modes:
            ns=statistics.median(r[4]/r[3]*1e9 for r in rows if r[1:3]==[dataset,mode])
            w.writerow([dataset,mode,ns]); print(dataset,mode,ns)
