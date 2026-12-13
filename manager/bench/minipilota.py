"""Mini-pilot of the whole chain (docs/worklog/CHAIN_PROFILE.md): manager -> workers ->
certificates -> checker -> composition, on one node.

For every target of a list it creates a state folder, runs
`dama_gestore esegui --traccia` with P workers until the root is solved, no job
is left, or the time limit (then SIGTERM: the manager stops with code 5 and
kills its workers), while a sampler records every 2 s the memory of the
manager's process tree (RSS, PSS, private and shared pages from
/proc/<pid>/smaps_rollup), the node's free memory, load and CPU use, and every
20 s the bytes and files of the state folder. Then `analizza.py` turns the
trace and the state folder into the breakdown.

List lines (comments with #):
    <name> <FEN> <W|B> <costante|mobilita|raccomandata> <B0> <R> <D> [<minutes>]

`raccomandata` = the search options recommended for the pilot by
docs/worklog/LAB_1_INITIAL_ESTIMATES.md section 4 (OPZIONI_RACCOMANDATE).
--crea-opzioni adds options to `crea` (e.g. "--politica pn --budget-max 32000000").
After the run (docs/worklog/MANAGER_FOR_THE_PILOT.md): the root certificate is checked by
dama_verify in an empty folder holding only its closure; with --compatta the
state folder is then pruned (`dama_gestore compatta`) and measured again.

    python3 -I -B minipilota.py --lista minipilota.txt --solver S --verify V --egdb-tool E --db DIR \
        --processi 28 --mib-tabella 4096 --tmp $SCRATCH/mp --uscita $OUT/mp [--solo a,b] \
        [--esegui-opzioni "--esecutore servizio"] [--etichetta base]

Untrusted measurement tool. Everything big stays under --tmp; --uscita gets
summaries, traces (gzip) and reports only.
"""

import argparse
import gzip
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time

QUI = os.path.dirname(os.path.abspath(__file__))
GESTORE = os.path.join(QUI, "..", "dama_gestore.py")
sys.path.insert(0, QUI)
sys.path.insert(0, os.path.join(QUI, ".."))
import analizza  # noqa: E402
from gestore import durevole, foglie  # noqa: E402

OPZIONI_RACCOMANDATE = ("--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 "
                        "--epsilon 1/4 --mib-archivio 2048")


def verifica_isolata(a, stato, rap):
    """The root certificate checked in an empty folder holding only what it cites."""
    cert = rap.get("certificato")
    esito = rap.get("esito")
    if not cert or esito not in ("NON_PERDE", "PERDE"):
        return None
    sha = os.path.splitext(os.path.basename(cert))[0]
    dest = stato + ".isolata"
    shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(dest)
    percorsi = foglie.chiusura(sha, lambda s: durevole.trova_certificato(os.path.join(stato, "certificati"), s))
    for p in percorsi:
        shutil.copy(p, dest)
    cfg = {}
    for r in open(os.path.join(stato, "CONFIG")):
        k, _, v = r.rstrip("\n").partition(" ")
        cfg[k] = v
    t = time.monotonic()
    p = subprocess.run([a.verify, "cert", "--richiesta", esito, cfg["obiettivo"], cfg["radice"], "--db", "kingsrow2",
                        a.db, "--pacchetto", dest, os.path.join(dest, os.path.basename(percorsi[0]))],
                       capture_output=True, text=True)
    out = {"verdetto": (p.stdout.splitlines() or ["-"])[0], "certificati": len(percorsi),
           "byte": sum(os.path.getsize(x) for x in percorsi), "s": round(time.monotonic() - t, 2),
           "premesse": [r for r in p.stdout.splitlines() if r.startswith("PREMESSA")][:4]}
    shutil.rmtree(dest, ignore_errors=True)
    return out


def discendenti(pid):
    """pid and all its descendants (from /proc/*/stat)."""
    figli = {}
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            with open("/proc/%s/stat" % d) as f:
                s = f.read()
            pp = int(s[s.rfind(")") + 2:].split()[1])
        except (OSError, ValueError, IndexError):
            continue
        figli.setdefault(pp, []).append(int(d))
    out, coda = [], [pid]
    while coda:
        p = coda.pop()
        out.append(p)
        coda.extend(figli.get(p, []))
    return out


def smaps(pid):
    out = {}
    try:
        with open("/proc/%d/smaps_rollup" % pid) as f:
            for r in f:
                t = r.split()
                if len(t) >= 2 and t[0].endswith(":") and t[1].isdigit():
                    out[t[0][:-1]] = int(t[1])
        with open("/proc/%d/comm" % pid) as f:
            out["comm"] = f.read().strip()
    except OSError:
        return None
    return out


def cpu_nodo():
    with open("/proc/stat") as f:
        t = f.readline().split()[1:]
    v = [int(x) for x in t]
    idle = v[3] + v[4]
    return sum(v), idle


def meminfo():
    out = {}
    with open("/proc/meminfo") as f:
        for r in f:
            k, _, v = r.partition(":")
            out[k] = int(v.split()[0])
    return out


def dimensione(cartella):
    byte = n = 0
    per = {}
    for d, _, fs in os.walk(cartella):
        rel = os.path.relpath(d, cartella).split(os.sep)[0]
        for f in fs:
            try:
                b = os.lstat(os.path.join(d, f)).st_size
            except OSError:
                continue
            byte += b
            n += 1
            k = per.setdefault(rel, [0, 0])
            k[0] += b
            k[1] += 1
    return byte, n, per


class Campionatore(threading.Thread):
    def __init__(self, pid, stato, percorso):
        super().__init__(daemon=True)
        self.pid, self.stato = pid, stato
        self.f = open(percorso, "w")
        self.fine = threading.Event()
        self.t0 = time.monotonic()

    def run(self):
        k = 0
        c0 = cpu_nodo()
        while not self.fine.is_set():
            t = time.monotonic() - self.t0
            tot = {"Rss": 0, "Pss": 0, "Private_Dirty": 0, "Private_Clean": 0, "Shared_Clean": 0,
                   "Shared_Dirty": 0, "Pss_Anon": 0, "Pss_File": 0}
            n = 0
            per_comm = {}
            for p in discendenti(self.pid):
                s = smaps(p)
                if not s:
                    continue
                n += 1
                for key in tot:
                    tot[key] += s.get(key, 0)
                c = per_comm.setdefault(s["comm"], [0, 0, 0])
                c[0] += 1
                c[1] += s.get("Rss", 0)
                c[2] += s.get("Pss", 0)
            m = meminfo()
            c1 = cpu_nodo()
            occ = 1.0 - (c1[1] - c0[1]) / max(1, c1[0] - c0[0])
            c0 = c1
            with open("/proc/loadavg") as fl:
                carico = fl.read().split()[0]
            rec = {"t": round(t, 2), "processi": n, "kib": tot, "per_comm": per_comm,
                   "mem_disponibile_kib": m.get("MemAvailable"), "carico": float(carico), "cpu_occupata": round(occ, 4)}
            if k % 10 == 0:
                b, nf, per = dimensione(self.stato)
                rec["disco"] = {"byte": b, "file": nf, "per": per}
            self.f.write(json.dumps(rec) + "\n")
            self.f.flush()
            k += 1
            self.fine.wait(2.0)
        self.f.close()


def attendi_gestore(g, traccia, t0, limite, stallo):
    if not stallo:
        g.wait(timeout=limite)
        return None
    ultima_radice = 0.0
    posizione = 0
    while True:
        trascorso = time.monotonic() - t0
        if trascorso >= limite:
            return "tempo"
        try:
            g.wait(timeout=min(10, limite - trascorso))
            return None
        except subprocess.TimeoutExpired:
            pass
        try:
            with open(traccia, "rb") as f:
                f.seek(posizione)
                for riga in f:
                    if not riga.endswith(b"\n"):
                        break
                    posizione += len(riga)
                    campi = riga.split(b"\t", 2)
                    if len(campi) == 3 and campi[1] == b"radice":
                        ultima_radice = float(campi[0])
        except FileNotFoundError:
            pass
        if time.monotonic() - t0 - ultima_radice >= stallo:
            return "radice"


def esegui_obiettivo(a, nome, fen, x, iniz, b0, r, d, minuti):
    stato = os.path.join(a.tmp, nome)
    shutil.rmtree(stato, ignore_errors=True)
    out = os.path.join(a.uscita, nome)
    os.makedirs(out, exist_ok=True)
    # --mib-tabella 0: no table option here (e.g. --opzioni-lavoratore "--mib-tabella-max 4096")
    opz = "--mib-tabella %d" % a.mib_tabella if a.mib_tabella else ""
    if iniz == "mobilita":
        opz += " --iniz mobilita"
    elif iniz == "raccomandata":
        opz += " " + OPZIONI_RACCOMANDATE
    if a.opzioni_lavoratore:
        opz += " " + a.opzioni_lavoratore
    crea = [sys.executable, "-I", "-B", GESTORE, "crea", stato, "--obiettivo", x, "--fen", fen,
            "--db", "kingsrow2", a.db, "--egdb-tool", a.egdb_tool, "--budget", str(b0), "--tentativi", str(r),
            "--profondita", str(d), "--processi", str(a.processi), "--max-nodi", str(a.max_nodi),
            "--opzioni-lavoratore", opz.strip(), "--verificatore", a.verify, "--risolutore", a.solver]
    crea += a.crea_opzioni.split()
    if a.budget_max_fattore:
        crea += ["--budget-max", str(b0 * a.budget_max_fattore)]
    t = time.monotonic()
    p = subprocess.run(crea, capture_output=True, text=True)
    t_crea = time.monotonic() - t
    if p.returncode != 0:
        print("crea %s: %d %s %s" % (nome, p.returncode, p.stdout, p.stderr), flush=True)
        return None
    traccia = os.path.join(a.tmp, nome + ".traccia")
    if os.path.exists(traccia):
        os.unlink(traccia)
    esegui = [sys.executable, "-I", "-B", GESTORE, "esegui", stato, "--processi", str(a.processi),
              "--traccia", traccia] + a.esegui_opzioni.split()
    log = open(os.path.join(a.tmp, nome + ".stdout"), "w")
    err = open(os.path.join(out, "gestore.stderr"), "w")
    t0 = time.monotonic()
    g = subprocess.Popen(esegui, stdout=log, stderr=err, stdin=subprocess.DEVNULL)
    camp = Campionatore(g.pid, stato, os.path.join(a.tmp, nome + ".campioni"))
    camp.start()
    ferma_radice_min = getattr(a, "ferma_radice_min", 0)
    try:
        arresto = attendi_gestore(g, traccia, t0, minuti * 60, ferma_radice_min * 60)
    except subprocess.TimeoutExpired:
        arresto = "tempo"
    scaduto = arresto is not None
    if scaduto:
        g.send_signal(signal.SIGTERM)
        try:
            g.wait(timeout=120)
        except subprocess.TimeoutExpired:
            g.kill()
            g.wait()
    wall = time.monotonic() - t0
    camp.fine.set()
    camp.join()
    log.close()
    err.close()
    rapporto = {}
    try:
        for riga in open(os.path.join(stato, "rapporto.txt")).read().splitlines():
            k, _, v = riga.partition(" ")
            if k != "aperto":
                rapporto[k] = v
    except OSError:
        pass
    print("%s: codice %s, %.1f s%s, esito %s" % (nome, g.returncode, wall, " (tempo scaduto)" if scaduto else "",
                                                     rapporto.get("esito", "-")), flush=True)
    if arresto == "radice":
        print("%s: radice ferma da almeno %g minuti" % (nome, ferma_radice_min), flush=True)
    meta = {"nome": nome, "fen": fen, "obiettivo": x, "iniz": iniz, "B0": b0, "R": r, "D": d, "P": a.processi,
            "mib_tabella": a.mib_tabella, "minuti": minuti, "codice": g.returncode, "scaduto": scaduto,
            "wall": round(wall, 3), "crea_s": round(t_crea, 3), "esegui_opzioni": a.esegui_opzioni,
            "crea_opzioni": a.crea_opzioni, "etichetta": a.etichetta, "rapporto": rapporto}
    if ferma_radice_min:
        meta["arresto"] = arresto
    ris = analizza.analizza(stato, traccia, os.path.join(a.tmp, nome + ".campioni"), meta)
    ris["verifica_isolata"] = verifica_isolata(a, stato, rapporto)
    if os.environ.get('DAMA_GESTORE_CONTABILITA') == '1':
        import lavoro_sprecato
        accounting = lavoro_sprecato.analizza(stato, traccia)
        with open(os.path.join(out, 'spreco.json'), 'w') as f:
            json.dump(accounting, f, indent=1, sort_keys=True)
        ris['spreco'] = {k: v for k, v in accounting.items() if k not in ('divisioni', 'esecuzioni')}
    print("%s: certificato della radice in una cartella con la sola chiusura: %s" % (nome, ris["verifica_isolata"]),
          flush=True)
    if a.compatta and rapporto.get("esito") in ("NON_PERDE", "PERDE"):
        t = time.monotonic()
        p = subprocess.run([sys.executable, "-I", "-B", GESTORE, "compatta", stato], capture_output=True, text=True)
        b, nf, per = dimensione(stato)
        ris["dopo_compatta"] = {"codice": p.returncode, "byte": b, "file": nf, "per": per,
                                "s": round(time.monotonic() - t, 2)}
        # a restart of the pruned folder must prove the same root with no new alarm
        p = subprocess.run([sys.executable, "-I", "-B", GESTORE, "esegui", stato] + a.esegui_opzioni.split(),
                           capture_output=True, text=True)
        rap2 = {}
        for riga in open(os.path.join(stato, "rapporto.txt")).read().splitlines():
            k, _, v = riga.partition(" ")
            rap2[k] = v
        ris["dopo_compatta"]["ripartenza"] = {"codice": p.returncode, "stesso_certificato":
                                             rap2.get("certificato") == rapporto.get("certificato"),
                                             "allarmi": rap2.get("allarmi")}
        print("%s: dopo la potatura %s" % (nome, ris["dopo_compatta"]), flush=True)
    righe = ris.pop("righe_lavori")
    with gzip.open(os.path.join(out, "lavori.tsv.gz"), "wt") as f:
        f.write("\t".join(["id", "nodo", "modo", "budget", "tentativo", "esito", "uso", "wall", "user", "sys",
                           "maxrss_kib", "ricerca", "estrazione", "scrittura", "autoverifica", "totale",
                           "espansioni", "figli_cert", "cert_byte", "figli_byte", "rss_picco", "motivo"]) + "\n")
        for r in righe:
            f.write("\t".join(str(x) for x in r) + "\n")
    with gzip.open(os.path.join(out, "registro.log.gz"), "wt") as f:
        d = os.path.join(stato, "registro")
        for nf in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            f.write(open(os.path.join(d, nf)).read())
    from gestore.principale import carica_stato
    logico, _ = carica_stato(stato)
    with gzip.open(os.path.join(out, "decisioni.txt.gz"), "wt") as f:
        f.write("\n".join(logico.ordine_lavori) + "\n")
    with open(os.path.join(out, "riassunto.json"), "w") as f:
        json.dump(ris, f, indent=1, sort_keys=True)
    for src, dst in ((traccia, "traccia.tsv.gz"), (os.path.join(a.tmp, nome + ".campioni"), "campioni.jsonl.gz")):
        try:
            with open(src, "rb") as fi, gzip.open(os.path.join(out, dst), "wb") as fo:
                shutil.copyfileobj(fi, fo)
        except OSError:
            pass
    for f in ("rapporto.txt", "CONFIG"):
        try:
            shutil.copy(os.path.join(stato, f), os.path.join(out, f))
        except OSError:
            pass
    if not a.tieni:
        shutil.rmtree(stato, ignore_errors=True)
    return ris


def main():
    global GESTORE
    ap = argparse.ArgumentParser()
    ap.add_argument("--lista", required=True)
    ap.add_argument("--solo")
    ap.add_argument("--solver", required=True)
    ap.add_argument("--gestore", help="manager entry point for a frozen before/after comparison")
    ap.add_argument("--verify", required=True)
    ap.add_argument("--egdb-tool", required=True)
    ap.add_argument("--db", required=True)
    ap.add_argument("--processi", type=int, default=28)
    ap.add_argument("--mib-tabella", type=int, default=4096)
    ap.add_argument("--max-nodi", type=int, default=10000)
    ap.add_argument("--opzioni-lavoratore", default="")
    ap.add_argument("--esegui-opzioni", default="")
    ap.add_argument("--crea-opzioni", default="")
    ap.add_argument("--budget-max-fattore", type=int, default=0,
                    help="policy pn: --budget-max = B0 of the target times this factor")
    ap.add_argument("--compatta", action="store_true", help="prune the solved state folder and measure it again")
    ap.add_argument("--etichetta", default="base")
    ap.add_argument("--minuti", type=float, default=10.0, help="default time limit per target")
    ap.add_argument("--ferma-radice-min", type=int, choices=range(0, 31), default=0, metavar="0..30",
                    help="stop after this many minutes without a new radice line (0: off)")
    ap.add_argument("--tmp", required=True)
    ap.add_argument("--uscita", required=True)
    ap.add_argument("--tieni", action="store_true")
    a = ap.parse_args()
    if a.gestore:
        GESTORE = os.path.abspath(a.gestore)
    a.solver, a.verify, a.egdb_tool = (os.path.abspath(p) for p in (a.solver, a.verify, a.egdb_tool))
    os.makedirs(a.tmp, exist_ok=True)
    os.makedirs(a.uscita, exist_ok=True)
    solo = set(a.solo.split(",")) if a.solo else None
    tutti = []
    for riga in open(a.lista):
        t = riga.split("#", 1)[0].split()
        if not t:
            continue
        if solo is not None and t[0] not in solo:
            continue
        nome, fen, x, iniz, b0, r, d = t[:7]
        minuti = float(t[7]) if len(t) > 7 else a.minuti
        ris = esegui_obiettivo(a, nome, fen, x, iniz, int(b0), int(r), int(d), minuti)
        if ris:
            tutti.append(ris)
    with open(os.path.join(a.uscita, "riassunti.json"), "w") as f:
        json.dump(tutti, f, indent=1, sort_keys=True)
    print(analizza.tabella(tutti), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
