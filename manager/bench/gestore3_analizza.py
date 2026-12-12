"""Read-only scheduling diagnosis and decision comparisons from mini-pilot artifacts."""
import gzip
import hashlib
import json
import os
import sys


def schedule(path, p, window):
    events = []
    with gzip.open(path, "rt") as f:
        for i, line in enumerate(f):
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 2:
                continue
            t, event, fields = float(parts[0]), parts[1], parts[2:]
            if event == "verifica":
                events.append((t - float(fields[4]), i - 0.5, "verify_start", fields))
            if event == "fase" and fields[0] in ("pianifica", "valuta", "chiudi_radice", "istantanea", "classifica"):
                events.append((t - float(fields[1]), i - 0.25, "manager_start", fields))
            events.append((t, i, event, fields))
    events.sort()
    active, queued, decided, lanciati = set(), set(), [], set()
    checks = consumed = manager_phases = 0
    start = previous = None
    idle = dict(avvio=0.0, gestore=0.0, fronte=0.0, finestra=0.0, coda_non_lanciata=0.0)
    for t, _, event, fields in events:
        if event == "inizio" and start is None:
            start = previous = t
        if start is None:
            continue
        free = max(0, p - len(active) - checks)
        reason = "avvio" if not decided else ("gestore" if manager_phases else (
            "coda_non_lanciata" if queued else ("finestra" if window and len(decided) - consumed >= window else "fronte")))
        idle[reason] += max(0.0, t - previous) * free
        previous = t
        if event == "decisione":
            decided.append(fields[0])
            if fields[0][:16] not in lanciati:   # a run ahead (--anticipa) was launched before its decision
                queued.add(fields[0])
        elif event == "lancio":
            queued.discard(fields[0])
            active.add(fields[0])
            lanciati.add(fields[0][:16])
        elif event == "fine":
            active.discard(fields[0])
        elif event == "consumo":
            consumed = int(fields[1])
        elif event == "verify_start":
            checks += 1
        elif event == "verifica":
            checks = max(0, checks - 1)
        elif event == "manager_start":
            manager_phases += 1
        elif event == "fase" and fields[0] in ("pianifica", "valuta", "chiudi_radice", "istantanea", "classifica"):
            manager_phases = max(0, manager_phases - 1)
        elif event == "chiusura":
            break
    total = (previous - start) * p if start is not None else 0
    return {"idle_slot_s": idle, "idle_share": {k: v / total if total else 0 for k, v in idle.items()},
            "decided": len(decided), "consumed": consumed}


def decisions(path):
    full = os.path.join(os.path.dirname(path), "decisioni.txt.gz")
    if os.path.isfile(full):
        with gzip.open(full, "rt") as f:
            return [i.strip() for i in f if i.strip()]
    out, seen = [], set()
    with gzip.open(path, "rt") as f:
        for line in f:
            parts = line.split()
            if len(parts) >= 4 and parts[2] == "LAVORO" and parts[3] not in seen:
                seen.add(parts[3])
                out.append(parts[3])
    return out


def main():
    rows, by_target = [], {}
    for folder in sys.argv[1:]:
        summary = os.path.join(folder, "riassunti.json")
        if not os.path.isfile(summary):
            continue
        for result in json.load(open(summary)):
            meta = result["meta"]
            target, label = meta["nome"], meta["etichetta"]
            root = os.path.join(folder, target)
            cfg = {}
            with open(os.path.join(root, "CONFIG")) as f:
                for line in f:
                    key, _, value = line.rstrip().partition(" ")
                    cfg[key] = value
            ids = decisions(os.path.join(root, "registro.log.gz"))
            row = {"target": target, "label": label, "wall_s": meta["wall"], "timed_out": meta["scaduto"],
                   "outcome": meta["rapporto"].get("esito", "-"), "decision_sha": hashlib.sha256("\n".join(ids).encode()).hexdigest(),
                   "root_certificate": meta["rapporto"].get("certificato"),
                   "memory_pss_gib": result["memoria"]["picco_pss_mib"] / 1024,
                   "schedule": schedule(os.path.join(root, "traccia.tsv.gz"), meta["P"], int(cfg.get("finestra", 0)))}
            rows.append(row)
            by_target.setdefault(target, {})[label] = ids
    comparisons = []
    for target, runs in by_target.items():
        for a, b in (("A", "B"), ("D", "C")):
            if a in runs and b in runs:
                x, y = runs[a], runs[b]
                common = min(len(x), len(y))
                comparisons.append({"target": target, "a": a, "b": b, "a_jobs": len(x), "b_jobs": len(y),
                                    "common_prefix_equal": x[:common] == y[:common], "common_jobs": common})
    print(json.dumps({"runs": rows, "comparisons": comparisons}, indent=1, sort_keys=True))
    if any(not c["common_prefix_equal"] for c in comparisons):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
