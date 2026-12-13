"""Bench of the worker in the campaign regime (docs/worklog/WORKER_PER_JOB_COST.md).

Runs many solver jobs through `dama_solver servizio` (the fork server the
manager uses: database opened once, one forked child per job) with at most
--paralleli jobs at a time, and records for every job: outcome, the counters of
statistiche.txt, the hashes of the certificate (without its `generatore`
line), of figli.txt and of every child certificate, the child's rusage seen by
the server (user, system, peak RSS, wall from fork to exit) and, with
--memoria, the peaks of its Private and Pss memory sampled from
/proc/<pid>/smaps_rollup.

A *trial* is one configuration: budget, table and extra options, plus an
environment (one fork server per distinct environment):

    --prova "nome|budget|opzioni extra|K=V,K=V"

(the key SOLVER=<path> in the environment field runs that trial with another
executable: before and after binaries interleaved under the same load).

The jobs of all trials are interleaved in one shuffled order (fixed seed), so
that every trial runs under the same load: times are comparable between
trials. Then, with --verifica, the certificates are checked by
`dama_verify cert` (all of them, or only those that differ from the
reference of the same job: the trial with the same budget whose name ends
with --riferimento, e.g. `t4096`).

    python3 -I -B banco_lavoratore.py --solver S --db DIR --lista L [--solo id,...] \
        --obiettivi W,B --opzioni "..." --prova "a|100000|--mib-tabella 4096|" ... \
        --paralleli 28 --tmp DIR --tsv out.tsv [--memoria] [--verifica V [--riferimento a]] \
        [--tieni] [--seme 1]
    python3 -I -B banco_lavoratore.py --riassunto out.tsv [--riferimento a]

List: `<id> <fen> ...` (the format of manager/bench/candidati.txt). Untrusted
tool: measurements only. Use only on a cluster node reserved for it.
"""

import argparse
import hashlib
import os
import random
import shutil
import statistics
import subprocess
import sys
import threading
import time

STAT = ["espansioni", "tt_inserimenti", "tt_sostituzioni_copie", "tt_sostituzioni_terminali",
        "tt_sostituzioni_aperte", "inserimenti_falliti", "tt_occupazione_finale", "tt_capacita", "tt_byte",
        "archivio_np", "archivio_pe", "archivio_byte_picco", "pendenti_byte_picco", "pendenti_max",
        "profondita_max", "riespansioni", "chiusure", "letture_database",
        "tempo_ricerca", "tempo_chiusure", "tempo_estrazione", "tempo_scrittura", "tempo_autoverifica",
        "tempo_figli", "tempo_fsync", "tempo_totale", "tempo_cpu_utente", "tempo_cpu_sistema",
        "certificato_byte", "autoverifica_record", "figli_certificati", "figli_record", "figli_byte",
        "memoria_picco_rss", "memoria_tabella_residente", "memoria_archivio_allocata",
        "memoria_tabella_condivisa", "database_indice_byte"]
COLS = (["prova", "id", "obiettivo", "budget", "opzioni", "codice", "esito", "motivo", "cert", "figli_txt",
         "figli_cert", "utente_s", "sistema_s", "rss_kib", "parete_s", "fault_minori", "fork_s", "privata_max", "pss_max", "anon_huge_max",
         "privata_sporca_max", "pss_anon_max", "pss_file_max", "stat_core", "esito_sha"]
        + STAT + ["verifica"])


def leggi_kv(percorso):
    out = {}
    try:
        with open(percorso) as f:
            for r in f:
                k, _, v = r.rstrip("\n").partition(" ")
                out[k] = v
    except OSError:
        pass
    return out


def sha_senza_generatore(percorso):
    with open(percorso, "rb") as f:
        b = f.read()
    if percorso.endswith(".txt"):
        b = b"\n".join(r for r in b.split(b"\n") if not r.startswith(b"generatore "))
    return hashlib.sha256(b).hexdigest()


def sha_file(percorso):
    try:
        with open(percorso, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return "-"


def leggi_lista(percorso, solo):
    out = []
    for r in open(percorso):
        t = r.split("#")[0].split()
        if len(t) >= 2 and (not solo or t[0] in solo):
            out.append((t[0], t[1]))
    return out


class Servizio:
    """One `dama_solver servizio` process; requests and replies are lines (main.cpp)."""

    def __init__(self, argv, env):
        self.p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1, env=env)
        r = self.p.stdout.readline().split()
        if not r or r[0] != "pronto":
            raise SystemExit("servizio non pronto: %r" % r)
        self.fine = {}  # tag -> fields
        self.pid = {}   # tag -> child pid
        self.cv = threading.Condition()
        threading.Thread(target=self._leggi, daemon=True).start()

    def _leggi(self):
        for r in self.p.stdout:
            t = r.split()
            with self.cv:
                if t and t[0] == "avviato":
                    self.pid[t[1]] = int(t[2])
                elif t and t[0] == "fine":
                    self.fine[t[1]] = t[2:]
                self.cv.notify_all()

    def invia(self, campi):
        self.p.stdin.write("\t".join(campi) + "\n")
        self.p.stdin.flush()

    def chiudi(self):
        self.p.stdin.close()
        self.p.wait()


def leggi_smaps(pid):
    v = {}
    try:
        with open("/proc/%d/smaps_rollup" % pid) as f:
            for r in f:
                t = r.split()
                if len(t) >= 2 and t[0].endswith(":"):
                    v[t[0][:-1]] = int(t[1])
    except (OSError, ValueError):
        return None
    return v


def esegui(a):
    lista = leggi_lista(a.lista, set(a.solo.split(",")) if a.solo else None)
    goals = a.obiettivi.split(",")
    prove = []
    for s in a.prova:
        parti = (s.split("|") + ["", "", "", ""])[:4]
        nome, budget, extra, env = parti
        envd = dict(x.split("=", 1) for x in env.split(",") if x)
        prove.append((nome, int(float(budget)), extra.split(), envd))
    if a.coppie:
        cp = [tuple(x.split(":")) for x in a.coppie.split(",") if x]
        fens = dict(leggi_lista(a.lista, None))
        lavori = [(p, i, fens[i], g) for p in prove for (i, g) in cp]
    else:
        lavori = [(p, i, fen, g) for p in prove for (i, fen) in lista for g in goals]
    random.Random(a.seme).shuffle(lavori)
    envs = {}
    for p in prove:
        envs.setdefault(tuple(sorted(p[3].items())), None)
    db = ["--db", "kingsrow2", a.db] if a.db else []
    serv = {}
    for k in envs:
        env = dict(os.environ)
        env.update(dict(k))
        solver = env.pop("SOLVER", a.solver)  # a trial may name its own executable
        serv[k] = Servizio([solver, "servizio"] + db, env)
    os.makedirs(a.tmp, exist_ok=True)
    comune = a.opzioni.split()
    righe = []
    attivi = {}  # tag -> (servizio, job, out, t0)
    picchi = {}  # tag -> [priv, pss, anonhuge]
    stop = threading.Event()

    def campiona():
        while not stop.is_set():
            for tag, (sv, *_r) in list(attivi.items()):
                pid = sv.pid.get(tag)
                if pid is None:
                    continue
                m = leggi_smaps(pid)
                if not m:
                    continue
                # Private_Clean is mostly pages of the mapped database files touched by
                # this child only: page cache, not memory of the worker. The worker's own
                # memory is the anonymous one (table, archive, PEND, heap, copied pages).
                pv = m.get("Private_Clean", 0) + m.get("Private_Dirty", 0)
                pk = picchi.setdefault(tag, [0, 0, 0, 0, 0, 0])
                pk[3] = max(pk[3], m.get("Private_Dirty", 0))
                pk[4] = max(pk[4], m.get("Pss_Anon", 0))
                pk[5] = max(pk[5], m.get("Pss_File", 0))
                pk[0] = max(pk[0], pv)
                pk[1] = max(pk[1], m.get("Pss", 0))
                pk[2] = max(pk[2], m.get("AnonHugePages", 0))
            stop.wait(a.intervallo)

    if a.memoria:
        threading.Thread(target=campiona, daemon=True).start()
    coda = list(enumerate(lavori))
    t_inizio = time.monotonic()
    fatti = 0
    while coda or attivi:
        while coda and len(attivi) < a.paralleli:
            n, (p, i, fen, g) = coda.pop(0)
            nome, budget, extra, env = p
            tag = "%s.%s.%s" % (nome, i, g)
            out = os.path.join(a.tmp, nome, "%s_%s" % (i, g))
            shutil.rmtree(out, ignore_errors=True)
            os.makedirs(out)
            argv = (["--obiettivo", g, "--fen", fen] + db + ["--max-espansioni", str(budget), "--certificati-figli"]
                    + comune + extra + ["--uscita", out])
            sv = serv[tuple(sorted(env.items()))]
            attivi[tag] = (sv, (p, i, fen, g), out, time.monotonic())
            sv.invia(["lavoro", tag, os.path.join(out, "stdout"), os.path.join(out, "stderr")] + argv)
        finiti = []
        for tag, (sv, job, out, t0) in attivi.items():
            with sv.cv:
                f = sv.fine.pop(tag, None)
            if f is not None:
                finiti.append((tag, sv, job, out, f))
        if not finiti:
            with list(serv.values())[0].cv:
                list(serv.values())[0].cv.wait(0.05)
            continue
        for tag, sv, job, out, f in finiti:
            del attivi[tag]
            p, i, fen, g = job
            pk = picchi.pop(tag, [0, 0, 0, 0, 0, 0])
            righe.append(raccogli(p, i, g, out, f, pk, a))
            fatti += 1
            if fatti % 50 == 0:
                print("  %d/%d lavori, %.0f s, carico %s" % (fatti, len(lavori), time.monotonic() - t_inizio,
                                                          open("/proc/loadavg").read().split()[0]), flush=True)
    stop.set()
    for s in serv.values():
        s.chiudi()
    if a.verifica:
        verifica(a, righe)
    with open(a.tsv, "w") as f:
        f.write("\t".join(COLS) + "\n")
        for r in righe:
            f.write("\t".join(str(r.get(c, "-")) for c in COLS) + "\n")
    print("%d lavori in %.0f s -> %s" % (len(righe), time.monotonic() - t_inizio, a.tsv), flush=True)
    riassunto(righe, a.riferimento)
    return confronta(righe, a.uguali)


def raccogli(p, i, g, out, f, pk, a):
    nome, budget, extra, env = p
    st = leggi_kv(os.path.join(out, "statistiche.txt"))
    es = leggi_kv(os.path.join(out, "esito.txt"))
    r = {"prova": nome, "id": i, "obiettivo": g, "budget": budget, "opzioni": "_".join(extra) or "-",
         "codice": f[0], "utente_s": f[1], "sistema_s": f[2], "rss_kib": f[3], "parete_s": f[4],
         "fault_minori": f[5] if len(f) > 5 else "-", "fork_s": f[7] if len(f) > 7 else "-",
         "privata_max": pk[0], "pss_max": pk[1], "anon_huge_max": pk[2], "privata_sporca_max": pk[3],
         "pss_anon_max": pk[4], "pss_file_max": pk[5],
         "esito": es.get("esito", "?"), "motivo": es.get("motivo", "-").replace(" ", "_") or "-"}
    for k in STAT:
        r[k] = st.get(k, "-")
    cert = es.get("certificato", "").split()
    r["cert"] = sha_senza_generatore(os.path.join(out, cert[0])) if cert else "-"
    r["cert_file"] = os.path.join(out, cert[0]) if cert else None
    r["figli_txt"] = sha_file(os.path.join(out, "figli.txt"))
    fd = os.path.join(out, "figli")
    fc = []
    if os.path.isdir(fd):
        for n in sorted(os.listdir(fd)):
            fc.append(sha_senza_generatore(os.path.join(fd, n))[:16])
    r["figli_cert"] = hashlib.sha256(" ".join(sorted(fc)).encode()).hexdigest()[:32] if fc else "-"
    # whole statistiche.txt without times, memory and the table's size (the
    # counters of the search), and esito.txt: for comparisons file by file
    try:
        with open(os.path.join(out, "statistiche.txt")) as fs:
            core = [l for l in fs if not l.startswith(("tempo_", "memoria_", "impronta ", "database_indice_byte ",
                                                       "tt_capacita ", "tt_byte "))]
        r["stat_core"] = hashlib.sha256("".join(core).encode()).hexdigest()[:32]
    except OSError:
        r["stat_core"] = "-"
    r["esito_sha"] = sha_file(os.path.join(out, "esito.txt"))[:32]
    r["fen"] = None
    if not a.tieni and not a.verifica:
        shutil.rmtree(out, ignore_errors=True)
    return r


def verifica(a, righe):
    fen = {i: f for i, f in leggi_lista(a.lista, None)}
    rif = riferimenti(righe, a.riferimento)
    compiti = []
    for r in righe:
        if not r.get("cert_file"):
            r["verifica"] = "-"
            continue
        k = (str(r["budget"]), r["id"], r["obiettivo"])
        if k in rif and rif[k] is not r and rif[k]["cert"] == r["cert"]:
            r["verifica"] = "uguale_al_riferimento"
            continue
        compiti.append(r)
    print("verifica di %d certificati" % len(compiti), flush=True)
    sem = threading.Semaphore(a.paralleli)

    def uno(r):
        with sem:
            cmd = [a.verify, "cert", "--richiesta", r["esito"], r["obiettivo"], fen[r["id"]]]
            if a.db:
                cmd += ["--db", "kingsrow2", a.db]
            cmd.append(r["cert_file"])
            p = subprocess.run(cmd, capture_output=True, text=True)
            t = (p.stdout + p.stderr).split()
            r["verifica"] = t[0] if p.returncode == 0 and t else "RIFIUTATO_%s" % "_".join(t[:3])

    th = [threading.Thread(target=uno, args=(r,)) for r in compiti]
    for t in th:
        t.start()
    for t in th:
        t.join()
    if not a.tieni:
        for r in righe:
            if r.get("cert_file"):
                shutil.rmtree(os.path.dirname(r["cert_file"]), ignore_errors=True)


def riferimenti(righe, suffisso):
    """(budget, id, goal) -> row of the reference trial (same budget, name ending with suffisso)."""
    rif = {}
    if suffisso:
        for r in righe:
            if r["prova"].endswith(suffisso):
                rif[(str(r["budget"]), r["id"], r["obiettivo"])] = r
    return rif


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def riassunto(righe, riferimento=None):
    per = {}
    for r in righe:
        per.setdefault(r["prova"], []).append(r)
    rif = riferimenti(righe, riferimento)
    print("prova            n  risolti  =rif  esp_M   ins/esp sost/esp  utente_s sistema_s  sist%  "
          "parete_s ricerca_s fuori_s  figli_s  autov_s  fsync_s  tab_res_MiB anon_max_MiB rss_max_MiB  archMiB  verifica")
    for nome in sorted(per, key=lambda n: (min(int(r["budget"]) for r in per[n]), n)):
        rs = per[nome]
        n = len(rs)
        sol = sum(1 for r in rs if r["esito"] in ("NON_PERDE", "PERDE"))
        K = lambda r: (str(r["budget"]), r["id"], r["obiettivo"])
        same = sum(1 for r in rs if K(r) in rif and rif[K(r)]["cert"] == r["cert"] and
                   rif[K(r)]["espansioni"] == r["espansioni"] and rif[K(r)]["esito"] == r["esito"])
        S = lambda k: sum(num(r.get(k)) for r in rs)
        esp = S("espansioni")
        ins = S("tt_inserimenti")
        sost = S("tt_sostituzioni_copie") + S("tt_sostituzioni_terminali") + S("tt_sostituzioni_aperte")
        ut, sy, wall = S("utente_s"), S("sistema_s"), S("parete_s")
        ric = S("tempo_ricerca") / 1e6
        fuori = sum(num(r["parete_s"]) - num(r["tempo_totale"]) / 1e6 for r in rs)
        figli = S("tempo_figli") / 1e6
        autov = S("tempo_autoverifica") / 1e6
        fs = S("tempo_fsync") / 1e6
        tab = max(num(r.get("memoria_tabella_residente")) for r in rs) / 2**20
        priv = max(num(r.get("pss_anon_max", r.get("privata_max"))) for r in rs) / 1024
        rss = max(num(r.get("rss_kib")) for r in rs) / 1024
        arch = max(num(r.get("memoria_archivio_allocata")) for r in rs) / 2**20
        ver = {}
        for r in rs:
            ver[r.get("verifica", "-")] = ver.get(r.get("verifica", "-"), 0) + 1
        print("%-14s %4d %7d %5s %7.1f %8.2f %8.3f %9.1f %9.1f %5.0f%% %9.1f %9.1f %7.1f %8.1f %8.1f %8.2f %12.0f %12.0f %11.0f %8.0f  %s" % (
            nome, n, sol, same if rif else "-", esp / 1e6, ins / max(esp, 1), sost / max(esp, 1), ut, sy,
            100 * sy / max(ut + sy, 1e-9), wall, ric, fuori, figli, autov, fs, tab, priv, rss, arch,
            " ".join("%s:%d" % kv for kv in sorted(ver.items()))), flush=True)


CAMPI_UGUALI = ("esito", "motivo", "cert", "figli_txt", "figli_cert", "stat_core", "esito_sha", "espansioni")


def confronta(righe, coppie):
    """--uguali A=B: every job of trial A must have, in trial B, the same outcome, certificate,
    children certificates, figli.txt, esito.txt and counters. Returns the number of differences."""
    diff = 0
    per = {}
    for r in righe:
        per[(r["prova"], str(r["budget"]), r["id"], r["obiettivo"])] = r
    for c in coppie:
        x, y = c.split("=")
        n = d = 0
        for (p, b, i, g), r in sorted(per.items()):
            if p != x:
                continue
            o = per.get((y, b, i, g))
            if o is None:
                continue
            n += 1
            bad = [k for k in CAMPI_UGUALI if r.get(k) != o.get(k)]
            if bad:
                d += 1
                print("DIVERSI %s %s %s %s: %s" % (x, y, i, g, " ".join(bad)))
        print("uguali %s = %s: %d lavori confrontati, %d diversi" % (x, y, n, d), flush=True)
        diff += d + (0 if n else 1)
    return diff


def leggi_tsv(percorso):
    with open(percorso) as f:
        cols = f.readline().rstrip("\n").split("\t")
        return [dict(zip(cols, r.rstrip("\n").split("\t"))) for r in f]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--solver")
    ap.add_argument("--verify")
    ap.add_argument("--db")
    ap.add_argument("--lista")
    ap.add_argument("--solo", default="")
    ap.add_argument("--coppie", default="", help="id:obiettivo,... instead of --solo/--obiettivi")
    ap.add_argument("--obiettivi", default="W,B")
    ap.add_argument("--opzioni", default="")
    ap.add_argument("--prova", action="append", default=[])
    ap.add_argument("--paralleli", type=int, default=28)
    ap.add_argument("--tmp")
    ap.add_argument("--tsv")
    ap.add_argument("--memoria", action="store_true")
    ap.add_argument("--intervallo", type=float, default=1.0)
    ap.add_argument("--verifica", action="store_true")
    ap.add_argument("--riferimento")
    ap.add_argument("--tieni", action="store_true")
    ap.add_argument("--seme", type=int, default=1)
    ap.add_argument("--riassunto")
    ap.add_argument("--uguali", action="append", default=[],
                    help="A=B: the jobs of trial A must give the same files as in trial B (exit 1 otherwise)")
    a = ap.parse_args()
    if a.riassunto:
        rr = leggi_tsv(a.riassunto)
        riassunto(rr, a.riferimento)
        return 1 if confronta(rr, a.uguali) else 0
    if a.verifica and not a.verify:
        ap.error("--verifica richiede --verify")
    return 1 if esegui(a) else 0


if __name__ == "__main__":
    sys.exit(main())
