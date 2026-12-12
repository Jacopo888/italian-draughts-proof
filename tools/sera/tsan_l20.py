"""L20 job (tools/par/_privati/job.json) at 7 threads with the given solver (ThreadSanitizer build):
NON_PERDE with a binary certificate, self-check OK, accepted by the unmodified verifier.

usage: tsan_l20.py SOLVER VERIFIER DB OUT_DIR
"""
import json
from pathlib import Path
import subprocess
import sys

solver, verifier, db, dest = sys.argv[1:5]
job = json.loads((Path(__file__).resolve().parent.parent / "par" / "_privati" / "job.json").read_bytes())
args = [solver, "risolvi", "--fen", job["root"], "--obiettivo", job["goal"], "--modo", job["mode"],
        "--max-espansioni", str(4 * job["budget"]), "--espansioni-tabella", str(job["table_budget"]),
        "--db", "kingsrow2", db, *job["options"], "--threads", "7", "--formato", "binario", "--uscita", dest]
run = subprocess.run(args, capture_output=True, text=True)
print("rc", run.returncode, run.stdout.strip(), run.stderr[-3000:], flush=True)
esito = (Path(dest) / "esito.txt").read_text()
print(esito, flush=True)
fields = dict(line.split(" ", 1) for line in esito.splitlines())
if run.returncode != 0 or fields.get("esito") != "NON_PERDE" or fields.get("autoverifica") != "OK":
    sys.exit(1)
cert = Path(dest) / fields["certificato"].split()[0]
check = subprocess.run([verifier, "cert", "--richiesta", "NON_PERDE", job["goal"], job["root"], "--db", "kingsrow2", db,
                        str(cert)], capture_output=True, text=True)
print(check.stdout[:500], check.stderr[-500:], flush=True)
sys.exit(0 if check.stdout.startswith("VALIDO") else 1)
