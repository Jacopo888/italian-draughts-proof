"""A certificate damaged before writing (--test-errore-scrittura) must fail the self-check with the
same message at 1 thread (serial self-check) and at 7 and 28 threads (parallel self-check).

usage: negativo.py SOLVER DB SCRATCH MANIFEST DUMP
SOLVER is a measurement build: the tail is replayed from the archive dump DUMP (DAMA_SERA_REPLAY),
so every thread count extracts the same certificate and damages the same record.
"""
import json
import os
from pathlib import Path
import subprocess
import sys

solver, db, scratch, manifest, dump = sys.argv[1:6]
job = json.loads((Path(__file__).resolve().parent.parent / "par" / "_privati" / manifest).read_bytes())
env = dict(os.environ, DAMA_SERA_REPLAY=dump)
ok = True
# "foglia" is not used: on a NON_PERDE certificate with the real database its injection relabels a
# record that is a database leaf anyway, and the certificate stays valid (seen in job 37166).
for kind in ("testimone", "successore", ""):
    seen = {}
    for threads in (1, 7, 28):
        dest = Path(scratch) / f"neg_{kind or 'nessuno'}_{threads}"
        args = [solver, "risolvi", "--fen", job["root"], "--obiettivo", job["goal"], "--modo", job["mode"],
                "--max-espansioni", str(job["budget"]), "--espansioni-tabella", str(job["table_budget"]),
                "--db", "kingsrow2", db, *job["options"], "--threads", str(threads), "--uscita", str(dest)]
        if kind:
            args += ["--test-errore-scrittura", kind]
        run = subprocess.run(args, capture_output=True, text=True, env=env)
        esito = (dest / "esito.txt").read_text() if (dest / "esito.txt").exists() else ""
        seen[threads] = [x for x in esito.splitlines() if x.startswith(("autoverifica", "esito", "motivo", "certificato"))]
        print(json.dumps(dict(kind=kind, threads=threads, rc=run.returncode, lines=seen[threads],
                              stderr=run.stderr[-500:])), flush=True)
    same = all(v == seen[1] for v in seen.values())
    expected = (not kind and any(x == "autoverifica OK" for x in seen[1])) or \
               (kind and any("FALLITA" in x for x in seen[1]))
    ok = ok and same and bool(expected)
    print(json.dumps(dict(kind=kind, alike=same, expected=bool(expected))), flush=True)
print("NEGATIVE OK" if ok else "NEGATIVE FAILED", flush=True)
