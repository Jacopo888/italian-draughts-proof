#!/usr/bin/env python3
"""Re-run regressions on HEAD's campaign in an isolated allowed build folder (no checkout)."""
import os
import pathlib
import shutil
import subprocess
import sys
import tarfile

root = pathlib.Path(__file__).resolve().parents[2]
dest = pathlib.Path.home() / "dama-build/sol-campagna-prima"
dest.mkdir(parents=True, exist_ok=True)
if len(sys.argv) == 2:
    # Windows worktree .git files contain Windows paths; pass an archive made by Windows git.
    with tarfile.open(sys.argv[1]) as archive:
        for member in archive.getmembers():
            if not member.isfile():
                continue
            p = dest / member.name
            if not p.resolve().is_relative_to(dest.resolve()) or not member.name.startswith("campagna/"):
                raise ValueError("percorso fuori dall'archivio campagna")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(archive.extractfile(member).read())
else:
    paths = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", "HEAD", "campagna"], cwd=root, text=True).splitlines()
    for path in paths:
        p = dest / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(subprocess.check_output(["git", "show", "HEAD:"+path], cwd=root))
for path in ("campagna/tests/test_review.py", "campagna/libcampagna/progresso.py"):
    shutil.copyfile(root / path, dest / path)
names = ("cached_check_cannot_prove_another_exit", "forbidden_direct_install", "lock_before_repair",
         "missing_proof_stops_without_relaunch", "pool_hash_and_existing_bytes", "root_cannot_change",
         "stale_fallback_output", "unknown_ledger_event_rejected", "untrusted_import_cannot_mark_proved",
         "publication_boundaries_and_full_disk", "creation_is_atomic", "forbidden_has_priority_over_proved",
         "killed_fallback_leaves_no_reconstructor", "explicit_resource_limits")
env = dict(os.environ)
env["DAMA_CAMPAGNA_TMP"] = str(dest / "tmp")
with open(dest / "risultati.log", "w") as log:
    result = subprocess.run([sys.executable, "-W", "ignore", "-I", "-B", str(dest / "campagna/tests/test_review.py"), "-v"] +
                            ["Review.test_"+n for n in names], env=env, stdout=log, stderr=subprocess.STDOUT)
print("baseline exit", result.returncode, "log", dest / "risultati.log")
print("\n".join((dest / "risultati.log").read_text().splitlines()[-5:]))
sys.exit(0 if result.returncode == 1 else 1)
