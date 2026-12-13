#!/usr/bin/env python3
"""Driver of the Kingsrow Italian engine for docs/worklog/MOVE_ORDERING.md ("Kingsrow as an oracle").

    python -I -B tools/ordine_mosse/kingsrow_guida.py --eseguo-kingsrow sonda
    python -I -B tools/ordine_mosse/kingsrow_guida.py --eseguo-kingsrow valida
    python -I -B tools/ordine_mosse/kingsrow_guida.py --eseguo-kingsrow lotto [--tempi 1,10] [--stima]
    python -I -B tools/ordine_mosse/kingsrow_guida.py --eseguo-kingsrow confronta --riferimento lotto_pc.jsonl
    python -I -B tools/ordine_mosse/kingsrow_guida.py --eseguo-kingsrow velocita --livelli 1,7,14,28

Two engine backends (--motore):
  ctypes  (default; Windows only) the DLL is loaded in the child process through ctypes;
  ospite  the child starts --comando, our Windows host wine/kr_ospite.exe (under Wine on the
          cluster: `apptainer exec ... kr_avvia.sh ... kr_ospite.exe Z:\\kr\\app`), and talks to it
          over the line protocol of kingsrow_ospite.py.  --app is then the host-side (Linux) path of
          the same files, used for the hash check and the file listings; --db is the path the
          engine sees (Windows syntax, e.g. Z:\\kr\\db).  See docs/worklog/KINGSROW_ON_THE_CLUSTER.md.

EXECUTES A THIRD-PARTY BINARY.  Only for the experiment authorised by the project owner, run by
the session that received the authorisation.  The engine's answers are hints: nothing in the proof
chain depends on them.  Never imported by the other tools.

Safety:
  - refuses to run without --eseguo-kingsrow and unless the SHA-256 of egdb64.dll and
    kr_italian64.dll are exactly the expected ones (checked in the parent and again in the child,
    before anything is loaded); the files are loaded in place, never copied;
  - only the documented CheckerBoard engine interface: getmove and enginecommand;
  - the engine runs in a child process at below-normal priority, pinned to --cpu cores; the parent
    kills it when a call exceeds its timeout or setup takes too long, records the call, and starts
    a new child for the remaining calls (a crash or hang is contained and recorded); the child and
    everything it starts (the host, Wine) die together: one Windows job object per child, or on
    Linux one process group per child, killed as a whole, plus a parent-death signal;
  - with --motore ospite the host checks the two hashes again itself (compiled in) before loading;
  - one engine instance at a time; working directory of the child under the git-ignored
    _libro_carico/ordine_mosse/kingsrow/cwd (files the engine writes there are listed by `sonda`).
Every call is logged as a JSON line under _libro_carico/ordine_mosse/kingsrow/: the request, the
raw reply strings, the boards before and after, the returned move, timings, exit status.
"""

import argparse
import collections
import hashlib
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import time

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, QUI)
import kingsrow_lettura as L  # noqa: E402

WINDOWS = os.name == "nt"

PRINCIPALE = os.path.join(os.path.expanduser("~"), "risoluzione dama italiana", "third_party", "kingsrow_italian")
APP = os.path.join(PRINCIPALE, "estratto", "app")
DB = os.path.join(PRINCIPALE, "db_2_8", "dati", "app")
ATTESI = {"egdb64.dll": "eb3dadda930cd4215f8c658c1683bbecd38391953aacfd2ff2c39f40b7d772f3",
          os.path.join("engines", "kr_italian64.dll"): "91fbbd16ce36c2997493318b3ee9872bd564930d3fd6c2586d1bb82442e05de3"}
GRAFO_LIBRO = os.path.join(os.path.expanduser("~"), "dama-libro", "_libro", "grafo.tsv")
FLAG = "--eseguo-kingsrow"


def controlla_impronte(app):
    """None if both files have the expected hash, else the reason."""
    for rel, atteso in ATTESI.items():
        p = os.path.join(app, rel)
        if not os.path.isfile(p):
            return "manca %s" % p
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for blocco in iter(lambda: f.read(1 << 20), b""):
                h.update(blocco)
        if h.hexdigest() != atteso:
            return "impronta diversa per %s: %s invece di %s" % (p, h.hexdigest(), atteso)
    return None


# ================================================================== child process

def _limita_cpu(n):
    """Pin this process to n logical CPUs (the highest ones) before the engine is loaded (the host
    started afterwards inherits the pinning).  Windows: the mask; Linux: the sorted CPU list."""
    if not WINDOWS:
        try:
            ammesse = sorted(os.sched_getaffinity(0))
            if isinstance(n, list):
                scelte = [c for c in n if c in ammesse] or ammesse[-1:]
            else:
                scelte = ammesse[-n:] if n > 0 else ammesse
            os.sched_setaffinity(0, scelte)
            return scelte
        except (OSError, AttributeError):
            return None
    try:
        import ctypes
        k = ctypes.WinDLL("kernel32")
        proc, sist = ctypes.c_size_t(), ctypes.c_size_t()
        h = k.GetCurrentProcess()
        if not k.GetProcessAffinityMask(h, ctypes.byref(proc), ctypes.byref(sist)):
            return None
        bits = [b for b in range(64) if sist.value >> b & 1]
        if isinstance(n, list):      # --paralleli: the logical CPUs given to this child
            scelti = [b for b in n if b in bits] or bits[-1:]
        else:
            scelti = bits[-n:] if n > 0 else bits
        mask = sum(1 << b for b in scelti)
        k.SetProcessAffinityMask(h, ctypes.c_size_t(mask))
        return mask
    except (OSError, AttributeError):
        return None


class MotoreVero:
    """The engine through ctypes: enginecommand and getmove only (CheckerBoard interface)."""

    def __init__(self, app):
        import ctypes
        self.ct = ctypes

        class Coor(ctypes.Structure):
            _fields_ = [("x", ctypes.c_int), ("y", ctypes.c_int)]

        class CBmove(ctypes.Structure):
            _fields_ = [("jumps", ctypes.c_int), ("newpiece", ctypes.c_int), ("oldpiece", ctypes.c_int),
                        ("from_", Coor), ("to", Coor), ("path", Coor * 12), ("del_", Coor * 12),
                        ("delpiece", ctypes.c_int * 12)]
        self.CBmove = CBmove
        self.Scacchiera = (ctypes.c_int * 8) * 8
        eng = os.path.join(app, "engines")
        os.add_dll_directory(app)
        os.add_dll_directory(eng)
        lib = ctypes.WinDLL(os.path.join(eng, "kr_italian64.dll"))
        self.cmd = lib.enginecommand
        self.cmd.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
        self.cmd.restype = ctypes.c_int
        self.gm = lib.getmove
        self.gm.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_double, ctypes.c_char_p,
                            ctypes.POINTER(ctypes.c_int), ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
        self.gm.restype = ctypes.c_int

    def comando(self, testo):
        c = self.ct.create_string_buffer(testo.encode("ascii")[:255], 256)
        r = self.ct.create_string_buffer(1024)
        ret = self.cmd(c, r)
        return ret, r.value.decode("latin-1")

    def mossa(self, board, colore, maxtime, info):
        ct = self.ct
        b = self.Scacchiera()
        for i in range(8):
            for j in range(8):
                b[i][j] = board[i][j]
        s = ct.create_string_buffer(1024)
        adesso = ct.c_int(0)
        mv = self.CBmove()
        ret = self.gm(ct.addressof(b), colore, maxtime, s, ct.byref(adesso), info, 0, ct.addressof(mv))
        dopo = [[b[i][j] for j in range(8)] for i in range(8)]
        mossa = {"jumps": mv.jumps, "newpiece": mv.newpiece, "oldpiece": mv.oldpiece,
                 "from": [mv.from_.x, mv.from_.y], "to": [mv.to.x, mv.to.y],
                 "path": [[p.x, p.y] for p in mv.path], "del": [[p.x, p.y] for p in mv.del_],
                 "delpiece": list(mv.delpiece)}
        return ret, s.value.decode("latin-1"), dopo, mossa


class MotoreFinto:
    """Test double (no DLL): reads the board with a secret mapping, plays the first legal successor
    in sorted order, writes it back; can hang or crash on chosen positions."""

    def __init__(self, conf):
        self.c = conf

    def comando(self, testo):
        if testo == "get gametype":
            return 1, "22"
        return 0, "?"

    def mossa(self, board, colore, maxtime, info):
        m = self.c["mappatura"]
        tratto = L.colore_da_codice(colore, m)
        fen = L.decodifica(board, m, tratto)
        if fen in self.c.get("blocca_su", []):
            time.sleep(10 ** 6)
        if fen in self.c.get("crash_su", []):
            os._exit(3)
        if self.c.get("dorme"):
            time.sleep(maxtime)
        if fen is None:
            return 3, "nonsense", board, None
        succ = sorted(L.rf.to_fen(s) for s in L.rules.successors(L.rf.parse_fen(fen)))
        if not succ:
            return 2, "no moves", board, None
        b, _ = L.codifica(succ[0], m)
        # score for the side to move: 100 per man of material difference (a test double)
        mat = sum((1 if col == tratto else -1) * (150 if re_ else 100)
                  for _, (col, re_) in L.rf.parse_fen(fen).pieces())
        return 3, "depth 7 value %d" % mat, b, None


def _prepara_figlio_posix(padre):
    """Linux child: die with the parent (PR_SET_PDEATHSIG -> SIGTERM -> the whole process group of
    this child, host and Wine included, gets SIGKILL), and run at lower priority."""
    if WINDOWS:
        return

    def fine(*_):
        if os.getpgrp() == os.getpid():      # leader of its own group (start_new_session): host included
            os.killpg(os.getpgrp(), signal.SIGKILL)
        os._exit(4)
    signal.signal(signal.SIGTERM, fine)
    try:
        import ctypes
        ctypes.CDLL(None).prctl(1, int(signal.SIGTERM))      # PR_SET_PDEATHSIG
    except (OSError, AttributeError):
        pass
    if padre and os.getppid() != padre:                      # the parent died before prctl
        fine()
    try:
        os.nice(10)
    except OSError:
        pass


def figlio(spec_path, out_path):
    with open(spec_path) as f:
        spec = json.load(f)
    _prepara_figlio_posix(spec.get("padre"))
    out = open(out_path, "a", encoding="utf-8", buffering=1)

    def scrivi(d):
        d["t"] = time.time()
        out.write(json.dumps(d) + "\n")
        out.flush()
        os.fsync(out.fileno())
    if spec.get("ospite"):
        import kingsrow_ospite as O
        if "finto" not in spec:              # a fake host (tests) has no files to check
            motivo = controlla_impronte(spec["app"])
            if motivo:
                scrivi({"stato": "rifiuto", "motivo": motivo})
                return 2
        mask = _limita_cpu(spec.get("cpu_scelte") or spec.get("cpu", 1))
        motore = O.MotoreOspite(spec["ospite"]["comando"], stderr=sys.stderr)
        try:
            pronto = motore.avvia()
        except O.OspiteMorto as e:
            scrivi({"stato": "rifiuto", "motivo": "ospite: %s (codice %s)" % (e.motivo, e.codice),
                    "rumore": motore.rumore[-20:]})
            return 2
        scrivi({"stato": "caricato", "affinita": mask, "ospite": pronto})
        try:
            return _servi(spec, motore, scrivi)
        except O.OspiteMorto as e:
            scrivi({"stato": "ospite_morto", "motivo": e.motivo, "codice": e.codice, "dettaglio": e.dettaglio,
                    "rumore": motore.rumore[-20:]})
            return 3
        finally:
            motore.chiudi()
    if spec.get("finto"):
        motore = MotoreFinto(spec["finto"])
    else:
        motivo = controlla_impronte(spec["app"])
        if motivo:
            scrivi({"stato": "rifiuto", "motivo": motivo})
            return 2
        mask = _limita_cpu(spec.get("cpu_scelte") or spec.get("cpu", 1))
        motore = MotoreVero(spec["app"])
        scrivi({"stato": "caricato", "affinita": mask})
    return _servi(spec, motore, scrivi)


def _servi(spec, motore, scrivi):
    """The setup commands, then the calls of the spec, one JSON line each (both backends)."""
    imp = []
    for c in spec.get("imposta", []):
        ret, r = motore.comando(c)
        imp.append({"comando": c, "ritorno": ret, "risposta": r})
    scrivi({"stato": "pronto", "imposta": imp, "pid": os.getpid()})
    for ch in spec["chiamate"]:
        scrivi({"stato": "inizio", "id": ch["id"]})
        t0 = time.perf_counter()
        if ch["tipo"] == "comando":
            ret, r = motore.comando(ch["comando"])
            scrivi({"stato": "fine", "id": ch["id"], "ritorno": ret, "risposta": r,
                    "secondi": time.perf_counter() - t0})
        else:
            gh = None
            if ch.get("gamehist"):
                # CheckerBoard sends "set gamehist <FEN> [from-to ...]" before every search; for a
                # position without a game behind it, the FEN alone (utility.c send_game_history)
                gh = motore.comando("set gamehist " + ch["fen"])
            board, colore = L.codifica(ch["fen"], ch["mappatura"])
            ret, s, dopo, mossa = motore.mossa(board, colore, ch["maxtime"], ch.get("info", spec.get("info", 3)))
            scrivi({"stato": "fine", "id": ch["id"], "ritorno": ret, "str": s, "board_prima": board,
                    "board_dopo": dopo, "mossa": mossa, "colore": colore, "gamehist_risposta": gh,
                    "secondi": time.perf_counter() - t0})
    scrivi({"stato": "finito"})
    return 0


# ================================================================== parent: run calls in children

def _nel_lavoro(p):
    """Windows: put child p in its own job object that kills its processes (the child and whatever it
    starts, e.g. the host) when the handle closes: stopping or killing the driver stops its engines
    too, and _uccidi stops one child with all its descendants.  Returns the handle (None on Linux,
    where the child leads its own process group instead).  kernel32 only."""
    if not WINDOWS:
        return None
    try:
        import ctypes
        from ctypes import wintypes as W
        k = ctypes.WinDLL("kernel32", use_last_error=True)

        class Base(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", W.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", W.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", W.DWORD), ("SchedulingClass", W.DWORD)]

        class Esteso(ctypes.Structure):
            _fields_ = [("Base", Base), ("IoInfo", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]
        k.CreateJobObjectW.restype = W.HANDLE
        h = k.CreateJobObjectW(None, None)
        if not h:
            return None
        info = Esteso()
        info.Base.LimitFlags = 0x2000          # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not k.SetInformationJobObject(W.HANDLE(h), 9, ctypes.byref(info), ctypes.sizeof(info)):
            k.CloseHandle(W.HANDLE(h))
            return None
        if not k.AssignProcessToJobObject(W.HANDLE(h), W.HANDLE(int(p._handle))):
            k.CloseHandle(W.HANDLE(h))
            return None
        return h
    except (OSError, AttributeError):
        return None


def _uccidi(p, lavoro):
    """Kill child p and everything it started (job object on Windows, process group on Linux)."""
    if WINDOWS:
        if lavoro:
            import ctypes
            from ctypes import wintypes as W
            ctypes.WinDLL("kernel32").TerminateJobObject(W.HANDLE(lavoro), 1)
        try:
            p.kill()
        except OSError:
            pass
        return
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except (OSError, ProcessLookupError):
        try:
            p.kill()
        except OSError:
            pass


def _chiudi_lavoro(lavoro):
    if WINDOWS and lavoro:
        import ctypes
        from ctypes import wintypes as W
        ctypes.WinDLL("kernel32").CloseHandle(W.HANDLE(lavoro))


class Registro:
    """The only writer of a log: whole JSON lines appended under a lock (several engine threads),
    flushed at once; also counts the engine children alive, recorded in every line."""

    def __init__(self, percorso, paralleli=1, eco=None):
        import threading
        os.makedirs(os.path.dirname(percorso), exist_ok=True)
        self.f = open(percorso, "a", encoding="utf-8")
        self.lock = threading.Lock()
        self.paralleli, self.vivi, self.eco, self.n = paralleli, 0, eco, 0

    def vivo(self, delta):
        with self.lock:
            self.vivi += delta

    def nome(self):
        with self.lock:
            self.n += 1
            return "%d_%d_%d" % (os.getpid(), time.time_ns(), self.n)

    def scrivi(self, rec):
        with self.lock:
            rec["registrato"] = time.time()
            rec["paralleli"] = self.paralleli      # engines configured for this run
            rec["motori_vivi"] = self.vivi          # engine children alive when this line was written
            self.f.write(json.dumps(rec) + "\n")
            self.f.flush()
            if self.eco:
                self.eco(rec)

    def chiudi(self):
        self.f.close()


def esegui(chiamate, base, log_path, cwd, attesa_carico=240.0, extra=30.0, max_ripartenze=8, eco=None,
           registro=None):
    """Run the calls in child processes, one at a time; append one JSON line per call to log_path
    (through `registro` when several engines share the log).  Returns the logged records of this
    run (also the failed ones)."""
    os.makedirs(cwd, exist_ok=True)
    tmp = os.path.join(os.path.dirname(log_path), "tmp")
    os.makedirs(tmp, exist_ok=True)
    per_id = {c["id"]: c for c in chiamate}
    restanti = [c["id"] for c in chiamate]
    registrati = []
    ripartenze = 0
    proprio = registro is None
    if proprio:
        registro = Registro(log_path, 1, eco)

    def registra(rec):
        registro.scrivi(rec)
        registrati.append(rec)
    while restanti:
        spec = dict(base, chiamate=[per_id[i] for i in restanti], padre=os.getpid())
        k = registro.nome()
        sp, op = os.path.join(tmp, "spec_%s.json" % k), os.path.join(tmp, "uscita_%s.jsonl" % k)
        with open(sp, "w") as f:
            json.dump(spec, f)
        err = open(os.path.join(tmp, "stderr_%s.txt" % k), "w")
        argv = [sys.executable, "-I", "-B", os.path.abspath(__file__), "_figlio", sp, op, FLAG]
        if WINDOWS:
            kw = {"creationflags": getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)}
        else:
            kw = {"start_new_session": True}     # its own process group: killed as a whole by _uccidi
        p = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=err, stderr=err, **kw)
        lavoro = _nel_lavoro(p)
        registro.vivo(+1)
        t0 = time.time()
        pronto, corrente, inizio_corr, progresso = False, None, None, False
        pos, resto = 0, ""
        motivo_stop = None
        ospite, morte = None, None
        while True:
            righe = []
            if os.path.exists(op):
                with open(op, encoding="utf-8") as f:   # only what the child appended since last time
                    f.seek(pos)
                    nuovo = f.read()
                    pos = f.tell()
                parti = (resto + nuovo).split("\n")
                resto = parti[-1]
                righe = [json.loads(x) for x in parti[:-1] if x.strip()]
            for d in righe:
                st = d.get("stato")
                if st == "rifiuto":
                    motivo_stop = "rifiuto del figlio: " + d.get("motivo", "")
                elif st == "caricato":
                    ospite = d.get("ospite")
                elif st == "ospite_morto":
                    morte = {x: d.get(x) for x in ("motivo", "codice", "dettaglio", "rumore")}
                elif st == "pronto":
                    pronto = True
                    rec = {"tipo": "imposta", "ok": True, "imposta": d["imposta"], "spec": k, "pid": d.get("pid"),
                           "cpu": base.get("cpu_scelte")}
                    if ospite is not None:
                        rec["ospite"] = ospite
                    registra(rec)
                elif st == "inizio":
                    corrente, inizio_corr = d["id"], time.time()
                elif st == "fine":
                    req = per_id[d["id"]]
                    rec = dict(req, ok=True, **{x: d[x] for x in d if x not in ("stato", "id", "t")})
                    registra(rec)
                    restanti.remove(d["id"])
                    corrente = None
                    progresso = True
            if motivo_stop:
                break
            fine = p.poll()
            adesso = time.time()
            if fine is not None and not righe:
                if corrente is not None:
                    rec = dict(per_id[corrente], ok=False, esito="crash", codice=fine)
                    if morte:
                        rec["ospite_morto"] = morte
                    registra(rec)
                    restanti.remove(corrente)
                elif not pronto:
                    motivo_stop = "il figlio è uscito (codice %s) prima di essere pronto" % fine
                elif restanti:
                    motivo_stop = "il figlio è uscito (codice %s) senza finire" % fine
                    if morte:
                        motivo_stop += " (ospite: %s)" % morte.get("motivo")
                break
            if not pronto and adesso - t0 > attesa_carico:
                _uccidi(p, lavoro)
                motivo_stop = "caricamento oltre %.0f s" % attesa_carico
                break
            if corrente is not None:
                c = per_id[corrente]
                lim = (3.0 * (c.get("maxtime") or 0) + extra) if c["tipo"] == "mossa" else extra
                if adesso - inizio_corr > lim:
                    _uccidi(p, lavoro)
                    p.wait()
                    registra(dict(c, ok=False, esito="timeout", limite=lim))
                    restanti.remove(corrente)
                    break
            time.sleep(0.2)
        _uccidi(p, lavoro)       # also whatever the child left behind (host, Wine)
        p.wait()
        _chiudi_lavoro(lavoro)
        registro.vivo(-1)
        err.close()
        if motivo_stop:
            registra({"tipo": "arresto", "ok": False, "motivo": motivo_stop})
            break
        if restanti:
            ripartenze = 0 if progresso else ripartenze + 1   # consecutive children without progress
            if ripartenze > max_ripartenze:
                registra({"tipo": "arresto", "ok": False, "motivo": "troppe ripartenze"})
                break
    if proprio:
        registro.chiudi()
    return registrati


def _core_fisici():
    """Linux: the logical CPUs this process may use (PBS cpuset included), grouped by physical core
    (from /sys topology; one group per CPU when it cannot be read), in order of first CPU."""
    gruppi = {}
    for c in sorted(os.sched_getaffinity(0)):
        base = "/sys/devices/system/cpu/cpu%d/topology/" % c
        try:
            with open(base + "physical_package_id") as f:
                pk = f.read().strip()
            with open(base + "core_id") as f:
                co = f.read().strip()
            chiave = (pk, co)
        except OSError:
            chiave = ("?", c)
        gruppi.setdefault(chiave, []).append(c)
    return sorted(gruppi.values())


def cpu_per_motori(n):
    """Logical CPUs for n engines: one each, on distinct physical cores when possible.  Windows:
    hyper-threading pairs them as (0,1), (2,3), ... (0, 2, 4, 6 for n = 4 on 8 logical CPUs).
    Linux: the allowed CPUs, first one per physical core, then the sibling threads.  None for
    n = 1 (as before: the highest logical CPU)."""
    if n <= 1:
        return None
    if WINDOWS:
        tot = os.cpu_count() or n
        return [2 * i for i in range(n)] if 2 * n <= tot else list(range(n))
    gruppi = _core_fisici()
    ordine = [g[0] for g in gruppi] + [c for g in gruppi for c in g[1:]]
    return ordine[:n] if n <= len(ordine) else [ordine[i % len(ordine)] for i in range(n)]


def massimo_paralleli():
    """Windows: one engine per physical core (logical CPUs / 2, as before).  Linux: the logical
    CPUs this process may use (a PBS job gets only its own); `velocita` measures how many pay."""
    if WINDOWS:
        return max(1, (os.cpu_count() or 1) // 2)
    return max(1, len(os.sched_getaffinity(0)))


def esegui_parallelo(chiamate, base, log_path, cwd, n, eco=None, **kw):
    """The calls on n engines at once.  Calls are taken pass by pass in the order of their budget's
    first appearance (the 1 s pass ends before the 10 s pass starts); a pass is dealt round-robin to
    n threads, each running its own children (one engine each, own CPU, own timeout and crash
    containment, as `esegui`).  One writer for the log."""
    import threading
    if n <= 1:
        return esegui(chiamate, base, log_path, cwd, eco=eco, **kw)
    registro = Registro(log_path, n, eco)
    cpu = cpu_per_motori(n)
    passi = []
    for c in chiamate:
        t = c.get("maxtime")
        if not passi or passi[-1][0] != t:
            passi.append((t, []))
        passi[-1][1].append(c)
    tutti = []
    for _, gruppo in passi:
        quote = [gruppo[i::n] for i in range(n)]
        risultati = [[] for _ in range(n)]

        def lavora(i):
            if quote[i]:
                risultati[i] = esegui(quote[i], dict(base, cpu_scelte=[cpu[i]]), log_path, cwd, registro=registro, **kw)
        th = [threading.Thread(target=lavora, args=(i,)) for i in range(n)]
        for x in th:
            x.start()
        for x in th:
            x.join()
        for r in risultati:
            tutti += r
    registro.chiudi()
    return tutti


# ================================================================== subcommands

COMANDI_GET = ["name", "about", "help", "get gametype", "get protocolversion", "get hashsize", "get book",
               "get dbpath", "get dbmbytes", "get max_dbpieces", "get enable_wld", "get allscores",
               "get threads", "get searchthreads", "get depth", "get maxdepth", "get usebook", "get bookfile",
               "get egdb_path", "get enable_egdb", "get options"]


def imposta_predefinita(a):
    base = ["set hashsize %d" % a.hash, "set book 0", "set searchthreads 1", "set dbpath %s" % a.db,
            "set dbmbytes %d" % a.dbmb, "set max_dbpieces %d" % getattr(a, "max_pezzi", 8)]
    return base + ["set enable_wld %d" % (1 if getattr(a, "wld", "si") == "si" else 0)]


def leggi_comando(testo):
    """--comando: a JSON list of arguments, or a POSIX shell-like string (shlex)."""
    testo = (testo or "").strip()
    if testo.startswith("["):
        v = json.loads(testo)
        if not (isinstance(v, list) and v and all(isinstance(x, str) for x in v)):
            raise ValueError("--comando: lista JSON di stringhe")
        return v
    v = shlex.split(testo)
    if not v:
        raise ValueError("--comando vuoto")
    return v


def base_spec(a, imposta):
    b = {"app": a.app, "imposta": imposta, "info": a.info, "cpu": a.cpu}
    if a.motore_finto:
        b["finto"] = json.loads(a.motore_finto)
    if getattr(a, "motore", "ctypes") == "ospite":
        b["ospite"] = {"comando": leggi_comando(a.comando_ospite)}
    return b


def cmd_sonda(a):
    cwd = a.cwd
    os.makedirs(cwd, exist_ok=True)
    eng = os.path.join(a.app, "engines")
    prima = {d: _elenco(d) for d in (cwd, a.app, eng)}
    sets = imposta_predefinita(a) + ["set threads 1", "set searchthreads 1"]
    comandi = COMANDI_GET + sets + COMANDI_GET[3:]
    chiamate = [{"id": i, "tipo": "comando", "comando": c, "scopo": "sonda"} for i, c in enumerate(comandi)]
    recs = esegui(chiamate, base_spec(a, []), os.path.join(a.cartella, "sonda.jsonl"), cwd)
    for r in recs:
        if r["tipo"] == "comando":
            print("%-40s -> %s %s" % (r["comando"][:40], r.get("ritorno"), (r.get("risposta") or r.get("esito", ""))[:200]
                                     .replace("\n", " | ")))
        elif r["tipo"] == "arresto":
            print("ARRESTO:", r["motivo"])
    for d in prima:
        nuovi = _elenco(d) - prima[d]
        print("file nuovi in %s: %s" % (d, sorted(nuovi) or "nessuno"))
    return 0


def _elenco(d):
    try:
        return set(os.listdir(d))
    except OSError:
        return set()


OPZ_MOSSA = {}   # gamehist / info for every getmove of this run (set by main from the options)


def _mosse(fens, m, t, scopo, inizio=0):
    return [dict({"id": inizio + i, "tipo": "mossa", "fen": f, "mappatura": m, "maxtime": t, "scopo": scopo},
                 **OPZ_MOSSA) for i, f in enumerate(fens)]


DOCUMENTI_LOG = os.path.join(os.path.expanduser("~"), "Documents", "Ed Gilbert", "kr_italian.log")


def _stato_file(p):
    try:
        st = os.stat(p)
        return {"esiste": True, "byte": st.st_size, "mtime": st.st_mtime}
    except OSError:
        return {"esiste": False}


IPOTESI = [
    # (name, setup commands, gamehist, info): the start position only, mapping t4n (CheckerBoard's
    # board for game type 22: b[column][row], row 0 on Black's side, dark squares column+row even)
    ("H0 nessuna impostazione, info 0", [], False, 0),
    ("H1 nessuna impostazione, gamehist, info 0", [], True, 0),
    ("H2 nessuna impostazione, gamehist, info 3", [], True, 3),
    ("H3 book 0 + hash + 1 thread, gamehist, info 0", ["set book 0", "set hashsize 256", "set searchthreads 1"], True, 0),
    ("H4 H3 + database 2-8 abilitato, gamehist, info 0", "DB_SI", True, 0),
    ("H5 impostazione di valida (database impostato ma spento), gamehist, info 0", "DB_NO", True, 0),
    ("H6 impostazione di valida, senza gamehist, info 0", "DB_NO", False, 0),
    ("H7 impostazione di valida, senza gamehist, info 3 (come la corsa fallita)", "DB_NO", False, 3),
    ("H8 H3 + allscores 1, gamehist, info 0",
     ["set book 0", "set hashsize 256", "set searchthreads 1", "set allscores 1"], True, 0),
]


def cmd_diagnosi(a):
    """One child per hypothesis, the start position only: which setting makes the engine search."""
    logp = os.path.join(a.cartella, "diagnosi.jsonl")
    doc_prima = _stato_file(DOCUMENTI_LOG)
    db_si = ["set book 0", "set hashsize %d" % a.hash, "set searchthreads 1", "set dbpath %s" % a.db,
             "set dbmbytes %d" % a.dbmb, "set max_dbpieces %d" % a.max_pezzi, "set enable_wld 1"]
    db_no = ["set hashsize %d" % a.hash, "set book 0", "set dbpath %s" % a.db, "set dbmbytes %d" % a.dbmb,
             "set max_dbpieces %d" % a.max_pezzi, "set searchthreads 1"]
    # numbering check, no search: the engine's own legal moves of our FENs
    forz = L.posizioni_forzate(3)
    cmds = ["get movelist " + f for f in [L.INIZIO] + forz] + ["get enable_wld", "get allscores", "about"]
    r = esegui([{"id": i, "tipo": "comando", "comando": c, "scopo": "movelist"} for i, c in enumerate(cmds)],
               base_spec(a, []), logp, a.cwd)
    print("== numerazione (get movelist, nessuna ricerca)")
    for x in r:
        if x["tipo"] == "comando":
            print("  %s -> %s %s" % (x["comando"][:60], x.get("ritorno"),
                                     (x.get("risposta") or x.get("esito", ""))[:300].replace("\n", " | ")))
    for f in [L.INIZIO] + forz:
        p = L.rf.parse_fen(f)
        print("  nostre mosse da %s: %s" % (f, " ".join(sorted(m.notation() for m in L.rules.legal_moves(p)))))
    print("== ipotesi (posizione iniziale, mappatura t4n, %.1f s)" % a.tempo_diagnosi)
    for k, (nome, imp, gh, info) in enumerate(IPOTESI):
        imp = db_si if imp == "DB_SI" else (db_no if imp == "DB_NO" else imp)
        for m in ("t4n",) + (("t7s",) if k == 1 else ()):
            ch = [{"id": 0, "tipo": "mossa", "fen": L.INIZIO, "mappatura": m, "maxtime": a.tempo_diagnosi,
                   "scopo": "diagnosi", "ipotesi": nome, "gamehist": gh, "info": info}]
            rr = esegui(ch, base_spec(a, imp), logp, a.cwd)
            mv = next((x for x in rr if x["tipo"] == "mossa"), None)
            imp_r = next((x for x in rr if x["tipo"] == "imposta"), {}).get("imposta", [])
            if mv is None:
                stop = next((x for x in rr if x["tipo"] == "arresto"), {})
                print("%s [%s]: nessuna risposta (%s)" % (nome, m, stop.get("motivo")))
                continue
            if not mv.get("ok"):
                print("%s [%s]: %s (codice %s)" % (nome, m, mv.get("esito"), mv.get("codice")))
            else:
                e = L.esito_mossa(L.INIZIO, m, mv)
                print("%s [%s]: ritorno %s, %.2f s, mossa %s (%s), stringa %r, gamehist %s" % (
                    nome, m, mv["ritorno"], mv["secondi"], "legale" if e["legale"] else "NON legale", e["fonte"],
                    (mv.get("str") or "")[:160], mv.get("gamehist_risposta")))
            rifiutati = [i["comando"] for i in imp_r if not i["ritorno"]]
            if rifiutati:
                print("    impostazioni non accettate: %s" % rifiutati)
    print("registro dell'engine %s: prima %s, dopo %s" % (DOCUMENTI_LOG, doc_prima, _stato_file(DOCUMENTI_LOG)))
    return 0


def cmd_valida(a):
    cart = a.cartella
    logp = os.path.join(cart, "valida.jsonl")
    imp = imposta_predefinita(a)
    base = base_spec(a, imp)
    verdetti = {}
    # 0. game type
    r = esegui([{"id": 0, "tipo": "comando", "comando": "get gametype", "scopo": "tipo"}], base, logp, a.cwd)
    gt = next((x for x in r if x["tipo"] == "comando"), {})
    imp_esito = next((x for x in r if x["tipo"] == "imposta"), {}).get("imposta")
    verdetti["tipo_di_gioco"] = {"risposta": gt.get("risposta"), "ritorno": gt.get("ritorno"),
                                 "passa": (gt.get("risposta") or "").strip() == "22"}
    print("impostazioni:", json.dumps(imp_esito))
    print("VERDETTO 0 tipo di gioco: risposta %r -> %s (22 = italiana nell'interfaccia CheckerBoard)"
          % (gt.get("risposta"), "PASSA" if verdetti["tipo_di_gioco"]["passa"] else "NON PASSA"))
    # 1-2. mapping discovery
    forzate = L.posizioni_forzate(a.forzate)
    prova1 = [L.INIZIO] + forzate[:5]
    ch = []
    for m in L.MAPPATURE:
        ch += _mosse(prova1, m, a.tempo_mappe, "mappa1", len(ch) + 1)
    r1 = esegui(ch, base, logp, a.cwd)
    b1 = L.bilancio_mappature([(x["mappatura"], x["fen"], x) for x in r1 if x["tipo"] == "mossa"])
    cand = [m for m in L.MAPPATURE if b1.get(m, {}).get("legali", 0) == len(prova1)]
    print("fase 1 (%d posizioni per mappatura): " % len(prova1) +
          " ".join("%s:%d/%d" % (m, b1.get(m, {}).get("legali", 0), len(prova1)) for m in L.MAPPATURE))
    specchi = [L.specchio(f) for f in forzate]
    risultati2 = {}
    for m in cand:
        r2 = esegui(_mosse([L.INIZIO] + forzate + specchi, m, a.tempo_mappe, "mappa2", 10000), base, logp, a.cwd)
        risultati2[m] = {x["fen"]: x for x in r2 if x["tipo"] == "mossa"}
    tab = {}
    for m, rs in risultati2.items():
        b = L.bilancio_mappature([(m, f, x) for f, x in rs.items()])[m]
        coppie = [(f, rs[f], s, rs[s], m) for f, s in zip(forzate, specchi) if f in rs and s in rs]
        buone, tot = L.coerenza_specchio(coppie)
        tab[m] = {"chiamate": b["chiamate"], "legali": b["legali"], "specchio": [buone, tot],
                  "passa": b["legali"] == b["chiamate"] == 1 + 2 * len(forzate) and buone == tot == len(forzate)}
        print("fase 2 %s: mosse legali e forzate %d/%d, risposte speculari %d/%d" % (m, b["legali"], b["chiamate"], buone, tot))
    passate = [m for m in L.MAPPATURE if tab.get(m, {}).get("passa")]
    verdetti["mappatura"] = {"fase1": b1, "fase2": tab, "passate": passate, "passa": bool(passate)}
    print("VERDETTO 1-2 mappatura: %s" % ("PASSA con %s (equivalenti: %s)" % (passate[0], passate[1:]) if passate
                                          else "NON PASSA: nessuna mappatura al 100%%"))
    conv = {"verdetti": verdetti, "imposta": imp, "imposta_esito": imp_esito, "info": a.info}
    if not passate:
        _scrivi_conv(a, conv)
        return 1
    m = passate[0]
    conv["mappatura"] = m
    # 3. score sign and scale
    insiemi = {"+2": L.posizioni_vinte(20, 2, 4, 2), "-2": L.posizioni_vinte(20, 4, 2, 4), "+1": L.posizioni_vinte(20, 5, 4, 3)}
    voci, per = [], {}
    for nome, fens in insiemi.items():
        r3 = esegui(_mosse(fens, m, a.tempo_segno, "segno" + nome, 20000), base, logp, a.cwd)
        # exact scores only: a bound (value>/value<) does not say the sign; a database draw is 0
        per[nome] = [(x["fen"], L.punteggio_esatto(x.get("str")), x.get("ritorno"))
                     for x in r3 if x["tipo"] == "mossa" and x.get("ok")]
        rel = collections.Counter(L.leggi_punteggio(x.get("str"))["relazione"] for x in r3 if x["tipo"] == "mossa")
        print("segno %s: forme delle risposte %s" % (nome, dict(rel)))
        if nome != "+1":
            voci += [(f, v, 1 if nome == "+2" else -1) for f, v, _ in per[nome]]
    conti = L.segno_convenzione(voci)
    migliore = max(conti, key=lambda k: conti[k][0])
    giusti, n = conti[migliore]
    passa3 = n >= 30 and giusti >= 0.9 * n
    mediane = {}
    for nome, xs in per.items():
        vs = sorted(L.per_chi_muove(f, v, migliore) for f, v, _ in xs if v is not None)
        mediane[nome] = vs[len(vs) // 2] if vs else None
    verdetti["segno"] = {"conti": conti, "convenzione": migliore, "mediane": mediane, "passa": passa3,
                         "ritorni": {k: [r for _, _, r in v] for k, v in per.items()}}
    print("segno: per convenzione (giusti/letti) %s; mediane per chi muove %s" % (conti, mediane))
    print("VERDETTO 3 segno: %s (convenzione '%s', %d/%d)" % ("PASSA" if passa3 else "NON PASSA", migliore, giusti, n))
    conv["segno"] = migliore
    # 4. opening book
    if os.path.exists(a.grafo):
        camp = L.campione_libro(a.grafo, a.libro_n)
        r4 = esegui(_mosse([f for f, _ in camp], m, a.tempo_libro, "libro", 30000), base, logp, a.cwd)
        val = dict(camp)
        xs, ys = [], []
        for x in r4:
            if x["tipo"] == "mossa" and x.get("ok"):
                v = L.per_chi_muove(x["fen"], L.punteggio_esatto(x.get("str")), migliore)
                if v is None:
                    continue
                xs.append(val[x["fen"]])
                ys.append(v if x["fen"][0] == "B" else -v)   # good for Black, as the book
        pear, spear, pend = L.correlazioni(xs, ys)
        forti = [(b, e) for b, e in zip(xs, ys) if abs(b) >= 30]
        accordo = sum((b > 0) == (e > 0) for b, e in forti if e != 0)
        passa4 = bool(forti) and accordo >= 0.8 * len(forti) and (spear or 0) >= 0.5
        verdetti["libro"] = {"n": len(xs), "pearson": pear, "spearman": spear, "pendenza": pend,
                             "segno_concorde": [accordo, len(forti)], "passa": passa4}
        print("VERDETTO 4 libro: %s (n=%d, segno concorde %d/%d con |libro|>=30, Pearson %s, Spearman %s, "
              "pendenza motore/libro %s)" % ("PASSA" if passa4 else "NON PASSA", len(xs), accordo, len(forti),
                                             _f(pear), _f(spear), _f(pend)))
    else:
        verdetti["libro"] = {"passa": False, "motivo": "manca %s" % a.grafo}
        print("VERDETTO 4 libro: NON ESEGUITO (manca %s)" % a.grafo)
    _scrivi_conv(a, conv)
    return 0 if passa3 else 1


def _f(x):
    return "-" if x is None else "%.3f" % x


def _scrivi_conv(a, conv):
    conv["scritto"] = time.strftime("%Y-%m-%d %H:%M:%S")
    with open(a.convenzioni, "w") as f:
        json.dump(conv, f, indent=1)


def richieste_lotto(a, conv):
    import analizza
    tutte = analizza.carica(analizza.ESTRATTI)
    fens = []
    visti = set()
    for nome, (js, _) in analizza.insiemi(tutte).items():
        for j in js:
            for n in j["nodi_x"]:
                for c in n["figli"]:
                    if c["nodo"] not in visti:
                        visti.add(c["nodo"])
                        fens.append(c["nodo"])
    out = []
    for t in a.tempi:
        out += _mosse(fens, conv["mappatura"], t, "lotto", len(out) + 100000)
    return out, len(fens)


def cmd_lotto(a):
    conv = L.leggi_convenzioni(a.convenzioni)
    v = (conv or {}).get("verdetti", {})
    if not conv or not v.get("mappatura", {}).get("passa") or not v.get("segno", {}).get("passa"):
        print("RIFIUTO: `valida` non ha una mappatura al 100% e un segno validato (%s)" % a.convenzioni)
        return 2
    logp = os.path.join(a.cartella, "lotto.jsonl")
    tutte, n_pos = richieste_lotto(a, conv)
    # a check of `allscores`: the node position itself (X to move), every root move scored in one
    # search, on a few nodes, compared afterwards with the one-call-per-move scores.  Used only for
    # that comparison, never for the order (one call per move is the documented score).
    controllo = []
    for t in a.tempi:
        controllo += [dict(r, maxtime=t, id=200000 + len(controllo) + i, scopo="tutte")
                      for i, r in enumerate(nodi_controllo(a, conv))]
    log = L.leggi_log(logp)
    fare = L.da_fare(tutte, log)
    fare_c = L.da_fare(controllo, log)
    stima = (sum(r["maxtime"] + 0.1 for r in fare) / a.paralleli + sum(r["maxtime"] + 0.1 for r in fare_c)
             + 2 * 5 * len(a.tempi))
    print("posizioni %d, budget %s s: chiamate %d (+%d di controllo allscores), già fatte %d, da fare %d; "
          "durata attesa circa %.0f minuti, %d motori alla volta, ciascuno su una CPU logica %s" % (
              n_pos, a.tempi, len(tutte), len(controllo), len(tutte) + len(controllo) - len(fare) - len(fare_c),
              len(fare) + len(fare_c), stima / 60, a.paralleli, cpu_per_motori(a.paralleli) or "(la più alta)"))
    if a.stima:
        return 0
    eng = os.path.join(a.app, "engines")
    prima = {d: _elenco(d) for d in (eng, a.app)}
    if fare_c:
        print("controllo allscores su %d nodi" % (len(fare_c) // max(1, len(a.tempi))), flush=True)
        esegui(fare_c, base_spec(a, conv["imposta"] + ["set allscores 1"]), logp, a.cwd)
    contatore = {"n": 0}

    def eco(rec):
        if rec["tipo"] == "mossa":
            contatore["n"] += 1
            if contatore["n"] % 25 == 0 or not rec.get("ok"):
                print("%d/%d %s" % (contatore["n"], len(fare), "ok" if rec.get("ok") else rec.get("esito")), flush=True)
    esegui_parallelo(fare, base_spec(a, conv["imposta"]), logp, a.cwd, a.paralleli, eco=eco)
    log = L.leggi_log(logp)
    rest = L.da_fare(tutte, log) + L.da_fare(controllo, log)
    rel = collections.Counter(L.leggi_punteggio(r.get("str"))["relazione"] for r in log
                              if r.get("tipo") == "mossa" and r.get("ok") and r.get("scopo") == "lotto")
    print("forme delle risposte: %s" % dict(rel))
    for d in prima:
        nuovi = _elenco(d) - prima[d]
        print("file nuovi in %s: %s" % (d, sorted(nuovi) or "nessuno"))
    print("fine: mancano %d chiamate (rilanciare `lotto` per riprenderle)" % len(rest))
    return 0


def _conv_validate(a):
    conv = L.leggi_convenzioni(a.convenzioni)
    v = (conv or {}).get("verdetti", {})
    if not conv or not v.get("mappatura", {}).get("passa") or not v.get("segno", {}).get("passa"):
        print("RIFIUTO: `valida` non ha una mappatura al 100% e un segno validato (%s)" % a.convenzioni)
        return None
    return conv


def _suffisso(a):
    return "_" + a.etichetta if a.etichetta else ""


SOGLIE_CONFRONTO = {"segno_concorde": 0.9, "spearman": 0.8, "stessa_mossa": 0.6}


def cmd_posizioni(a):
    """Score a supplied list at 1 s per FEN. Freeze the first exact answer per position."""
    from oracolo_x import libro_guida, scrivi

    conv = _conv_validate(a)
    if not conv or not a.posizioni or not a.uscita:
        print("RIFIUTO: posizioni richiede --posizioni e --uscita e convenzioni validate")
        return 2
    with open(a.posizioni, encoding="ascii") as f:
        fens = sorted(set(f.read().split()))
    if not fens or not all(libro_guida.fen_valida(f) for f in fens):
        print("RIFIUTO: serve un elenco di FEN canoniche")
        return 2
    imp = imposta_predefinita(a)
    chiave = hashlib.sha256(json.dumps([ATTESI, imp, a.info, OPZ_MOSSA, conv["segno"], conv["mappatura"]],
                                       sort_keys=True).encode("utf-8")).hexdigest()
    logp = os.path.join(a.cartella, "posizioni-" + chiave + ".jsonl")
    richieste = _mosse(fens, conv["mappatura"], 1.0, "posizioni")
    richieste_per_fen = {r["fen"]: L.chiave_richiesta(r) for r in richieste}

    def dal_registro():
        punteggi = {}
        for r in L.leggi_log(logp):
            fen = r.get("fen")
            if fen not in richieste_per_fen or L.chiave_richiesta(r) != richieste_per_fen[fen] or not r.get("ok"):
                continue
            valore = L.per_chi_muove(fen, L.punteggio_esatto(r.get("str")), conv["segno"])
            if valore is not None and abs(valore) <= 100000:
                punteggi.setdefault(fen, valore if fen[0] == "B" else -valore)
        return punteggi

    fatti = dal_registro()
    fare = [r for r in richieste if r["fen"] not in fatti]
    if fare:
        # After an interruption, isolate a torn last record before appending.
        with open(logp, "ab+") as f:
            if f.seek(0, os.SEEK_END):
                f.seek(-1, os.SEEK_END)
                if f.read(1) != b"\n":
                    f.write(b"\n")
        esegui_parallelo(fare, base_spec(a, imp), logp, a.cwd, a.paralleli)
    punteggi = dal_registro()
    scrivi(a.uscita, punteggi, "kingsrow_1s_" + chiave)
    print("punteggi esatti %d/%d, nuove richieste %d, registro %s" %
          (len(punteggi), len(fens), len(fare), logp))
    return 0


def cmd_confronta(a):
    """The same positions as a reference log (the PC's lotto.jsonl) on this engine: chosen move,
    sign, rank.  Settings: the current options (imposta_predefinita, e.g. --max-pezzi 8 or 10),
    not those of `valida`, so that two runs differ only in what is being compared."""
    conv = _conv_validate(a)
    if not conv:
        return 2
    if not a.riferimento or not os.path.exists(a.riferimento):
        print("RIFIUTO: serve --riferimento <lotto.jsonl del PC> (manca %s)" % a.riferimento)
        return 2
    rif_m, rif_t = L.campione_riferimento(L.leggi_log(a.riferimento), a.tempo_confronto, a.campione)
    m, scopo = conv["mappatura"], "confronto" + _suffisso(a)
    req = [dict({"id": 300000 + i, "tipo": "mossa", "fen": r["fen"], "mappatura": m, "maxtime": a.tempo_confronto,
                 "scopo": scopo}, **OPZ_MOSSA) for i, r in enumerate(rif_m)]
    req_t = [dict({"id": 350000 + i, "tipo": "mossa", "fen": r["fen"], "mappatura": m, "maxtime": a.tempo_confronto,
                   "scopo": scopo + "_tutte"}, **OPZ_MOSSA) for i, r in enumerate(rif_t)]
    logp = os.path.join(a.cartella, "confronto.jsonl")
    log = L.leggi_log(logp)
    fare, fare_t = L.da_fare(req, log), L.da_fare(req_t, log)
    imp = imposta_predefinita(a)
    print("confronto '%s': %d posizioni (+%d nodi allscores) a %.1f s dal riferimento %s; da fare %d + %d; "
          "impostazioni %s" % (scopo, len(req), len(req_t), a.tempo_confronto, a.riferimento, len(fare), len(fare_t), imp))
    if fare_t:
        esegui(fare_t, base_spec(a, imp + ["set allscores 1"]), logp, a.cwd)
    if fare:
        esegui_parallelo(fare, base_spec(a, imp), logp, a.cwd, a.paralleli)
    nuovi = {}
    for r in L.leggi_log(logp):
        if r.get("tipo") == "mossa" and r.get("ok") and r.get("scopo") in (scopo, scopo + "_tutte"):
            nuovi.setdefault((r["scopo"], r["fen"]), r)
    coppie = [(r, nuovi[(scopo, r["fen"])]) for r in rif_m if (scopo, r["fen"]) in nuovi]
    coppie_t = [(r, nuovi[(scopo + "_tutte", r["fen"])]) for r in rif_t if (scopo + "_tutte", r["fen"]) in nuovi]
    c = L.confronto(coppie, coppie_t, conv.get("segno", "nero"))
    t = c["tutte"]

    def quota(x, n):
        return "%d/%d (%s)" % (x, n, "%.0f%%" % (100.0 * x / n) if n else "-")
    print("| fascia | coppie | stessa mossa (entrambe legali) | segno concorde (|rif|>=30) | nuovo = 0 | Spearman | |diff| mediana |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for nome, d in [("tutte", t)] + list(c["fasce"].items()):
        print("| %s | %d | %s | %s | %d | %s | %s |" % (nome, d["coppie"], quota(d["stessa_mossa"], d["mosse_legali"]),
                                                    quota(d["segno_concorde"], d["forti"]), d["nuovo_zero"],
                                                    _f(d["spearman"]), d["differenza_mediana"]))
    n = c["nodi"]
    print("nodi allscores: %d, stessa prima mossa %d, Spearman mediano %s" % (n["nodi"], n["stessa_prima"],
                                                                            _f(n["spearman_mediano"])))
    for k, v in c["velocita"].items():
        print("velocità (riferimento con %s motori): %d coppie, kN/s mediani %s -> %s, rapporto mediano %s"
              % (k, v["n"], v["rif_mediana"], v["nuovo_mediana"], _f(v["rapporto_mediano"])))
    passa = (t["forti"] > 0 and t["segno_concorde"] >= SOGLIE_CONFRONTO["segno_concorde"] * t["forti"]
             and (t["spearman"] or 0) >= SOGLIE_CONFRONTO["spearman"]
             and t["mosse_legali"] > 0 and t["stessa_mossa"] >= SOGLIE_CONFRONTO["stessa_mossa"] * t["mosse_legali"])
    print("VERDETTO confronto %s: %s (soglie proposte %s; mancano %d coppie)" % (
        scopo, "PASSA" if passa else "NON PASSA", SOGLIE_CONFRONTO, len(req) - len(coppie)))
    with open(os.path.join(a.cartella, "confronto%s.json" % _suffisso(a)), "w") as f:
        json.dump(dict(c, passa=passa, imposta=imp, riferimento=a.riferimento, tempo=a.tempo_confronto), f, indent=1)
    return 0 if passa else 1


def cmd_velocita(a):
    """Thousands of nodes per second with 1, 2, ... engines at once (--livelli), --per-motore calls
    each, on the reference positions (same as the PC, so the speeds compare) or on quiet
    middle-game positions."""
    conv = _conv_validate(a)
    if not conv:
        return 2
    rif = {}
    if a.riferimento and os.path.exists(a.riferimento):
        rif = {r["fen"]: r for r in L.campione_riferimento(L.leggi_log(a.riferimento), a.tempo_velocita, 10 ** 6)[0]}
        fens = sorted(rif)
    else:
        fens = L.posizioni_di_meta(max(a.livelli) * a.per_motore)
    imp = imposta_predefinita(a)
    logp = os.path.join(a.cartella, "velocita.jsonl")
    riassunto = []
    print("| motori | chiamate ok | kN/s mediani per motore | kN/s totali (mediana x motori) | profondità mediana | "
          "parete s | rapporto mediano con il PC |")
    print("|---:|---:|---:|---:|---:|---:|---:|")
    for n in a.livelli:
        k = min(n * a.per_motore, len(fens))
        scopo = "velocita_%d%s" % (n, _suffisso(a))
        req = [dict({"id": 400000 + i, "tipo": "mossa", "fen": f, "mappatura": conv["mappatura"],
                     "maxtime": a.tempo_velocita, "scopo": scopo}, **OPZ_MOSSA) for i, f in enumerate(fens[:k])]
        fare = L.da_fare(req, L.leggi_log(logp))
        if fare:
            esegui_parallelo(fare, base_spec(a, imp), logp, a.cwd, n)
        recs = [r for r in L.leggi_log(logp) if r.get("scopo") == scopo and r.get("tipo") == "mossa" and r.get("ok")]
        kns = [x for x in (L.velocita_kns(r.get("str")) for r in recs) if x]
        prof = [x for x in (L.leggi_punteggio(r.get("str"))["profondita"] for r in recs) if x is not None]
        parete = (max(r["registrato"] for r in recs) - min(r["registrato"] - r.get("secondi", 0) for r in recs)
                  if recs else None)
        rapp = [L.velocita_kns(r.get("str")) / float(L.velocita_kns(rif[r["fen"]].get("str"))) for r in recs
                if r["fen"] in rif and L.velocita_kns(r.get("str")) and L.velocita_kns(rif[r["fen"]].get("str"))]
        med = L._mediana(kns)
        riga = {"motori": n, "chiamate": len(recs), "kns_mediana": med, "kns_totali": med * n if med else None,
                "profondita_mediana": L._mediana(prof), "parete": parete, "rapporto_pc": L._mediana(rapp)}
        riassunto.append(riga)
        print("| %d | %d | %s | %s | %s | %s | %s |" % (n, len(recs), med, riga["kns_totali"], riga["profondita_mediana"],
                                                       "-" if parete is None else "%.0f" % parete, _f(riga["rapporto_pc"])))
    print("riferimento del PC: 2108 kN/s a un motore (docs/worklog/MOVE_ORDERING.md, 8.1); impostazioni %s" % imp)
    with open(os.path.join(a.cartella, "velocita%s.json" % _suffisso(a)), "w") as f:
        json.dump({"livelli": riassunto, "imposta": imp, "tempo": a.tempo_velocita}, f, indent=1)
    return 0


def nodi_controllo(a, conv, n=10):
    """The first n proof X-nodes of the pools (pool order, then run, then node): requests on the
    node position itself, for the allscores check."""
    import analizza
    out, visti = [], set()
    for nome, (js, _) in analizza.insiemi(analizza.carica(analizza.ESTRATTI)).items():
        for j in js:
            for nd in j["nodi_x"]:
                if nd["nodo"] not in visti and len(out) < n:
                    visti.add(nd["nodo"])
                    out.append({"tipo": "mossa", "fen": nd["nodo"], "mappatura": conv["mappatura"],
                                "maxtime": None, "scopo": "tutte", **OPZ_MOSSA})
    return out


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "_figlio":
        if FLAG not in argv:
            return 2
        return figlio(argv[1], argv[2])
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(FLAG, dest="eseguo", action="store_true", help="required: run the third-party engine")
    ap.add_argument("comando", choices=["sonda", "diagnosi", "valida", "lotto", "confronta", "velocita", "posizioni"])
    ap.add_argument("--motore", choices=["ctypes", "ospite"], default="ctypes",
                    help="ctypes: the DLL in the child (Windows); ospite: the child talks to --comando (wine/kr_ospite.c)")
    ap.add_argument("--comando", dest="comando_ospite", help="--motore ospite: the command that starts the host (JSON list or shell-like string)")
    ap.add_argument("--max-pezzi", type=int, default=8, help="set max_dbpieces (8 as on the PC; 10 with the 2-10 database)")
    ap.add_argument("--riferimento", help="confronta/velocita: a reference log (the PC's lotto.jsonl, copied apart)")
    ap.add_argument("--posizioni", help="posizioni: canonical FEN list (one position per line)")
    ap.add_argument("--uscita", help="posizioni: frozen SUGGERIMENTI 1 score file")
    ap.add_argument("--campione", type=int, default=100, help="confronta: positions taken from the reference")
    ap.add_argument("--tempo-confronto", type=float, default=1.0)
    ap.add_argument("--etichetta", default="", help="confronta/velocita: name of this run (e.g. db8, db10)")
    ap.add_argument("--livelli", type=lambda s: [int(x) for x in s.split(",")], default=[1],
                    help="velocita: engines at once, one level after the other")
    ap.add_argument("--per-motore", type=int, default=4, help="velocita: calls per engine at each level")
    ap.add_argument("--tempo-velocita", type=float, default=1.0)
    ap.add_argument("--app", default=APP)
    ap.add_argument("--db", default=DB)
    ap.add_argument("--cartella", default=L.CARTELLA)
    # the engine finds its weight files only from its own folder (diagnosi: every getmove crashed from
    # another working folder); nothing is written there by the driver, and `sonda`/`diagnosi` saw no
    # file created by the engine; valida and lotto list that folder before and after anyway
    ap.add_argument("--cwd", default=os.path.join(APP, "engines"))
    ap.add_argument("--convenzioni", default=L.CONVENZIONI)
    ap.add_argument("--grafo", default=GRAFO_LIBRO)
    ap.add_argument("--hash", type=int, default=256, help="MB (at most 512)")
    ap.add_argument("--dbmb", type=int, default=256)
    ap.add_argument("--info", type=int, default=0,
                    help="getmove info bits; 0 as CheckerBoard (2 = exact time gives bounds, value>/value<, not scores)")
    ap.add_argument("--cpu", type=int, default=1, help="logical CPUs the child may use (1 or 2)")
    ap.add_argument("--forzate", type=int, default=32)
    ap.add_argument("--tempo-mappe", type=float, default=0.3)
    ap.add_argument("--tempo-segno", type=float, default=0.5)
    ap.add_argument("--tempo-libro", type=float, default=1.0)
    ap.add_argument("--libro-n", type=int, default=100)
    ap.add_argument("--tempi", type=lambda s: [float(x) for x in s.split(",")], default=[1.0, 10.0])
    ap.add_argument("--stima", action="store_true")
    ap.add_argument("--paralleli", type=int, default=1,
                    help="lotto: engines at once, each in its own child on its own logical CPU (0, 2, 4, ...)")
    ap.add_argument("--gamehist", choices=["si", "no"], default="si",
                    help="send 'set gamehist <FEN>' before every getmove, as CheckerBoard does")
    ap.add_argument("--wld", choices=["si", "no"], default="si", help="enable the 2-8 piece WLD database")
    ap.add_argument("--tempo-diagnosi", type=float, default=1.0)
    ap.add_argument("--motore-finto", help=argparse.SUPPRESS)   # tests only: no DLL is loaded
    a = ap.parse_args(argv)
    if not a.eseguo:
        print("RIFIUTO: serve %s (esegue un binario di terzi, solo per l'esperimento autorizzato)" % FLAG)
        return 2
    if a.hash > 512 or a.cpu not in (1, 2):
        print("RIFIUTO: hash al più 512 MB, 1 o 2 CPU")
        return 2
    tetto = massimo_paralleli()
    if not all(1 <= x <= tetto for x in [a.paralleli] + a.livelli):
        print("RIFIUTO: --paralleli e --livelli fra 1 e %d (%s)" % (
            tetto, "un motore per core fisico" if WINDOWS else "le CPU logiche concesse a questo processo"))
        return 2
    if not 2 <= a.max_pezzi <= 10 or not re.match(r"^[a-z0-9_]{0,20}$", a.etichetta):
        print("RIFIUTO: --max-pezzi fra 2 e 10, --etichetta di sole minuscole, cifre e _")
        return 2
    if a.motore == "ospite":
        try:
            leggi_comando(a.comando_ospite)
        except ValueError as e:
            print("RIFIUTO: --motore ospite richiede --comando valido (%s)" % e)
            return 2
    elif not WINDOWS and not a.motore_finto:
        print("RIFIUTO: --motore ctypes solo su Windows; qui serve --motore ospite --comando ...")
        return 2
    if not a.motore_finto:
        motivo = controlla_impronte(a.app)
        if motivo:
            print("RIFIUTO: " + motivo)
            return 2
    os.makedirs(a.cartella, exist_ok=True)
    OPZ_MOSSA["gamehist"] = a.gamehist == "si"
    return {"sonda": cmd_sonda, "diagnosi": cmd_diagnosi, "valida": cmd_valida, "lotto": cmd_lotto,
            "confronta": cmd_confronta, "velocita": cmd_velocita, "posizioni": cmd_posizioni}[a.comando](a)


if __name__ == "__main__":
    sys.exit(main())
