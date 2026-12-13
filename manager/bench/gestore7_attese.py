"""Attese dei lavori decisi e lavoro anticipato, da una traccia del gestore (.traccia.gz)."""
import gzip
import sys
from collections import Counter


def analizza(percorso):
    decisi, lanci, anticipati, eventi = {}, {}, set(), Counter()
    testa_attese = []          # (head, since when it has been an unlaunched head)
    testa, da = None, None
    tetti = []
    with gzip.open(percorso, "rt") as f:
        for r in f:
            c = r.rstrip("\n").split("\t")
            t, e = float(c[0]), c[1]
            eventi[e] += 1
            if e == "decisione":
                decisi.setdefault(c[2], t)
            elif e == "lancio":
                lanci.setdefault(c[2], t)
                if c[-1] == "anticipo":
                    anticipati.add(c[2])
                if c[2] == testa and da is not None:
                    testa_attese.append(t - da)
                    da = None
            elif e == "anticipo_definizione":
                pass
            elif e == "nessun_passo":
                h, finito = c[5], c[9]
                if h != testa:
                    testa, da = h, None
                if h != "-" and finito == "0" and h not in lanci and da is None:
                    da = t
            elif e == "tetto":
                tetti.append((t, int(c[2])))
    attese = sorted((lanci[i] - t0, i) for i, t0 in decisi.items() if i in lanci and lanci[i] > t0)
    coperti = sum(1 for i, t0 in decisi.items() if i in lanci and lanci[i] <= t0)
    mai = sum(1 for i in decisi if i not in lanci)
    return dict(decisi=len(decisi), coperti_da_anticipo=coperti, mai_lanciati=mai,
                attesa_somma=round(sum(a for a, _ in attese), 1),
                attesa_max=round(attese[-1][0], 1) if attese else 0,
                attese_oltre_10s=sum(1 for a, _ in attese if a > 10),
                testa_max=round(max(testa_attese), 1) if testa_attese else 0,
                testa_somma=round(sum(testa_attese), 1),
                anticipi=len(anticipati), adottati=eventi["anticipo_adottato"],
                completi=eventi["anticipo_completo"], incompleti=eventi["anticipo_incompleto"],
                cambi_tetto=len(tetti))


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print(p, analizza(p))
