"""Tests of the per-job worker changes (docs/worklog/WORKER_PER_JOB_COST.md).

1. Table sized from the budget (--mib-tabella-max M): configurazione.txt shows
   the size given by the rule (re-implemented here from the constants that the
   file declares) for many budgets and caps, and the option is refused together
   with --mib-tabella or --voci-tabella, or with M = 0.
2. A smaller table gives the same job as a larger one when it never loses an
   entry: for every job run with the sized table and with a 1 GiB table, if the
   sized run replaced no entry and no insertion failed (statistiche.txt), every
   output file is byte for byte the one of the large table (certificate,
   children certificates, figli.txt, esito.txt) and statistiche.txt differs only
   in the table size, times and memory. Every certificate of both runs goes to
   `dama_verify cert`, whether or not the runs coincide.
3. `dama_solver servizio` (the executable hash is computed once by the server)
   gives the same files as `dama_solver risolvi` on the same jobs, including the
   `eseguibile` line of configurazione.txt and the `generatore` line of every
   certificate.
4. The table reused from one job to the next by the server (pool, generation
   tag instead of zeroing) gives the same files as a fresh table: about 70 jobs
   one at a time in random order, tables of 16-64 MiB, the generation wraps.

Positions without database (endgames of benchmark_posizioni.txt and random
positions of the realistic list); with DAMA_EGDB_DIR also the kingsrow2 jobs.
"""

import os
import random
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Report, Workdir, parse_args, run, scale, verify_cmd  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
A = parse_args()
R = Report("lavoratore")


def kv(path):
    out = {}
    try:
        with open(path) as f:
            for line in f:
                k, _, v = line.rstrip("\n").partition(" ")
                out[k] = v
    except OSError:
        pass
    return out


def files(d):
    out = {}
    for base, _, names in os.walk(d):
        for n in names:
            p = os.path.join(base, n)
            with open(p, "rb") as f:
                out[os.path.relpath(p, d)] = f.read()
    return out


def stats_core(b, also=()):
    keep = []
    for line in b.decode().splitlines():
        k = line.split(" ", 1)[0]
        if k.startswith(("tempo_", "memoria_")) or k in ("impronta", "database_indice_byte") or k in also:
            continue
        keep.append(line)
    return keep


def config_core(b, also=()):
    return [l for l in b.decode().splitlines()
            if l.split(" ", 1)[0] not in ("data", "riga_di_comando", "impronta") + tuple(also)]


def compare(a, b, stats_also=(), config_also=(), skip=("stdout", "stderr")):
    """Names of the files that differ between two job folders (after the allowed differences)."""
    fa, fb = files(a), files(b)
    diff = []
    for n in sorted(set(fa) | set(fb)):
        if n in skip:
            continue
        if n not in fa or n not in fb:
            diff.append(n + " (manca)")
            continue
        if n == "statistiche.txt":
            same = stats_core(fa[n], stats_also) == stats_core(fb[n], stats_also)
        elif n == "configurazione.txt":
            same = config_core(fa[n], config_also) == config_core(fb[n], config_also)
        else:
            same = fa[n] == fb[n]
        if not same:
            diff.append(n)
    return diff


def jobs(db):
    out = []
    for line in open(os.path.join(HERE, "benchmark_posizioni.txt")):
        t = line.split("#")[0].split()
        if not t:
            continue
        pid, fen, goal, mode, dbk, abl, budget = t
        if dbk == "kingsrow2" and not db:
            continue
        extra = ["--db", "kingsrow2", db, "--ablazione", abl] if dbk == "kingsrow2" else []
        for b in (20000, 300000):
            out.append(("%s_%d" % (pid, b), fen, goal, mode, b, extra))
    rng = random.Random(20261114)
    real = [l.split() for l in open(os.path.join(HERE, "benchmark_realistico_3.txt")) if l.strip() and not l.startswith("#")]
    for t in rng.sample(real, min(len(real), scale(6))):
        out.append((t[0] + "_r", t[1], t[2], "indizi", 50000, []))
    return out


def check_rule():
    with Workdir("lav_regola") as w:
        cases = 0
        for budget in (1, 1000, 10000, 65536, 65537, 100000, 699051, 699052, 1000000, 10000000, 100000000, 10 ** 12):
            for cap in (4096, 100, 16, 8, 1):
                out = os.path.join(w, "r%d_%d" % (budget, cap))
                rc, so, se = run([A.solver, "risolvi", "--fen", "B:WK1:B17", "--obiettivo", "B", "--modo", "certo",
                                  "--max-espansioni", str(budget), "--mib-tabella-max", str(cap), "--max-secondi", "5",
                                  "--uscita", out])
                c = kv(os.path.join(out, "configurazione.txt"))
                rule = c.get("mib_tabella_max", "").split()
                if rc not in (0, 4) or len(rule) != 7:
                    R.error("regola: budget %d max %d: rc %d %s" % (budget, cap, rc, se[:200]))
                    continue
                bpe, mn, step = int(rule[2]), int(rule[4]), int(rule[6])
                want = -(-budget * bpe // 2 ** 20)          # MiB, rounded up
                m = max(mn, -(-want // step) * step)       # multiple of step, at least the minimum
                m = min(m, cap)
                if int(rule[0]) != cap or c.get("mib_tabella") != str(m):
                    R.error("regola: budget %d max %d: mib_tabella %s, attesa %d" % (budget, cap, c.get("mib_tabella"), m))
                else:
                    cases += 1
                st = kv(os.path.join(out, "statistiche.txt"))
                # entries = M MiB / 40 B rounded up to a whole bucket of 160 B
                if st.get("tt_byte") and int(st["tt_byte"]) > m * 2 ** 20 + 160:
                    R.error("regola: tabella di %s byte oltre %d MiB" % (st["tt_byte"], m))
        R.count("casi della regola", cases)
        # time budget only: the cap
        out = os.path.join(w, "sec")
        run([A.solver, "risolvi", "--fen", "B:WK1:B17", "--obiettivo", "B", "--max-secondi", "1", "--mib-tabella-max", "64",
             "--uscita", out])
        if kv(os.path.join(out, "configurazione.txt")).get("mib_tabella") != "64":
            R.error("regola: con il solo budget in secondi la tabella deve essere il massimo")
        for bad in (["--mib-tabella", "64"], ["--voci-tabella", "1024"], []):
            m = "0" if not bad else "64"
            rc, so, se = run([A.solver, "risolvi", "--fen", "B:WK1:B17", "--obiettivo", "B", "--max-espansioni", "10",
                              "--mib-tabella-max", m] + bad + ["--uscita", os.path.join(w, "bad")])
            if rc != 2:
                R.error("--mib-tabella-max %s %s accettata (rc %d)" % (m, " ".join(bad), rc))
            else:
                R.count("combinazioni rifiutate")


def verify_dir(d, job):
    e = kv(os.path.join(d, "esito.txt"))
    cert = e.get("certificato", "").split()
    if not cert:
        return
    db = None
    if "--db" in job[5]:
        i = job[5].index("--db")
        db = (job[5][i + 1], job[5][i + 2])
    rc, so, se = run(verify_cmd(A.verify, e["esito"], job[2], job[1], os.path.join(d, cert[0]), db=db))
    if rc != 0 or not so.startswith("VALIDO"):
        R.error("%s: certificato rifiutato da dama_verify: %s" % (job[0], (so + se)[:200]))
    else:
        R.count("certificati accettati da dama_verify")


def check_small_table(js):
    with Workdir("lav_tabella") as w:
        for job in js:
            name, fen, goal, mode, budget, extra = job
            outs = {}
            for tag, opt in (("piccola", ["--mib-tabella-max", "1024"]), ("grande", ["--mib-tabella", "1024"])):
                out = os.path.join(w, name + "_" + tag)
                rc, so, se = run([A.solver, "risolvi", "--fen", fen, "--obiettivo", goal, "--modo", mode,
                                  "--max-espansioni", str(budget), "--certificati-figli"] + extra + opt + ["--uscita", out])
                if rc not in (0, 4):
                    R.error("%s %s: rc %d %s" % (name, tag, rc, se[:200]))
                outs[tag] = out
                verify_dir(out, job)
            st = kv(os.path.join(outs["piccola"], "statistiche.txt"))
            lost = sum(int(st.get(k, "0")) for k in ("tt_sostituzioni_copie", "tt_sostituzioni_terminali",
                                                       "tt_sostituzioni_aperte", "inserimenti_falliti"))
            if lost:
                R.count("lavori con sostituzioni nella tabella piccola (solo certificati controllati)")
                continue
            d = compare(outs["piccola"], outs["grande"], stats_also=("tt_capacita", "tt_byte"),
                        config_also=("mib_tabella", "mib_tabella_max"))
            if d:
                R.error("%s: tabella piccola senza sostituzioni ma file diversi: %s" % (name, ", ".join(d)))
            else:
                R.count("lavori identici con la tabella dimensionata (nessuna sostituzione)")


def check_servizio(js):
    with Workdir("lav_servizio") as w:
        groups = {}
        for job in js:
            groups.setdefault(tuple(job[5]), []).append(job)  # all instance options (--db, --ablazione)
        for inst, group in groups.items():
            srv = subprocess.Popen([A.solver, "servizio"] + list(inst), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   text=True, bufsize=1)
            if not srv.stdout.readline().startswith("pronto"):
                R.error("servizio non pronto")
                return
            pending = {}
            for job in group:
                name, fen, goal, mode, budget, extra = job
                argv = ["--fen", fen, "--obiettivo", goal, "--modo", mode, "--max-espansioni", str(budget),
                        "--certificati-figli", "--mib-tabella-max", "512"] + extra
                a, b = os.path.join(w, name + "_srv"), os.path.join(w, name + "_ris")
                srv.stdin.write("\t".join(["lavoro", name, os.path.join(w, name + ".so"), os.path.join(w, name + ".se")]
                                          + argv + ["--uscita", a]) + "\n")
                srv.stdin.flush()
                run([A.solver, "risolvi"] + argv + ["--uscita", b])
                pending[name] = (a, b)
            srv.stdin.close()
            for line in srv.stdout:
                t = line.split()
                if t and t[0] == "fine" and t[1] in pending:
                    a, b = pending.pop(t[1])
                    d = compare(a, b)
                    if d or t[2] not in ("0", "4"):
                        R.error("%s: servizio diverso da risolvi (codice %s): %s" % (t[1], t[2], ", ".join(d)))
                    else:
                        R.count("lavori uguali con servizio e risolvi")
            srv.wait()
            if pending:
                R.error("servizio: lavori senza fine: %s" % ", ".join(pending))


def check_pool(js):
    """Table reused from job to job (pool of `servizio`, generation tag): jobs one at a
    time, so that each reuses the table of the previous one, in random order, with
    tables of 16, 32 and 64 MiB and sized by the rule (all within the pool's 64 MiB),
    more jobs than the 31 generations so that the generation wraps; every job must
    give the files of a fresh `risolvi` with the same options."""
    rng = random.Random(77)
    tables = (["--mib-tabella", "16"], ["--mib-tabella", "32"], ["--mib-tabella", "64"], ["--mib-tabella-max", "64"])
    seq = [(job, rng.choice(tables)) for job in js for _ in range(2)]
    while len(seq) < 70:
        seq.append((rng.choice(js), rng.choice(tables)))
    rng.shuffle(seq)
    ref = {}
    with Workdir("lav_pool") as w:
        groups = {}
        for job, opt in seq:
            groups.setdefault(tuple(job[5]), []).append((job, opt))
        reused = 0
        for inst, group in groups.items():
            env = dict(os.environ, DAMA_SOLVER_SERVIZIO_TABELLE_MIB="64")
            srv = subprocess.Popen([A.solver, "servizio"] + list(inst), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   text=True, bufsize=1, env=env)
            if not srv.stdout.readline().startswith("pronto"):
                R.error("servizio non pronto")
                return
            for n, (job, opt) in enumerate(group):
                name, fen, goal, mode, budget, extra = job
                argv = ["--fen", fen, "--obiettivo", goal, "--modo", mode, "--max-espansioni", str(budget),
                        "--certificati-figli"] + extra + opt
                key = (name, tuple(opt))
                if key not in ref:
                    ref[key] = os.path.join(w, "ref%d" % len(ref))
                    run([A.solver, "risolvi"] + argv + ["--uscita", ref[key]])
                out = os.path.join(w, "p%d" % n)
                tag = "t%d" % n
                srv.stdin.write("\t".join(["lavoro", tag, os.path.join(w, tag + ".so"), os.path.join(w, tag + ".se")]
                                          + argv + ["--uscita", out]) + "\n")
                srv.stdin.flush()
                code = None
                for line in srv.stdout:  # one job at a time: wait for its end
                    t = line.split()
                    if t and t[0] == "fine" and t[1] == tag:
                        code = t[2]
                        break
                d = compare(out, ref[key])
                if d or code not in ("0", "4"):
                    R.error("%s %s: tabella riusata diversa da una nuova (codice %s): %s" % (name, " ".join(opt), code,
                                                                                         ", ".join(d)))
                else:
                    R.count("lavori uguali con la tabella riusata e con una nuova")
                if int(kv(os.path.join(out, "statistiche.txt")).get("memoria_tabella_condivisa", "0")) > 0:
                    reused += 1

                shutil.rmtree(out, ignore_errors=True)
            srv.stdin.close()
            srv.wait()
        R.count("lavori con la tabella del servizio", reused)
        if reused < 40:
            R.error("troppo pochi lavori hanno usato la tabella del servizio: %d" % reused)


def main():
    db = os.environ.get("DAMA_EGDB_DIR")
    js = jobs(db)
    check_rule()
    check_small_table(js)
    check_servizio(js)
    check_pool(js)
    return R.finish()


if __name__ == "__main__":
    sys.exit(main())
