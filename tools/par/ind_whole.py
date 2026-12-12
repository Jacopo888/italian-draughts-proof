"""Investigation: one whole exit (tools/par/_privati/whole.json) as a single parallel job,
at several core counts with a declared search-time cap each. Uses pilot.trial, so a
closing run is checked by the unmodified verifier.

usage: ind_whole.py OUT SCRATCH VERIFIER DB  label=binary:flags:cores:seconds ...
"""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pilot  # noqa: E402
from ind_ablation import physical_cpus, timeline, lane_files  # noqa: E402


def capped(job, seconds):
    job = json.loads(json.dumps(job))
    opts = job["options"]
    opts[opts.index("--max-secondi") + 1] = str(seconds)
    opts[opts.index("--max-secondi-totali") + 1] = str(seconds + 180)
    return job


if __name__ == "__main__":
    out, scratch, verifier, db = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4]
    base = json.loads((Path(__file__).parent / "_privati" / "whole.json").read_bytes())
    cpus, _ = physical_cpus()
    state = pilot.directory(scratch / "whole-state")
    for spec in sys.argv[5:]:
        label, rest = spec.split("=", 1)
        binary, flags, cores, seconds, *manifest = rest.split(":")
        cores, seconds = int(cores), int(seconds)
        job = json.loads((Path(__file__).parent / "_privati" / manifest[0]).read_bytes()) if manifest else base
        os.environ["DAMA_IND_EXP"] = flags
        os.environ["DAMA_IND_TRACE"] = str(out / (label + "_trace.csv"))
        os.sched_setaffinity(0, cpus[:cores])
        try:
            r = pilot.trial(capped(job, seconds), label, cores, binary, verifier, db, state, scratch)
            get = lane_files(state, label)
            r["timeline"] = timeline(get("parallel.tsv"))
            (out / (label + "_statistiche.txt")).write_bytes(get("statistiche.txt"))
            (out / (label + "_esito.txt")).write_bytes(get("esito.txt"))
        except Exception as e:
            r = dict(label=label, error=repr(e)[:3000])
        r.update(ind_flags=flags, binary=Path(binary).name, cap_s=seconds)
        with (out / "whole.jsonl").open("a") as f:
            f.write(json.dumps(r) + "\n")
        print(json.dumps({k: r.get(k) for k in ("label", "outcome", "reason", "verified", "wall_s", "cpu_s",
                                                "expansions", "idle_share", "peak_rss_bytes", "error")}), flush=True)
