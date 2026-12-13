#!/usr/bin/env python3
"""docs/CAMPAIGN.md 21.6: from a state's lanci.log, how many parallel worker processes were alive at
the same time (start = `parallelo avvio … pid P t T`, end = `parallelo uscito pid P t T`), the lanes and
the Cpus_allowed_list read back from each process.

    vivi_insieme.py <lanci.log>
"""
import re
import sys


def main():
    inizio, fine, info = {}, {}, {}
    import time as _t
    chiusi_da_riavvio = 0
    for r in open(sys.argv[1], errors="replace"):
        if "affinita' della guida" in r or ("corsie del secondo stadio" in r):
            # a new guide started: the workers of a previous guide still without an exit line died with
            # it (killed: qdel, end of time); close them at this line's time
            try:
                t0 = _t.mktime(_t.strptime(r[:19], "%Y-%m-%d %H:%M:%S"))
            except ValueError:
                t0 = None
            if t0 is not None:
                for pid in inizio:
                    if pid not in fine and inizio[pid] <= t0:
                        fine[pid] = t0
                        chiusi_da_riavvio += 1
            continue
        m = re.search(r"parallelo avvio (\S+) .* corsia (\S+) cpu (\S+) pid (\d+) t ([0-9.]+)", r)
        if m:
            pid = int(m.group(4))
            inizio[pid] = float(m.group(5))
            info[pid] = (m.group(1), m.group(2), m.group(3))
            continue
        m = re.search(r"parallelo uscito pid (\d+) t ([0-9.]+)", r)
        if m:
            fine[int(m.group(1))] = float(m.group(2))
    ev = sorted([(t, 1) for t in inizio.values()] + [(t, -1) for p, t in fine.items() if p in inizio],
                key=lambda x: (x[0], x[1]))
    vivi = picco = 0
    for _, d in ev:
        vivi += d
        picco = max(picco, vivi)
    for pid in sorted(inizio, key=inizio.get):
        d, corsia, cpu = info[pid]
        print("pid %d %s corsia %s cpu %s vita %.1f s" % (pid, d, corsia, cpu, fine.get(pid, float("nan")) - inizio[pid]))
    print("lavori paralleli: %d; vivi insieme al massimo: %d; senza uscita registrata: %d; chiusi al riavvio "
          "della guida (morti con la guida precedente): %d" % (
              len(inizio), picco, len([p for p in inizio if p not in fine]), chiusi_da_riavvio))
    return 0


if __name__ == "__main__":
    sys.exit(main())
