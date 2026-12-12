"""Summarize existing cluster measurements; never runs the solver."""
import collections
import csv
import glob
import json
import os
import statistics as st
import sys

d = sys.argv[1]
rows = json.load(open(os.path.join(d, "sessioni.json")))
print("## Costo per espansione (CPU, lavori che consumano il budget)")
print("| versione | pagine | caso | n | microsecondi/espansione (mediana) |")
groups = collections.defaultdict(list)
for r in rows:
    if r["kind"] in ("small", "wide4", "wide16", "fresh4") and r["expansions"] >= r["budget"]:
        groups[r["solver"], r["hp"], r["kind"]].append(1e6 * r["cpu"] / r["budget"])
for key, values in sorted(groups.items()):
    print("| %s | %s | %s | %d | %.3f |" % (*key, len(values), st.median(values)))

chains = collections.defaultdict(list)
fresh = {}
for r in rows:
    key = r["solver"], r["hp"], r["position"], r["repeat"]
    if r["kind"] == "fresh4":
        fresh[key] = r
    if r["kind"] in ("chain", "dense"):
        chains[key + (r["kind"],)].append(r)
summary = collections.defaultdict(list)
for key, chain in chains.items():
    chain.sort(key=lambda r: r["budget"])
    if chain[-1]["budget"] != 4000000 or any(r["result"] != "sospeso" for r in chain):
        continue
    f = fresh[key[:-1]]
    total = sum(r["parent_cpu"] + r.get("reporter_cpu", r["reporter_cpu_est"]) for r in chain)
    reporter = sum(r.get("reporter_cpu", r["reporter_cpu_est"]) for r in chain)
    summary[key[0], key[1], key[-1]].append((1e6 * total / 4e6, total / f["cpu"], reporter / total,
        sum(r["parent_faults"] for r in chain), sum(r.get("reporter_faults", 0) for r in chain)))
print("\n## Continuazione (CPU esterna del padre più CPU del relatore, fino all'ultima pausa)")
print("| versione | pagine | caso | n | us/esp | CPU / da capo | quota relatore | fault padre | fault relatori |")
for key, values in sorted(summary.items()):
    med = [st.median(v[i] for v in values) for i in range(5)]
    print("| %s | %s | %s | %d | %.3f | %.3f | %.1f%% | %.0f | %.0f |" % (*key, len(values), *med[:2], 100 * med[2], *med[3:]))

paused = [r for r in rows if r["result"] == "sospeso"]
print("\n## Memoria alla pausa (MiB; PSS anonimo include la quota condivisa dell'indice DB)")
print("| versione | N | n | PSS anon mediana / massimo | TT allocata | archivio/indice allocato mediana / massimo | fork relatore mediana ms |")
groups = collections.defaultdict(list)
for r in paused:
    if r["hp"] == "auto":
        groups[r["solver"], r["table_budget"]].append(r)
for key, rr in sorted(groups.items()):
    anon = [r["anon_kib"] / 1024 for r in rr]
    arch = [r.get("parent_archive_bytes", r["archive"]) / 2**20 for r in rr]
    tt = [r.get("parent_table_bytes", r["table"]) / 2**20 for r in rr]
    fk = [r.get("reporter_fork_us", 0) / 1000 for r in rr]
    print("| %s | %d | %d | %.1f / %.1f | %.1f | %.1f / %.1f | %.2f |" %
          (*key, len(rr), st.median(anon), max(anon), st.median(tt), st.median(arch), max(arch), st.median(fk)))

if any("parent_private_kib" in r for r in paused):
    print("\n## Memoria privata delle pause e interventi sullo stack")
    print("| ambiente | pagine | pause | privato MiB mediana / massimo | interventi stack |")
    groups = collections.defaultdict(list)
    for r in paused:
        if "parent_private_kib" in r:
            groups[r["solver"], r["hp"]].append(r)
    for key, rr in sorted(groups.items()):
        v = [r["parent_private_kib"] / 1024 for r in rr]
        print("| %s | %s | %d | %.1f / %.1f | %d |" %
              (*key, len(rr), st.median(v), max(v), sum(r.get("stack_virtual_advised", 0) > 0 for r in rr)))

print("\n## Replay TT (stessa traccia; mediana di tre ripetizioni)")
print("| MiB | grandi | relatore per mille | ns/sonda+inserimento | fault padre | fork ms | CPU relatore ms | fault relatore |")
groups = collections.defaultdict(list)
replay_path = os.path.join(d, "replay.csv")
for r in csv.DictReader(open(replay_path)) if os.path.exists(replay_path) else []:
    assert r["correct"] == "1"
    groups[int(r["mib"]), int(r["huge"]), int(r["report_per_mille"])] .append(r)
for key, rr in sorted(groups.items()):
    vals = ([1e9 * float(r["parent_cpu"]) / int(r["operations"]) for r in rr],
            [int(r["parent_faults"]) for r in rr], [1000 * float(r["fork_s"]) for r in rr],
            [1000 * float(r["reporter_cpu"]) for r in rr], [int(r["reporter_faults"]) for r in rr])
    print("| %d | %d | %d | %.1f | %.0f | %.2f | %.2f | %.0f |" % (*key, *(st.median(v) for v in vals)))

print("\n## Mini-pilota")
print("| obiettivo | prova | secondi | lavori | CPU lavoratori s | espansioni fatte | rifatte | sessioni max n / GiB | PSS max GiB |")
for p in sorted(glob.glob(os.path.join(d, "*", "*", "riassunto.json"))):
    r = json.load(open(p))
    m, w = r["meta"], r["lavori"]
    c = r.get("continuazione", {})
    sessions = c.get("sessioni", {})
    print("| %s | %s | %.1f | %d | %.1f | %.0f | %.0f | %s / %.1f | %.1f |" %
        (m["nome"], m.get("etichetta", ""), m["wall"], w["n"], w["somma"]["user"] + w["somma"]["sys"],
         c.get("espansioni_fatte", w["somma"]["espansioni"]), c.get("espansioni_rifatte", 0), sessions.get("max_n", 0),
         sessions.get("max_gib", 0), r["memoria"].get("picco_pss_mib", 0) / 1024))
