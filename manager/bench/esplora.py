"""Single-job exploration of candidate roots, with per-process costs.

Runs `dama_solver risolvi` on every (position, goal, variant) of a list with at
most --paralleli processes at a time, each in its own output folder, and
records per job: outcome, counters and times of statistiche.txt, the wall time
seen from outside (process creation to exit), user/system CPU and peak RSS of
the process (os.wait4). Then, with --verifica, every certificate written
(main and children, 6.9) is checked with `dama_verify cert` (same pool), again
with wall, CPU and peak RSS per check.

    python3 -I -B esplora.py --solver S --verify V --db DIR --lista candidati.txt \
        --obiettivi W,B --variante costante= --variante "mobilita=--iniz mobilita" \
        --budget 10000000 --mib-tabella 4096 --paralleli 28 --tmp DIR \
        --tsv lavori.tsv [--verifica verifiche.tsv] [--tieni]

Untrusted tool (measurements only).
"""

import argparse
import os
import shutil
import subprocess
import sys
import time

CAMPI_STAT = ["espansioni", "profondita_max", "letture_database", "tempo_ricerca", "tempo_chiusure",
              "tempo_estrazione", "tempo_scrittura", "tempo_autoverifica", "tempo_totale",
              "memoria_picco_rss", "tt_byte", "database_indice_byte", "certificato_byte",
              "figli_certificati", "figli_record", "figli_byte", "archivio_byte_picco"]


def leggi_kv(percorso):
    out = {}
    try:
        for r in open(percorso).read().splitlines():
            k, _, v = r.partition(" ")
            out[k] = v
    except OSError:
        pass
    return out


class Pool:
    """Runs argv lists with at most n processes; returns per-task wall and rusage."""

    def __init__(self, n):
        self.n = n

    def esegui(self, compiti, fine_cb):
        attivi = {}
        coda = list(compiti)
        while coda or attivi:
            while coda and len(attivi) < self.n:
                c = coda.pop(0)
                out = open(c["stdout"], "wb") if c.get("stdout") else subprocess.DEVNULL
                p = subprocess.Popen(c["argv"], stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                     env=c.get("env"))
                if out is not subprocess.DEVNULL:
                    out.close()
                attivi[p.pid] = (p, c, time.monotonic())
            pid, status, ru = os.wait4(-1, 0)
            if pid not in attivi:
                continue
            p, c, t0 = attivi.pop(pid)
            p.returncode = os.waitstatus_to_exitcode(status)
            fine_cb(c, {"wall": time.monotonic() - t0, "user": ru.ru_utime, "sys": ru.ru_stime,
                        "maxrss_kib": ru.ru_maxrss, "codice": p.returncode,
                        "minflt": ru.ru_minflt, "majflt": ru.ru_majflt})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--solver", required=True)
    ap.add_argument("--verify", required=True)
    ap.add_argument("--db")
    ap.add_argument("--lista", required=True)
    ap.add_argument("--solo", help="comma separated ids")
    ap.add_argument("--obiettivi", default="W,B")
    ap.add_argument("--variante", action="append", default=[])
    ap.add_argument("--budget", type=int, default=10 ** 7)
    ap.add_argument("--mib-tabella", type=int, default=4096)
    ap.add_argument("--modo", default="indizi")
    ap.add_argument("--paralleli", type=int, default=28)
    ap.add_argument("--tmp", required=True)
    ap.add_argument("--tsv", required=True)
    ap.add_argument("--verifica")
    ap.add_argument("--tieni", action="store_true")
    a = ap.parse_args()
    varianti = []
    for v in a.variante or ["base="]:
        nome, _, opz = v.partition("=")
        varianti.append((nome, opz.split()))
    solo = set(a.solo.split(",")) if a.solo else None
    pos = []
    for r in open(a.lista):
        t = r.split()
        if not t or t[0].startswith("#"):
            continue
        if solo is None or t[0] in solo:
            pos.append((t[0], t[1]))
    db = ["--db", "kingsrow2", a.db] if a.db else []
    os.makedirs(a.tmp, exist_ok=True)
    compiti = []
    for pid, fen in pos:
        for x in a.obiettivi.split(","):
            for nome, opz in varianti:
                d = os.path.join(a.tmp, "%s_%s_%s" % (pid, x, nome))
                shutil.rmtree(d, ignore_errors=True)
                os.makedirs(d)
                argv = [a.solver, "risolvi", "--obiettivo", x, "--fen", fen] + db + [
                    "--modo", a.modo, "--max-espansioni", str(a.budget), "--mib-tabella", str(a.mib_tabella),
                    "--certificati-figli"] + opz + ["--uscita", d]
                compiti.append({"argv": argv, "dir": d, "id": pid, "fen": fen, "x": x, "variante": nome,
                                "stdout": os.path.join(d, "stdout")})
    righe = []
    certs = []

    def fine(c, m):
        e = leggi_kv(os.path.join(c["dir"], "esito.txt"))
        s = leggi_kv(os.path.join(c["dir"], "statistiche.txt"))
        cert = e.get("certificato", "").split()
        r = [c["id"], c["fen"], c["x"], c["variante"], e.get("esito", "?"), e.get("motivo", "-"),
             "%.3f" % m["wall"], "%.3f" % m["user"], "%.3f" % m["sys"], str(m["maxrss_kib"]), str(m["minflt"]),
             str(m["codice"]), cert[4] if len(cert) > 4 else "-"]
        r += [s.get(k, "-") for k in CAMPI_STAT]
        righe.append(r)
        if len(cert) >= 3:
            certs.append((c, os.path.join(c["dir"], cert[0]), e.get("esito"), c["fen"], "principale"))
        try:
            for f in sorted(os.listdir(os.path.join(c["dir"], "figli"))):
                certs.append((c, os.path.join(c["dir"], "figli", f), None, None, "figlio"))
        except OSError:
            pass
        print("%s %s %s %s %s %.1fs" % (c["id"], c["x"], c["variante"], e.get("esito"), s.get("espansioni"),
                                        m["wall"]), flush=True)

    t0 = time.monotonic()
    Pool(a.paralleli).esegui(compiti, fine)
    print("lavori: %d in %.1f s" % (len(compiti), time.monotonic() - t0), flush=True)
    with open(a.tsv, "w") as f:
        f.write("\t".join(["id", "fen", "obiettivo", "variante", "esito", "motivo", "wall", "user", "sys",
                           "maxrss_kib", "minflt", "codice", "record"] + CAMPI_STAT) + "\n")
        for r in sorted(righe):
            f.write("\t".join(r) + "\n")
    if a.verifica:
        figli_di = {}
        compiti = []
        for c, f, esito, radice, genere in certs:
            if genere == "figlio":
                # root, type, goal from the certificate header (text) or figli.txt
                tipo = rad = None
                if f.endswith(".txt"):
                    for r in open(f):
                        t = r.split()
                        if t and t[0] == "tipo":
                            tipo = t[1]
                        elif t and t[0] == "radice":
                            rad = t[1]
                        if tipo and rad:
                            break
                if not (tipo and rad):
                    continue
                esito, radice = tipo, rad
            out = f + ".verifica"
            compiti.append({"argv": [a.verify, "cert", "--richiesta", esito, c["x"], radice] + db + [f],
                            "stdout": out, "file": f, "genere": genere, "c": c})
            figli_di.setdefault(c["dir"], 0)
        vr = []

        def fine_v(c, m):
            try:
                prima = open(c["stdout"]).readline().strip()
            except OSError:
                prima = "?"
            rec = 0
            if c["file"].endswith(".txt"):
                with open(c["file"], "rb") as fh:
                    for r in fh:
                        if r[:6] in (b"scelta", b"tutte ", b"foglia"):
                            rec += 1
            vr.append([c["c"]["id"], c["c"]["x"], c["c"]["variante"], c["genere"], os.path.basename(c["file"]),
                       str(os.path.getsize(c["file"])), str(rec), prima.split()[0] if prima else "?",
                       "%.3f" % m["wall"], "%.3f" % m["user"], "%.3f" % m["sys"], str(m["maxrss_kib"]),
                       str(m["minflt"])])
        t0 = time.monotonic()
        Pool(a.paralleli).esegui(compiti, fine_v)
        print("verifiche: %d in %.1f s" % (len(compiti), time.monotonic() - t0), flush=True)
        with open(a.verifica, "w") as f:
            f.write("\t".join(["id", "obiettivo", "variante", "genere", "file", "byte", "record", "verdetto",
                               "wall", "user", "sys", "maxrss_kib", "minflt"]) + "\n")
            for r in sorted(vr):
                f.write("\t".join(r) + "\n")
        nv = [r for r in vr if r[7] != "VALIDO"]
        print("non VALIDO: %d" % len(nv))
        for r in nv[:20]:
            print("  " + " ".join(r))
    if not a.tieni:
        shutil.rmtree(a.tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
