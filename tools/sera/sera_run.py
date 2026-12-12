"""Runs of the tail after the parallel team (docs/TRATTO_SERIALE_INTERNO.md).

usage: sera_run.py OUT SCRATCH VERIFIER DB PLAN
PLAN lines: label binary cores manifest [NAME=VALUE ...] [-- extra solver options...]
  manifest: a whole-exit manifest of tools/par/_privati; NAME=VALUE: environment of that run only
  (DAMA_SERA_DUMP=<file> saves the archive at the end of the team, DAMA_SERA_REPLAY=<file> skips the
  search and starts the tail from such a file; measurement build only).
Every run goes through tools/par/pilot.trial: a closing run's certificate is checked by the
unmodified verifier. One JSON line per run in OUT/sera.jsonl, with tratto.tsv and the tail items.
"""
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "par"))
import pilot  # noqa: E402
from ind_ablation import physical_cpus, lane_files  # noqa: E402
from ind_fix import profile  # noqa: E402


def tsv_fields(text):
    out = {}
    for line in text.decode().splitlines():
        r = line.split("\t")
        if len(r) >= 2 and r[0] in ("team_ns", "archive_merge_ns"):
            out[r[0]] = int(r[1])
    return out


def marks(text):
    """tratto.tsv: name, ns since the first mark, rss MiB, peak MiB so far."""
    rows = [line.split("\t") for line in text.decode().splitlines() if line]
    return [(r[0], int(r[1]) / 1e9, int(r[2]), int(r[3])) for r in rows]


def items(stats, tsv, tr):
    """Tail items in seconds. tail = merge + (tempo_totale - tempo_ricerca): from the end of the team
    to the statistics file (tempo_ricerca includes the merge)."""
    s = {k: int(v) / 1e6 for k, v in stats.items() if k.startswith("tempo_")}
    merge = tsv.get("archive_merge_ns", 0) / 1e9
    out = dict(merge=merge, extraction=s.get("tempo_estrazione"), write=s.get("tempo_scrittura"),
               selfcheck=s.get("tempo_autoverifica"), children=s.get("tempo_figli"),
               tail=merge + s.get("tempo_totale", 0) - s.get("tempo_ricerca", 0))
    if tr:
        t = {name: sec for name, sec, _, _ in tr}
        if "squadra_fine" in t and "file_finali" in t:
            out["tail_marks"] = t["file_finali"] - t["squadra_fine"]
    return out


if __name__ == "__main__":
    out, scratch, verifier, db, plan = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5]
    manifests = HERE.parent / "par" / "_privati"
    cpus, _ = physical_cpus()
    state = pilot.directory(scratch / "sera-state")
    for line in Path(plan).read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        words = line.split()
        label, binary, cores, manifest, rest = words[0], words[1], int(words[2]), words[3], words[4:]
        extra = rest[rest.index("--") + 1:] if "--" in rest else []
        env = dict(w.split("=", 1) for w in (rest[:rest.index("--")] if "--" in rest else rest))
        job = json.loads((manifests / manifest).read_bytes())
        job["options"] = job["options"] + extra
        saved = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        os.sched_setaffinity(0, cpus[:cores])
        try:
            r = pilot.trial(job, label, cores, binary, verifier, db, state, scratch)
            get = lane_files(state, label)
            stats = dict(x.split(" ", 1) for x in get("statistiche.txt").decode().splitlines())
            tr = get("tratto.tsv")
            r["tratto"] = marks(tr) if tr else None
            r["items"] = items(stats, tsv_fields(get("parallel.tsv")), r["tratto"])
            try:
                r["profile"] = profile(get("parallel.tsv"))
            except IndexError:  # no team thread time (replay of a saved archive)
                r["profile"] = None
            r["rate_mps"] = int(stats["espansioni"]) / max(1, int(stats["tempo_ricerca"]))
            r["tsv_head"] = [line for line in get("parallel.tsv").decode().splitlines()
                             if line.split("\t")[0] in ("archive_probe", "thp_kib", "huge", "team_ns")]
            r["cert_bytes"] = int(stats.get("certificato_byte", 0))
            r["cert_records"] = int(stats.get("autoverifica_record", 0))
            for name in ("statistiche.txt", "esito.txt", "tratto.tsv", "fasi.txt"):
                data = get(name)
                if data:
                    (out / f"{label}_{name}").write_bytes(data)
        except Exception as e:
            r = dict(label=label, error=repr(e)[:3000])
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        r.update(binary=binary, manifest=manifest, extra=extra, env=env)
        with (out / "sera.jsonl").open("a") as f:
            f.write(json.dumps(r) + "\n")
        print(json.dumps({k: r.get(k) for k in ("label", "outcome", "verified", "wall_s", "solver_wall_s",
                                                "expansions", "peak_rss_bytes", "items", "error")}), flush=True)
