#!/usr/bin/env python3
"""docs/worklog/BOOK_EXITS.md, "Pilot test on the hard exits": the fixed queue of hard exits,
the enlarged sample, the trajectory sampler run beside the manager, and the trajectory tables.

    pilota_uscite.py coda --non-risolti NR.txt --gestore G1.txt [G2 ...] --seme S --uscita Q.txt
        the fixed queue (minipilota list format), in the order of the pilot's rules
    pilota_uscite.py campione --popolazione U.tsv --gia L.txt --seme S --per-strato 200 --uscita L2.txt
        200 exits of kind A per goal x stratum 17-18, 19-20, 21-22: the 40 already measured plus
        new ones (all at --tabella MiB)
    pilota_uscite.py estendi --risultati J.json [...] --coda Q.txt --seme S --per-obiettivo 3
        exits of the enlarged sample unresolved at 1e8, at 19-22 pieces, not in the queue:
        per goal the first N of a seeded shuffle (rule fixed before the results)
    pilota_uscite.py traiettoria --pid P --stato DIR --traccia T --uscita F.tsv [--ogni 180]
        (on the node) every --ogni seconds: wall, CPU seconds received by the process tree of P,
        load, the manager's graph and jobs from a read-only replay of DIR, slots busy
    pilota_uscite.py analizza DIR [...]
        per target (folders written by tools/libro/cluster/uscite_03_pilota.sh): outcome,
        expansions done, CPU received, starved or not, and the trajectory in 10-minute steps
Untrusted measurement tool, standard library only (plus manager/gestore for the replay).
"""

import argparse
import gzip
import json
import os
import random
import signal
import sys
import time

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, QUI)


# ------------------------------------------------------------------ queue and sample

def leggi_nr(p):
    out = []
    for r in open(p):
        t = r.split()
        if len(t) >= 5:
            out.append(dict(job=t[0], goal=t[1], tipo=t[2], strato=t[3], fen=t[4]))
    return out


def cmd_coda(a):
    nr = leggi_nr(a.non_risolti)
    gia = set()
    for g in a.gestore:
        for r in open(g):
            if r.split():
                gia.add(r.split()[0])
    rng = random.Random(a.seme)
    riga = lambda d: "%s %s %s raccomandata 1000000 2 2" % (d["job"], d["fen"], d["goal"])
    per_id = {d["job"]: d for d in nr}
    coda = []
    # 1. the exits already known open, in the coordinator's order
    for j in ("AW_21_22_35", "AW_19_20_28", "AB_21_22_10"):
        coda.append(per_id[j])
    # 2. White exits of kind A at 19-22 unresolved at 1e8 never sent to the manager
    g2 = sorted((d for d in nr if d["goal"] == "W" and d["tipo"] == "A" and d["strato"] in ("19-20", "21-22")
                 and d["job"] not in gia), key=lambda d: d["job"])
    rng.shuffle(g2)
    coda += g2
    # 3. three White and three Black exits of kind A at 23-24 (alternating), then three of kind B at 19-22
    g3 = {}
    for x in "WB":
        c = sorted((d for d in nr if d["goal"] == x and d["tipo"] == "A" and d["strato"] == "23-24"),
                   key=lambda d: d["job"])
        rng.shuffle(c)
        g3[x] = c[:3]
    for i in range(3):
        coda += [g3["W"][i], g3["B"][i]]
    gb = sorted((d for d in nr if d["tipo"] == "B" and d["strato"] in ("19-20", "21-22")), key=lambda d: d["job"])
    rng.shuffle(gb)
    coda += gb[:3]
    with open(a.uscita, "w") as f:
        f.write("\n".join(riga(d) for d in coda) + "\n")
    for i, d in enumerate(coda):
        print("%2d %s %s %s %s" % (i + 1, d["job"], d["goal"], d["tipo"], d["strato"]))
    return 0


def cmd_coda2(a):
    """docs/worklog/BOOK_EXITS.md 9: the fixed queue of hard exits of the cost-optimal skeleton
    (dama-scheletri candidati_gestore.txt: name goal kind pieces 'pezzi' FEN), drawn per cell with
    a seed, White first, the piece bands alternating."""
    celle = {}
    for r in open(a.candidati):
        t = r.split()
        if len(t) < 6 or t[0].startswith("#"):
            continue
        n = int(t[3])
        banda = "%d-%d" % (n - 1 + n % 2, n + n % 2)
        celle.setdefault((t[1], t[2], banda), []).append((t[0], t[5], t[1]))
    rng = random.Random(a.seme)
    scelte = {}
    for k in sorted(celle):
        c = sorted(celle[k])
        rng.shuffle(c)
        scelte[k] = c
    ordine = [("W", "A", "19-20"), ("W", "A", "21-22"), ("W", "A", "17-18"), ("W", "A", "23-24")] * 2 +         [("W", "A", "19-20"), ("W", "A", "21-22"), ("W", "B", "17-18"), ("W", "A", "19-20"), ("W", "A", "21-22"),
         ("B", "A", "19-20"), ("B", "A", "21-22"), ("B", "A", "23-24"), ("B", "A", "19-20"), ("B", "A", "21-22")]
    out = []
    for k in ordine:
        nome, fen, x = scelte[k].pop(0)
        out.append("%s %s %s raccomandata 1000000 2 2" % (nome, fen, x))
        print("%2d %s %s %s %s" % (len(out), nome, k[0], k[1], k[2]))
    with open(a.uscita, "w", newline="\n") as f:
        f.write("\n".join(out) + "\n")
    return 0


def cmd_campione(a):
    from libro import COLONNE_USCITE, strato
    pop = {}
    for r in open(a.popolazione):
        if r.startswith("#") or r.startswith("goal\t"):
            continue
        d = dict(zip(COLONNE_USCITE, r.rstrip("\n").split("\t")))
        if d["tipo"] == "A":
            pop.setdefault((d["goal"], strato(int(d["pezzi"]))), []).append(d)
    gia = {}
    for r in open(a.gia):
        t = r.split()
        if t and t[0][0] == "A":
            gia[t[0]] = t[1]
    rng = random.Random(a.seme)
    out = []
    for x in "WB":
        for st in ("17-18", "19-20", "21-22"):
            vecchi = sorted(j for j in gia if j[1] == x and j[3:].startswith(st.replace("-", "_")))
            fen_v = {gia[j] for j in vecchi}
            cand = sorted((d for d in pop[(x, st)] if d["fen"] not in fen_v), key=lambda d: d["fen"])
            nuovi = rng.sample(cand, min(a.per_strato - len(vecchi), len(cand)))
            g = "G%s_%s" % (x, st)
            for j in vecchi:
                out.append("%s %s %s indizi completo - %d tabella=%d secondi=%d gruppo=%s" % (
                    "G" + j, gia[j], x, a.budget, a.tabella, a.secondi, g))
            for i, d in enumerate(nuovi):
                out.append("%s %s %s indizi completo - %d tabella=%d secondi=%d gruppo=%s" % (
                    "GN%s_%s_%03d" % (x, st.replace("-", "_"), i), d["fen"], x, a.budget, a.tabella, a.secondi, g))
            print("%s %s: %d gia misurate + %d nuove (popolazione %d)" % (x, st, len(vecchi), len(nuovi), len(pop[(x, st)])))
    with open(a.uscita, "w") as f:
        f.write("\n".join(out) + "\n")
    return 0


def cmd_estendi(a):
    from libro import strato
    rows = {}
    for p in a.risultati:
        for r in json.load(open(p))["rows"]:
            rows[r["job"]] = r
    in_coda = {r.split()[1] for r in open(a.coda) if r.split()}
    rng = random.Random(a.seme)
    agg = []
    for x in "WB":
        c = sorted((r for r in rows.values() if r["goal"] == x and r["esito"] not in ("NON_PERDE", "PERDE", "PERDE_INDIZIO")
                    and r["group"].split("_")[-1] in ("19-20", "21-22") and r["fen"] not in in_coda),
                   key=lambda r: r["job"])
        rng.shuffle(c)
        agg += c[:a.per_obiettivo]
    for r in agg:
        print("%s %s %s raccomandata 1000000 2 2" % (r["job"], r["fen"], r["goal"]))
    return 0


# ------------------------------------------------------------------ trajectory sampler (on the node)

def discendenti(pid):
    figli = {}
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            s = open("/proc/%s/stat" % d).read()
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


def cpu_albero(pid):
    """CPU seconds of the tree of pid: utime+stime+cutime+cstime of every live process (a dead
    process is counted in its parent's cutime once reaped), and the RSS sum in GiB."""
    hz = os.sysconf("SC_CLK_TCK")
    tot = rss = 0
    for p in discendenti(pid):
        try:
            s = open("/proc/%d/stat" % p).read()
            f = s[s.rfind(")") + 2:].split()
            tot += int(f[11]) + int(f[12]) + int(f[13]) + int(f[14])
            rss += int(f[21])
        except (OSError, ValueError, IndexError):
            continue
    return tot / hz, rss * os.sysconf("SC_PAGE_SIZE") / 2 ** 30


def grafo(stato):
    """Read-only replay of the state folder (as `dama_gestore stato`)."""
    sys.path.insert(0, os.path.join(QUI, "..", "..", "manager"))
    from gestore.principale import carica_stato
    from gestore.config import Config
    cfg = Config.leggi(os.path.join(stato, "CONFIG"))
    st, _ = carica_stato(stato)
    nodi = {n for n, _ in st.nodi}
    interni = {g for _, g in st.nodi if g is not None} & nodi
    ok = lambda s: s not in st.potati and st.verifiche.get(s, ("?",))[0] == "VALIDO"
    np_ = {n for n, t, s in st.fatti if t == "NON_PERDE" and ok(s)}
    pe = {n for n, t, s in st.fatti if t == "PERDE" and ok(s)}
    esiti = {}
    for i in st.ordine_lavori:
        e = st.esiti.get(i, ("in_volo",))[0]
        esiti[e] = esiti.get(e, 0) + 1
    figli_r = [n for n, g in st.nodi if g == cfg.radice]
    return dict(nodi=len(nodi), divisi=len(interni), chiusi_np=len(np_ & nodi), chiusi_pe=len(pe & nodi),
                aperti=len(nodi - interni - np_ - pe), decisi=len(st.ordine_lavori),
                con_esito=sum(1 for i in st.ordine_lavori if i in st.esiti), esiti=esiti,
                figli_radice=len(figli_r), figli_radice_np=sum(1 for n in figli_r if n in np_),
                radice_np=int(cfg.radice in np_), radice_pe=int(cfg.radice in pe))


def leggi_traccia(p):
    ev = []
    try:
        for r in open(p, errors="replace"):
            t = r.rstrip("\n").split("\t")
            if len(t) >= 2:
                try:
                    ev.append((float(t[0]), t[1], t[2:]))
                except ValueError:
                    pass
    except OSError:
        pass
    return ev


def cmd_traiettoria(a):
    t0 = time.monotonic()
    fine = [False]

    def basta(*_):
        fine[0] = True
    signal.signal(signal.SIGTERM, basta)
    f = open(a.uscita, "w")
    f.write("t_s\tcpu_s\trss_gib\tcarico1\tcarico5\tlavori_attivi\tgrafo\n")
    cpu = rss = 0.0
    while True:
        t = time.monotonic() - t0
        if os.path.exists("/proc/%d" % a.pid):
            cpu, rss = cpu_albero(a.pid)   # a finished tree keeps its last value
        car = open("/proc/loadavg").read().split()
        att = "-"
        ev = leggi_traccia(a.traccia)
        for _, e, c in reversed(ev):
            if e in ("lancio", "fine") and c:
                att = c[-1] if e == "fine" else (c[5] if len(c) > 5 else "-")
                break
        try:
            g = json.dumps(grafo(a.stato), sort_keys=True)
        except Exception as x:   # replay of a folder being written: report and go on
            g = json.dumps({"errore": str(x)[:80]})
        f.write("%.0f\t%.1f\t%.2f\t%s\t%s\t%s\t%s\n" % (t, cpu, rss, car[0], car[1], att, g))
        f.flush()
        if fine[0] or not os.path.exists("/proc/%d" % a.pid):
            break
        for _ in range(int(a.ogni)):
            if fine[0]:
                break
            time.sleep(1)
    f.close()
    return 0


def cmd_sorveglia(a):
    """At --a-minuti from its start, decide whether the run goes on (docs/worklog/BOOK_EXITS.md 8.4,
    long job): it goes on if, in the last third of the run so far, the closed nodes of the manager's
    graph or its decided jobs grew (rows of the trajectory file); otherwise SIGTERM to the manager
    (`dama_gestore esegui <stato>`), which stops cleanly. The decision goes to --uscita."""
    t0 = time.monotonic()
    limite = a.a_minuti * 60
    stato = os.path.abspath(a.stato)

    def pid_gestore():
        for d in os.listdir("/proc"):
            if not d.isdigit():
                continue
            try:
                c = open("/proc/%s/cmdline" % d, "rb").read().split(b"\0")
            except OSError:
                continue
            if b"esegui" in c and stato.encode() in c:
                return int(d)
        return None
    visto = False
    while time.monotonic() - t0 < limite:
        time.sleep(10)
        p = pid_gestore()
        visto = visto or p is not None
        if visto and p is None:
            open(a.uscita, "w").write("finito prima di %d minuti\n" % a.a_minuti)
            return 0
    righe = []
    for r in open(a.traiettoria).read().splitlines()[1:]:
        t = r.split("\t")
        try:
            g = json.loads(t[6])
            righe.append((float(t[0]), g.get("chiusi_np", 0) + g.get("chiusi_pe", 0), g.get("decisi", 0)))
        except (IndexError, ValueError):
            continue
    soglia = limite * 2 / 3
    prima = [x for x in righe if x[0] <= soglia]
    if not prima or not righe:
        dec = "esteso (traiettoria insufficiente)"
    else:
        a0, a1 = prima[-1], righe[-1]
        muove = a1[1] > a0[1] or a1[2] > a0[2]
        dec = "%s: chiusi %d -> %d, decisi %d -> %d fra %.0f e %.0f min" % (
            "esteso" if muove else "fermato (fermo)", a0[1], a1[1], a0[2], a1[2], a0[0] / 60, a1[0] / 60)
        if not muove:
            p = pid_gestore()
            if p is not None:
                os.kill(p, signal.SIGTERM)
    open(a.uscita, "w").write(dec + "\n")
    print(dec, flush=True)
    return 0


def leggi_radice(traccia):
    """(epoch of the manager's start or None, [(s, fields...)] of the `radice` lines) of a trace
    (docs/worklog/MANAGER_STALL.md 4 of the dama-blocco copy: `<s> radice <pn> <dn> <aperti>
    <aperti rilevanti> <dimostrati> <confutati> <divisi> <c> <n>`); an incomplete last line is
    ignored."""
    epoch, righe = None, []
    try:
        testo = open(traccia, errors="replace").read()
    except OSError:
        return None, []
    for r in testo.split("\n")[:-1]:      # the last piece has no newline yet: ignored
        t = r.split("\t")
        if len(t) >= 3 and t[1] == "inizio":   # several `esegui` in one trace: the last one counts
            try:
                epoch = float(t[2]) - float(t[0])
                righe = []
            except ValueError:
                pass
        elif len(t) >= 11 and t[1] == "radice":
            try:
                righe.append((float(t[0]),) + tuple(t[2:11]))
            except ValueError:
                pass
    return epoch, righe


def cmd_sorveglia2(a):
    """Watchdog for the repaired manager (docs/worklog/BOOK_EXITS.md 11):
    - early stop: no new `radice` line for --fermo-minuti (no change of the logical state): SIGTERM
      to the manager; active only after the first `radice` line (off with a manager without it);
    - at --a-minuti, if the run goes on: it goes on (up to the run's own ceiling) only if, in the
      last third of the run so far, closed nodes grew, or at least --min-decisi more jobs were
      decided, or the run averaged more than --min-core busy cores (CPU received); else SIGTERM.
    Every decision is appended to --uscita with the minute."""
    t0 = time.monotonic()
    stato = os.path.abspath(a.stato)
    out = open(a.uscita, "a")

    def scrivi(s):
        out.write("%.1f min: %s\n" % ((time.monotonic() - t0) / 60, s))
        out.flush()

    def pid_gestore():
        for d in os.listdir("/proc"):
            if not d.isdigit():
                continue
            try:
                c = open("/proc/%s/cmdline" % d, "rb").read().split(b"\0")
            except OSError:
                continue
            if b"esegui" in c and stato.encode() in c:
                return int(d)
        return None

    def ferma(motivo):
        scrivi(motivo)
        p = pid_gestore()
        if p is not None:
            os.kill(p, signal.SIGTERM)
    visto, deciso = False, False
    while True:
        time.sleep(a.ogni)
        p = pid_gestore()
        visto = visto or p is not None
        if visto and p is None:
            scrivi("gestore finito")
            return 0
        if not visto:
            continue
        epoch, righe = leggi_radice(a.traccia)
        if righe and epoch is not None:
            fermo = time.time() - (epoch + righe[-1][0])
            if fermo >= a.fermo_minuti * 60:
                ferma("fermato: nessun avanzamento da %g minuti (ultima riga radice al minuto %.1f del "
                      "gestore, pn %s dn %s, dimostrati %s, decisi %s)" % (
                          a.fermo_minuti, righe[-1][0] / 60, righe[-1][1], righe[-1][2], righe[-1][5], righe[-1][10]))
                return 0
        if not deciso and time.monotonic() - t0 >= a.a_minuti * 60:
            deciso = True
            tr = []
            for r in open(a.traiettoria).read().splitlines()[1:]:
                t = r.split("\t")
                try:
                    g = json.loads(t[6])
                    tr.append((float(t[0]), float(t[1]), g.get("chiusi_np", 0) + g.get("chiusi_pe", 0),
                               g.get("decisi", 0)))
                except (IndexError, ValueError):
                    continue
            soglia = (time.monotonic() - t0) * 2 / 3
            prima = [x for x in tr if x[0] <= soglia]
            if not prima or len(tr) < 2:
                scrivi("prolungato (traiettoria insufficiente)")
                continue
            x0, x1 = prima[-1], tr[-1]
            core = (x1[1] - x0[1]) / max(1.0, x1[0] - x0[0])
            ok = x1[2] > x0[2] or x1[3] - x0[3] >= a.min_decisi or core > a.min_core
            msg = "chiusi %d -> %d, decisi %d -> %d, core medi %.1f fra %.0f e %.0f min" % (
                x0[2], x1[2], x0[3], x1[3], core, x0[0] / 60, x1[0] / 60)
            if ok:
                scrivi("prolungato: " + msg)
            else:
                ferma("fermato a %g min (aperto): " % a.a_minuti + msg)
                return 0


def cmd_misura(a):
    """Run a command; write the CPU seconds of all its reaped descendants (RUSAGE_CHILDREN)."""
    import resource
    import subprocess
    t = time.monotonic()
    rc = subprocess.call(a.comando)
    u = resource.getrusage(resource.RUSAGE_CHILDREN)
    with open(a.uscita, "w") as f:
        f.write("cpu_figli_s %.1f user %.1f sys %.1f wall_s %.1f rc %d\n" % (
            u.ru_utime + u.ru_stime, u.ru_utime, u.ru_stime, time.monotonic() - t, rc))
    return rc


def cmd_riprendi(a):
    """Continue a saved state folder (already in --tmp/<nome>) with minipilota's own run, report
    and isolated check (its `crea` is skipped and the folder is not wiped), then measure the work
    the restart redid: jobs of this run whose previous attempt of the same node and mode is an
    IGNOTO of an earlier run (paused sessions do not survive a job: that attempt is redone)."""
    import subprocess
    import types
    sys.path.insert(0, os.path.join(QUI, "..", "..", "manager", "bench"))
    sys.path.insert(0, os.path.join(QUI, "..", "..", "manager"))
    import minipilota as mp
    from gestore.principale import carica_stato
    stato = os.path.abspath(os.path.join(a.tmp, a.nome))
    prima, _ = carica_stato(stato)
    vecchi = set(prima.esiti)
    vero_rmtree, vero_run = mp.shutil.rmtree, mp.subprocess.run

    def rmtree(p, *x, **k):
        if os.path.abspath(p) == stato:
            return None
        return vero_rmtree(p, *x, **k)

    def run(cmd, *x, **k):
        if isinstance(cmd, list) and len(cmd) > 4 and cmd[4] == "crea":
            return subprocess.CompletedProcess(cmd, 0, "", "")
        return vero_run(cmd, *x, **k)
    mp.shutil.rmtree, mp.subprocess.run = rmtree, run
    ns = types.SimpleNamespace(solver=os.path.abspath(a.solver), verify=os.path.abspath(a.verify),
                               egdb_tool=os.path.abspath(a.egdb_tool), db=a.db, processi=a.processi, mib_tabella=0,
                               max_nodi=10000, opzioni_lavoratore="", esegui_opzioni=a.esegui_opzioni, crea_opzioni="",
                               budget_max_fattore=0, compatta=False, etichetta="ripresa", minuti=a.minuti,
                               tmp=a.tmp, uscita=a.uscita, tieni=True)
    os.makedirs(a.uscita, exist_ok=True)
    try:
        from gestore.config import Config
        cfg = Config.leggi(os.path.join(stato, "CONFIG"))
        ris = mp.esegui_obiettivo(ns, a.nome, cfg.radice, cfg.obiettivo, "ripresa", 0, 0, 0, a.minuti)
    finally:
        mp.shutil.rmtree, mp.subprocess.run = vero_rmtree, vero_run
    with open(os.path.join(a.uscita, "riassunti.json"), "w") as f:
        json.dump([ris] if ris else [], f, indent=1, sort_keys=True)
    dopo, _ = carica_stato(stato)
    esp = {}
    try:
        with gzip.open(os.path.join(a.uscita, a.nome, "lavori.tsv.gz"), "rt") as f:
            h = f.readline().rstrip("\n").split("\t")
            for riga in f:
                v = dict(zip(h, riga.rstrip("\n").split("\t")))
                esp[v["id"]] = float(v["espansioni"])
    except OSError:
        pass
    per_tent = {(l.nodo, l.modo, l.tentativo): i for i, l in dopo.lavori.items()}
    rifatto = n = 0
    for i, l in dopo.lavori.items():
        if i in vecchi or i[:16] not in esp:
            continue
        p = per_tent.get((l.nodo, l.modo, l.tentativo - 1))
        if p in vecchi and dopo.esiti.get(p, ("?",))[0] == "IGNOTO":
            n += 1
            rifatto += min(dopo.lavori[p].budget, esp[i[:16]])
    out = dict(lavori_prima=len(vecchi), lavori_dopo=len(dopo.esiti), nodi_prima=len(prima.nodi),
               nodi_dopo=len(dopo.nodi), lavori_che_rifanno=n, espansioni_rifatte_dalla_ripresa=rifatto)
    with open(os.path.join(a.uscita, "ripresa_rifatto.json"), "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
    print("ripresa %s: %s" % (a.nome, out), flush=True)
    return 0


# ------------------------------------------------------------------ analysis

def cmd_analizza(a):
    for d in a.cartelle:
        nome = os.path.basename(d.rstrip("/"))
        ris = os.path.join(d, nome, "riassunto.json")
        if not os.path.exists(ris):
            print("%s: nessun riassunto" % nome)
            continue
        r = json.load(open(ris))
        m = r["meta"]
        ev = []
        with gzip.open(os.path.join(d, nome, "traccia.tsv.gz"), "rt") as f:
            for riga in f:
                t = riga.rstrip("\n").split("\t")
                if len(t) >= 2:
                    ev.append((float(t[0]), t[1], t[2:]))
        lav = {}
        with gzip.open(os.path.join(d, nome, "lavori.tsv.gz"), "rt") as f:
            h = f.readline().rstrip("\n").split("\t")
            for riga in f:
                v = dict(zip(h, riga.rstrip("\n").split("\t")))
                lav[v["id"]] = v
        per_tent = {(v["nodo"], v["modo"], int(v["tentativo"])): k for k, v in lav.items()}
        cont = {c[0]: c[1] == "1" for _, e, c in ev if e == "esito_sessione" and len(c) >= 2}
        # physical expansions done, credited at the job's end (its "fine" event)
        fatte_t = []
        visti = set()
        for t, e, c in ev:
            if e != "fine" or not c or c[0] not in lav or c[0] in visti:
                continue
            visti.add(c[0])
            v = lav[c[0]]
            esp = float(v["espansioni"])
            p = per_tent.get((v["nodo"], v["modo"], int(v["tentativo"]) - 1))
            prev = float(lav[p]["espansioni"]) if p and lav[p]["esito"] == "IGNOTO" else 0.0
            fatte_t.append((t, max(0.0, esp - prev) if cont.get(c[0]) else esp))
        # slot-seconds busy, from the active count after each launch / end
        att, t_prec, occ = 0, 0.0, 0.0
        for t, e, c in ev:
            if e in ("lancio", "fine") and c:
                occ += att * (t - t_prec)
                t_prec = t
                try:
                    att = int(c[5] if e == "lancio" and len(c) > 5 else c[-1] if e == "fine" else att)
                except ValueError:
                    pass
        traj = []
        tf = os.path.join(d, nome + ".traiettoria.tsv")
        if os.path.exists(tf):
            for riga in open(tf).read().splitlines()[1:]:
                t = riga.split("\t")
                traj.append((float(t[0]), float(t[1]), float(t[2]), t[3], t[5], json.loads(t[6])))
        wall = m["wall"]
        cpu = traj[-1][1] if traj else float("nan")
        mf = os.path.join(d, nome + ".cpu.txt")
        if os.path.exists(mf):
            cpu = float(open(mf).read().split()[1])
        cont_r = r.get("continuazione", {})
        libera = r.get("programmazione", {}).get("frazione_libera", 0.0)
        esp_tot = cont_r.get("espansioni_fatte", 0)
        quota = cpu / (28 * wall)
        affamato = cpu < 0.5 * 28 * wall * max(0.05, 1 - libera)
        print("== %s: esito %s%s, wall %.0f s, espansioni fatte %.3g, CPU ricevuta %.0f s (%.0f%% di 28 core), "
              "slot liberi %.0f%% (gestore), CPU per slot occupato %.2f core, us CPU/esp %.2f, %s, certificato isolato %s" % (
                  nome, m["rapporto"].get("esito", "-"), " (scaduto)" if m["scaduto"] else "", wall, esp_tot, cpu,
                  100 * quota, 100 * libera, quota / max(0.05, 1 - libera), 1e6 * cpu / max(1, esp_tot),
                  "AFFAMATO" if affamato else "non affamato", (r.get("verifica_isolata") or {}).get("verdetto", "-")))
        print("(espansioni nella traiettoria: contate alla fine di ogni lavoro logico, quindi in ritardo e senza "
              "gli anticipi; la CPU ricevuta è la misura continua del lavoro)")
        print("| min | espansioni fatte | CPU ricevuta (s) | carico | lavori decisi / con esito | nodi di G (divisi / chiusi / aperti) | figli della radice chiusi | RSS (GiB) |")
        print("|---:|---:|---:|---:|---|---|---|---:|")
        passo = a.passo * 60
        prossimo = 0.0
        for (t, c, rs, car, att, g) in traj:
            if t + 1 < prossimo and (t, c) != traj[-1][:2]:
                continue
            prossimo = t + passo
            esp = sum(x for tt, x in fatte_t if tt <= t)
            if "errore" in g:
                gs = "?"
                gr = "?"
                dec = "?"
            else:
                gs = "%d (%d / %d / %d)" % (g["nodi"], g["divisi"], g["chiusi_np"] + g["chiusi_pe"], g["aperti"])
                gr = "%d / %d" % (g["figli_radice_np"], g["figli_radice"])
                dec = "%d / %d" % (g["decisi"], g["con_esito"])
            print("| %.0f | %.2e | %.0f | %s | %s | %s | %s | %.0f |" % (t / 60, esp, c, car, dec, gs, gr, rs))
        disco = os.path.join(d, nome + ".disco.txt")
        if os.path.exists(disco):
            print("disco: " + " ".join(open(disco).read().split()))
    return 0


def cmd_coda3(a):
    """docs/worklog/BOOK_EXITS.md 10: Black's hard exits, current skeleton (C: kind A unresolved at 1e8
    in the enlarged sample at 4096 MiB, all of them) against the cost-optimal skeleton (N: kind A
    of candidati_gestore.txt, drawn per piece band to match C's count, minus pilot 2's targets);
    C and N alternating, bands rotating 21-22, 19-20, 17-18."""
    rows = []
    for p in a.grande:
        rows += json.load(open(p))["rows"]
    ok = ("NON_PERDE", "PERDE", "PERDE_INDIZIO")
    bande = ("21-22", "19-20", "17-18")
    C = {b: sorted((r["job"], r["fen"]) for r in rows if r["goal"] == "B" and r["group"] == "GB_" + b
                   and not (r["esito"] in ok and "error" not in r)) for b in bande}
    escludi = set()
    for r in open(a.escludi):
        if r.split():
            escludi.add(r.split()[0])
    N = {b: [] for b in bande}
    for r in open(a.candidati):
        t = r.split()
        if len(t) < 6 or t[1] != "B" or t[2] != "A" or t[0] in escludi:
            continue
        n = int(t[3])
        b = "%d-%d" % (n - 1 + n % 2, n + n % 2)
        if b in N:
            N[b].append((t[0], t[5]))
    rng = random.Random(a.seme)
    for b in bande:
        c = sorted(N[b])
        N[b] = rng.sample(c, min(len(C[b]), len(c)))
    out = []
    i = 0
    while any(C[b] or N[b] for b in bande):
        for b in bande:
            for pop, nome in ((C, "C"), (N, "N")):
                if pop[b]:
                    j, fen = pop[b].pop(0)
                    out.append("%s %s B raccomandata 1000000 2 2" % (j, fen))
                    i += 1
                    print("%2d %s %s %s" % (i, nome, b, j))
    with open(a.uscita, "w", newline="\n") as f:
        f.write("\n".join(out) + "\n")
    return 0


def cmd_grande(a):
    """docs/worklog/BOOK_EXITS.md 8.13: the enlarged sample (4096 MiB cap) per goal x stratum, the
    40 old positions per stratum at 1024 vs 4096 MiB, and the revised count of exits over 1e8."""
    from libro import COLONNE_USCITE, strato
    from analizza_uscite import quantile, wilson
    feat, pop = {}, {}
    for r in open(a.popolazione):
        if r.startswith("#") or r.startswith("goal\t"):
            continue
        d = dict(zip(COLONNE_USCITE, r.rstrip("\n").split("\t")))
        feat[(d["goal"], d["fen"], d["tipo"])] = d
        k = (d["goal"], strato(int(d["pezzi"])), d["tipo"])
        pop[k] = pop.get(k, 0) + 1
    ris = lambda r: r["esito"] in ("NON_PERDE", "PERDE", "PERDE_INDIZIO") and "error" not in r and \
        (r["esito"] != "NON_PERDE" or (r["verify"] or {}).get("ok"))
    nuovi = []
    for p in a.nuovi:
        nuovi += json.load(open(p))["rows"]
    vecchi = {}
    for p in a.vecchi:
        for r in json.load(open(p))["rows"]:
            vecchi[(r["goal"], r["fen"], r["job"][0])] = r
    err = [r for r in nuovi if "error" in r or (r["esito"] == "NON_PERDE" and not (r["verify"] or {}).get("ok"))]
    print("lavori %d (attesi %d); errori o certificati non VALIDO %d; NON_PERDE %d; PERDE_INDIZIO %d" % (
        len(nuovi), a.attesi, len(err), sum(r["esito"] == "NON_PERDE" for r in nuovi),
        sum(r["esito"] == "PERDE_INDIZIO" for r in nuovi)))
    print("\n| X | pezzi | n | risolti (IC 95%) | esp. dei risolti q1 / mediana / q3 | X deve prendere: risolti | "
          "X non deve prendere: risolti | popolazione A | oltre 10^8 stimate (IC 95%) |")
    print("|---|---|---:|---|---|---|---|---:|---|")
    nuovo_conto = {}
    for x in "WB":
        for st in ("17-18", "19-20", "21-22"):
            v = [r for r in nuovi if r["goal"] == x and r["group"] == "G%s_%s" % (x, st)]
            if not v:
                continue
            k = sum(map(ris, v))
            lo, hi = wilson(k, len(v))
            e = [int(r["stats"]["espansioni"]) for r in v if ris(r)]
            pf = [ris(r) for r in v if feat[(x, r["fen"], "A")]["presa_x"] == "1"]
            pn = [ris(r) for r in v if feat[(x, r["fen"], "A")]["presa_x"] == "0"]
            N = pop[(x, st, "A")]
            f, flo, fhi = 1 - k / len(v), 1 - hi, 1 - lo
            nuovo_conto[(x, st)] = (N * f, N * flo, N * fhi)
            print("| %s | %s | %d | %d (%.0f%%; %.0f–%.0f%%) | %.1e / %.1e / %.1e | %d/%d | %d/%d | %d | %d (%d – %d) |" % (
                x, st, len(v), k, 100 * k / len(v), 100 * lo, 100 * hi, quantile(e, .25), quantile(e, .5),
                quantile(e, .75), sum(pf), len(pf), sum(pn), len(pn), N, round(N * f), round(N * flo), round(N * fhi)))
    print("\n| X | pezzi | vecchie 40: non risolte a 1024 | di queste risolte a 4096 | risolte a 1024 ma non a 4096 |")
    print("|---|---|---:|---:|---:|")
    for x in "WB":
        for st in ("17-18", "19-20", "21-22"):
            v = [r for r in nuovi if r["goal"] == x and r["group"] == "G%s_%s" % (x, st) and r["job"].startswith("GA")]
            nr = [r for r in v if not ris(vecchi[(x, r["fen"], "A")])]
            print("| %s | %s | %d | %d | %d |" % (x, st, len(nr), sum(map(ris, nr)),
                                               sum(1 for r in v if ris(vecchi[(x, r["fen"], "A")]) and not ris(r))))
    # the other strata and kind B: the 1024 MiB estimates of section 4
    print("\n| X | uscite oltre 10^8: A 17-22 rifatte a 4096 | resto (sezione 4, 1024 MiB) | totale (IC 95%) |")
    print("|---|---|---|---|")
    for x in "WB":
        vec = {}
        for (g, f, t), r in vecchi.items():
            if g != x or t not in "AB":
                continue
            st = strato(int(feat[(g, f, t)]["pezzi"]))
            vec.setdefault((st, t), []).append(ris(r))
        a17 = [sum(nuovo_conto[(x, s)][i] for s in ("17-18", "19-20", "21-22")) for i in range(3)]
        resto = [0.0, 0.0, 0.0]
        for (st, t), rr in vec.items():
            if t == "A" and st in ("17-18", "19-20", "21-22"):
                continue
            N = pop.get((x, st, t), 0)
            k = sum(rr)
            lo, hi = wilson(k, len(rr))
            for i, fr in enumerate((1 - k / len(rr), 1 - hi, 1 - lo)):
                resto[i] += N * fr
        print("| %s | %d (%d – %d) | %d (%d – %d) | **%d (%d – %d)** |" % (
            x, a17[0], a17[1], a17[2], resto[0], resto[1], resto[2], a17[0] + resto[0], a17[1] + resto[1],
            a17[2] + resto[2]))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = ap.add_subparsers(dest="cmd", required=True)
    c = s.add_parser("coda")
    c.add_argument("--non-risolti", required=True)
    c.add_argument("--gestore", nargs="+", required=True)
    c.add_argument("--seme", type=int, required=True)
    c.add_argument("--uscita", required=True)
    c = s.add_parser("coda2")
    c.add_argument("--candidati", required=True)
    c.add_argument("--seme", type=int, required=True)
    c.add_argument("--uscita", required=True)
    c = s.add_parser("campione")
    c.add_argument("--popolazione", required=True)
    c.add_argument("--gia", required=True)
    c.add_argument("--seme", type=int, required=True)
    c.add_argument("--uscita", required=True)
    c.add_argument("--per-strato", type=int, default=200)
    c.add_argument("--budget", type=int, default=100000000)
    c.add_argument("--secondi", type=int, default=1800)
    c.add_argument("--tabella", type=int, default=4096)
    c = s.add_parser("estendi")
    c.add_argument("--risultati", nargs="+", required=True)
    c.add_argument("--coda", required=True)
    c.add_argument("--seme", type=int, required=True)
    c.add_argument("--per-obiettivo", type=int, default=3)
    c = s.add_parser("traiettoria")
    c.add_argument("--pid", type=int, required=True)
    c.add_argument("--stato", required=True)
    c.add_argument("--traccia", required=True)
    c.add_argument("--uscita", required=True)
    c.add_argument("--ogni", type=float, default=180)
    c = s.add_parser("misura")
    c.add_argument("--uscita", required=True)
    c.add_argument("comando", nargs=argparse.REMAINDER)
    c = s.add_parser("sorveglia")
    c.add_argument("--traiettoria", required=True)
    c.add_argument("--stato", required=True)
    c.add_argument("--uscita", required=True)
    c.add_argument("--a-minuti", type=float, default=100)
    c = s.add_parser("sorveglia2")
    c.add_argument("--traccia", required=True)
    c.add_argument("--traiettoria", required=True)
    c.add_argument("--stato", required=True)
    c.add_argument("--uscita", required=True)
    c.add_argument("--a-minuti", type=float, default=100)
    c.add_argument("--fermo-minuti", type=float, default=30)
    c.add_argument("--min-decisi", type=int, default=10)
    c.add_argument("--min-core", type=float, default=2.0)
    c.add_argument("--ogni", type=float, default=15)
    c = s.add_parser("riprendi")
    for k in ("--nome", "--tmp", "--uscita", "--solver", "--verify", "--egdb-tool", "--db", "--esegui-opzioni"):
        c.add_argument(k, required=True)
    c.add_argument("--processi", type=int, default=28)
    c.add_argument("--minuti", type=float, required=True)
    c = s.add_parser("coda3")
    c.add_argument("--grande", nargs="+", required=True)
    c.add_argument("--candidati", required=True)
    c.add_argument("--escludi", required=True)
    c.add_argument("--seme", type=int, required=True)
    c.add_argument("--uscita", required=True)
    c = s.add_parser("grande")
    c.add_argument("--nuovi", nargs="+", required=True)
    c.add_argument("--vecchi", nargs="+", required=True)
    c.add_argument("--popolazione", required=True)
    c.add_argument("--attesi", type=int, default=1200)
    c = s.add_parser("analizza")
    c.add_argument("cartelle", nargs="+")
    c.add_argument("--passo", type=float, default=10, help="minutes between trajectory rows")
    a = ap.parse_args()
    return {"coda": cmd_coda, "coda2": cmd_coda2, "coda3": cmd_coda3, "grande": cmd_grande, "campione": cmd_campione, "estendi": cmd_estendi, "traiettoria": cmd_traiettoria, "misura": cmd_misura, "riprendi": cmd_riprendi, "sorveglia": cmd_sorveglia, "sorveglia2": cmd_sorveglia2,
            "analizza": cmd_analizza}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
