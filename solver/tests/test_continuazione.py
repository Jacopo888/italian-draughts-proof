"""Continuation of a paused job (docs/worklog/JOB_CONTINUATION.md).

The property: a job continued from budget B1 to B2, ..., Bk in k - 1 steps is,
expansion for expansion, the job run from the start with Bk.  Checked file by
file (every output file, statistiche.txt without times and memory,
configurazione.txt without date and command line):

  for every chain (job J, budgets B1 < ... < Bk, table budget Bt >= Bk):
    `servizio` request `sessione` with B1; at its pause (`sospeso`) the folder
    of the attempt must be the folder of a fresh job with B1; then `continua`
    with B2: at its pause or end the folder must be the fresh job with B2; ...
    A chain whose job ends before its budget (`fine`) must give the fresh job
    with that budget.

Fresh jobs: `lavoro` requests to a second server (`servizio` = `risolvi`, test
`lavoratore`).  Chains: abstract graphs of ref/generatore.py (cyclic, 13-200
nodes, tiny budgets, tiny tables, guard 1 so that pauses fall inside the
closure, random INIZ, both modes), real positions without database, with
DAMA_EGDB_DIR the 2-8 database under ablation, and with DAMA_CONTINUA_ELENCO
(lines "<fen> <goal>", e.g. manager/bench/candidati.txt) and DAMA_CONTINUA_DB
(a kingsrow2 folder, e.g. the 2-10 database on the cluster) real jobs with the
recommended options.  Coverage is counted from the pause lines: pauses inside a
closure, with pending conditional results (PEND), deep in the recursion;
chains solved after a continuation, chains never solved.

Then the protocol: refusals (other mode, other table budget, smaller budget,
unknown session), `abbandona`, a session dying while paused or answering out
of protocol (DAMA_SOLVER_GUASTO_SESSIONE), EOF of the server with paused
sessions (no process left).
"""

import os
import random
import selectors
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Report, Workdir, parse_args, run, scale, verify_many  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
A = parse_args(lambda ap: ap.add_argument("--seme", type=int, default=20261114))
R = Report("continuazione")
P = int(os.environ.get("DAMA_SOLVER_PROCESSI", "2"))

import generatore  # noqa: E402  (ref/, path set by parse_args)

RECOMMENDED = ["--lab-mobilita", "entrambi", "--lab-valutazione", "quiete", "--lab-val-a", "32", "--lab-val-b", "4",
               "--epsilon", "1/4"]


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


def config_core(b):
    return [l for l in b.decode().splitlines() if l.split(" ", 1)[0] not in ("data", "riga_di_comando", "impronta")]


def compare(a, b):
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
            if config_core(fa[n]) != config_core(fb[n]):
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


# ---------------------------------------------------------------- servers
class Server:
    """`dama_solver servizio`; every request repeats the server's instance options."""

    def __init__(self, inst, env=None):
        e = dict(os.environ)
        if env:
            e.update(env)
        self.inst = list(inst)
        self.p = subprocess.Popen([A.solver, "servizio"] + self.inst, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  env=e)
        self.fd = self.p.stdout.fileno()
        self.buf = b""
        self.eof = False
        line = self.readline()
        if not line.startswith("pronto"):
            raise RuntimeError("servizio non pronto: %r" % line)
        self.n = 0

    def send(self, *fields):
        f = [str(x) for x in fields]
        if f[0] in ("lavoro", "sessione"):
            f = f[:4] + self.inst + f[4:]
        elif f[0] == "continua":
            f = f[:5] + self.inst + f[5:]
        self.p.stdin.write(("\t".join(f) + "\n").encode())
        self.p.stdin.flush()

    def tag(self, prefix):
        self.n += 1
        return "%s%d" % (prefix, self.n)

    def has_line(self):
        return b"\n" in self.buf or self.eof

    def fill(self):
        """One read from the pipe (blocks until something comes)."""
        b = os.read(self.fd, 1 << 16)
        if not b:
            self.eof = True
        self.buf += b

    def readline(self, timeout=120):
        """The next line ("" at EOF), blocking."""
        end = time.monotonic() + timeout
        while b"\n" not in self.buf and not self.eof:
            with selectors.DefaultSelector() as sel:
                sel.register(self.fd, selectors.EVENT_READ)
                if not sel.select(max(0, end - time.monotonic())):
                    raise TimeoutError("servizio: nessuna riga entro il limite")
            self.fill()
        if b"\n" not in self.buf:
            return ""
        line, _, self.buf = self.buf.partition(b"\n")
        return line.decode() + "\n"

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


class Chain:
    __slots__ = ("name", "args", "budgets", "bt", "i", "tag", "srv_done", "fresh_done", "folders", "fresh", "ended",
                 "continued", "verify", "reports")


def job_args(c, i, out):
    report = ["--resoconto", c.reports[i]] if c.reports else []
    return c.args + report + ["--max-espansioni", str(c.budgets[i]), "--espansioni-tabella", str(c.bt), "--uscita", out]


def run_chains(w, inst, chains, env=None, fresh_env=None):
    """Runs the chains with at most P jobs in flight per server; compares as results arrive."""
    S, F = Server(inst, env=env), Server(inst, env=env if fresh_env is None else fresh_env)
    sel = selectors.DefaultSelector()
    sel.register(S.p.stdout, selectors.EVENT_READ, "S")
    sel.register(F.p.stdout, selectors.EVENT_READ, "F")
    by_tag_s, by_tag_f = {}, {}
    todo = list(chains)
    active = []
    fresh_inflight = 0
    pending_fresh = []

    def start(c):
        c.i = 0
        c.srv_done, c.fresh_done = {}, set()
        c.folders = [os.path.join(w, "%s_s%d" % (c.name, i)) for i in range(len(c.budgets))]
        c.fresh = [os.path.join(w, "%s_f%d" % (c.name, i)) for i in range(len(c.budgets))]
        c.ended = False
        c.continued = 0
        c.tag = S.tag("s")
        by_tag_s[c.tag] = c
        S.send("sessione", c.tag, c.folders[0] + ".so", c.folders[0] + ".se", *job_args(c, 0, c.folders[0]))
        for i in range(len(c.budgets)):
            pending_fresh.append((c, i))
        active.append(c)

    def check(c, i):
        if i not in c.srv_done or i not in c.fresh_done:
            return
        kind = c.srv_done.pop(i)
        d = compare(c.folders[i], c.fresh[i])
        if d:
            R.error("%s B=%d (%s, dopo %d continuazioni): diverso dal lavoro da capo: %s" % (
                c.name, c.budgets[i], kind, i, ", ".join(d)))
        else:
            R.count("passi uguali al lavoro da capo")
            if i > 0:
                R.count("continuazioni uguali al lavoro da capo")
        e = kv(os.path.join(c.folders[i], "esito.txt"))
        if c.name.startswith("cert_fase"):
            if e.get("modo") != "certo":
                R.error("certifica_perde: tentativo non passato alla fase certo")
            elif kind == "sospeso":
                R.count("pause nella fase certo dopo indizio")
        if c.name == "pagine" and i >= 2:
            timing = kv(os.path.join(c.folders[i], "statistiche.txt"))
            measured = int(timing.get("tempo_ricerca", "0")) + int(timing.get("tempo_chiusure", "0"))
            if measured > int(timing.get("tempo_totale", "0")) + 1000:
                R.error("timer della ricerca/chiusura includono l'attesa della sessione")
            else:
                R.count("timer attivi senza attesa della continuazione")
        if c.name.startswith("grow_"):
            stats = kv(os.path.join(c.folders[i], "statistiche.txt"))
            period = int(c.args[c.args.index("--tabella-crescente") + 1])
            if "--voci-tabella" in c.args:
                entries = (int(c.args[c.args.index("--voci-tabella") + 1]) + 3) // 4 * 4
                max_mib = int(c.args[c.args.index("--mib-tabella") + 1])
            else:
                max_mib = int(c.args[c.args.index("--mib-tabella-max") + 1])
                mib = min(max_mib, max(16, ((24 * period + (16 << 20) - 1) // (16 << 20)) * 16))
                entries = (mib << 20) // 160 * 4
            exp = int(stats.get("espansioni", "0"))
            while period < exp and entries * 2 * 40 <= max_mib << 20:
                entries *= 2
                period *= 2
            if int(stats.get("tt_capacita", "0")) != entries:
                R.error("%s B=%d: capacita' diversa dalla sequenza di crescita" % (c.name, c.budgets[i]))
            else:
                R.count("crescita: capacita' al conteggio previsto")
        cert = e.get("certificato", "").split()
        if cert and c.verify is not None:
            # the certificate is kept for dama_verify (the folders are removed)
            keep = os.path.join(CERTS, "%s_%d_%s" % (c.name, i, cert[0]))
            shutil.copy(os.path.join(c.folders[i], cert[0]), keep)
            VER.append((e["esito"],) + c.verify(keep))
        if c.name in ("scratch", "stack_active", "stack_closure"):
            child_dir = os.path.join(c.folders[i], "figli")
            for name in os.listdir(child_dir):
                src = os.path.join(child_dir, name)
                header = {}
                with open(src) as f:
                    for _ in range(12):
                        parts = f.readline().rstrip().split(" ", 1)
                        if len(parts) == 2:
                            header[parts[0]] = parts[1]
                keep = os.path.join(CERTS, "scratch_%d_%s" % (i, name))
                shutil.copy(src, keep)
                context = c.verify(keep)
                VER.append((header["tipo"], header["obiettivo"], header["radice"], keep) + context[3:])
        if kind == "fine" and i > 0 and e.get("esito") in ("NON_PERDE", "PERDE"):
            R.count("catene risolte dopo una continuazione")
        if os.environ.get("DAMA_SOLVER_TIENI") != "1":
            shutil.rmtree(c.folders[i], ignore_errors=True)
            shutil.rmtree(c.fresh[i], ignore_errors=True)

    # A chain can end before its fresh twin: keep checking the twins until all
    # have returned. The old final drain silently skipped these comparisons.
    while todo or active or pending_fresh or fresh_inflight:
        while todo and len(active) < P:
            start(todo.pop(0))
        while pending_fresh and fresh_inflight < P:
            c, i = pending_fresh.pop(0)
            t = F.tag("f")
            by_tag_f[t] = (c, i)
            F.send("lavoro", t, c.fresh[i] + ".so", c.fresh[i] + ".se", *job_args(c, i, c.fresh[i]))
            fresh_inflight += 1
        ready = [x for x in ("S", "F") if (S if x == "S" else F).has_line()]
        if not ready:
            for key, _ in sel.select(timeout=600):
                (S if key.data == "S" else F).fill()
            ready = [x for x in ("S", "F") if (S if x == "S" else F).has_line()]
            if not ready:
                continue
        for which in ready:
            line = (S if which == "S" else F).readline()
            if not line:
                R.error("un servizio si e' chiuso")
                return
            t = line.split()
            if which == "F":
                if t[0] == "fine" and t[1] in by_tag_f:
                    c, i = by_tag_f.pop(t[1])
                    fresh_inflight -= 1
                    if t[2] not in ("0", "4"):
                        R.error("%s: lavoro da capo B=%d codice %s" % (c.name, c.budgets[i], t[2]))
                    c.fresh_done.add(i)
                    check(c, i)
                continue
            if t[0] == "avviato":
                continue
            c = by_tag_s.pop(t[1], None)
            if c is None:
                if t[0] != "chiusa":
                    R.error("riga inattesa del servizio: %s" % line.strip())
                continue
            if t[0] == "sospeso":
                if t[2] not in ("0", "4"):  # 0: the final closure of the attempt solved the root
                    R.error("%s: tentativo sospeso con codice %s" % (c.name, t[2]))
                R.count("pause")
                if t[2] == "0":
                    R.count("pause con radice risolta dal relatore")
                mem, esp, path, clos, pend = (int(x) for x in t[10:15])
                if c.name.startswith("grow_"):
                    if clos:
                        R.count("crescita: pause in chiusura")
                    if pend:
                        R.count("crescita: pause con PEND")
                    if path >= 10:
                        R.count("crescita: pause con almeno dieci cornici vive")
                    R.count("crescita: pause ai bordi")
                R.counts["massimo PSS anonimo di una sessione sospesa KiB"] = max(
                    R.counts.get("massimo PSS anonimo di una sessione sospesa KiB", 0), mem)
                if len(t) >= 23:
                    R.counts["massimo Private_Dirty di una sessione sospesa KiB"] = max(
                        R.counts.get("massimo Private_Dirty di una sessione sospesa KiB", 0), int(t[22]))
                    if c.name not in ("scratch", "stack_active", "stack_closure") and int(t[21]):
                        R.count("byte di scratch liberati su posizioni reali", int(t[21]))
                if c.name == "scratch" and c.i == 0:
                    if len(t) < 22 or int(t[20]) != 0 or int(t[21]) < (1 << 20):
                        R.error("scratch della componente non liberato alla pausa: %s" % t[15:])
                    else:
                        R.count("byte di scratch liberati senza cambiare i risultati", int(t[21]))
                if c.name == "stack_active" and c.i == 1 and os.environ.get("DAMA_SOLVER_LIBERA_STACK") != "0":
                    if len(t) < 24 or int(t[23]) <= 0 or path < 4096:
                        R.error("stack inattivo non restituito con cornici ancora vive")
                    else:
                        R.count("pause con stack restituito e almeno 4096 cornici ancora vive")
                if c.name == "stack_closure" and c.i == 0 and os.environ.get("DAMA_SOLVER_LIBERA_STACK") != "0":
                    if len(t) < 24 or int(t[23]) <= 0 or not clos:
                        R.error("stack inattivo non restituito dentro la chiusura")
                    else:
                        R.count("pause con stack restituito e grafo di chiusura ancora vivo")
                if esp != c.budgets[c.i]:
                    R.error("%s: pausa a %d espansioni invece di %d" % (c.name, esp, c.budgets[c.i]))
                if clos:
                    R.count("pause dentro una chiusura")
                if pend:
                    R.count("pause con risultati condizionali pendenti")
                if path >= 10:
                    R.count("pause a profondita' >= 10")
                c.srv_done[c.i] = "sospeso"
                check(c, c.i)
                if c.i + 1 < len(c.budgets):
                    if t[2] == "0":
                        R.count("continuazioni dopo una soluzione del relatore")
                    c.i += 1
                    c.continued += 1
                    if c.name == "pagine" and c.i == 2:
                        # The idle interval must not enter timers whose start
                        # is stored on the suspended MID/closure stack.
                        time.sleep(0.2)
                    c.tag = S.tag("s")
                    by_tag_s[c.tag] = c
                    S.send("continua", c.tag, t[1], c.folders[c.i] + ".so", c.folders[c.i] + ".se",
                           *job_args(c, c.i, c.folders[c.i]))
                else:
                    S.send("abbandona", t[1])
                    R.count("catene mai risolte (abbandonate a fine budget)")
                    active.remove(c)
                    for j in range(c.i + 1, len(c.budgets)):
                        c.fresh_done.add(j)
            elif t[0] == "fine":
                if t[2] not in ("0", "4"):
                    R.error("%s: fine con codice %s" % (c.name, t[2]))
                R.count("catene finite prima del budget" if c.i == 0 else "catene finite dopo una continuazione")
                c.srv_done[c.i] = "fine"
                check(c, c.i)
                active.remove(c)
            else:
                R.error("%s: %s" % (c.name, line.strip()))
                active.remove(c)
    S.close()
    F.close()
    if os.environ.get("DAMA_SOLVER_TIENI") != "1":
        for name in os.listdir(w):
            p = os.path.join(w, name)
            shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.remove(p)


VER = []
CERTS = None  # folder of the certificates kept for dama_verify (set in main)


def budgets(rng, lo, hi, kmax):
    b = [rng.randint(lo, hi)]
    for _ in range(rng.randint(1, kmax)):
        b.append(b[-1] + rng.randint(1, max(1, b[-1] * 2)))
    return b


def new_chain(name, args, bud, bt, verify):
    c = Chain()
    c.name, c.args, c.budgets, c.bt, c.verify = name, args, bud, bt, verify
    c.reports = None
    return c


def growth_boundaries(wd):
    """Same splits on fresh/continued runs, including non power-of-two buckets.

    A stop at N precedes the split before expansion N+1. No other output field
    is normalized: in particular capacity, occupancy and replacements must agree.
    """
    rng = random.Random(20261115)
    gp = os.path.join(wd, "grow_pending.txt")
    text = "GRAFO 1\nnodo r B -> a b0\nnodo a W -> r\n"
    text += "".join("nodo b%d %s -> %s\n" % (i, "W" if i % 2 == 0 else "B", "b%d" % (i + 1) if i < 63 else "r")
                    for i in range(64)) + "fine\n"
    open(gp, "w").write(text)
    for kind, period, extra in (("pend", 2, []), ("closure", 1, ["--chiusura-periodica", "1", "--espansioni-forzate", "64"])):
        b = sorted({1} | {x for k in range(8) for x in (period * 2**k - 1, period * 2**k, period * 2**k + 1) if x > 0})
        args = ["--radice", "r", "--obiettivo", "W", "--voci-tabella", "4", "--mib-tabella", "1",
                "--tabella-crescente", str(period), "--certificati-figli", "--controlli-interni"] + extra
        c = new_chain("grow_" + kind, args, b, b[-1], lambda cert, g=gp: ("W", "r", cert, g, None, None))
        c.reports = ["leggero"] * (len(b) - 1) + ["finale"]
        print("crescita: caso mirato", kind, flush=True)
        with Workdir("cont_grow_target") as w:
            run_chains(w, ["--grafo", gp], [c], env={"DAMA_SOLVER_PAGINE_GRANDI": "0"},
                       fresh_env={"DAMA_SOLVER_PAGINE_GRANDI": "1"})
    for gi in range(24):
        print("crescita: grafo", gi, flush=True)
        gp = os.path.join(wd, "grow%d.txt" % gi)
        if gi == 0:
            text = "GRAFO 1\n" + "".join("nodo a%d %s -> a%d\n" % (i, "W" if i % 2 == 0 else "B", (i + 1) % 300)
                                         for i in range(300)) + "fine\n"
            root = "a0"
        else:
            text = generatore.grafo_casuale(rng, n=200).testo()
            root = [l.split()[1] for l in text.splitlines() if l.startswith("nodo ")][0]
        open(gp, "w").write(text)
        cs = []
        for variant, period in enumerate((1, 3, 7, 31) if gi == 0 else (1, 3, 7)):
            b = sorted({1} | {x for k in range(7) for x in (period * 2**k - 1, period * 2**k, period * 2**k + 1) if x > 0})
            extra = GRAPH_VARIANTS[(gi + variant) % len(GRAPH_VARIANTS)]
            if variant == 3:
                extra = []  # 31 deep activations, only four entries: local handles survive the split too
            extra = [s.replace("{seed}", str(gi)) for s in extra]
            args = ["--radice", root, "--obiettivo", "W", "--modo", "certo" if gi % 2 else "indizi",
                    "--voci-tabella", str((4, 12, 64, 4)[variant]), "--mib-tabella", "1",
                    "--tabella-crescente", str(period), "--certificati-figli", "--controlli-interni"] + extra
            if gi % 3 == 0:
                args += ["--invecchiamento-tt", "si"]
            c = new_chain("grow_%d_%d" % (gi, variant), args, b, b[-1],
                          lambda cert, g=gp, r=root: ("W", r, cert, g, None, None))
            if variant != 1:  # mix full reporters, light pauses and final materialization
                c.reports = ["leggero"] * (len(b) - 1) + ["finale"]
            cs.append(c)
        with Workdir("cont_grow") as w:
            run_chains(w, ["--grafo", gp], cs, env={"DAMA_SOLVER_PAGINE_GRANDI": str(gi % 2)},
                       fresh_env={"DAMA_SOLVER_PAGINE_GRANDI": str(1 - gi % 2)})
    # Real mapping boundaries, including huge-page promotion, independent of B.
    print("crescita: posizione reale e mappe 16..256 MiB", flush=True)
    fen = [l.split() for l in open(os.path.join(HERE, "benchmark_realistico_3.txt"))
           if l.strip() and not l.startswith("#")][0]
    # Keep the complete archive/PEND invariant checks also on this real case.
    # Short periods exercise the same 16..256 MiB mappings without making the
    # quadratic diagnostic rescan dominate millions of expansions.
    period = 500000 if os.environ.get("DAMA_CONTINUA_CRESCITA_LUNGA") else 500
    b = [1] + [x for k in range(4) for x in (period * 2**k - 1, period * 2**k, period * 2**k + 1)]
    args = ["--fen", fen[1], "--obiettivo", fen[2], "--mib-tabella-max", "256", "--tabella-crescente", str(period),
            "--certificati-figli", "--controlli-interni"] + RECOMMENDED
    c = new_chain("grow_real", args, b, b[-1], lambda cert: (fen[2], fen[1], cert, None, None, None))
    c.reports = ["leggero"] * (len(b) - 1) + ["finale"]
    with Workdir("cont_grow_real") as w:
        run_chains(w, [], [c], env={"DAMA_SOLVER_PAGINE_GRANDI": str(8 * period)},
                   fresh_env={"DAMA_SOLVER_PAGINE_GRANDI": "1"})
    for field in ("crescita: pause in chiusura", "crescita: pause con PEND",
                  "crescita: pause con almeno dieci cornici vive"):
        if not R.counts.get(field):
            R.error("copertura: " + field)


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
]


def graphs(wd):
    rng = random.Random(A.seme)
    chains = []
    n = scale(60)
    for gi in range(n):
        g = generatore.grafo_casuale(rng, n=rng.randint(13, 200))
        gpath = os.path.join(wd, "g%03d.txt" % gi)
        with open(gpath, "w") as f:
            f.write(g.testo())
        nodes = sorted(g.succ) if hasattr(g, "succ") else None
        if not nodes:
            nodes = [l.split()[1] for l in g.testo().splitlines() if l.startswith("nodo ")]
        for k in range(4):
            root = rng.choice(nodes)
            goal = rng.choice("WB")
            mode = rng.choice(("indizi", "certo"))
            var = [v.replace("{seed}", str(gi * 10 + k)) for v in GRAPH_VARIANTS[(gi + k) % len(GRAPH_VARIANTS)]]
            table = rng.choice((["--voci-tabella", "8"], ["--voci-tabella", "64"], ["--voci-tabella", "4096"]))
            args = ["--radice", root, "--obiettivo", goal, "--modo", mode, "--certificati-figli"] + table + var
            bud = budgets(rng, 1, 40, 3)
            chains.append((gpath, new_chain("g%03d_%d" % (gi, k), args, bud, bud[-1] * rng.choice((1, 3)),
                                            lambda cert, gp=gpath, r=root, x=goal: (x, r, cert, gp, None, None))))
    by_graph = {}
    for gpath, c in chains:
        by_graph.setdefault(gpath, []).append(c)
    with Workdir("cont_grafi_run") as w:
        for gpath, cs in by_graph.items():
            run_chains(w, ["--grafo", gpath], cs)
    R.count("catene sui grafi astratti", len(chains))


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
                     ["--guardia", "1", "--espansioni-forzate", "64"])):  # closures that expand: pauses inside them
            tab = [] if "--voci-tabella" in opts else ["--mib-tabella-max", "64"]
            args = ["--fen", t[1], "--obiettivo", t[2], "--modo", "indizi", "--certificati-figli"] + tab + opts
            bud = budgets(rng, 500, 15000, 2)
            chains.append(new_chain("%s_%d" % (t[0], oi), args, bud, bud[-1] * 2,
                                    lambda cert, f=t[1], x=t[2]: (x, f, cert, None, None, None)))
    with Workdir("cont_reali") as w:
        run_chains(w, [], chains)
    R.count("catene su posizioni senza database", len(chains))


def small_steps(wd):
    """Exact boundaries, reporting that solves a still-paused search, limits."""
    gp = os.path.join(wd, "passi.txt")
    # A cycle plus an unexplored alternative: the final closure may solve an
    # attempt while the search parent must remain unchanged and continue.
    with open(gp, "w") as f:
        f.write("GRAFO 1\nnodo a W -> b c\nnodo b B -> a c\nnodo c W -> d\nnodo d B -> a\nfine\n")
    cs = []
    for i, extra in enumerate(([], ["--valutazione", "differita"],
                              ["--guardia", "1", "--espansioni-forzate", "64"],
                              ["--chiusura-periodica", "2"], ["--mib-archivio", "0"],
                              ["--max-espansioni-estrazione", "1"], ["--diagnosi", "si"],
                              ["--test-togli-archivio", "100", "--test-seme", "1"], ["--formato", "binario"],
                              ["--max-pendenti", "0", "--chiusura-finale", "no"])):
        cs.append(new_chain("passi%d" % i, ["--radice", "a", "--obiettivo", "W", "--voci-tabella", "4",
                                            "--certificati-figli"] + extra,
                            list(range(1, 65)) + [128, 1024, 100001, 200003], 200003,
                            lambda cert: ("W", "a", cert, gp, None, None)))
    with Workdir("cont_passi") as w:
        run_chains(w, ["--grafo", gp], cs)
    fen = [l.split() for l in open(os.path.join(HERE, "benchmark_realistico_3.txt"))
           if l.strip() and not l.startswith("#")][0]
    previous = os.environ.get("DAMA_SOLVER_PAGINE_GRANDI")
    try:
        # A pause immediately before/at/after promotion, and a final budget
        # above 100000 so that the derived extraction budget changes too.
        os.environ["DAMA_SOLVER_PAGINE_GRANDI"] = "65536"
        with Workdir("cont_pagine") as w:
            run_chains(w, [], [new_chain("pagine", ["--fen", fen[1], "--obiettivo", fen[2],
                       "--mib-tabella", "16", "--max-nodi-chiusura", "4096"] + RECOMMENDED,
                       list(range(1, 65)) + [65535, 65536, 65537, 200003], 4000000,
                       lambda cert: (fen[2], fen[1], cert, None, None, None))])
    finally:
        if previous is None:
            os.environ.pop("DAMA_SOLVER_PAGINE_GRANDI", None)
        else:
            os.environ["DAMA_SOLVER_PAGINE_GRANDI"] = previous


def certain_phase(wd):
    # The root is immediately an uncertified loss in indizi mode. With
    # certifica_perde the parent enters the certo search *before* any
    # expansion, so every pause below is unambiguously in that second phase.
    gp = os.path.join(wd, "fase_certo.txt")
    lines = ["GRAFO 1"]
    for i in range(50):
        lines.append("nodo n%d %s -> n%d" % (i, "W" if i % 2 == 0 else "B", (i + 1) % 50))
    lines += ["db n0 S", "fine"]
    with open(gp, "w") as f:
        f.write("\n".join(lines) + "\n")
    cs = []
    for i, options in enumerate(([], ["--guardia", "1", "--espansioni-forzate", "64", "--chiusura-periodica", "2"])):
        cs.append(new_chain("cert_fase%d" % i, ["--radice", "n0", "--obiettivo", "W", "--certifica-perde",
                     "--voci-tabella", "256", "--certificati-figli"] + options,
                     [1, 2, 3, 4, 8, 16, 32, 64, 128], 128,
                     lambda cert: ("W", "n0", cert, gp, None, None)))
    with Workdir("cont_fase_certo") as w:
        run_chains(w, ["--grafo", gp], cs)


def pause_scratch(wd):
    gp = os.path.join(wd, "scratch.txt")
    n = 32768
    with open(gp, "w") as f:
        f.write("GRAFO 1\nnodo r B -> a0 b0\n")
        for prefix, count in (("a", n), ("b", 64)):
            for i in range(count):
                f.write("nodo %s%d %s -> %s%d\n" % (prefix, i, "W" if i % 2 == 0 else "B", prefix, (i + 1) % count))
        f.write("fine\n")
    c = new_chain("scratch", ["--radice", "r", "--obiettivo", "W", "--voci-tabella", "131072",
                  "--mib-archivio", "16", "--certificati-figli"], [n + 1, n + 17, n + 129], (n + 129) * 2,
                  lambda cert: ("W", "r", cert, gp, None, None))
    with Workdir("cont_scratch") as w:
        run_chains(w, ["--grafo", gp], [c], env={"DAMA_SOLVER_DIAGNOSI_SESSIONE": "1"})


def large_budgets(wd):
    """Optional cluster extension: up to 100M expansions, only two chains."""
    cs = []
    for line in open(os.path.join(HERE, "lab1_insieme.txt")):
        t = line.split()
        if not t or t[0] not in ("A00W", "A02B"):
            continue
        name, fen, goal = t[:3]
        cs.append(new_chain("lungo_" + name, ["--fen", fen, "--obiettivo", goal, "--certificati-figli",
                     "--mib-tabella-max", "4096", "--mib-archivio", "2048"] + RECOMMENDED,
                     [1, 2, 64, 1000000, 4000000, 16000000, 32000000, 100000000], 100000000,
                     lambda cert, f=fen, x=goal: (x, f, cert, None, ("kingsrow2", os.environ["DAMA_CONTINUA_DB"]), None)))
    with Workdir("cont_lungo") as w:
        run_chains(w, ["--db", "kingsrow2", os.environ["DAMA_CONTINUA_DB"]], cs,
                   env={"DAMA_SOLVER_DIAGNOSI_SESSIONE": "1"})
    R.count("catene con budget fino a cento milioni", len(cs))


def stack_live_frames(wd):
    gp = os.path.join(wd, "stack_vivo.txt")
    n, b = 32768, 8192
    with open(gp, "w") as f:
        f.write("GRAFO 1\nnodo r B -> a0 b0\n")
        for prefix, count in (("a", n), ("b", b)):
            for i in range(count):
                f.write("nodo %s%d %s -> %s%d\n" % (prefix, i, "W" if i % 2 == 0 else "B", prefix, (i + 1) % count))
        f.write("fine\n")
    c = new_chain("stack_active", ["--radice", "r", "--obiettivo", "W", "--voci-tabella", "131072",
                  "--mib-archivio", "16", "--certificati-figli"], [16384, n + 4097, n + b + 1], (n + b + 1) * 2,
                  lambda cert: ("W", "r", cert, gp, None, None))
    with Workdir("cont_stack_vivo") as w:
        run_chains(w, ["--grafo", gp], [c], env={"DAMA_SOLVER_DIAGNOSI_SESSIONE": "1"})
    c = new_chain("stack_closure", ["--radice", "r", "--obiettivo", "W", "--voci-tabella", "131072",
                  "--mib-archivio", "16", "--chiusura-periodica", str(n), "--certificati-figli"],
                  [n + 1, n + 232, 50000, 100000], 100000,
                  lambda cert: ("W", "r", cert, gp, None, None))
    with Workdir("cont_stack_chiusura") as w:
        run_chains(w, ["--grafo", gp], [c], env={"DAMA_SOLVER_DIAGNOSI_SESSIONE": "1"})


def adversarial_protocol(wd):
    """Bounded requests and unique tags, including an unresponsive session."""
    import signal
    fen = [l.split() for l in open(os.path.join(HERE, "benchmark_realistico_3.txt"))
           if l.strip() and not l.startswith("#")][0]
    base = ["--fen", fen[1], "--obiettivo", fen[2], "--mib-tabella", "16",
            "--espansioni-tabella", "40000", "--max-espansioni", "1"]
    s = Server([])
    pid = None
    try:
        out = os.path.join(wd, "edge")
        s.send("sessione", "held", out + ".so", out + ".se", *base, "--uscita", out)
        a = wait_for(s, ("avviato",), "held")
        pid = int(a[2])
        if not wait_for(s, ("sospeso",), "held"):
            raise RuntimeError("sessione avversaria non sospesa")
        s.send("lavoro", "held", out + "2.so", out + "2.se", *base, "--uscita", out + "2")
        r = wait_for(s, ("rifiutato", "avviato"), "held")
        if not r or r[0] != "rifiutato" or r[2] != "tag_in_uso":
            R.error("protocollo: tag duplicato accettato: %s" % r)
        else:
            R.count("tag duplicati rifiutati senza perdere la sessione")
        # The server must not block in send() if this session stops reading.
        os.kill(pid, signal.SIGSTOP)
        s.send("continua", "large", "held", out + "3.so", out + "3.se", *base,
               "--uscita", out + "3", "--ignota", "x" * 300000)
        s.send("malformata", "ping")
        r = wait_for(s, ("fine",), "ping", timeout=5)
        if not r:
            R.error("protocollo: sessione ferma blocca il servizio")
        else:
            R.count("servizio reattivo con sessione che non legge")
    except (TimeoutError, RuntimeError) as e:
        R.error(str(e))
    finally:
        if pid and alive(pid):
            os.kill(pid, signal.SIGCONT)
            os.kill(pid, signal.SIGKILL)
        s.close()
    s = Server([])
    try:
        s.send("malformata", "x" * (2 << 20))
        r = wait_for(s, ("fine",), "-", timeout=5)
        s.send("malformata", "dopo_lunga")
        if not r or not wait_for(s, ("fine",), "dopo_lunga", timeout=5):
            R.error("protocollo: nessun recupero dopo riga oltre 1 MiB")
        else:
            R.count("righe oltre 1 MiB rifiutate e input successivo letto")
    except TimeoutError as e:
        R.error(str(e))
    finally:
        s.close()
    for v in ("nan", "inf", "1e999", "-inf"):
        rc, _, _ = run([A.solver, "risolvi"] + base + ["--max-secondi", v, "--uscita", out + "_numero"])
        if rc != 2:
            R.error("limite temporale non finito %s accettato (rc=%d)" % (v, rc))
        else:
            R.count("limiti temporali non finiti rifiutati")
    for field in ("--mib-tabella", "--mib-archivio", "--mib-successori", "--memoria-dichiarata"):
        args = ["--fen", fen[1], "--obiettivo", fen[2], "--max-espansioni", "1", field, str(1 << 44),
                "--uscita", out + "_dimensione"]
        rc, _, _ = run([A.solver, "risolvi"] + args)
        if rc != 2:
            R.error("dimensione in MiB traboccante accettata: %s" % field)
        else:
            R.count("dimensioni in MiB non rappresentabili rifiutate")
    rc, _, _ = run([A.solver, "risolvi"] + base + ["--mib-archivio", "0", "--max-pendenti", str(1 << 63),
                      "--memoria-dichiarata", "128", "--uscita", out + "_preflight"])
    if rc != 2:
        R.error("preflight della memoria traboccante accettato")
    else:
        R.count("preflight della memoria senza traboccamento")
    for fault in ("fork_fallisce", "orfano_relatore"):
        s = Server([], env={"DAMA_SOLVER_GUASTO_SESSIONE": fault})
        try:
            s.send("sessione", fault, out + fault + ".so", out + fault + ".se", *base, "--uscita", out + fault)
            r = wait_for(s, ("fine", "sospeso"), fault)
            if not r or r[0] != "fine" or (fault == "fork_fallisce" and r[2] != "4"):
                R.error("protocollo: guasto %s senza fine attesa: %s" % (fault, r))
            else:
                R.count("guasti del relatore terminati senza sessione residua")
            if fault == "fork_fallisce":
                fresh = out + "_fork_ref"
                run([A.solver, "risolvi"] + base + ["--uscita", fresh])
                if compare(out + fault, fresh):
                    R.error("fork fallito: file diversi dal lavoro da capo")
        finally:
            s.close()
        if fault == "orfano_relatore":
            time.sleep(0.1)
            if os.path.exists(os.path.join(out + fault, "esito.txt")):
                R.error("relatore sopravvissuto alla sessione, ha scritto l'esito")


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
            groups.setdefault(abl, []).append(new_chain("%s_%d" % (pid, oi), args, bud, bud[-1] * 2,
                                                       lambda cert, f=fen, x=goal: (x, f, cert, None, ("kingsrow2", db), None)))
    n = 0
    with Workdir("cont_db") as w:
        for abl, cs in sorted(groups.items()):
            run_chains(w, ["--db", "kingsrow2", db, "--ablazione", abl], cs)
            n += len(cs)
    R.count("catene con il database 2-8 in ablazione", n)


def listed_positions(path, db):
    """Real jobs of a list (e.g. manager/bench/candidati.txt) with the recommended options."""
    rng = random.Random(A.seme + 3)
    chains = []
    lines = [l.split() for l in open(path) if l.strip() and not l.startswith("#")]
    lo = int(os.environ.get("DAMA_CONTINUA_BUDGET", "20000"))
    for k, t in enumerate(lines):
        if ":" not in t[0]:      # "<id> <FEN> ..." (candidati.txt) or "<FEN> [<goal>]"
            t = t[1:]
        fen = t[0]
        for goal in (t[1:2] if len(t) > 1 and t[1] in ("W", "B") else ["W", "B"]):
            args = ["--fen", fen, "--obiettivo", goal, "--modo", "indizi", "--certificati-figli",
                    "--mib-tabella-max", "4096", "--mib-archivio", "2048"] + RECOMMENDED
            bud = [lo]
            for _ in range(rng.randint(1, 3)):
                bud.append(bud[-1] * rng.choice((2, 2, 3)))
            chains.append(new_chain("e%03d%s" % (k, goal), args, bud, bud[-1] * rng.choice((1, 4)),
                                    lambda cert, f=fen, x=goal: (x, f, cert, None, ("kingsrow2", db), None)))
    with Workdir("cont_elenco") as w:
        run_chains(w, ["--db", "kingsrow2", db], chains)
    R.count("catene di lavori reali dall'elenco", len(chains))


# ---------------------------------------------------------------- protocol
def wait_for(srv, words, tag, timeout=120):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        line = srv.readline(timeout=max(0, end - time.monotonic()))
        if not line:
            return None
        t = line.split()
        if len(t) >= 2 and t[0] in words and t[1] == tag:
            return t
    return None


def alive(pid):
    try:
        with open("/proc/%d/stat" % pid) as f:
            return f.read().split()[2] != "Z"
    except OSError:
        return False


def protocol(wd):
    fen = [l.split() for l in open(os.path.join(HERE, "benchmark_realistico_3.txt"))
           if l.strip() and not l.startswith("#")][0]
    base = ["--fen", fen[1], "--obiettivo", fen[2], "--modo", "indizi", "--certificati-figli", "--mib-tabella-max", "64"]

    def args(b, out, bt=40000, extra=()):
        return base + list(extra) + ["--max-espansioni", str(b), "--espansioni-tabella", str(bt), "--uscita", out]

    def paused(srv, name):
        t = srv.tag(name)
        out = os.path.join(wd, t)
        srv.send("sessione", t, out + ".so", out + ".se", *args(1000, out))
        a = wait_for(srv, ("avviato",), t)
        s = wait_for(srv, ("sospeso", "fine"), t)
        if not s or s[0] != "sospeso":
            R.error("protocollo: la sessione %s non si e' sospesa: %s" % (t, s))
            return None, None
        return t, int(a[2])

    S = Server([])
    # refusals: the session ends, the job must be run from the start by the caller
    for why, extra, b, bt in (("modo", ["--modo", "certo"], 3000, 40000), ("tabella", [], 3000, 80000),
                              ("budget", [], 1000, 40000), ("opzioni", ["--guardia", "7"], 3000, 40000)):
        t, pid = paused(S, "p")
        if t is None:
            continue
        n = S.tag("c")
        out = os.path.join(wd, n)
        a = list(base) + ["--max-espansioni", str(b), "--espansioni-tabella", str(bt), "--uscita", out]
        if why == "modo":
            a = [x for x in a]
            a[a.index("--modo") + 1] = "certo"
        a += [x for x in extra if why == "opzioni"]
        S.send("continua", n, t, out + ".so", out + ".se", *a)
        r = wait_for(S, ("rifiutato", "avviato"), n)
        if r and r[0] == "avviato":
            r = wait_for(S, ("rifiutato", "fine", "sospeso"), n)
        if not r or r[0] != "rifiutato":
            R.error("protocollo: continuazione con %s diverso non rifiutata: %s" % (why, r))
        else:
            R.count("continuazioni non compatibili rifiutate")
        time.sleep(0.2)
        if alive(pid):
            R.error("protocollo: la sessione che ha rifiutato e' ancora viva")
    n = S.tag("c")
    S.send("continua", n, "nessuna", os.path.join(wd, n + ".so"), os.path.join(wd, n + ".se"), *args(3000, os.path.join(wd, n)))
    r = wait_for(S, ("rifiutato",), n)
    if not r or r[2] != "assente":
        R.error("protocollo: continuazione di una sessione inesistente: %s" % r)
    else:
        R.count("continuazioni di sessioni assenti rifiutate")
    for reused in (False, True):
        t, pid = paused(S, "p")
        if not t:
            continue
        out = os.path.join(wd, t)
        if reused:
            out = os.path.join(wd, "gia_usata")
            os.makedirs(out, exist_ok=True)
            with open(os.path.join(out, "esito.txt"), "w") as f:
                f.write("tentativo precedente\n")
        n = S.tag("c")
        before = files(out)
        S.send("continua", n, t, out + ".new.so", out + ".new.se", *args(3000, out))
        r = wait_for(S, ("avviato", "rifiutato"), n)
        if r and r[0] == "avviato":
            r = wait_for(S, ("rifiutato", "sospeso", "fine"), n)
        if not r or r[0] != "rifiutato" or r[2] != "uscita_gia_usata":
            R.error("continuazione nella cartella di un tentativo precedente accettata")
        else:
            R.count("cartelle gia usate rifiutate senza cancellare risultati")
            if files(out) != before:
                R.error("rifiuto della cartella usata ha modificato i risultati precedenti")
        S.send("abbandona", n)
    # A client may archive/delete an old attempt after consuming its files.
    # Make the old parent inaccessible: unlike racing rmtree, this fails
    # deterministically if accept() still resolves the old path again.
    retired = os.path.join(wd, "cartella_ritirata")
    os.makedirs(retired)
    old = os.path.join(retired, "tentativo")
    t = S.tag("ritirata")
    S.send("sessione", t, old + ".so", old + ".se", *args(1000, old))
    wait_for(S, ("avviato",), t)
    r = wait_for(S, ("sospeso", "fine"), t)
    if not r or r[0] != "sospeso":
        R.error("protocollo: prova della cartella ritirata senza sospensione")
    else:
        os.chmod(retired, 0)
        try:
            n = S.tag("dopo_ritirata")
            out = os.path.join(wd, n)
            S.send("continua", n, t, out + ".so", out + ".se", *args(3000, out))
            wait_for(S, ("avviato",), n)
            r = wait_for(S, ("sospeso", "fine", "rifiutato"), n)
            if not r or r[0] == "rifiutato":
                R.error("continuazione rifiutata con cartella precedente non accessibile: %s" % r)
            else:
                ref = out + "_fresh"
                run([A.solver, "risolvi"] + args(3000, ref))
                if compare(out, ref):
                    R.error("cartella precedente ritirata: file diversi dal lavoro da capo")
                else:
                    R.count("continuazioni indipendenti dalla cartella precedente ritirata")
                if r[0] == "sospeso":
                    S.send("abbandona", n)
                    wait_for(S, ("chiusa",), n)
        finally:
            os.chmod(retired, 0o700)
    t, pid = paused(S, "p")
    if t:
        S.send("abbandona", t)
        r = wait_for(S, ("chiusa",), t)
        if not r or alive(pid):
            R.error("protocollo: abbandona non ha chiuso la sessione: %s" % r)
        else:
            R.count("sessioni abbandonate")
    S.send("abbandona", "nessuna")
    if not wait_for(S, ("chiusa",), "nessuna"):
        R.error("protocollo: abbandona di una sessione inesistente senza risposta")
    # EOF with paused sessions: the server ends and kills them
    t1, p1 = paused(S, "p")
    t2, p2 = paused(S, "p")
    S.p.stdin.close()
    try:
        S.p.wait(timeout=60)
        time.sleep(0.2)
        if any(p and alive(p) for p in (p1, p2)):
            R.error("protocollo: sessioni sospese vive dopo la fine del servizio")
        else:
            R.count("servizio chiuso con sessioni sospese, nessun processo rimasto")
    except subprocess.TimeoutExpired:
        R.error("protocollo: il servizio non finisce con sessioni sospese")
        S.p.kill()
    # faults injected in the session
    S = Server([], env={"DAMA_SOLVER_GUASTO_SESSIONE": "muori"})
    t = S.tag("m")
    out = os.path.join(wd, t)
    S.send("sessione", t, out + ".so", out + ".se", *args(1000, out))
    r = wait_for(S, ("chiusa",), t)
    if not r:
        R.error("protocollo: sessione morta da sospesa senza `chiusa`")
    else:
        R.count("sessioni morte da sospese segnalate")
    S.close()
    S = Server([], env={"DAMA_SOLVER_GUASTO_SESSIONE": "spazzatura"})
    t, pid = paused(S, "z")
    if t:
        n = S.tag("c")
        S.send("continua", n, t, os.path.join(wd, n + ".so"), os.path.join(wd, n + ".se"), *args(3000, os.path.join(wd, n)))
        r = wait_for(S, ("rifiutato",), n)
        time.sleep(0.2)
        if not r or r[2] != "protocollo" or alive(pid):
            R.error("protocollo: risposta fuori protocollo non gestita: %s" % r)
        else:
            R.count("risposte fuori protocollo: sessione uccisa e continuazione rifiutata")
    S.close()
    # a plain `lavoro` is unchanged: `fine` and the same files as `risolvi`
    S = Server([])
    t = S.tag("l")
    out = os.path.join(wd, t)
    S.send("lavoro", t, out + ".so", out + ".se", *args(2000, out))
    r = wait_for(S, ("fine",), t)
    ref = os.path.join(wd, "ref")
    run([A.solver, "risolvi"] + args(2000, ref))
    if not r or compare(out, ref):
        R.error("protocollo: `lavoro` diverso da `risolvi`")
    else:
        R.count("lavori normali invariati")
    S.send("continua", "dopo_fine", t, ref + ".so", ref + ".se", *args(4000, ref + "_dopo"))
    r = wait_for(S, ("rifiutato",), "dopo_fine")
    if not r or r[2] != "assente":
        R.error("protocollo: continuazione dopo fine non rifiutata")
    else:
        R.count("continuazioni dopo fine rifiutate")
    S.close()


def main():
    global CERTS
    with Workdir("continuazione") as wd:
        CERTS = os.path.join(wd, "certificati")
        os.makedirs(CERTS)
        if os.environ.get("DAMA_CONTINUA_SOLO_BORDI"):
            adversarial_protocol(wd)
            return R.finish()
        if os.environ.get("DAMA_CONTINUA_SOLO_PROTOCOLLO"):
            protocol(wd)
            return R.finish()
        if os.environ.get("DAMA_CONTINUA_SOLO_CRESCITA"):
            growth_boundaries(wd)
        elif os.environ.get("DAMA_CONTINUA_SOLO_STACK"):
            stack_live_frames(wd)
        elif os.environ.get("DAMA_CONTINUA_SOLO_LUNGO"):
            large_budgets(wd)
        else:
            growth_boundaries(wd)
            small_steps(wd)
            certain_phase(wd)
            pause_scratch(wd)
            stack_live_frames(wd)
            if os.environ.get("DAMA_CONTINUA_LUNGO"):
                large_budgets(wd)
            if not os.environ.get("DAMA_CONTINUA_SOLO_PASSI"):
                graphs(wd)
                positions_without_db(wd)
                db = os.environ.get("DAMA_EGDB_DIR")
                if db:
                    positions_with_db(db)
                elenco, dbe = os.environ.get("DAMA_CONTINUA_ELENCO"), os.environ.get("DAMA_CONTINUA_DB")
                if elenco and dbe:
                    listed_positions(elenco, dbe)
                protocol(wd)
                adversarial_protocol(wd)
        res = verify_many(A.verify, VER)
        for (tipo, x, root, cert, gp, db, pk), (rc, first) in zip(VER, res):
            if rc != 0 or not first.startswith("VALIDO"):
                R.error("certificato rifiutato: %s %s %s: %s" % (tipo, x, root, first))
            else:
                R.count("certificati accettati da dama_verify")
    if any(os.environ.get(k) for k in ("DAMA_CONTINUA_SOLO_PASSI", "DAMA_CONTINUA_SOLO_LUNGO", "DAMA_CONTINUA_SOLO_STACK", "DAMA_CONTINUA_SOLO_CRESCITA")):
        return R.finish()
    for k in ("pause dentro una chiusura", "pause con risultati condizionali pendenti", "catene risolte dopo una continuazione",
              "catene mai risolte (abbandonate a fine budget)", "continuazioni uguali al lavoro da capo",
              "pause nella fase certo dopo indizio"):
        if not R.counts.get(k):
            R.error("copertura: nessun caso di '%s'" % k)
    return R.finish()


if __name__ == "__main__":
    sys.exit(main())
