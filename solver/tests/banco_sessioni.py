"""Cluster-only measurements: table size, reporting fork, resumed parent faults.

One opened server per executable/environment, at most --processi jobs at once.
Trials are shuffled with a fixed seed. CPU/faults of paused parents are read
from /proc, independently of the combined reporter+parent protocol counters.
Every continued attempt is compared with its fresh twin (same executable/N).
"""
import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import random
import selectors
import shutil
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from worker_files import snapshot

AP = argparse.ArgumentParser()
AP.add_argument("--solver", action="append", required=True, help="label=executable")
AP.add_argument("--db", required=True)
AP.add_argument("--root", required=True)
AP.add_argument("--tmp", required=True)
AP.add_argument("--out", required=True)
AP.add_argument("--processi", type=int, default=4)
AP.add_argument("--ripetizioni", type=int, default=3)
A = AP.parse_args()
OPT = ["--lab-mobilita", "entrambi", "--lab-valutazione", "quiete", "--lab-val-a", "32", "--lab-val-b", "4",
       "--epsilon", "1/4", "--mib-tabella-max", "4096", "--mib-archivio", "2048", "--certificati-figli"]


def own_stat(pid):
    try:
        s = open("/proc/%d/stat" % pid).read().rsplit(") ", 1)[1].split()
        return {"cpu": (int(s[11]) + int(s[12])) / os.sysconf("SC_CLK_TCK"), "minflt": int(s[7]), "majflt": int(s[9])}
    except OSError:
        return {}


class Server:
    def __init__(self, exe, hp, label):
        self.lock = threading.Lock()
        self.seq = 0
        self.err = open(os.path.join(A.tmp, "server_%s_%s.err" % (label, hp)), "w")
        env = dict(os.environ)
        env["DAMA_SOLVER_SERVIZIO_TABELLE_MIB"] = "0"
        env["DAMA_SOLVER_DIAGNOSI_SESSIONE"] = "1"
        if hp != "auto":
            env["DAMA_SOLVER_PAGINE_GRANDI"] = hp
        self.p = subprocess.Popen([exe, "servizio", "--db", "kingsrow2", A.db], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=self.err, text=True, bufsize=1, env=env)
        self.events = {}
        self.cv = threading.Condition()
        assert self.p.stdout.readline().startswith("pronto ")
        self.reader = threading.Thread(target=self.read)
        self.reader.start()

    def read(self):
        for line in self.p.stdout:
            t = line.split()
            with self.cv:
                self.events.setdefault(t[1], []).append(t)
                self.cv.notify_all()
        with self.cv:
            self.cv.notify_all()

    def send(self, *parts):
        with self.lock:
            self.p.stdin.write("\t".join(map(str, parts)) + "\n")
            self.p.stdin.flush()

    def wait(self, tag, kinds):
        end = time.monotonic() + 600
        with self.cv:
            while True:
                ev = self.events.get(tag, [])
                for i, t in enumerate(ev):
                    if t[0] in kinds:
                        return ev.pop(i)
                if self.p.poll() is not None or time.monotonic() >= end:
                    raise RuntimeError("server ended/timed out: %s %s" % (tag, kinds))
                self.cv.wait(timeout=min(1, end - time.monotonic()))

    def tag(self):
        with self.lock:
            self.seq += 1
            return "b%d" % self.seq

    def close(self):
        self.p.stdin.close()
        self.p.wait(timeout=60)
        self.reader.join()
        self.err.close()


def one(srv, label, hp, pos, budgets, n, repeat, kind):
    name, fen, goal = pos
    args = ["--db", "kingsrow2", A.db, "--fen", fen, "--obiettivo", goal, "--modo", "indizi",
            "--espansioni-tabella", str(n)] + OPT
    previous = None
    parent0 = {"cpu": 0, "minflt": 0, "majflt": 0}
    out = []
    try:
        for b in budgets:
            tag = srv.tag()
            d = os.path.join(A.tmp, label + "_" + hp + "_" + tag)
            options = args + ["--max-espansioni", str(b), "--uscita", d]
            if previous:
                srv.send("continua", tag, previous, d + ".so", d + ".se", *options)
            else:
                srv.send("sessione" if len(budgets) > 1 else "lavoro", tag, d + ".so", d + ".se", *options)
            started = srv.wait(tag, ("avviato",))
            r = srv.wait(tag, ("sospeso", "fine", "rifiutato"))
            if r[0] == "rifiutato" or r[2] not in ("0", "4"):
                raise RuntimeError("invalid result: %s" % r)
            parent = own_stat(int(started[2])) if r[0] == "sospeso" else {}
            kv = dict(l.rstrip().split(" ", 1) for l in open(os.path.join(d, "statistiche.txt")))
            row = dict(solver=label, hp=hp, position=name, repeat=repeat, kind=kind, budget=b, table_budget=n,
                       result=r[0], code=int(r[2]), cpu=float(r[3]) + float(r[4]), sys=float(r[4]), wall=float(r[6]),
                       faults=int(r[7]), fork=float(r[9]), expansions=int(kv["espansioni"]),
                       table=int(kv["memoria_tabella_residente"]), archive=int(kv["memoria_archivio_allocata"]))
            if parent:
                row.update(parent_cpu=parent["cpu"] - parent0["cpu"], parent_faults=parent["minflt"] - parent0["minflt"],
                           anon_kib=int(r[10]), path=int(r[12]), closure=int(r[13]))
                row["reporter_cpu_est"] = max(0, row["cpu"] - row["parent_cpu"])
                if len(r) >= 20:
                    row.update(reporter_fork_us=int(r[15]), reporter_cpu=int(r[16]) / 1e6,
                               reporter_faults=int(r[17]), parent_table_bytes=int(r[18]), parent_archive_bytes=int(r[19]))
                if len(r) >= 23:
                    row.update(parent_scratch_bytes=int(r[20]), parent_scratch_freed=int(r[21]), parent_private_kib=int(r[22]))
                if len(r) >= 24:
                    row["stack_virtual_advised"] = int(r[23])
                parent0 = parent
            result_files = snapshot(d)
            row["output_hash"] = hashlib.sha256(json.dumps(result_files, sort_keys=True).encode()).hexdigest()
            if len(budgets) > 1:
                twin = srv.tag()
                f = d + "_fresh"
                srv.send("lavoro", twin, f + ".so", f + ".se", *(args + ["--max-espansioni", str(b), "--uscita", f]))
                rr = srv.wait(twin, ("fine",))
                if rr[2] != r[2] or result_files != snapshot(f):
                    raise AssertionError("continuation differs: %s %s %s B=%d" % (label, hp, name, b))
                row.update(fresh_cpu=float(rr[3]) + float(rr[4]), fresh_sys=float(rr[4]), fresh_faults=int(rr[7]))
                shutil.rmtree(f)
            out.append(row)
            shutil.rmtree(d)
            previous = tag if r[0] == "sospeso" else None
            if not previous:
                break
    finally:
        if previous:
            srv.send("abbandona", previous)
            srv.wait(previous, ("chiusa",))
    return out


def main():
    os.makedirs(A.tmp, exist_ok=True)
    positions = []
    for l in open(os.path.join(A.root, "solver/tests/lab1_insieme.txt")):
        t = l.split()
        if t and t[0] in ("A00W", "A02B", "M00W", "M02B", "V04W", "V16B"):
            positions.append(tuple(t[:3]))
    servers = {}
    trials = []
    for spec in A.solver:
        label, exe = spec.split("=", 1)
        for hp in ("auto", "0"):
            srv = servers[label, hp] = Server(exe, hp, label)
            for repeat in range(A.ripetizioni):
                for pos in positions:
                    for kind, budgets, n in (("small", [1000000], 1000000), ("wide4", [1000000], 4000000),
                                             ("wide16", [1000000], 16000000), ("fresh4", [4000000], 4000000),
                                             ("chain", [1000000, 2000000, 4000000], 4000000),
                                             ("dense", [100000, 200000, 400000, 600000, 800000, 1000000, 2000000, 4000000], 4000000)):
                        trials.append((srv, label, hp, pos, budgets, n, repeat, kind))
    random.Random(20261114).shuffle(trials)
    rows = []
    try:
        with cf.ThreadPoolExecutor(max_workers=max(1, A.processi // 2)) as pool:
            for r in pool.map(lambda t: one(*t), trials):
                rows.extend(r)
                with open(A.out, "w") as f:
                    json.dump(rows, f)
    finally:
        for srv in servers.values():
            srv.close()
    by_job = {}
    for r in rows:
        key = tuple(r[k] for k in ("hp", "position", "repeat", "kind", "budget", "table_budget"))
        old = by_job.setdefault(key, r["output_hash"])
        if old != r["output_hash"]:
            raise AssertionError("different output across executables/environments: %s" % (key,))
    print("banco_sessioni:", len(rows), "tentativi, tutti i continuati uguali ai riferimenti")
    print("confronto dei risultati fra eseguibili/ambienti: OK")


if __name__ == "__main__":
    main()
