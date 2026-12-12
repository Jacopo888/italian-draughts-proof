"""One line per team run of saturation jobs: outcome, expansions, open / INDIZIO evictions per insert, redo shares.

usage: righe.py OUTDIR [OUTDIR ...]
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from riassunto import read  # noqa: E402

for d in sys.argv[1:]:
    for line in open(os.path.join(d, "satura.jsonl")):
        r = json.loads(line)
        if "error" in r:
            print("ERROR", r["label"], r["error"][:300])
            continue
        s = read(os.path.join(d, r["label"] + "_saturazione.tsv"))
        c, t = s["sum"], r["stats"]
        e, ins = max(1, c["exp"]), max(1, t["tt_inserimenti"])
        other = c["redo_other"] + c.get("redo_indizio", 0)
        print(f"{r['label']:12} {r['man'][6:9]} TT {round(s['total']['tt_capacity'] * 40 / 2**30):3d} "
              f"lever {r['env'].get('DAMA_SATURA_RIMPIAZZO', '0')} {r['outcome']:9} {r['verified']!s:5} "
              f"{r['expansions'] / 1e9:5.2f} G | open ev/ins {t['tt_sostituzioni_aperte'] / ins:.2f} "
              f"terminal ev/ins {t['tt_sostituzioni_terminali'] / ins:.2f} | redo {c['redo_evict'] / e:.3f} "
              f"+ other {other / e:.3f} = {(c['redo_evict'] + other) / e:.3f} (indizio {c.get('redo_indizio', 0) / e:.3f}) "
              f"| first {c['first'] / e:.3f} | {r['rate_Ms']:.2f} M/s peak {r['peak_rss_gb']:.0f} GB")
