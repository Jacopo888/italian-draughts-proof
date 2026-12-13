"""One row per run of a gestore6 job folder (docs/worklog/MANAGER_STALL.md).

    python3 -I -B blocco_tabella.py JOBDIR [JOBDIR ...]

For every <target>-<tag>/<target> folder: outcome, seconds, closure check, decided jobs,
physical expansions (accounting), the accounting categories in millions, and the idle share of
the 28 slots over the run (decided jobs and run-ahead, from the lancio/fine events).
"""

import gzip
import json
import os
import sys


def occupati(traccia):
    attivi, tot, fine = {}, 0.0, 0.0
    for line in gzip.open(traccia, "rt"):
        t = line.rstrip("\n").split("\t")
        if len(t) < 3:
            continue
        s = float(t[0])
        fine = max(fine, s)
        if t[1] == "lancio":
            attivi[t[2]] = s
        elif t[1] in ("fine", "anticipo_annullato") and t[2] in attivi:
            tot += s - attivi.pop(t[2])
    tot += sum(fine - s for s in attivi.values())
    return tot, fine


def main(dirs):
    print("| corsa | esito | s | verifica | lavori | esp. fisiche M | alternative X M | anticipi scartati M | prima divisione M | slot liberi |")
    print("|---|---|---:|---|---:|---:|---:|---:|---:|---:|")
    for j in dirs:
        for run in sorted(os.listdir(j)):
            for sub in sorted(os.listdir(os.path.join(j, run))) if os.path.isdir(os.path.join(j, run)) else []:
                d = os.path.join(j, run, sub)
                if not os.path.isfile(os.path.join(d, "riassunto.json")):
                    continue
                r = json.load(open(os.path.join(d, "riassunto.json")))
                m = r["meta"]
                s = json.load(open(os.path.join(d, "spreco.json"))) if os.path.exists(os.path.join(d, "spreco.json")) else {}
                c = s.get("categorie", {})
                lav = len(gzip.open(os.path.join(d, "decisioni.txt.gz"), "rt").read().split())
                occ, fine = occupati(os.path.join(d, "traccia.tsv.gz"))
                libero = 1 - occ / (28 * fine) if fine else 0
                v = (r.get("verifica_isolata") or {}).get("verdetto", "-")
                print("| %s | %s | %.0f | %s | %d | %.0f | %.0f | %.0f | %.0f | %.0f%% |" % (
                    run, m["rapporto"].get("esito", "aperto"), m["wall"], v, lav,
                    s.get("espansioni_fisiche", 0) / 1e6, c.get("alternative_x", 0) / 1e6,
                    c.get("anticipo_scartato", 0) / 1e6, c.get("prima_divisione", 0) / 1e6, 100 * libero))


if __name__ == "__main__":
    main(sys.argv[1:])
