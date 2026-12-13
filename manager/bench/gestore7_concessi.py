"""Average over time of the granted cores (sum of the caps) in an elastic phase, from tetti.tsv and risultato.json."""
import json
import sys
from pathlib import Path

d = Path(sys.argv[1])
r = json.loads((d / "risultato.json").read_text())
fine = {c["nome"]: c["secondi"] for c in r["corse"]}
parete = r["secondi"]
tetti = {n: [(0.0, 7)] for n in fine}
for riga in (d / "tetti.tsv").read_text().splitlines()[1:]:
    t, n, p = riga.split("\t")[:3]
    tetti[n].append((float(t), int(p)))
passo, area, t = 0.5, 0.0, 0.0
while t < parete:
    s = 0
    for n, v in tetti.items():
        if t < fine[n]:
            s += [p for (tt, p) in v if tt <= t][-1]
    area += s * passo
    t += passo
print(f"{d.name}: parete {parete:.0f} s, core concessi in media {area / parete:.1f} su 28, "
      f"CPU media {r['cpu'] / parete:.1f}")
