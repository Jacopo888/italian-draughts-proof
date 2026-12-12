"""Table of the dive diagnosis of laboratory 1 from a lab1_banco.py JSON run
with --diagnosi (option --diagnosi si of dama_solver).

  python3 -I -B solver/tests/lab1_diagnosi.py diagnosi.json [variant ...]

For every job and variant: outcome, expansions, share of the expansions done
at depth < 100, < 1000, < 10^4, distinct positions expanded at depth >= 1000
(and expansions there), and for the deepest path recorded (the path at the
depth interrupt, else the deepest power of two from 1024): length, reversible
tail (plies since the last capture / man move), pieces and kings at the
bottom, and on the levels from 1000 on the share of first expansions, of
activations entered with TCA's inc flag and of TCA threshold raises.
"""
import json
import sys


def parse(text):
    rows, paths = {}, []
    cur = None
    for line in text.splitlines():
        t = line.split()
        if not t:
            continue
        if t[0] == "percorso":
            cur = dict(kind=t[1], len=int(t[3]), tratti=[])
            paths.append(cur)
        elif cur is not None and t[0] == "pezzi":
            cur.update(bottom=int(t[4]), kings=int(t[8]))
        elif cur is not None and t[0] == "semimosse_irreversibili":
            cur.update(irr=int(t[1]), tail=int(t[7]))
        elif cur is not None and t[0] == "tratto" and t[1] != "da":
            cur["tratti"].append([int(x) for x in t[1:7]])
        elif t[0] == "espansioni_da_profondita":
            rows["deep%s" % t[1]] = (int(t[2]), int(t[4]))
        elif cur is None and len(t) == 8 and t[1].isdigit():
            rows[t[0]] = [int(x) for x in t[1:]]
    return rows, paths


def main():
    d = json.load(open(sys.argv[1]))
    want = sys.argv[2:]
    print("lavoro\tvariante\tesito\tesp_M\t<100\t<1000\t<10^4\tesp>=1000\tdistinte>=1000\tpercorso\tlunghezza"
          "\tcoda_reversibile\tpezzi_fondo\tdame_fondo\tprima%>=1000\tinc%>=1000\tinnalzati%>=1000")
    for r in d["rows"]:
        if want and r["variant"] not in want or "diagnosi" not in r:
            continue
        rows, paths = parse(r["diagnosi"])
        tot = [a + b for a, b in zip(rows["espansioni_prime"], rows["espansioni_ripetute"])]
        T = max(1, sum(tot))
        cum = lambda k: sum(tot[:k]) / T
        p = ([x for x in paths if x["kind"] == "interruzione_profondita"] or paths[-1:] or [None])[0]
        cells = [r["job"], r["variant"], r["result"].split()[0] + ("" if not r["result"].startswith("IGNOTO") else ":" + r["result"].split()[1]),
                 "%.2f" % (T / 1e6), "%.3f" % cum(2), "%.3f" % cum(3), "%.3f" % cum(4),
                 "%d" % rows["deep1000"][0], "%d" % rows["deep1000"][1]]
        if p:
            lv = [x for x in p["tratti"] if x[0] >= 1000]
            n = sum(x[2] for x in lv) or 1
            cells += [p["kind"], str(p["len"]), str(p.get("tail", "-")), str(p.get("bottom", "-")), str(p.get("kings", "-")),
                      "%.0f" % (100 * sum(x[3] for x in lv) / n), "%.0f" % (100 * sum(x[4] for x in lv) / n),
                      "%.0f" % (100 * sum(x[5] for x in lv) / n)]
        else:
            cells += ["-"] * 8
        print("\t".join(cells))


if __name__ == "__main__":
    main()
