#!/usr/bin/env python3
"""docs/worklog/PARALLEL_SAMPLE.md: the hard exits of the pilot queue, each as ONE parallel job
(dama_solver_par), in the campaign configuration.

    campione.py PIANO.json

Round 1: every exit of the queue, LANES lanes of CORES cores each (two lanes of 14 = one
28-core job), a table of TT_MIB, archive ARCH_MIB, declared search cap CAP_S. Round 2: the
exits that round 1 did not close (IGNOTO), one at a time on all the cores, with the round-2
settings. An exit is "finished" for its lane when esito.txt appears; its certificate is then
checked by the unmodified verifier (`dama_verify cert ... --memoria 4096`) in the background
while the lane starts the next exit. A closing run counts only if the verifier says VALIDO.

Every finished exit is appended to a persistent registry (JSON lines, one per exit and round);
an exit already in the registry for that round is not run again (resume after an interruption).
A rejected certificate is kept (moved to KEEP_DIR) and reported at once, like any PERDE or
PERDE_INDIZIO.  Untrusted measurement tool, standard library only.
"""
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import threading
import time

LOCK = threading.Lock()
LIVE = {}   # pid -> admitted memory (MiB) of every solver process not yet reaped


def log(piano, text):
    line = "%s %s" % (time.strftime("%F %T"), text)
    print(line, flush=True)
    with LOCK, open(piano["avanzamento"], "a") as f:
        f.write(line + "\n")


def fields(path):
    try:
        return dict(l.split(" ", 1) for l in path.read_text().splitlines() if " " in l)
    except OSError:
        return {}


def physical_lanes(n_lanes, cores):
    """Lanes of distinct physical cores, one socket per lane when possible."""
    phys = {}
    for c in sorted(os.sched_getaffinity(0)):
        t = Path("/sys/devices/system/cpu/cpu%d/topology" % c)
        key = tuple(int((t / f).read_text()) for f in ("physical_package_id", "core_id"))
        phys.setdefault(key, c)
    by_socket = {}
    for key in sorted(phys):
        by_socket.setdefault(key[0], []).append(phys[key])
    pool = [c for s in sorted(by_socket) for c in by_socket[s]]
    if len(pool) < n_lanes * cores:
        raise SystemExit("solo %d core fisici, ne servono %d" % (len(pool), n_lanes * cores))
    lanes, used = [], set()
    for i in range(n_lanes):
        socks = sorted(by_socket)
        pref = [c for c in by_socket[socks[i % len(socks)]] if c not in used] if len(socks) >= n_lanes else []
        lane = (pref + [c for c in pool if c not in used and c not in pref])[:cores]
        used.update(lane)
        lanes.append(lane)
    return lanes


def registry(path):
    done = {}
    try:
        for line in open(path):
            r = json.loads(line)
            done[(r["nome"], r["giro"])] = r
    except FileNotFoundError:
        pass
    return done


def tail_s(dest):
    try:
        for line in (dest / "parallel.tsv").read_text().splitlines():
            r = line.split("\t")
            if r[0] == "team_ns":
                return int(r[1]) / 1e9
    except OSError:
        pass
    return None


def run_one(piano, giro, g, nome, fen, goal, cores_list, lane_free, results):
    dest = Path(piano["scratch"]) / ("g%d_%s" % (giro, nome))
    subprocess.run(["rm", "-rf", str(dest)])
    dest.mkdir(parents=True)
    args = [piano["solver"], "risolvi", "--fen", fen, "--obiettivo", goal, "--modo", "indizi",
            "--max-espansioni", str(g["budget"]), "--espansioni-tabella", str(g["budget"]),
            "--resoconto", "leggero", "--db", "kingsrow2", piano["db"], "--indice-db", piano["indice"],
            *piano["opzioni"], "--mib-tabella", str(g["tt_mib"]), "--mib-archivio", str(g["arch_mib"]),
            "--max-secondi", str(g["cap_s"]), "--max-secondi-totali", str(g["cap_s"] + g["coda_s"]),
            "--threads", str(len(cores_list)), "--uscita", str(dest)]
    load = os.getloadavg()[0]
    t0 = time.monotonic()
    t_inizio = time.time()
    p = subprocess.Popen(args, stdout=open(dest / "stdout.txt", "w"), stderr=subprocess.STDOUT,
                         preexec_fn=lambda: os.sched_setaffinity(0, cores_list))
    with LOCK:
        LIVE[p.pid] = g["tt_mib"] + g["arch_mib"] + g["margine_mib"]
    time.sleep(0.5)
    try:   # the solver and its threads inherit the lane's affinity: read it back
        allowed = [l.split(":")[1].strip() for l in open("/proc/%d/status" % p.pid) if l.startswith("Cpus_allowed_list")][0]
    except (OSError, IndexError):
        allowed = "?"
    log(piano, "inizio giro %d %s su %d core [%s], processi vivi %d, carico %.1f" % (
        giro, nome, len(cores_list), allowed, len(LIVE), load))
    limit = g["cap_s"] + g["coda_s"] + 600
    wall, reaped = None, None
    while reaped is None:
        if wall is None and (dest / "esito.txt").exists():
            wall = time.monotonic() - t0       # time to the result; the lane stays busy until the process exits
        pid, status, ru = os.wait4(p.pid, os.WNOHANG)
        if pid:
            reaped = (status, ru)
            break
        if wall is None and time.monotonic() - t0 > limit:
            p.kill()
            log(piano, "ATTENZIONE %s: oltre %d s senza esito.txt, ucciso" % (nome, limit))
        time.sleep(1)
    status, ru = reaped
    p.returncode = os.WEXITSTATUS(status) if os.WIFEXITED(status) else -os.WTERMSIG(status)
    end = time.monotonic() - t0
    t_fine = time.time()
    with LOCK:
        LIVE.pop(p.pid, None)
    lane_free.set()                            # the ONLY place where the lane is freed: process exited
    if wall is None:
        wall = end
    es = fields(dest / "esito.txt")
    st = fields(dest / "statistiche.txt")
    team = tail_s(dest)
    r = dict(nome=nome, giro=giro, fen=fen, obiettivo=goal, core=len(cores_list), tt_mib=g["tt_mib"],
             arch_mib=g["arch_mib"], cap_s=g["cap_s"], rc=p.returncode, esito=es.get("esito", "ERRORE"),
             motivo=es.get("motivo"), wall_s=round(wall, 1), processo_s=round(end, 1),
             cpu_s=round(ru.ru_utime + ru.ru_stime, 1), core_s_occupati=round(wall * len(cores_list), 1),
             espansioni=int(st.get("espansioni", 0)), picco_rss=int(st.get("memoria_picco_rss", 0)),
             squadra_s=team, dopo_squadra_s=round(wall - team, 1) if team is not None else None,
             carico_avvio=round(load, 2), host=os.uname().nodename, verificato=None, cert_byte=None,
             t_inizio=round(t_inizio, 1), t_fine=round(t_fine, 1), core_lista=cores_list)
    figli = dest / "figli.txt"
    if figli.exists():
        r["figli_testa"] = figli.read_text().splitlines()[:3]
    if r["esito"] in ("NON_PERDE", "PERDE"):
        name = es["certificato"].split()[0]
        cert = dest / name
        r["cert_byte"] = cert.stat().st_size
        tv = time.monotonic()
        v = subprocess.run([piano["verify"], "cert", "--richiesta", r["esito"], goal, fen, "--db", "kingsrow2",
                            piano["db"], "--memoria", "4096", str(cert)], capture_output=True, text=True)
        first = (v.stdout.splitlines() or ["-"])[0]
        r.update(verificato=v.returncode == 0 and first == "VALIDO", verifica_s=round(time.monotonic() - tv, 1),
                 verifica_riga=first[:120], autoverifica=es.get("autoverifica"))
        if not r["verificato"]:
            keep = Path(piano["tieni"]) / ("g%d_%s" % (giro, nome))
            keep.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["rm", "-rf", str(keep)])
            subprocess.run(["mv", str(dest), str(keep)])
            (keep / "verifica.txt").write_text(v.stdout + v.stderr)
            log(piano, "ATTENZIONE CERTIFICATO RIFIUTATO %s giro %d: %s (conservato in %s)" % (nome, giro, first, keep))
    if r["esito"] in ("PERDE", "PERDE_INDIZIO"):
        log(piano, "ATTENZIONE %s giro %d: esito %s" % (nome, giro, r["esito"]))
    subprocess.run(["rm", "-rf", str(dest)])
    with LOCK:
        for path in (piano["registro"], piano.get("registro_copia")):
            if path:
                with open(path, "a") as f:
                    f.write(json.dumps(r) + "\n")
    with LOCK:
        results.append(r)
    log(piano, "fine giro %d %s: %s%s, %.0f s, %.3g espansioni, verificato %s" % (
        giro, nome, r["esito"], " (%s)" % r["motivo"] if r["motivo"] else "", wall, r["espansioni"], r["verificato"]))


def giro(piano, n, coda):
    g = piano["giro%d" % n]
    g.setdefault("margine_mib", 30 * 1024)
    lanes = physical_lanes(g["corsie"], g["core"])
    tutti = [c for l in lanes for c in l]
    if len(set(tutti)) != len(tutti):
        raise SystemExit("corsie non disgiunte: %s" % lanes)
    log(piano, "giro %d: %d corsie, core %s (affinita' del lavoro: %d cpu)" % (
        n, len(lanes), " | ".join(",".join(map(str, l)) for l in lanes), len(os.sched_getaffinity(0))))
    free = [threading.Event() for _ in lanes]
    for e in free:
        e.set()
    threads, results = [], []
    need = g["tt_mib"] + g["arch_mib"] + g["margine_mib"]
    for nome, fen, goal in coda:
        while True:
            with LOCK:
                vivi, mem = len(LIVE), sum(LIVE.values())
            idle = [i for i, e in enumerate(free) if e.is_set()]
            if vivi > len(lanes):
                log(piano, "ARRESTO: %d processi del risolutore vivi con %d corsie" % (vivi, len(lanes)))
                raise SystemExit(3)
            load = os.getloadavg()[0]
            if load > 2 * len(tutti) + 8:
                log(piano, "ARRESTO: carico del nodo %.0f con %d core del lavoro" % (load, len(tutti)))
                raise SystemExit(3)
            if idle and vivi < len(lanes) and mem + need <= piano["memoria_mib"]:
                break
            time.sleep(1)
        i = idle[0]
        free[i].clear()
        t = threading.Thread(target=run_one, args=(piano, n, g, nome, fen, goal, lanes[i], free[i], results))
        t.start()
        threads.append(t)
        time.sleep(1)       # the process is in LIVE before the next admission
    for t in threads:
        t.join()
    # never more than `corsie` runs alive at once (from the recorded intervals)
    ev = sorted([(r["t_inizio"], 1) for r in results] + [(r["t_fine"], -1) for r in results], key=lambda x: (x[0], x[1]))
    cur = peak = 0
    for _, d in ev:
        cur += d
        peak = max(peak, cur)
    log(piano, "giro %d: sovrapposizione massima %d (corsie %d)%s" % (n, peak, len(lanes),
                                                                     "" if peak <= len(lanes) else " ATTENZIONE"))
    return results


def main():
    piano = json.load(open(sys.argv[1]))
    coda = []
    for line in open(piano["coda"]):
        t = line.split()
        if t and not t[0].startswith("#") and (not piano.get("solo") or t[0] in piano["solo"]):
            coda.append((t[0], t[1], t[2]))
    done = registry(piano["registro"])
    log(piano, "piano %s: %d uscite in coda, %d gia registrate" % (piano.get("nome", "-"), len(coda), len(done)))
    todo1 = [c for c in coda if (c[0], 1) not in done]
    giro(piano, 1, todo1)
    if piano.get("giro2"):
        done = registry(piano["registro"])
        todo2 = [c for c in coda if done.get((c[0], 1), {}).get("esito") == "IGNOTO" and (c[0], 2) not in done]
        log(piano, "giro 2: %d uscite non chiuse al giro 1" % len(todo2))
        giro(piano, 2, todo2)
    log(piano, "piano finito")


if __name__ == "__main__":
    main()
