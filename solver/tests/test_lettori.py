"""Raw vs fast scalar/batch through the actual solver Instance, not library calls."""
import os
import random
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import parse_args, scale

a = parse_args(lambda ap: ap.add_argument("--synthetic-writer"))
db = os.environ.get("DAMA_EGDB_DIR")
temporary = None
if a.synthetic_writer:
    temporary = tempfile.TemporaryDirectory(prefix="solver_synthetic_", dir=os.path.dirname(a.synthetic_writer))
    db = os.path.join(temporary.name, "db")
    subprocess.run([a.synthetic_writer, "--write-synthetic", db], check=True)
if not db:
    print("SALTATO: DAMA_EGDB_DIR assente")
    sys.exit(77)
rng = random.Random(812631)
fens = ["B:WK14:B10", "W:W30:BK26,K27", "W:W21:B1", "B:WK1:BK32",
        "W:WK30,32:B1,K3", "W:WK32:BK1,K3"]
for n in range(1, 11):
    for _ in range(scale(10000)):
        squares = rng.sample(range(1, 33), n)
        nw = rng.randrange(n + 1)  # absent colour, >5 per colour, not covered
        w, b = [], []
        for i, sq in enumerate(squares):
            king = rng.random() < .5 or (sq <= 4 if i < nw else sq >= 29)
            (w if i < nw else b).append(("K" if king else "") + str(sq))
        fens.append(rng.choice("WB") + ":W" + ",".join(w) + ":B" + ",".join(b))
data = ("\n".join(fens) + "\n").encode()
for abl in (None, "3", "6"):
    ref = None
    for reader, batch in (("raw", "no"), ("egdb", "no"), ("egdb", "si")):
        cmd = [a.solver, "classifica", "--db", "kingsrow2", db, "--lettore-db", reader, "--batch-db", batch]
        if abl:
            cmd += ["--ablazione", abl]
        p = subprocess.run(cmd, input=data, capture_output=True, check=True)
        assert len(p.stdout.splitlines()) == len(fens)
        if ref is None:
            ref = p.stdout
            if a.synthetic_writer and abl is None:
                assert b"W:WK30,32:B1,K3 NON_FOGLIA sconosciuto" in ref
                assert b"W:WK32:BK1,K3 NON_FOGLIA non_coperta" in ref
        else:
            assert p.stdout == ref, (reader, batch, abl, "classificazioni diverse")
    print("lettori: %d posizioni, ablazione %s, raw = egdb scalar = egdb batch" % (len(fens), abl), flush=True)
if temporary:
    temporary.cleanup()
