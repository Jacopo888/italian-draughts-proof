"""Read recorded measurements only; never launches the solver."""
import json
import statistics as s
import sys

for path in sys.argv[1:]:
    rows = json.load(open(path))
    print(path)
    variants = list(dict.fromkeys(r["variant"] for r in rows))
    jobs = list(dict.fromkeys(r["job"] for r in rows))
    print("job variant result exp search wall cpu exp/s RSS_MiB replacements re/first")
    for job in jobs:
        for variant in variants:
            rr = [r for r in rows if r["job"] == job and r["variant"] == variant]
            if not rr:
                continue
            med = lambda k: s.median(float(r["stats"][k]) for r in rr)
            ex = med("espansioni")
            sec = med("tempo_ricerca") / 1e6
            replacements = sum(med(k) for k in ("tt_sostituzioni_copie", "tt_sostituzioni_terminali", "tt_sostituzioni_aperte"))
            print(job, variant, "/".join(sorted(set(r["esito"] for r in rr))),
                  int(ex), round(sec, 4), round(s.median(r["wall"] for r in rr), 4),
                  round(s.median(r.get("cpu", 0) for r in rr), 4),
                  round(ex / max(sec, 1e-9)), round(med("memoria_picco_rss") / 2**20, 1),
                  int(replacements), round(med("riespansioni") / max(1, med("prime_espansioni")), 3))
    print("aggregate variant solved/jobs search wall cpu [sums of per-job medians]")
    for variant in variants:
        sums = [0., 0., 0.]
        solved = 0
        for job in jobs:
            rr = [r for r in rows if r["job"] == job and r["variant"] == variant]
            if not rr:
                continue
            solved += all(r["esito"] in ("NON_PERDE", "PERDE") for r in rr)
            sums[0] += s.median(int(r["stats"]["tempo_ricerca"]) / 1e6 for r in rr)
            sums[1] += s.median(r["wall"] for r in rr)
            sums[2] += s.median(r.get("cpu", 0) for r in rr)
        print(variant, "%d/%d" % (solved, len(jobs)), *(round(v, 4) for v in sums))
