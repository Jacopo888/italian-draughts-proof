"""Replay the single frozen pilot job. The sole consumer reads committed bundles."""
import fcntl
from contextlib import contextmanager
import gzip
import hashlib
import json
import os
from pathlib import Path
import resource
import struct
import subprocess
import sys
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "manager"))
from gestore import durevole, foglie


def encoded(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fields(path):
    return dict(line.split(" ", 1) for line in path.read_text().splitlines() if " " in line)


def cpu():
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return usage.ru_utime + usage.ru_stime + time.process_time()


def directory(path):
    path.mkdir(exist_ok=True)
    durevole.fsync_cartella(path.parent)
    return path


def store_blob(store, data):
    sha = digest(data)
    path = store / (sha + ".gz")
    if not path.exists():
        durevole.scrivi_durevole(str(path), gzip.compress(data, compresslevel=1, mtime=0))
    elif digest(gzip.decompress(path.read_bytes())) != sha:
        raise ValueError("damaged content-addressed object " + sha)
    return sha


def committed(store, lane, inputs):
    sha = (lane / "COMMIT").read_text().strip()
    body = (lane / (sha + ".json")).read_bytes()
    if digest(body) != sha:
        raise ValueError("damaged committed manifest")
    manifest = json.loads(body)
    if manifest["inputs"] != inputs:
        raise ValueError("record belongs to different inputs")
    for ref in set(manifest["files"].values()):
        with gzip.open(store / (ref + ".gz"), "rb") as f:
            if digest(f.read()) != ref:
                raise ValueError("damaged committed artifact " + ref)
    return manifest["result"]


def positions(cert):
    """Verified pilot certificates have no lemma exits. Return key -> chosen child or None."""
    result = {}
    with cert.open("rb") as f:
        if f.read(8) == b"DAMACERT":
            f.seek(0)
            _, _, n, _, _, offset = foglie._intestazione(f)
            for rec in foglie._sezione(f, offset, n, 32):
                result[rec[:13]] = rec[14:27] if rec[13] == 1 else None
        else:
            f.seek(0)
            for line in f:
                tok = line.decode().split()
                if tok and tok[0] in ("scelta", "tutte", "foglia"):
                    result[foglie.chiave(tok[1])] = foglie.chiave(tok[2]) if tok[0] == "scelta" else None
    return result


def attribution(path, cert, allocated):
    proof = positions(cert) if cert else {}
    lineages, samples, workers = {}, [], []
    cancelled = set()
    sample_period = 256  # original pilot format
    metrics = {}
    with path.open() as f:
        for line in f:
            kind, *r = line.rstrip().split("\t")
            if kind == "worker":
                workers.append(list(map(int, r)))
            elif kind == "task":
                edges = zip(r[1::2], r[2::2])
                lineages[r[0]] = any(proof.get(foglie.chiave(p)) != foglie.chiave(c) for p, c in edges)
            elif kind == "sample":
                task, node, order, ns = r
                samples.append((int(order), foglie.chiave(node), task, int(ns)))
            elif kind == "cancelled":
                cancelled.add(r[0])
            elif kind == "sample_period":
                sample_period = int(r[0])
            elif kind in ("table_lock", "scheduler_lock", "wait"):
                sums = metrics.setdefault(kind, [0] * len(r))
                for i, value in enumerate(r):
                    sums[i] += int(value)
            elif kind in ("team_ns", "archive_merge_ns", "serial_tail_cpu_ns"):
                metrics[kind] = int(r[0])
    total = sum(s[3] for s in samples)
    seen = set()
    bins = dict(duplicated=0, discarded=0, final_proof=0, other_search=0)
    overlap = dict(duplicated=0, discarded=0, final_proof=0)
    for _, k, task, ns in sorted(samples):
        discarded = (lineages[task] and k not in proof) if cert else task in cancelled
        if discarded:
            overlap["discarded"] += ns
        if k in proof:
            overlap["final_proof"] += ns
        if k in seen:
            category = "duplicated"
            overlap["duplicated"] += ns
        elif k in proof:
            category = "final_proof"
        elif discarded:
            category = "discarded"
        else:
            category = "other_search"
        seen.add(k)
        bins[category] += ns
    # Inverse inclusion probability equals the worker's sample period. These
    # are estimates of exclusive expansion CPU, including intra-thread revisits.
    shares = {k: (v * sample_period * 1e-9 / allocated if total else None) for k, v in bins.items()}
    if not cert:
        shares.update(final_proof=None)
    return dict(shares=shares, raw_sampled_cpu_ns=overlap, sampled_expansions=len(samples), workers=workers,
                sample_period=sample_period, diagnostics=metrics,
                discard_basis="absent X choice and off-proof key" if cert else "observed X-choice cancellations only",
                search_cpu_s=sum(w[-1] for w in workers) * 1e-9)


def fen(key):
    side, white, black, kings = struct.unpack(">BIII", key)
    def pieces(mask):
        return ",".join(("K" if kings & (1 << i) else "") + str(i + 1)
                        for i in range(32) if mask & (1 << i))
    return "WB"[side] + ":W" + pieces(white) + ":B" + pieces(black)


def verify_one(verifier, db, path, verdict, goal, root):
    # This specific job has no lemmas. An empty package forces the entire
    # closure to be present in the individual certificate.
    if foglie.riferimenti(path):
        raise ValueError("unexpected reference in a pilot with no lemma package")
    check = subprocess.run([verifier, "cert", "--richiesta", verdict, goal, root,
                            "--db", "kingsrow2", db, path], text=True, capture_output=True)
    if check.returncode or check.stdout.splitlines()[:1] != ["VALIDO"]:
        raise RuntimeError("STOP: rejected certificate " + str(path) + "\n" + check.stdout + check.stderr)
    return check.stdout


def trial(job, label, threads, solver, verifier, db, out, scratch):
    lane = directory(out / label)
    blobs = directory(out / "objects")
    child_args = ["--certificati-figli"] if job.get("child_certs", True) else []
    args = ["risolvi", "--fen", job["root"], "--obiettivo", job["goal"], "--modo", job["mode"],
            "--max-espansioni", str(job["budget"]), "--espansioni-tabella", str(job["table_budget"]),
            "--resoconto", "leggero", *child_args, "--db", "kingsrow2", db, *job["options"]]
    if label != "legacy":
        args += ["--threads", str(threads)]
    inputs = dict(job=job, solver=durevole.sha256_file(solver), verifier=durevole.sha256_file(verifier),
                  args=args, cores=threads)
    with directory_lock(lane):
        if (lane / "COMMIT").exists():
            return committed(blobs, lane, inputs)
        attempt = uuid.uuid4().hex
        dest = directory(scratch / attempt)
        durevole.scrivi_durevole(str(lane / (attempt + ".start")), encoded(inputs))
        load = os.getloadavg()
        t0, cpu0 = time.monotonic(), cpu()
        run = subprocess.run([solver, *args, "--uscita", dest], text=True, capture_output=True)
        if run.returncode not in (0, 4):
            raise RuntimeError(f"STOP: worker {run.returncode}\n" + run.stdout + run.stderr)
        solver_wall = time.monotonic() - t0
        outcome = fields(dest / "esito.txt")
        config = fields(dest / "configurazione.txt")
        if (config["database"] != "kingsrow2 " + job["db_hash"] or config["regole"] != job["rules"]
                or outcome["radice"] != job["root"] or outcome["obiettivo"] != job["goal"]):
            raise ValueError("replay input identity mismatch")
        stats = fields(dest / "statistiche.txt")
        if int(stats["figli_autoverifica_fallita"]):
            raise RuntimeError("STOP: rejected child witness")
        verdict = outcome["esito"]
        cert = None
        verified = {}
        if verdict in ("NON_PERDE", "PERDE"):
            name, _, sha, *_ = outcome["certificato"].split()
            cert = dest / name
            if run.returncode or durevole.impronta_certificato(str(cert)) != sha or outcome.get("autoverifica") != "OK":
                raise ValueError("root certificate identity mismatch")
            verified[name] = verify_one(verifier, db, cert, verdict, job["goal"], job["root"])
        elif run.returncode != 4 or verdict not in ("IGNOTO", "PERDE_INDIZIO"):
            raise ValueError("invalid bounded outcome")
        wall, consumed = time.monotonic() - t0, cpu() - cpu0
        allocated = wall * threads
        result = dict(label=label, outcome=verdict if cert else "IGNOTO", worker_outcome=verdict,
                      reason=outcome.get("motivo"), verified=bool(cert), wall_s=wall,
                      solver_wall_s=solver_wall, allocated_core_s=allocated, cpu_s=consumed,
                      idle_share=(allocated - consumed) / allocated, expansions=int(stats["espansioni"]),
                      host=os.uname().nodename, cpus=sorted(os.sched_getaffinity(0)), load=load,
                      tt_bytes=int(stats["tt_byte"]), peak_rss_bytes=int(stats["memoria_picco_rss"]))
        result["worker_stats"] = {key: int(val) for key, val in stats.items()
                                  if key.startswith(("tempo_", "tt_sostituzioni_", "archivio_np", "archivio_pe"))
                                  or key in ("stalli", "chiusure")}
        for child in sorted((dest / "figli").glob("*")):
            kind, goal, key = foglie.identita(child)
            if goal != job["goal"] or durevole.impronta_certificato(str(child)) != child.stem:
                raise ValueError("child certificate identity mismatch")
            verified[str(child.relative_to(dest))] = verify_one(verifier, db, child, kind, goal, fen(key))
        if label != "legacy":
            result.update(attribution(dest / "parallel.tsv", cert, allocated))
            result["other_cpu_share"] = consumed / allocated - sum(v or 0 for v in result["shares"].values())
        (dest / "checks.json").write_bytes(encoded(verified))
        artifacts = {str(p.relative_to(dest)): store_blob(blobs, p.read_bytes())
                     for p in sorted(dest.rglob("*")) if p.is_file()}
        result["wall_before_manifest_s"] = time.monotonic() - t0
        manifest = encoded(dict(attempt=attempt, inputs=inputs, result=result, files=artifacts))
        sha = digest(manifest)
        durevole.scrivi_durevole(str(lane / (sha + ".json")), manifest)
        durevole.scrivi_durevole(str(lane / "COMMIT"), (sha + "\n").encode())
        return committed(blobs, lane, inputs)


@contextmanager
def directory_lock(lane):
    # Lock the lane itself, so deleting a separate lock file cannot admit a
    # second publisher. The kernel releases the lock on SIGKILL.
    fd = os.open(lane, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def measure(job, variants, solver, parallel, verifier, db, out, scratch, state_parent):
    binaries = [durevole.sha256_file(exe) for exe in (solver, parallel, verifier)]
    state = directory(directory(Path(state_parent)) / digest(encoded([job, binaries, variants, db])))
    # Stay within PBS affinity. Use distinct physical cores, preferring one socket.
    physical = {}
    for cpu_id in sorted(os.sched_getaffinity(0)):
        topo = Path(f"/sys/devices/system/cpu/cpu{cpu_id}/topology")
        key = tuple(int((topo / field).read_text()) for field in ("physical_package_id", "core_id"))
        physical.setdefault(key, cpu_id)
    cpus = [physical[key] for key in sorted(physical)]
    if len(cpus) < max(n for _, n in variants):
        raise RuntimeError("insufficient allocated physical cores")
    results = []
    for label, cores in variants:
        os.sched_setaffinity(0, cpus[:cores])
        result = trial(job, label, cores, solver if label == "legacy" else parallel,
                       verifier, db, state, Path(scratch))
        results.append(result)
        print(json.dumps(result), flush=True)
    summary = dict(runs=results)
    by_label = {r["label"]: r for r in results if r["verified"]}
    if "legacy" in by_label:
        baseline = by_label["legacy"]["wall_s"]
        summary["speedup_vs_legacy"] = {k: baseline / r["wall_s"] for k, r in by_label.items()}
        if "one" in by_label:
            summary["one_thread_ratio"] = by_label["one"]["wall_s"] / baseline
        if "seven" in by_label:
            summary["seven_core_speedup"] = baseline / by_label["seven"]["wall_s"]
    # Persistent state survives PBS job IDs. Fetchable preview of the same
    # bytes via the wrapper, using hard links within the tag's /work volume.
    exported = directory(Path(out) / "bundles")
    for src in state.rglob("*"):
        dest = exported / src.relative_to(state)
        if src.is_dir():
            directory(dest)
        elif not dest.exists():
            os.link(src, dest)
        elif not src.samefile(dest):
            raise ValueError("export already contains another bundle")
    durevole.scrivi_durevole(str(Path(out) / "result.json"), encoded(summary))


if __name__ == "__main__":
    job = json.loads((Path(__file__).parent / "_privati" / "job.json").read_text())
    variants = [("legacy", 1), ("one", 1), ("seven", 7)]
    if os.environ.get("NCPUS") == "28":
        variants += [("fourteen", 14), ("twenty_eight", 28)]
    measure(job, variants, *sys.argv[1:])
