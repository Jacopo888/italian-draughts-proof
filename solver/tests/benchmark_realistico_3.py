"""Realistic-regime benchmark of the solver (docs/worklog/SOLVER_OPTIMISATION_3.md).

Runs the jobs of a list (tests/benchmark_realistico_3.txt) for several variants
(executables, extra options, environment), several repetitions, with up to
--paralleli processes at the same time, each pinned to its own CPU (one per
physical core first). The order of (job, variant) pairs is shuffled with a
fixed seed per repetition, so every variant meets the same mix of neighbours.
Every NON_PERDE / PERDE is checked by `dama_verify cert` (VALIDO required);
IGNOTO / PERDE_INDIZIO runs are censored, never reported as solve times.

  python3 -I -B solver/tests/benchmark_realistico_3.py --lista L --verify V \
      --variante base=/path/dama_solver \
      --variante "mobilita=/path/dama_solver;--iniz mobilita" \
      --variante "pagine4k=/path/dama_solver;env:DAMA_SOLVER_PAGINE_GRANDI=0" \
      --paralleli 14 --ripetizioni 3 --json out.json [--gruppi A,B] [--solo id,id]

  # throughput with N simultaneous workers (all start together, same budget):
  python3 -I -B solver/tests/benchmark_realistico_3.py --lista L --verify V \
      --variante base=/path/dama_solver --carico 1,7,14,28 --json load.json

  # summary of recorded runs only (never launches the solver):
  python3 -I -B solver/tests/benchmark_realistico_3.py --riassunto out.json [--riferimento base]

List format: `<id> <fen> <goal> <mode> <db> <ablation|-> <max_espansioni>`
followed by optional `tabella=<MiB>`, `secondi=<s>` (search cap), `gruppo=<G>`.
The kingsrow2 lines need DAMA_EGDB_DIR. Outputs go under TMPDIR (removed after
each run); the JSON keeps the command, outcome, every counter of
statistiche.txt, wall and CPU time, maximum RSS, verifier line and time.
Use only on a cluster node reserved for it, never on the shared laptop.
"""

import argparse
import json
import os
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def read_list(path):
    jobs = []
    for line in open(path):
        t = line.split("#")[0].split()
        if not t:
            continue
        extra = dict(x.split("=", 1) for x in t[7:])
        jobs.append(dict(id=t[0], fen=t[1], goal=t[2], mode=t[3], db=t[4], abl=t[5], budget=t[6],
                         table=extra.get("tabella"), seconds=extra.get("secondi"),
                         group=extra.get("gruppo", "-")))
    return jobs


def parse_variant(s):
    name, rest = s.split("=", 1)
    parts = rest.split(";")
    v = dict(name=name, exe=parts[0], args=[], env={})
    for p in parts[1:]:
        p = p.strip()
        if p.startswith("env:"):
            k, val = p[4:].split("=", 1)
            v["env"][k] = val
        elif p:
            v["args"] += p.split()
    return v


def cpus_by_core():
    """Allowed CPUs, one per physical core first, then the hyperthread siblings."""
    allowed = sorted(os.sched_getaffinity(0))
    first, second, seen = [], [], set()
    for c in allowed:
        try:
            base = "/sys/devices/system/cpu/cpu%d/topology/" % c
            core = (open(base + "physical_package_id").read().strip(), open(base + "core_id").read().strip())
        except OSError:
            core = ("?", str(c))
        (second if core in seen else first).append(c)
        seen.add(core)
    return first + second


def command(variant, job, out, db):
    cmd = [variant["exe"], "risolvi"] + variant["args"] + [
        "--fen", job["fen"], "--obiettivo", job["goal"], "--modo", job["mode"],
        "--max-espansioni", job["budget"], "--uscita", out]
    if job["db"] == "kingsrow2":
        cmd += ["--db", "kingsrow2", db] + (["--ablazione", job["abl"]] if job["abl"] != "-" else [])
    if job["table"]:
        cmd += ["--mib-tabella", job["table"]]
    if job["seconds"]:
        cmd += ["--max-secondi", job["seconds"]]
    return cmd


TASKSET = shutil.which("taskset")


def pinned(cmd, cpu):
    # taskset execs the program in the same process (rusage and pid unchanged);
    # preexec_fn is avoided because it is not safe with several threads.
    if cpu is None:
        return cmd
    if not TASKSET:
        sys.exit("serve taskset per fissare i processi alle CPU")
    return [TASKSET, "-c", str(cpu)] + cmd


def run_pinned(cmd, cpu, env, log):
    """Runs cmd on one CPU; returns (exit code, wall, cpu seconds, max RSS bytes)."""
    with open(log, "wb") as f:
        t0 = time.monotonic()
        p = subprocess.Popen(pinned(cmd, cpu), stdout=f, stderr=subprocess.STDOUT, env=env)
        _, status, ru = os.wait4(p.pid, 0)
        p.returncode = os.waitstatus_to_exitcode(status)
        wall = time.monotonic() - t0
    return p.returncode, wall, ru.ru_utime + ru.ru_stime, ru.ru_maxrss * 1024


class PssMonitor(threading.Thread):
    """Peak of the summed Pss / Rss / private bytes of the given processes."""

    def __init__(self, pids):
        super().__init__(daemon=True)
        self.pids, self.stop, self.peak = pids, threading.Event(), dict(pss=0, rss=0, private=0)

    def run(self):
        while not self.stop.is_set():
            tot = dict(pss=0, rss=0, private=0)
            for pid in list(self.pids):
                try:
                    for line in open("/proc/%d/smaps_rollup" % pid):
                        k = line.split(":", 1)[0]
                        v = int(line.split()[1]) * 1024 if k in ("Pss", "Rss", "Private_Clean", "Private_Dirty") else 0
                        if k == "Pss": tot["pss"] += v
                        elif k == "Rss": tot["rss"] += v
                        elif v: tot["private"] += v
                except (OSError, ValueError, IndexError):
                    pass
            for k in tot:
                self.peak[k] = max(self.peak[k], tot[k])
            self.stop.wait(0.5)


def one_run(variant, job, rep, cpu, verify, db, tmp):
    out = tempfile.mkdtemp(prefix="real_", dir=tmp)
    env = dict(os.environ)
    env.update(variant["env"])
    cmd = command(variant, job, os.path.join(out, "u"), db)
    rc, wall, cpu_s, maxrss = run_pinned(cmd, cpu, env, os.path.join(out, "log"))
    first = open(os.path.join(out, "log"), errors="replace").readline().strip()
    row = dict(job=job["id"], group=job["group"], variant=variant["name"], repetition=rep, cpu_id=cpu,
               command=cmd, env=variant["env"], rc=rc, result=first, esito=first.split()[0] if first else "?",
               wall=wall, cpu=cpu_s, maxrss=maxrss, verify=None, stats=None)
    try:
        row["stats"] = dict(l.split() for l in open(os.path.join(out, "u", "statistiche.txt")) if len(l.split()) == 2)
    except OSError:
        pass
    if rc not in (0, 4) or row["stats"] is None:
        row["error"] = open(os.path.join(out, "log"), errors="replace").read()[-2000:]
    elif row["esito"] in ("NON_PERDE", "PERDE"):
        certs = [f for f in os.listdir(os.path.join(out, "u")) if f in ("certificato.txt", "certificato.bin")]
        vcmd = [verify, "cert", "--richiesta", row["esito"], job["goal"], job["fen"], os.path.join(out, "u", certs[0])]
        if job["db"] == "kingsrow2":
            vcmd += ["--db", "kingsrow2", db]
        vrc, vwall, vcpu, vrss = run_pinned(vcmd, cpu, os.environ, os.path.join(out, "vlog"))
        line = open(os.path.join(out, "vlog"), errors="replace").readline().strip()
        row["verify"] = dict(rc=vrc, line=line, wall=vwall, maxrss=vrss, ok=vrc == 0 and line.startswith("VALIDO"))
    shutil.rmtree(out, ignore_errors=True)
    return row


def measure(a, variants, jobs, db):
    cpus = cpus_by_core()[: a.paralleli]
    if len(cpus) < a.paralleli:
        sys.exit("solo %d CPU disponibili" % len(cpus))
    tasks = []
    for rep in range(a.ripetizioni):
        block = [(rep, j, v) for j in jobs for v in variants]
        random.Random(1000 + rep).shuffle(block)
        tasks += block
    rows, lock, it = [], threading.Lock(), iter(tasks)

    def worker(cpu):
        while True:
            with lock:
                t = next(it, None)
            if t is None:
                return
            rep, j, v = t
            r = one_run(v, j, rep, cpu, a.verify, db, a.tmp)
            with lock:
                rows.append(r)
                json.dump(dict(mode="misura", paralleli=a.paralleli, variants=[x["name"] for x in variants],
                               rows=rows), open(a.json, "w"), indent=1)
                st = r["stats"] or {}
                print(r["job"], r["variant"], rep, r["esito"], "cpu", cpu, "wall %.1f" % r["wall"],
                      "esp", st.get("espansioni"), "ver", (r["verify"] or {}).get("line", "-")[:20],
                      "ERR" if "error" in r else "", flush=True)

    ths = [threading.Thread(target=worker, args=(c,)) for c in cpus]
    for t in ths: t.start()
    for t in ths: t.join()
    return rows


def load_test(a, variants, jobs, db):
    """N simultaneous workers (job i % len(jobs)), all started together."""
    levels = [int(x) for x in a.carico.split(",")]
    allcpus = cpus_by_core()
    v = variants[0]
    result = []
    for n in levels:
        if n > len(allcpus):
            sys.exit("livello %d oltre le CPU disponibili" % n)
        procs, outs, t0 = [], [], time.monotonic()
        env = dict(os.environ); env.update(v["env"])
        for i in range(n):
            j = jobs[i % len(jobs)]
            out = tempfile.mkdtemp(prefix="load_", dir=a.tmp)
            cmd = command(v, j, os.path.join(out, "u"), db)
            f = open(os.path.join(out, "log"), "wb")
            cpu = allcpus[i]
            p = subprocess.Popen(pinned(cmd, cpu), stdout=f, stderr=subprocess.STDOUT, env=env)
            procs.append((p, f, j, out, cpu, time.monotonic()))
        mon = PssMonitor([p.pid for p, *_ in procs]); mon.start()
        rows = []
        try:
            for p, f, j, out, cpu, ts in procs:
                _, status, ru = os.wait4(p.pid, 0)
                p.returncode = os.waitstatus_to_exitcode(status)
                f.close()
                st = dict(l.split() for l in open(os.path.join(out, "u", "statistiche.txt")) if len(l.split()) == 2)
                first = open(os.path.join(out, "log")).readline().strip()
                rows.append(dict(job=j["id"], cpu_id=cpu, rc=p.returncode, result=first,
                                 cpu=ru.ru_utime + ru.ru_stime, maxrss=ru.ru_maxrss * 1024, stats=st))
                shutil.rmtree(out, ignore_errors=True)
        finally:
            mon.stop.set(); mon.join()
            for p, *_ in procs:
                if p.poll() is None: p.kill()
        makespan = time.monotonic() - t0
        exps = [int(r["stats"]["espansioni"]) for r in rows]
        rates = [int(r["stats"]["espansioni"]) / max(1, int(r["stats"]["tempo_ricerca"])) * 1e6 for r in rows]
        level = dict(workers=n, makespan=makespan, expansions=sum(exps),
                     aggregate_rate=sum(exps) / makespan, median_worker_rate=statistics.median(rates),
                     min_worker_rate=min(rates), sum_worker_rates=sum(rates),
                     peak_group_pss=mon.peak["pss"], peak_group_rss=mon.peak["rss"],
                     peak_group_private=mon.peak["private"],
                     max_worker_rss=max(r["maxrss"] for r in rows),
                     median_worker_rss=statistics.median(r["maxrss"] for r in rows), rows=rows)
        result.append(level)
        print("lavoratori %d: tempo %.1f s, aggregato %.0f esp/s, mediana per processo %.0f esp/s, "
              "PSS gruppo %.2f GiB, RSS massimo per processo %.2f GiB" % (
                  n, makespan, level["aggregate_rate"], level["median_worker_rate"],
                  level["peak_group_pss"] / 2**30, level["max_worker_rss"] / 2**30), flush=True)
        json.dump(dict(mode="carico", variant=v, levels=result), open(a.json, "w"), indent=1)
    return result


# ------------------------------------------------------------------ summary
def volatile(k):
    # as in benchmark_ab.py: times, memory and hashes that name the executable
    return k.startswith("tempo_") or k.startswith("memoria_") or k in (
        "tt_byte", "database_indice_byte", "impronta", "certificato_impronta")


def summary(path, ref):
    d = json.load(open(path))
    if d.get("mode") == "carico":
        base = d["levels"][0]
        print("lavoratori\ttempo_s\tesp_aggregate_s\tmediana_esp_s_processo\trapporto_su_%d\tPSS_gruppo_GiB\tprivato_GiB\tRSS_max_GiB" % base["workers"])
        for l in d["levels"]:
            print("%d\t%.1f\t%.0f\t%.0f\t%.3f\t%.2f\t%.2f\t%.2f" % (
                l["workers"], l["makespan"], l["aggregate_rate"], l["median_worker_rate"],
                l["median_worker_rate"] / base["median_worker_rate"], l["peak_group_pss"] / 2**30,
                l["peak_group_private"] / 2**30, l["max_worker_rss"] / 2**30))
        return 0
    rows = [r for r in d["rows"] if r["stats"] is not None]
    bad = [r for r in d["rows"] if "error" in r or (r["verify"] and not r["verify"]["ok"])]
    variants = d.get("variants") or list(dict.fromkeys(r["variant"] for r in d["rows"]))
    jobs = list(dict.fromkeys(r["job"] for r in d["rows"]))
    ref = ref or variants[0]
    med = statistics.median
    S = lambda r, k: float(r["stats"].get(k, 0))
    cols = ["job", "variante", "risolti", "esito", "espansioni", "esp_s", "riesp_per_prima",
            "sostituzioni", "sost_aperte", "ins_falliti", "chiusure", "t_chiusure_s", "t_estrazione_s",
            "t_totale_s", "tempo_soluzione_s", "rss_MiB", "verifica_s", "esp_s/rif", "contatori=rif"]
    print("\t".join(cols))
    agg = {}
    for j in jobs:
        rate_ref = None
        ref_counters = None
        for v in [ref] + [x for x in variants if x != ref]:
            rr = [r for r in rows if r["job"] == j and r["variant"] == v]
            if not rr:
                continue
            solved = [r for r in rr if r["esito"] in ("NON_PERDE", "PERDE")]
            rate = med(S(r, "espansioni") / max(1, S(r, "tempo_ricerca")) * 1e6 for r in rr)
            counters = [{k: x for k, x in r["stats"].items() if not volatile(k)} for r in rr]
            if v == ref:
                rate_ref = rate
                ref_counters = counters[0]
            same = "-" if ref_counters is None else ("si" if all(c == ref_counters for c in counters) else "no")
            repl = med(S(r, "tt_sostituzioni_copie") + S(r, "tt_sostituzioni_terminali") + S(r, "tt_sostituzioni_aperte") for r in rr)
            tts = med(S(r, "tempo_totale") / 1e6 for r in solved) if len(solved) == len(rr) else None
            line = [j, v, "%d/%d" % (len(solved), len(rr)), "/".join(sorted(set(r["esito"] + ("" if r["esito"] != "IGNOTO" else ":" + (r["result"].split() + ["", ""])[1]) for r in rr))),
                    "%d" % med(S(r, "espansioni") for r in rr), "%.0f" % rate,
                    "%.3f" % med(S(r, "riespansioni") / max(1, S(r, "prime_espansioni")) for r in rr),
                    "%d" % repl, "%d" % med(S(r, "tt_sostituzioni_aperte") for r in rr),
                    "%d" % med(S(r, "inserimenti_falliti") for r in rr), "%d" % med(S(r, "chiusure") for r in rr),
                    "%.2f" % med(S(r, "tempo_chiusure") / 1e6 for r in rr),
                    "%.2f" % med(S(r, "tempo_estrazione") / 1e6 for r in rr),
                    "%.2f" % med(S(r, "tempo_totale") / 1e6 for r in rr),
                    "%.2f" % tts if tts is not None else "censurato",
                    "%.0f" % (med(S(r, "memoria_picco_rss") for r in rr) / 2**20),
                    "%.2f" % med(r["verify"]["wall"] for r in solved) if solved else "-",
                    "%.3f" % (rate / rate_ref) if rate_ref else "-", same]
            print("\t".join(line))
            g = rr[0]["group"]
            a = agg.setdefault((g, v), dict(ratios=[], solved=0, runs=0, jobs=0, all_solved=0, tts=0.0))
            a["runs"] += len(rr); a["solved"] += len(solved); a["jobs"] += 1
            if rate_ref:
                a["ratios"].append(rate / rate_ref)
            if tts is not None:
                a["all_solved"] += 1
    print()
    print("gruppo\tvariante\tlavori\trisolti_corse\tlavori_sempre_risolti\tmedia_geometrica_esp_s/rif")
    for (g, v), a in sorted(agg.items()):
        gm = statistics.geometric_mean(a["ratios"]) if a["ratios"] else float("nan")
        print("%s\t%s\t%d\t%d/%d\t%d\t%.3f" % (g, v, a["jobs"], a["solved"], a["runs"], a["all_solved"], gm))
    # time-to-solve on the jobs solved in every run by both the reference and the variant
    print()
    print("gruppo\tvariante\tlavori_risolti_da_entrambi\ttempo_rif_s\ttempo_variante_s\trapporto\tsolo_rif\tsolo_variante")
    for v in variants:
        if v == ref:
            continue
        for g in sorted(set(r["group"] for r in rows)):
            tr = tv = 0.0
            both = only_r = only_v = 0
            for j in jobs:
                rr = [r for r in rows if r["job"] == j and r["group"] == g and r["variant"] == ref]
                vv = [r for r in rows if r["job"] == j and r["group"] == g and r["variant"] == v]
                if not rr or not vv:
                    continue
                sr = all(r["esito"] in ("NON_PERDE", "PERDE") for r in rr)
                sv = all(r["esito"] in ("NON_PERDE", "PERDE") for r in vv)
                if sr and sv:
                    both += 1
                    tr += med(S(r, "tempo_totale") / 1e6 for r in rr)
                    tv += med(S(r, "tempo_totale") / 1e6 for r in vv)
                elif sr:
                    only_r += 1
                elif sv:
                    only_v += 1
            print("%s\t%s\t%d\t%.2f\t%.2f\t%s\t%d\t%d" % (g, v, both, tr, tv, "%.3f" % (tr / tv) if tv else "-", only_r, only_v))
    details(rows, variants, jobs, ref)
    if bad:
        print("\nERRORI: %d esecuzioni con errore o certificato non VALIDO" % len(bad))
        for r in bad[:10]:
            print(r["job"], r["variant"], r.get("error", "")[:300], r["verify"])
        return 1
    return 0


def details(rows, variants, jobs, ref):
    """Tables of docs/worklog/SOLVER_OPTIMISATION_3.md: variants with counters
    identical to the reference (pure speed) compared on search time of the jobs
    where the reference searches >= 5 s; outcome per job; group medians."""
    med = statistics.median
    S = lambda r, k: float(r["stats"].get(k, 0))
    get = lambda j, v: [r for r in rows if r["job"] == j and r["variant"] == v]
    print("\nvariante_pura\tgruppo\tlavori\tmedia_geom_rif/var\tsomma_ricerca_rif_s\tsomma_ricerca_var_s\trapporto\tmin\tmax")
    for v in variants:
        if v == ref:
            continue
        pure = all(get(j, v) and get(j, ref) and all(
            {k: x for k, x in r["stats"].items() if not volatile(k)} ==
            {k: x for k, x in get(j, ref)[0]["stats"].items() if not volatile(k)} for r in get(j, v)) for j in jobs)
        if not pure:
            continue
        by = {}
        for j in jobs:
            tb = med(S(r, "tempo_ricerca") for r in get(j, ref)) / 1e6
            tv = med(S(r, "tempo_ricerca") for r in get(j, v)) / 1e6
            if tb >= 5:
                by.setdefault(get(j, ref)[0]["group"], []).append((tb / tv, tb, tv))
        for g, xs in sorted(by.items()):
            print("%s\t%s\t%d\t%.3f\t%.1f\t%.1f\t%.3f\t%.3f\t%.3f" % (
                v, g, len(xs), statistics.geometric_mean([x[0] for x in xs]), sum(x[1] for x in xs),
                sum(x[2] for x in xs), sum(x[1] for x in xs) / sum(x[2] for x in xs),
                min(x[0] for x in xs), max(x[0] for x in xs)))
    print("\nlavoro\t" + "\t".join(variants) + "\t[esito espansioni tempo_totale, mediane]")
    for j in jobs:
        cells = [j]
        for v in variants:
            x = get(j, v)
            if not x:
                cells.append("-")
                continue
            es = "/".join(sorted(set(r["esito"] + ("" if r["esito"] != "IGNOTO" else ":" + r["result"].split()[1]) for r in x)))
            cells.append("%s %.3gM %.1fs" % (es, med(S(r, "espansioni") for r in x) / 1e6, med(S(r, "tempo_totale") for r in x) / 1e6))
        print("\t".join(cells))
    print("\ngruppo\tvariante\triesp_per_prima\tsost_per_esp\tfalliti_per_esp\tquota_chiusure\tesp_s\trss_MiB\t[mediane fra lavori delle mediane per lavoro]")
    for g in sorted(set(r["group"] for r in rows)):
        for v in variants:
            js = [j for j in jobs if get(j, v) and get(j, v)[0]["group"] == g]
            if not js:
                continue
            m = lambda f: med(med(f(r) for r in get(j, v)) for j in js)
            print("%s\t%s\t%.3f\t%.3f\t%.4f\t%.3f\t%.0f\t%.0f" % (
                g, v, m(lambda r: S(r, "riespansioni") / max(1, S(r, "prime_espansioni"))),
                m(lambda r: (S(r, "tt_sostituzioni_copie") + S(r, "tt_sostituzioni_terminali") + S(r, "tt_sostituzioni_aperte")) / max(1, S(r, "espansioni"))),
                m(lambda r: S(r, "inserimenti_falliti") / max(1, S(r, "espansioni"))),
                m(lambda r: S(r, "tempo_chiusure") / max(1, S(r, "tempo_totale"))),
                m(lambda r: S(r, "espansioni") / max(1, S(r, "tempo_ricerca")) * 1e6),
                m(lambda r: S(r, "memoria_picco_rss") / 2**20)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lista", default=os.path.join(HERE, "benchmark_realistico_3.txt"))
    ap.add_argument("--variante", action="append", default=[])
    ap.add_argument("--verify")
    ap.add_argument("--paralleli", type=int, default=1)
    ap.add_argument("--ripetizioni", type=int, default=1)
    ap.add_argument("--json")
    ap.add_argument("--gruppi", default="")
    ap.add_argument("--solo", default="")
    ap.add_argument("--carico", default="")
    ap.add_argument("--riassunto")
    ap.add_argument("--riferimento", default="")
    ap.add_argument("--tmp", default=tempfile.gettempdir())
    a = ap.parse_args()
    if a.riassunto:
        return summary(a.riassunto, a.riferimento)
    if not a.variante or not a.json or not a.verify:
        ap.error("servono --variante, --json, --verify")
    variants = [parse_variant(s) for s in a.variante]
    jobs = read_list(a.lista)
    if a.gruppi:
        jobs = [j for j in jobs if j["group"] in a.gruppi.split(",")]
    if a.solo:
        jobs = [j for j in jobs if j["id"] in a.solo.split(",")]
    db = os.environ.get("DAMA_EGDB_DIR")
    if any(j["db"] == "kingsrow2" for j in jobs) and not db:
        sys.exit("serve DAMA_EGDB_DIR")
    if a.carico:
        load_test(a, variants, jobs, db)
        return 0
    rows = measure(a, variants, jobs, db)
    bad = [r for r in rows if "error" in r or (r["verify"] and not r["verify"]["ok"])]
    print("esecuzioni %d, errori %d" % (len(rows), len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
