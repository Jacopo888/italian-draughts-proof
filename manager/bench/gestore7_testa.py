"""Per le attese più lunghe della testa: stato degli slot (tetto, attivi, anticipi) in quell'intervallo."""
import gzip
import sys

p = sys.argv[1]
ev = []
with gzip.open(p, "rt") as f:
    for r in f:
        c = r.rstrip("\n").split("\t")
        ev.append((float(c[0]), c[1], c[2:]))
lanci = {}
for t, e, c in ev:
    if e == "lancio":
        lanci.setdefault(c[0], (t, c[-1] == "anticipo"))
testa, da, attese = None, None, []
for t, e, c in ev:
    if e == "nessun_passo":
        h, fin = c[3], c[7]
        if h != testa:
            testa, da = h, None
        if h != "-" and fin == "0" and da is None and (h not in lanci or lanci[h][0] > t):
            da = t
    elif e == "lancio" and c[0] == testa and da is not None:
        attese.append((t - da, da, t, testa))
        da = None
attese.sort(reverse=True)
for w, a, b, h in attese[:4]:
    tetto = [x for x in ev if x[1] == "tetto" and x[0] <= b]
    lim = tetto[-1][2][0] if tetto else "-"
    occ_ant = 0
    vivi = {}
    for t, e, c in ev:
        if t > a:
            break
        if e == "lancio":
            vivi[c[0]] = c[-1] == "anticipo"
        elif e == "fine":
            vivi.pop(c[0], None)
    lanci_dentro = [(round(t - a, 1), c[-1] == "anticipo") for t, e, c in ev if e == "lancio" and a < t < b]
    fini_dentro = sum(1 for t, e, c in ev if e == "fine" and a < t < b)
    print(f"attesa {w:.1f}s da {a:.1f}: tetto {lim}, in volo all'inizio {len(vivi)} "
          f"(anticipi {sum(vivi.values())}), lanci nell'attesa {lanci_dentro[:8]}, fini {fini_dentro}")
