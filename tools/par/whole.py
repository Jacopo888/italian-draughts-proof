"""Freeze a reference exit's CONFIG, or run that root as a single recorded job."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pilot


manifest = Path(__file__).parent / "_privati" / "whole.json"
# Search seconds and expansion ceiling. PBS also leaves time to extract, check and publish.
limits = {"SAB_21_22_117": (2100, 12_000_000_000), "SAB_21_22_061": (5100, 72_000_000_000)}


def freeze(target, config):
    config = Path(config)
    seconds, cap = limits[target]
    ref = pilot.fields(config)
    if config.name != "CONFIG" or config.parent.name != target or ref["istanza"] != "dama":
        raise ValueError("wrong reference CONFIG")
    source = Path(__file__).resolve().parents[1] / "parallela/_privati/bersagli.txt"
    row, = [line.split() for line in source.read_text().splitlines() if line.split()[:1] == [target]]
    if (ref["radice"], ref["obiettivo"]) != tuple(row[1:3]) or ref["ablazione"] != "-":
        raise ValueError("root or goal disagrees with the target list")
    options = ref["opzioni_lavoratore"].split()
    for name in ("--tabella-crescente", "--mib-tabella-max", "--mib-archivio"):
        i = options.index(name)
        del options[i:i + 2]
    options += ["--mib-tabella", "32768", "--mib-archivio", "40960", "--sample-period", "65536",
                "--max-secondi", str(seconds), "--max-secondi-totali", str(seconds + 180),
                "--chiusura-finale", "no"]
    job = dict(target=target, root=ref["radice"], goal=ref["obiettivo"], mode=ref["modo"],
               options=options, budget=cap, table_budget=cap, lemmas=None, child_certs=False,
               db_hash=ref["database"].split()[1], rules=ref["regole"],
               config_sha256=pilot.digest(config.read_bytes()))
    manifest.parent.mkdir(exist_ok=True)
    manifest.write_bytes(pilot.encoded(job))


if __name__ == "__main__":
    if sys.argv[1] == "prepare":
        freeze(*sys.argv[2:])
    else:
        job = json.loads(manifest.read_bytes())
        if job["target"] not in limits:
            raise ValueError("unexpected target")
        pilot.measure(job, [(job["target"], 28)], *sys.argv[1:])
