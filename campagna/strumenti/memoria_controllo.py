#!/usr/bin/env python3
"""docs/CAMPAIGN.md 19.4: where the memory of the final check goes.  Runs the UNMODIFIED checker on
principals of different sizes of one closure folder and samples /proc/<pid>/smaps_rollup:
Anonymous (the checker's own heap: certificates kept open, indices, cache) versus file-backed pages
(database and certificate files mapped or cached: shared, reclaimable, but counted in RSS).

    memoria_controllo.py --verify V --db D --pacchetto DIR --principali FILE --uscita OUT.json [--memoria MiB]
    FILE lines: <name> <certificate file in DIR> <root FEN>     (request NON_PERDE W <root>)
"""
import argparse
import json
import os
import subprocess
import time


def campione(pid):
    v = {}
    try:
        for l in open("/proc/%d/smaps_rollup" % pid):
            t = l.split()
            if len(t) >= 2 and t[0].endswith(":") and t[1].isdigit():
                v[t[0][:-1]] = int(t[1]) * 1024
    except OSError:
        pass
    return v


def main():
    ap = argparse.ArgumentParser()
    for k in ("verify", "db", "pacchetto", "principali", "uscita"):
        ap.add_argument("--" + k, required=True)
    ap.add_argument("--memoria", type=int)
    a = ap.parse_args()
    out = []
    for r in open(a.principali):
        t = r.split()
        if len(t) != 3:
            continue
        nome, cert, radice = t
        argv = [a.verify, "cert", "--richiesta", "NON_PERDE", "W", radice, "--db", "kingsrow2", a.db,
                "--pacchetto", a.pacchetto] + (["--memoria", str(a.memoria)] if a.memoria else []) + [
                os.path.join(a.pacchetto, cert)]
        t0 = time.time()
        pr = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        picco = {}
        while pr.poll() is None:
            for k, v in campione(pr.pid).items():
                picco[k] = max(picco.get(k, 0), v)
            time.sleep(0.2)
        testo = pr.stdout.read().decode(errors="replace").splitlines()
        riga = dict(nome=nome, certificato=cert, secondi=round(time.time() - t0, 2), codice=pr.returncode,
                    verdetto=testo[0] if testo else "", certificati=next((l for l in testo if "certificati" in l), ""),
                    picco_GiB={k: round(v / 2 ** 30, 3) for k, v in picco.items()
                               if k in ("Rss", "Pss", "Anonymous", "Shared_Clean", "Private_Clean", "Private_Dirty")})
        out.append(riga)
        print(json.dumps(riga), flush=True)
        with open(a.uscita, "w") as f:
            json.dump(out, f, indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
