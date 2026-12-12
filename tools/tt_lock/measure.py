"""Paired Release rates, verified closures, and lock time for BLOCCO_TABELLA.md."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS / "gara"))
from gara import EXITS, fields, sockets


def trial(solver, verifier, db, dest, name, cpus, gate, cap, mib, campaign):
    job = EXITS[name]
    options = dict(zip(job["options"][::2], job["options"][1::2]))
    options["--sample-period"] = "65536"
    env = dict(os.environ, DAMA_TT_BUCKET_GATE=str(gate), DAMA_SATURA_RIMPIAZZO="1",
               DAMA_GARA_DIVISA="1", DAMA_GARA_MORBIDE="1", DAMA_GARA_RIESAME="1000000")
    if campaign:
        env.update(DAMA_GARA_KR="2", DAMA_GARA_ELENCO=str(TOOLS / "gara" / f"kr_ordine_{name}_1s.txt"),
                   DAMA_GARA_LIVELLO2=str(TOOLS / "tt_lock" / f"livello2_{name}.txt"))
        options.update({"--mib-tabella": str(mib), "--mib-archivio": str(mib),
                        "--max-secondi": "600", "--max-secondi-totali": "720"})
    pinned = ["taskset", "-c", ",".join(map(str, cpus))]
    cmd = [*pinned, solver, "risolvi", "--fen", job["root"], "--obiettivo", job["goal"], "--modo", "indizi",
           "--max-espansioni", str(cap or job["budget"]), "--espansioni-tabella", str(job["table_budget"]),
           "--resoconto", "finale", "--db", "kingsrow2", db, "--threads", str(len(cpus)), "--uscita", str(dest)]
    cmd.extend(word for pair in options.items() for word in pair)
    start = time.monotonic()
    run = subprocess.run(cmd, env=env, text=True, capture_output=True, timeout=2400)
    row = dict(label=dest.name, exit=name, cpus=cpus, cores=len(cpus), gate=gate, cap=cap or job["budget"],
               solver_wall_s=time.monotonic() - start, rc=run.returncode)
    if run.returncode not in (0, 4):
        return dict(row, outcome="ERROR", stdout=run.stdout[-2000:], stderr=run.stderr[-2000:])
    outcome, stats = fields(dest / "esito.txt"), fields(dest / "statistiche.txt")
    row.update(outcome=outcome["esito"], reason=outcome.get("motivo"), verified=False,
               peak_rss_bytes=int(stats["memoria_picco_rss"]), table_bytes=int(stats["tt_byte"]),
               occupancy=int(stats["tt_occupazione_finale"]),
               resident_tt_bytes=int(stats["memoria_tabella_residente"]),
               archive_bytes=int(stats["memoria_archivio_allocata"]),
               archive_records=int(stats["archivio_np"]) + int(stats["archivio_pe"]))
    if (dest / "fasi.txt").exists():
        phases = [line.split() for line in (dest / "fasi.txt").read_text().splitlines()]
        row["peak_rss_bytes"] = max(int(phase[3]) for phase in phases) << 20
        if name == "117":
            row["phases_memory_mib"] = {name: list(map(int, memory)) for name, _, *memory in phases}
    if outcome["esito"] in ("NON_PERDE", "PERDE"):
        cert = dest / outcome["certificato"].split()[0]
        check = subprocess.run([*pinned, verifier, "cert", "--richiesta", outcome["esito"], job["goal"],
                                job["root"], "--db", "kingsrow2", db, str(cert)],
                               text=True, capture_output=True, timeout=600)
        row.update(verified=check.returncode == 0 and check.stdout.splitlines()[:1] == ["VALIDO"],
                   verifier_output=(check.stdout + check.stderr)[-1200:],
                   certificate=outcome["certificato"], wall_verified_s=time.monotonic() - start)
    team_ns, expansions = 0, 0
    thread_cpu_ns = 0
    locks = {name: [0] * 4 for name in ("table_lock", "scheduler_lock")}
    ticks = Counter()
    lines = []
    for line in (dest / "parallel.tsv").read_text().splitlines():
        kind, *values = line.split("\t")
        if kind == "team_ns":
            team_ns = int(values[0])
        elif kind == "worker":
            expansions += int(values[1])
            thread_cpu_ns += int(values[7])
        elif kind in locks:
            locks[kind] = [a + int(b) for a, b in zip(locks[kind], values)]
        elif kind == "prof":
            for item in values[1:]:
                cat, n = item.split("=")
                ticks[cat] += int(n)
        elif kind == "line":
            lines.append(values)
    shard_calls, shard_samples, contended, wait_ns = locks["table_lock"]
    row.update(team_ns=team_ns, thread_cpu_ns=thread_cpu_ns, expansions=expansions, rate=expansions * 1e9 / team_ns,
               shard_calls=shard_calls, shard_samples=shard_samples, sampled_contended=contended,
               sampled_wait_ns=wait_ns, scheduler_lock=locks["scheduler_lock"], prof=dict(ticks), lines=lines)
    if row["verified"] or row["outcome"] not in ("NON_PERDE", "PERDE"):
        shutil.rmtree(dest)
    return row


def main():
    base, candidate, profile, verifier, db, out, scratch, *mode = sys.argv[1:]
    if mode not in ([], ["--memory"], ["--memory-profile"]):
        raise ValueError(f"Unknown measurement mode {mode}")
    topo = sorted(sockets().items())
    if len(topo) != 2 or any(len(cpus) < 28 for _, cpus in topo):
        raise RuntimeError(f"Need 28 physical cores visible per socket, found {topo}")
    print(json.dumps(dict(topology=topo)), flush=True)
    with ThreadPoolExecutor(max_workers=4) as pool, (Path(out) / "runs.jsonl").open("x") as log:
        # Arms overlap in each round and swap sockets at the next round.
        def pair(phase, name, cores, repetition, cap=None, mib=None):
            futures = []
            for index, (socket, cpus) in enumerate(topo):
                gate = (index + repetition) % 2
                solver = profile if phase in ("profile", "memory_profile") else candidate if gate else base
                for twin in range(2 if cores == 13 else 1):
                    label = f"{phase}.{name}.{cores}.r{repetition + 1}.s{socket}.t{twin}"
                    args = solver, verifier, db, Path(scratch) / label, name, cpus[twin * cores:(twin + 1) * cores]
                    futures.append(pool.submit(trial, *args, gate, cap, mib, name in ("134", "W18")))
            rows = [dict(future.result(), phase=phase, round=repetition + 1) for future in futures]
            for row in rows:
                data = json.dumps(row, sort_keys=True)
                print(data, file=log, flush=True)
                print(data, flush=True)
            for row in rows:
                if row["outcome"] in ("NON_PERDE", "PERDE") and not row["verified"]:
                    raise RuntimeError(f"Verifier rejected {row['label']}")
                if row["outcome"] == "ERROR":
                    raise RuntimeError(f"Solver error in {row['label']}")

        if mode == ["--memory-profile"]:
            for repetition in range(4):
                pair("memory_profile", "117", 28, repetition, 350_000_000)
            return
        if mode == ["--memory"]:
            for repetition in range(4):
                pair("memory", "134", 28, repetition, 1_250_000_000, 49152)
                pair("memory", "117", 28, repetition, 350_000_000)
            return
        for repetition in range(3):
            for name in ("134", "W18"):
                pair("rate", name, 28, repetition, 1_250_000_000, 49152)
                pair("rate", name, 13, repetition, 750_000_000, 24576)
        for repetition in range(3):
            for name in ("117", "L20"):
                pair("closure", name, 28, repetition)
        for repetition in range(2):
            pair("profile", "W18", 28, repetition, 750_000_000, 49152)
            pair("profile", "W18", 13, repetition, 500_000_000, 24576)


if __name__ == "__main__":
    main()
