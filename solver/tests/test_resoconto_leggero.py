"""Light reports of unsolved attempts (docs/worklog/ENGINE_DIAGNOSIS.md, `--resoconto`).

A job whose search budget ends can report in three ways:
  completo  final closure, children certificates, every file (as always);
  leggero   only its numbers, written at the stop point without touching the search;
  finale    as completo; a `sessione` then ends instead of pausing.

Properties checked, file by file (every output file; statistiche.txt without times and
memory; configurazione.txt without date and command line):

  P1  a `sessione` with `--resoconto leggero`, paused at B1 and continued (leggero) to
      B2, ..., B(k-1): at every pause its folder is the folder of a job run from the
      start with that budget and `--resoconto leggero`;
  P2  continued to Bk with `--resoconto finale` it ends (`fine`, never `sospeso`) and its
      folder is the folder of a job run from the start with Bk and `--resoconto finale`;
  P3  that folder is also, but for the line `resoconto finale` of configurazione.txt, the
      folder of the plain job (no `--resoconto`) with Bk: the light pauses and the option
      never change the search, the closure, the extraction or the certificates;
  P4  a chain that ends before a budget (solved, or another interruption) gives the job
      run from the start with the same options;
  P5  a light session continued without `--resoconto` (the old protocol) pauses as before
      (a process is forked to end the attempt) with the files of the plain job.

  P6  archives (`--archivio-scrivi`, `--archivio-leggi`: what a job proved, written at its
      end and loaded by another job before its search): the file written by the last job
      of a chain with light pauses is byte for byte the file of the job run from the start
      and of the plain job; a job that loads the file of another job is still continued
      as it is run from the start, and its certificates (which contain loaded records) are
      accepted by dama_verify.

Sets: abstract cyclic graphs (tiny budgets, tiny tables, pauses inside closures and with
pending conditional results), real positions without database, with DAMA_EGDB_DIR the
2-8 database under ablation, with DAMA_CONTINUA_ELENCO and DAMA_CONTINUA_DB real jobs with
the recommended options (cluster).  Every certificate goes to dama_verify.  Then the
protocol: abandon, EOF, faults of a paused light session, a light job outside the server.
"""

import os
import random
import shutil
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Report, Workdir, parse_args, run, scale, verify_many  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
A = parse_args(lambda ap: ap.add_argument("--seme", type=int, default=20261115))
R = Report("resoconto_leggero")
P = int(os.environ.get("DAMA_SOLVER_PROCESSI", "2"))
LOCK = threading.Lock()

import generatore  # noqa: E402  (ref/, path set by parse_args)

RECOMMENDED = ["--lab-mobilita", "entrambi", "--lab-valutazione", "quiete", "--lab-val-a", "32", "--lab-val-b", "4",
               "--epsilon", "1/4"]
VER = []
CERTS = None


def count(k, n=1):
    with LOCK:
        R.count(k, n)


def error(m):
    with LOCK:
        R.error(m)


# ---------------------------------------------------------------- file comparison
def files(d):
    out = {}
    for base, _, names in os.walk(d):
        for n in names:
            p = os.path.join(base, n)
            with open(p, "rb") as f:
                out[os.path.relpath(p, d)] = f.read()
    return out


def stats_core(b):
    return [l for l in b.decode().splitlines()
            if not l.split(" ", 1)[0].startswith(("tempo_", "memoria_"))
            and l.split(" ", 1)[0] not in ("impronta", "database_indice_byte")]


def config_core(b, senza=()):
    return [l for l in b.decode().splitlines()
            if l.split(" ", 1)[0] not in ("data", "riga_di_comando", "impronta") + tuple(senza)]


def compare(a, b, senza_config=()):
    fa, fb = files(a), files(b)
    diff = []
    for n in sorted(set(fa) | set(fb)):
        if n in ("stdout", "stderr"):
            continue
        if n not in fa or n not in fb:
            diff.append(n + " (manca)")
        elif n == "statistiche.txt":
            if stats_core(fa[n]) != stats_core(fb[n]):
                diff.append(n)
        elif n == "configurazione.txt":
            if config_core(fa[n], senza_config) != config_core(fb[n], senza_config):
                diff.append(n)
        elif fa[n] != fb[n]:
            diff.append(n)
    return diff


def kv(path):
    out = {}
    try:
        for line in open(path):
            k, _, v = line.rstrip("\n").partition(" ")
            out[k] = v
    except OSError:
        pass
    return out


# ---------------------------------------------------------------- server
class Server:
    """`dama_solver servizio`; one request at a time (the callers run several servers)."""

    def __init__(self, inst, env=None):
        e = dict(os.environ)
        if env:
            e.update(env)
        self.inst = list(inst)
        self.p = subprocess.Popen([A.solver, "servizio"] + self.inst, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  env=e, text=True, bufsize=1)
        line = self.p.stdout.readline()
        if not line.startswith("pronto"):
            raise RuntimeError("servizio non pronto: %r" % line)
        self.n = 0

    def send(self, *fields):
        f = [str(x) for x in fields]
        if f[0] in ("lavoro", "sessione"):
            f = f[:4] + self.inst + f[4:]
        elif f[0] == "continua":
            f = f[:5] + self.inst + f[5:]
        self.p.stdin.write("\t".join(f) + "\n")
        self.p.stdin.flush()

    def tag(self, prefix="t"):
        self.n += 1
        return "%s%d" % (prefix, self.n)

    def wait(self, words, tag):
        """The next line `<word> <tag> ...` with word in words (other lines are skipped)."""
        while True:
            line = self.p.stdout.readline()
            if not line:
                return None
            t = line.split()
            if len(t) >= 2 and t[0] in words and t[1] == tag:
                return t

    def close(self):
        try:
            self.p.stdin.close()
        except OSError:
            pass
        try:
            self.p.wait(timeout=60)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait()


def alive(pid):
    try:
        with open("/proc/%d/stat" % pid) as f:
            return f.read().split()[2] != "Z"
    except OSError:
        return False


# ---------------------------------------------------------------- chains
class Chain:
    __slots__ = ("name", "args", "budgets", "bt", "verify", "misto", "archivio")


def new_chain(name, args, bud, bt, verify, misto=False, archivio=False):
    c = Chain()
    c.name, c.args, c.budgets, c.bt, c.verify, c.misto, c.archivio = name, args, bud, bt, verify, misto, archivio
    return c


def job_args(c, budget, out, resoconto, scrivi=True):
    a = c.args + ["--max-espansioni", str(budget), "--espansioni-tabella", str(c.bt), "--uscita", out]
    if c.archivio and resoconto != "leggero" and scrivi:
        # as the manager does: every job that reports in full writes what it proved
        a += ["--archivio-scrivi", os.path.join(out, "archivio.bin")]
    return a + (["--resoconto", resoconto] if resoconto else [])


def keep_certificates(c, folder, label):
    e = kv(os.path.join(folder, "esito.txt"))
    cert = e.get("certificato", "").split()
    if cert and c.verify is not None:
        keep = os.path.join(CERTS, "%s_%s_%s" % (c.name, label, cert[0]))
        shutil.copy(os.path.join(folder, cert[0]), keep)
        with LOCK:
            VER.append((e["esito"],) + c.verify(keep))


def run_chain(S, F, w, c):
    """One chain on server S; the jobs run from the start on server F."""
    k = len(c.budgets)
    session = None
    for i, b in enumerate(c.budgets):
        last = i == k - 1
        # a `misto` chain continues its last step without --resoconto (P5)
        res = (None if c.misto else "finale") if last else "leggero"
        out = os.path.join(w, "%s_s%d" % (c.name, i))
        t = S.tag()
        if session is None:
            S.send("sessione", t, out + ".so", out + ".se", *job_args(c, b, out, res))
        else:
            S.send("continua", t, session, out + ".so", out + ".se", *job_args(c, b, out, res))
        r = S.wait(("sospeso", "fine", "rifiutato"), t)
        if r is None or r[0] == "rifiutato":
            error("%s B=%d: %s" % (c.name, b, r))
            return
        fresh = os.path.join(w, "%s_f%d" % (c.name, i))
        ft = F.tag()
        F.send("lavoro", ft, fresh + ".so", fresh + ".se", *job_args(c, b, fresh, res))
        fr = F.wait(("fine",), ft)
        if fr is None or fr[2] not in ("0", "4") or r[2] not in ("0", "4"):
            error("%s B=%d: codici %s / %s" % (c.name, b, r[2], fr and fr[2]))
            return
        d = compare(out, fresh)
        if d:
            error("%s B=%d (%s %s dopo %d continuazioni): diverso dal lavoro da capo: %s" % (
                c.name, b, r[0], res, i, ", ".join(d)))
        else:
            count("tentativi uguali al lavoro da capo")
            if i > 0:
                count("continuazioni uguali al lavoro da capo")
        e = kv(os.path.join(out, "esito.txt"))
        ended = r[0] == "fine"
        if r[0] == "sospeso" and res == "leggero":
            count("pause leggere")
            mem, esp, path, clos, pend = (int(x) for x in r[10:15])
            if esp != b:
                error("%s: pausa a %d espansioni invece di %d" % (c.name, esp, b))
            if clos:
                count("pause leggere dentro una chiusura")
            if pend:
                count("pause leggere con risultati condizionali pendenti")
            if path >= 10:
                count("pause leggere a profondita' >= 10")
            names = sorted(n for n in files(out) if n not in ("stdout", "stderr"))
            want = ["configurazione.txt", "esito.txt", "figli.txt", "statistiche.txt"]
            if "--diagnosi" in c.args:
                want = sorted(want + ["diagnosi.txt"])
            if names != want or e.get("esito") != "IGNOTO" or e.get("motivo") != "budget_espansioni":
                error("%s B=%d: un tentativo leggero ha scritto %s, esito %s %s" % (
                    c.name, b, names, e.get("esito"), e.get("motivo")))
            st = kv(os.path.join(out, "statistiche.txt"))
            if int(st.get("espansioni", -1)) != b or int(st.get("figli_certificati", -1)) != 0:
                error("%s B=%d: statistiche di un tentativo leggero: espansioni %s" % (c.name, b, st.get("espansioni")))
        elif r[0] == "sospeso" and last and res == "finale":
            error("%s: l'ultimo tentativo (finale) si e' sospeso" % c.name)
        elif r[0] == "sospeso" and last:
            count("continuazioni senza --resoconto dopo pause leggere, uguali al lavoro normale (P5)")
        if last or ended:
            keep_certificates(c, out, "s%d" % i)
            if os.path.isdir(os.path.join(out, "figli")):
                for name in os.listdir(os.path.join(out, "figli")):
                    count("certificati dei figli nell'ultimo tentativo")
            if c.archivio and res != "leggero":
                if os.path.exists(os.path.join(out, "archivio.bin")) and not d:
                    count("archivi scritti uguali a quelli del lavoro da capo (P6)")
                else:
                    error("%s B=%d: archivio.bin assente o diverso" % (c.name, b))
            if "--archivio-leggi" in c.args and e.get("esito") in ("NON_PERDE", "PERDE"):
                count("certificati di lavori che hanno caricato un archivio (P6)")
            if res == "finale" or (ended and res == "leggero"):
                # P3: but for the line of the option, the plain job with this budget
                plain = os.path.join(w, "%s_p%d" % (c.name, i))
                pt = F.tag()
                # (a light job that ends before its budget has not been asked for an archive)
                F.send("lavoro", pt, plain + ".so", plain + ".se", *job_args(c, b, plain, None, scrivi=res != "leggero"))
                pr = F.wait(("fine",), pt)
                d = compare(out, plain, senza_config=("resoconto",))
                if pr is None or d:
                    error("%s B=%d: diverso dal lavoro senza --resoconto: %s" % (c.name, b, ", ".join(d)))
                else:
                    count("ultimi tentativi uguali al lavoro senza --resoconto (P3)")
                    if i > 0:
                        count("catene con pause leggere uguali al lavoro senza --resoconto (P3)")
            if ended and i > 0 and e.get("esito") in ("NON_PERDE", "PERDE"):
                count("catene risolte dopo una continuazione")
            if ended and not last:
                count("catene finite prima dell'ultimo budget (P4)")
        if os.environ.get("DAMA_SOLVER_TIENI") != "1":
            for d_ in (out, fresh, os.path.join(w, "%s_p%d" % (c.name, i))):
                shutil.rmtree(d_, ignore_errors=True)
        if ended:
            return
        session = t
    if session is not None:   # a `misto` chain still paused
        S.send("abbandona", session)
        S.wait(("chiusa",), session)


def run_chains(w, inst, chains, env=None):
    """P pairs of servers, each taking chains from a common list."""
    todo = list(chains)

    def worker():
        S, F = Server(inst, env=env), Server(inst, env=env)
        try:
            while True:
                with LOCK:
                    if not todo:
                        return
                    c = todo.pop(0)
                try:
                    run_chain(S, F, w, c)
                except Exception as x:  # noqa: BLE001  (reported, the other chains go on)
                    error("%s: %r" % (c.name, x))
                    S.close(), F.close()
                    S, F = Server(inst, env=env), Server(inst, env=env)
        finally:
            S.close()
            F.close()

    ths = [threading.Thread(target=worker) for _ in range(max(1, min(P, len(todo))))]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    if os.environ.get("DAMA_SOLVER_TIENI") != "1":
        for name in os.listdir(w):
            p = os.path.join(w, name)
            shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.remove(p)


def budgets(rng, lo, hi, kmax):
    b = [rng.randint(lo, hi)]
    for _ in range(rng.randint(1, kmax)):
        b.append(b[-1] + rng.randint(1, max(1, b[-1] * 2)))
    return b


# ---------------------------------------------------------------- the sets
GRAPH_VARIANTS = [
    [],
    ["--guardia", "1", "--espansioni-forzate", "1"],
    ["--guardia", "1", "--espansioni-forzate", "64"],   # long closures: pauses inside them
    ["--guardia", "2", "--espansioni-forzate", "16", "--valutazione", "differita"],
    ["--guardia", "3", "--espansioni-forzate", "4", "--valutazione", "differita"],
    ["--epsilon", "1/4", "--guardia", "10"],
    ["--test-iniz-casuale", "{seed}", "--guardia", "2"],
    ["--tca", "no", "--guardia", "5"],
    ["--diagnosi", "si"],
    ["--profondita-dati", "2"],
]


def graphs(wd):
    rng = random.Random(A.seme)
    by_graph = {}
    n = scale(60)
    total = 0
    for gi in range(n):
        g = generatore.grafo_casuale(rng, n=rng.randint(13, 200))
        gpath = os.path.join(wd, "g%03d.txt" % gi)
        with open(gpath, "w") as f:
            f.write(g.testo())
        nodes = [l.split()[1] for l in g.testo().splitlines() if l.startswith("nodo ")]
        for k in range(4):
            root = rng.choice(nodes)
            goal = rng.choice("WB")
            mode = rng.choice(("indizi", "certo"))
            var = [v.replace("{seed}", str(gi * 10 + k)) for v in GRAPH_VARIANTS[(gi + k) % len(GRAPH_VARIANTS)]]
            table = rng.choice((["--voci-tabella", "8"], ["--voci-tabella", "64"], ["--voci-tabella", "4096"]))
            args = ["--radice", root, "--obiettivo", goal, "--modo", mode, "--certificati-figli"] + table + var
            if rng.random() < 0.2:
                args.append("--certifica-perde")
            bud = budgets(rng, 1, 40, 3)
            by_graph.setdefault(gpath, []).append(new_chain(
                "g%03d_%d" % (gi, k), args, bud, bud[-1] * rng.choice((1, 3)),
                lambda cert, gp=gpath, r=root, x=goal: (x, r, cert, gp, None, None), misto=rng.random() < 0.15))
            total += 1
    with Workdir("legg_grafi_run") as w:
        for gpath, cs in by_graph.items():
            run_chains(w, ["--grafo", gpath], cs)
    count("catene sui grafi astratti", total)


def archives(wd):
    """P6: a job writes what it proved, other jobs of the same graph load it."""
    rng = random.Random(A.seme + 7)
    by_graph = {}
    total = 0
    for gi in range(scale(30)):
        g = generatore.grafo_casuale(rng, n=rng.randint(20, 200), p_db=0.3 if gi % 2 else 0.0, p_bugia=0.0)
        gpath = os.path.join(wd, "a%03d.txt" % gi)
        with open(gpath, "w") as f:
            f.write(g.testo())
        nodes = [l.split()[1] for l in g.testo().splitlines() if l.startswith("nodo ")]
        goal = rng.choice("WB")
        mode = rng.choice(("indizi", "certo"))
        # the donors: two jobs on other roots, with a small budget, solved or not
        dono = []
        for k in range(2):
            out = os.path.join(wd, "a%03d_dono%d" % (gi, k))
            f = out + ".arch"
            rc, _, err = run([A.solver, "risolvi", "--grafo", gpath, "--radice", rng.choice(nodes), "--obiettivo", goal,
                              "--modo", mode, "--voci-tabella", "4096", "--max-espansioni", str(rng.randint(5, 60)),
                              "--archivio-scrivi", f, "--uscita", out])
            if rc not in (0, 4) or not os.path.exists(f):
                error("archivi: il donatore %d del grafo %d non ha scritto il file (rc %d): %s" % (k, gi, rc, err[-200:]))
                continue
            dono.append(f)
            shutil.rmtree(out, ignore_errors=True)
        for k in range(6):
            root = rng.choice(nodes)
            table = rng.choice((["--voci-tabella", "64"], ["--voci-tabella", "4096"]))
            args = ["--radice", root, "--obiettivo", goal, "--modo", mode, "--certificati-figli"] + table
            if dono and k > 0:
                args += ["--archivio-leggi", ",".join(dono[:1 + k % 2])]
            # tiny steps, so that most chains reach their last (full) job
            bud = [rng.randint(1, 2)]
            for _ in range(rng.randint(1, 2)):
                bud.append(bud[-1] + rng.randint(1, 3))
            by_graph.setdefault(gpath, []).append(new_chain(
                "a%03d_%d" % (gi, k), args, bud, bud[-1] * rng.choice((1, 3)),
                lambda cert, gp=gpath, r=root, x=goal: (x, r, cert, gp, None, None), archivio=True))
            total += 1
    with Workdir("legg_archivi") as w:
        for gpath, cs in by_graph.items():
            run_chains(w, ["--grafo", gpath], cs)
    count("catene con archivi sui grafi astratti", total)
    # refusals: a file of another goal, a truncated file, a file that is not an archive
    gp = os.path.join(wd, "a000.txt")
    nodes = [l.split()[1] for l in open(gp).read().splitlines() if l.startswith("nodo ")]
    base = [A.solver, "risolvi", "--grafo", gp, "--radice", nodes[0], "--max-espansioni", "20"]
    f = os.path.join(wd, "rifiuti.arch")
    run(base + ["--obiettivo", "W", "--archivio-scrivi", f, "--uscita", os.path.join(wd, "rifiuti_w")])
    rc1, _, _ = run(base + ["--obiettivo", "B", "--archivio-leggi", f, "--uscita", os.path.join(wd, "rifiuti_b")])
    with open(f, "rb") as fh:
        dati = fh.read()
    with open(f + ".tronco", "wb") as fh:
        fh.write(dati[:-5] if len(dati) > 40 else dati + b"x")
    rc2, _, _ = run(base + ["--obiettivo", "W", "--archivio-leggi", f + ".tronco", "--uscita", os.path.join(wd, "rifiuti_t")])
    with open(f + ".altro", "wb") as fh:
        fh.write(b"CERTIFICATO 1\n" * 4)
    rc3, _, _ = run(base + ["--obiettivo", "W", "--archivio-leggi", f + ".altro", "--uscita", os.path.join(wd, "rifiuti_a")])
    rc4, _, _ = run(base + ["--obiettivo", "W", "--archivio-leggi", f + ".assente", "--uscita", os.path.join(wd, "rifiuti_n")])
    if (rc1, rc2, rc3) != (2, 2, 2) or rc4 not in (2, 3):
        error("archivi: file di un altro obiettivo, troncato, estraneo o assente accettato (%d %d %d %d)" % (rc1, rc2, rc3, rc4))
    else:
        count("archivi non validi rifiutati", 4)


def small_steps(wd):
    """Every budget from 1 on a small cyclic graph: light pauses at every point of the search."""
    gp = os.path.join(wd, "passi.txt")
    with open(gp, "w") as f:
        f.write("GRAFO 1\nnodo a W -> b c\nnodo b B -> a c\nnodo c W -> d\nnodo d B -> a\nfine\n")
    cs = []
    for i, extra in enumerate(([], ["--valutazione", "differita"], ["--guardia", "1", "--espansioni-forzate", "64"],
                              ["--chiusura-periodica", "2"], ["--mib-archivio", "0"], ["--diagnosi", "si"],
                              ["--max-pendenti", "0", "--chiusura-finale", "no"])):
        cs.append(new_chain("passi%d" % i, ["--radice", "a", "--obiettivo", "W", "--voci-tabella", "4",
                                            "--certificati-figli"] + extra,
                            list(range(1, 40)) + [64, 128, 1024, 100001], 100001,
                            lambda cert: ("W", "a", cert, gp, None, None)))
    # a long cycle under an opponent's node: deep paths, a large component, pending results
    gl = os.path.join(wd, "lungo.txt")
    n = 4096
    with open(gl, "w") as f:
        f.write("GRAFO 1\nnodo r B -> a0 b0\n")
        for prefix, m in (("a", n), ("b", 64)):
            for i in range(m):
                f.write("nodo %s%d %s -> %s%d\n" % (prefix, i, "W" if i % 2 == 0 else "B", prefix, (i + 1) % m))
        f.write("fine\n")
    cl = [new_chain("lungo", ["--radice", "r", "--obiettivo", "W", "--voci-tabella", "16384", "--certificati-figli"],
                    [100, 2000, n + 1, n + 30, n + 200], (n + 200) * 2, lambda cert: ("W", "r", cert, gl, None, None))]
    with Workdir("legg_passi") as w:
        run_chains(w, ["--grafo", gp], cs)
        run_chains(w, ["--grafo", gl], cl)


def positions_without_db(wd):
    rng = random.Random(A.seme + 1)
    chains = []
    for line in open(os.path.join(HERE, "benchmark_posizioni.txt")):
        t = line.split("#")[0].split()
        if not t or t[4] != "nessuno":
            continue
        pid, fen, goal, mode = t[:4]
        for oi, opts in enumerate(([], RECOMMENDED)):
            args = ["--fen", fen, "--obiettivo", goal, "--modo", mode, "--certificati-figli", "--mib-tabella-max", "64"] + opts
            bud = budgets(rng, 200, 20000, 3)
            chains.append(new_chain("%s_%d" % (pid, oi), args, bud, bud[-1] * rng.choice((1, 2)),
                                    lambda cert, f=fen, x=goal: (x, f, cert, None, None, None)))
    real = [l.split() for l in open(os.path.join(HERE, "benchmark_realistico_3.txt")) if l.strip() and not l.startswith("#")]
    for t in rng.sample(real, min(len(real), scale(12))):
        for oi, opts in enumerate(([], RECOMMENDED, ["--voci-tabella", "2048", "--guardia", "50"],
                                   ["--guardia", "1", "--espansioni-forzate", "64"])):
            tab = [] if "--voci-tabella" in opts else ["--mib-tabella-max", "64"]
            args = ["--fen", t[1], "--obiettivo", t[2], "--modo", "indizi", "--certificati-figli"] + tab + opts
            bud = budgets(rng, 500, 15000, 2)
            chains.append(new_chain("%s_%d" % (t[0], oi), args, bud, bud[-1] * 2,
                                    lambda cert, f=t[1], x=t[2]: (x, f, cert, None, None, None), misto=oi == 3))
    with Workdir("legg_reali") as w:
        run_chains(w, [], chains)
    count("catene su posizioni senza database", len(chains))


def positions_with_db(db):
    rng = random.Random(A.seme + 2)
    groups = {}
    for line in open(os.path.join(HERE, "benchmark_posizioni.txt")):
        t = line.split("#")[0].split()
        if not t or t[4] != "kingsrow2":
            continue
        pid, fen, goal, mode, _, abl = t[:6]
        for oi, opts in enumerate(([], RECOMMENDED)):
            args = ["--fen", fen, "--obiettivo", goal, "--modo", mode, "--certificati-figli", "--mib-tabella-max", "64"] + opts
            bud = budgets(rng, 300, 30000, 3)
            groups.setdefault(abl, []).append(new_chain(
                "%s_%d" % (pid, oi), args, bud, bud[-1] * 2,
                lambda cert, f=fen, x=goal: (x, f, cert, None, ("kingsrow2", db), None)))
    n = 0
    with Workdir("legg_db") as w:
        for abl, cs in sorted(groups.items()):
            run_chains(w, ["--db", "kingsrow2", db, "--ablazione", abl], cs)
            n += len(cs)
    count("catene con il database 2-8 in ablazione", n)


def listed_positions(path, db):
    """Real jobs of a list (e.g. manager/bench/candidati.txt) with the recommended options and
    the budgets of a chain of the manager (b, 2b, 4b with the table of 4b)."""
    rng = random.Random(A.seme + 3)
    chains = []
    lines = [l.split() for l in open(path) if l.strip() and not l.startswith("#")]
    lo = int(os.environ.get("DAMA_CONTINUA_BUDGET", "20000"))
    for k, t in enumerate(lines):
        if ":" not in t[0]:
            t = t[1:]
        fen = t[0]
        for goal in (t[1:2] if len(t) > 1 and t[1] in ("W", "B") else ["W", "B"]):
            args = ["--fen", fen, "--obiettivo", goal, "--modo", "indizi", "--certificati-figli",
                    "--mib-tabella-max", "4096", "--mib-archivio", "2048"] + RECOMMENDED
            b = lo * rng.choice((1, 1, 2, 5))
            chains.append(new_chain("e%03d%s" % (k, goal), args, [b, 2 * b, 4 * b], 4 * b,
                                    lambda cert, f=fen, x=goal: (x, f, cert, None, ("kingsrow2", db), None)))
    with Workdir("legg_elenco") as w:
        run_chains(w, ["--db", "kingsrow2", db], chains)
    count("catene di lavori reali dall'elenco", len(chains))


# ---------------------------------------------------------------- protocol
def protocol(wd):
    fen = [l.split() for l in open(os.path.join(HERE, "benchmark_realistico_3.txt"))
           if l.strip() and not l.startswith("#")][0]
    base = ["--fen", fen[1], "--obiettivo", fen[2], "--modo", "indizi", "--certificati-figli", "--mib-tabella-max", "64"]

    def args(b, out, res="leggero", extra=()):
        return base + list(extra) + ["--max-espansioni", str(b), "--espansioni-tabella", "40000", "--uscita", out] + (
            ["--resoconto", res] if res else [])

    def paused(srv):
        t = srv.tag("p")
        out = os.path.join(wd, t)
        srv.send("sessione", t, out + ".so", out + ".se", *args(1000, out))
        a = srv.wait(("avviato",), t)
        s = srv.wait(("sospeso", "fine"), t)
        if not s or s[0] != "sospeso":
            error("protocollo: la sessione leggera %s non si e' sospesa: %s" % (t, s))
            return None, None
        return t, int(a[2])

    # outside the server: `risolvi --resoconto leggero` is the job that ends at the stop point
    S = Server([])
    t, pid = paused(S)
    ref = os.path.join(wd, "fuori")
    rc, out_, _ = run([A.solver, "risolvi"] + args(1000, ref))
    if t and (rc != 4 or out_.split() != ["IGNOTO", "budget_espansioni"] or compare(os.path.join(wd, t), ref)):
        error("protocollo: `risolvi --resoconto leggero` diverso dalla sessione sospesa (rc %d)" % rc)
    else:
        count("lavoro leggero fuori dal servizio uguale alla sessione sospesa")
    # no process is forked at a light pause: the session has no child
    if t:
        try:
            figli = open("/proc/%d/task/%d/children" % (pid, pid)).read().split()
        except OSError:
            figli = []
        if figli:
            error("protocollo: una sessione leggera sospesa ha processi figli: %s" % figli)
        else:
            count("pause leggere senza processo relatore")
    # refusals as for any session: another option, a budget that is not larger
    for why, extra, b in (("opzioni", ["--guardia", "7"], 3000), ("budget", [], 1000)):
        if t is None:
            t, pid = paused(S)
            if t is None:
                continue
        n = S.tag("c")
        o = os.path.join(wd, n)
        S.send("continua", n, t, o + ".so", o + ".se", *args(b, o, extra=extra))
        r = S.wait(("rifiutato", "sospeso", "fine"), n)
        if not r or r[0] != "rifiutato":
            error("protocollo: continuazione leggera con %s diverso non rifiutata: %s" % (why, r))
        else:
            count("continuazioni non compatibili rifiutate")
        time.sleep(0.2)
        if alive(pid):
            error("protocollo: la sessione leggera che ha rifiutato e' ancora viva")
        t = None
    t, pid = paused(S)
    if t:
        S.send("abbandona", t)
        r = S.wait(("chiusa",), t)
        if not r or alive(pid):
            error("protocollo: abbandona non ha chiuso la sessione leggera: %s" % r)
        else:
            count("sessioni leggere abbandonate")
    # EOF with paused light sessions: the server ends and kills them
    t1, p1 = paused(S)
    t2, p2 = paused(S)
    S.p.stdin.close()
    try:
        S.p.wait(timeout=60)
        time.sleep(0.2)
        if any(p and alive(p) for p in (p1, p2)):
            error("protocollo: sessioni leggere vive dopo la fine del servizio")
        else:
            count("servizio chiuso con sessioni leggere sospese, nessun processo rimasto")
    except subprocess.TimeoutExpired:
        error("protocollo: il servizio non finisce con sessioni leggere sospese")
        S.p.kill()
    # faults injected in the session
    S = Server([], env={"DAMA_SOLVER_GUASTO_SESSIONE": "muori"})
    t = S.tag("m")
    o = os.path.join(wd, t)
    S.send("sessione", t, o + ".so", o + ".se", *args(1000, o))
    r = S.wait(("chiusa",), t)
    if not r:
        error("protocollo: sessione leggera morta da sospesa senza `chiusa`")
    else:
        count("sessioni leggere morte da sospese segnalate")
    S.close()
    S = Server([], env={"DAMA_SOLVER_GUASTO_SESSIONE": "spazzatura"})
    t, pid = paused(S)
    if t:
        n = S.tag("c")
        o = os.path.join(wd, n)
        S.send("continua", n, t, o + ".so", o + ".se", *args(3000, o))
        r = S.wait(("rifiutato",), n)
        time.sleep(0.2)
        if not r or r[2] != "protocollo" or alive(pid):
            error("protocollo: risposta fuori protocollo non gestita: %s" % r)
        else:
            count("risposte fuori protocollo: sessione uccisa e continuazione rifiutata")
    S.close()
    # a wrong value of the option is a usage error
    rc, _, _ = run([A.solver, "risolvi"] + args(10, os.path.join(wd, "errata"), res="breve"))
    if rc != 2:
        error("protocollo: --resoconto con un valore sconosciuto accettato (rc %d)" % rc)
    else:
        count("valori sconosciuti di --resoconto rifiutati")


def main():
    global CERTS
    with Workdir("resoconto_leggero") as wd:
        CERTS = os.path.join(wd, "certificati")
        os.makedirs(CERTS)
        small_steps(wd)
        if not os.environ.get("DAMA_CONTINUA_SOLO_PASSI"):
            archives(wd)
            graphs(wd)
            positions_without_db(wd)
            db = os.environ.get("DAMA_EGDB_DIR")
            if db:
                positions_with_db(db)
            elenco, dbe = os.environ.get("DAMA_CONTINUA_ELENCO"), os.environ.get("DAMA_CONTINUA_DB")
            if elenco and dbe:
                listed_positions(elenco, dbe)
            protocol(wd)
        res = verify_many(A.verify, VER)
        for (tipo, x, root, cert, gp, db, pk), (rc, first) in zip(VER, res):
            if rc != 0 or not first.startswith("VALIDO"):
                R.error("certificato rifiutato: %s %s %s: %s" % (tipo, x, root, first))
            else:
                R.count("certificati accettati da dama_verify")
    if os.environ.get("DAMA_CONTINUA_SOLO_PASSI"):
        return R.finish()
    for k in ("pause leggere", "pause leggere dentro una chiusura", "pause leggere con risultati condizionali pendenti",
              "pause leggere a profondita' >= 10", "catene risolte dopo una continuazione",
              "catene con pause leggere uguali al lavoro senza --resoconto (P3)",
              "continuazioni senza --resoconto dopo pause leggere, uguali al lavoro normale (P5)",
              "certificati dei figli nell'ultimo tentativo", "certificati accettati da dama_verify",
              "archivi scritti uguali a quelli del lavoro da capo (P6)",
              "certificati di lavori che hanno caricato un archivio (P6)"):
        if not R.counts.get(k):
            R.error("copertura: nessun caso di '%s'" % k)
    return R.finish()


if __name__ == "__main__":
    sys.exit(main())
