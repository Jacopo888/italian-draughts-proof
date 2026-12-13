# Audit 3 follow-up: per-slice table and totals of the exhaustive reader comparison (exh.cpp).
#   ssh <cluster> 'cat /work/<user>/dama/sol/audit3/results/exh_items.txt' | python riassumi_exh.py > results/exh_per_fetta.tsv
import sys, collections
items = {}
mism = []
for line in sys.stdin:
    t = line.split()
    if not t:
        continue
    if t[0] == "MISMATCH":
        mism.append(line.rstrip())
    elif t[0] == "item":
        f = dict(zip(t[2::2], t[3::2]))
        if t[1] in items:
            sys.stderr.write("item twice: %s\n" % t[1])
        items[t[1]] = f
print("# item = normalised slice bm bk wm wk _ colour stored; positions = valid positions of that slice with that side to move")
print("# (each also checked in the other orientation, see AUDIT_3_DATABASE.md Follow-up); digest = sum of mix(index*8+value)")
print("item\tpieces\tpositions\tslice_size\tcount\tvalue_mismatches\tmapping_mismatches\tW\tL\tD\tother\tdigest\tseconds")
tot = collections.Counter()
per_n = collections.defaultdict(collections.Counter)
for name in sorted(items, key=lambda k: (int(items[k]["pieces"]), k)):
    f = items[name]
    print("\t".join([name, f["pieces"], f["positions"], f["slice_size"], f["count"], f["value_mismatches"], f["mapping_mismatches"],
                     f["W"], f["L"], f["D"], f["other"], f["digest"], f["seconds"]]))
    for k in ("positions", "value_mismatches", "mapping_mismatches", "W", "L", "D", "other", "seconds"):
        tot[k] += int(f[k]); per_n[f["pieces"]][k] += int(f[k])
    tot["items"] += 1; per_n[f["pieces"]]["items"] += 1
    tot["count_wrong"] += f["count"] != "OK"
for n in sorted(per_n, key=int):
    c = per_n[n]
    print("# pieces %s items %d positions %d value_mismatches %d mapping_mismatches %d" % (n, c["items"], c["positions"], c["value_mismatches"], c["mapping_mismatches"]))
print("# TOTAL items %d positions %d (x2 orientations = %d) count_wrong %d value_mismatches %d mapping_mismatches %d W %d L %d D %d other %d thread-seconds/28 %d" % (
    tot["items"], tot["positions"], 2 * tot["positions"], tot["count_wrong"], tot["value_mismatches"], tot["mapping_mismatches"],
    tot["W"], tot["L"], tot["D"], tot["other"], tot["seconds"]))
print("# MISMATCH lines %d" % len(mism))
for m in mism:
    print("# " + m)
