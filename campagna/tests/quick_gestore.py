#!/usr/bin/env python3
"""Run the existing quick wrapper, relocating ONLY its build prefix to our allowed folder."""
import os
import pathlib
import subprocess

root = pathlib.Path(__file__).resolve().parents[2]
script = (root / "manager/tests/quick_review.sh").read_text().replace("sol-gestore2-", "sol-campagna-")
env = dict(os.environ, DAMA_GESTORE_CONTINUO="fissa")
raise SystemExit(subprocess.run(["bash", "-c", script, "manager/tests/quick_review.sh", "anticipo", "continuo"],
                               cwd=root, env=env).returncode)
