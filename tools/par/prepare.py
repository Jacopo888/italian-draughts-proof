"""Freeze the cited 36983 job, including its chain-wide memory and expansion caps."""
import csv
import gzip
import hashlib
import json
from pathlib import Path
import sys


def read(path):
    return gzip.open(path, "rt") if path.suffix == ".gz" else path.open()


def prepare(source):
    with read(source / "lavori.tsv.gz") as f:
        jobs = list(csv.DictReader(f, delimiter="\t"))
    # totale is cumulative across session continuations. wall/user/sys in a
    # single fine event cover only the last segment of a chain.
    job = max((j for j in jobs if j["uso"] == "citato" and j["esito"] == "NON_PERDE"),
              key=lambda j: float(j["totale"]))
    with read(source / "registro.log.gz") as f:
        next(f)
        snapshot = json.loads(next(f))
    row, = [r for r in snapshot["stato"]["lavori"] if r[0].startswith(job["id"])]
    identity, root, mode, budget, attempt, _, lemmas, table_budget, _ = row
    if identity != "6e189a89b6c4fecdf16e382c85b434f9964f9756bf3ecd79c6771928d22d7622" or lemmas:
        raise ValueError("unexpected job or lemma package")
    config_bytes = (source / "CONFIG").read_bytes()
    config = dict(line.split(" ", 1) for line in config_bytes.decode().splitlines())
    opts = config["opzioni_lavoratore"].split()
    grow = opts.index("--tabella-crescente")
    del opts[grow:grow + 2]
    return dict(run=36983, job=identity, attempt=attempt, root=root, goal=config["obiettivo"],
                mode=mode, budget=budget, table_budget=table_budget, options=opts, lemmas=lemmas,
                db_hash=config["database"].split()[1], rules=config["regole"],
                config_sha256=hashlib.sha256(config_bytes).hexdigest(),
                historical_expansions=int(job["espansioni"]))


if __name__ == "__main__":
    out = Path(__file__).parent / "_privati" / "job.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(prepare(Path(sys.argv[1])), indent=2) + "\n")
