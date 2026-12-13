"""Measured memory of the whole job, for `esegui --memoria-gb` (docs/worklog/MANAGER_REVIEW.md).

The manager's admission model (Gestore.memoria_lavoro, sessions' Pss_Anon) is an estimate,
not an upper bound: it does not count the manager itself, the fork server, checks beyond
0.4 GB each, children of the workers, or a worker above its model.  What kills a cluster
job is its memory cgroup.  This module reads the non-reclaimable part of the nearest
ancestor cgroup that has a limit: anonymous memory plus shmem (tmpfs files count there),
not the page cache, which the kernel reclaims before it kills anything.  The manager uses
max(model, measurement): a physical decision only (when to start a job, which sessions to
drop), never a logical one.

Without a readable cgroup with a limit (a laptop, a container without the files)
`Misura.gb()` is None and only the model is used.
"""

import os
import time


def _leggi(p):
    try:
        with open(p) as f:
            return f.read()
    except OSError:
        return None


def trova(radice="/sys/fs/cgroup", proc="/proc/self/cgroup"):
    """(stat file, version, limit in bytes) of the nearest ancestor memory cgroup with a
    limit; None if there is none (an unlimited cgroup may contain other users' processes:
    its measurement would say nothing about this job)."""
    testo = _leggi(proc)
    if testo is None:
        return None
    for riga in testo.splitlines():
        parti = riga.split(":", 2)
        if len(parti) != 3:
            continue
        _, ctrl, percorso = parti
        if ctrl == "":
            base, ver, fil_lim, fil_stat = radice, 2, "memory.max", "memory.stat"
        elif "memory" in ctrl.split(","):
            base, ver, fil_lim, fil_stat = os.path.join(radice, "memory"), 1, "memory.limit_in_bytes", "memory.stat"
        else:
            continue
        p = os.path.normpath(os.path.join(base, percorso.lstrip("/")))
        while p.startswith(base):
            if os.path.exists(os.path.join(p, fil_stat)):
                lim = (_leggi(os.path.join(p, fil_lim)) or "").strip()
                if lim.isdigit() and int(lim) < (1 << 60):
                    return os.path.join(p, fil_stat), ver, int(lim)
            if p == base:
                break
            p = os.path.dirname(p)
    return None


def non_recuperabile(stat, ver):
    """Bytes of anonymous memory and shmem in a memory.stat text."""
    kv = {}
    for r in stat.splitlines():
        t = r.split()
        if len(t) == 2 and t[1].isdigit():
            kv[t[0]] = int(t[1])
    if ver == 2:
        return kv.get("anon", 0) + kv.get("shmem", 0)
    return kv.get("total_rss", kv.get("rss", 0)) + kv.get("total_shmem", kv.get("shmem", 0))


class Misura:
    """Sampled at most every `periodo` seconds (one small file read)."""

    def __init__(self, periodo=1.0, dove=None):
        self.periodo = periodo
        self.dove = trova() if dove is None else dove
        self.t = -1e18
        self.v = None
        self.picco = 0.0

    def gb(self):
        if not self.dove:
            return None
        now = time.monotonic()
        if now - self.t >= self.periodo:
            self.t = now
            testo = _leggi(self.dove[0])
            self.v = None if testo is None else non_recuperabile(testo, self.dove[1]) / float(1 << 30)
            if self.v is not None and self.v > self.picco:
                if self.v >= self.picco + 1.0:      # measurement only: the peak, by steps of 1 GiB
                    from . import traccia
                    traccia.evento("memoria_cgroup", "%.2f" % self.v)
                self.picco = self.v
        return self.v

    def limite_gb(self):
        return self.dove[2] / float(1 << 30) if self.dove and self.dove[2] else None


# ---------------------------------------------------------------- the process tree
# docs/worklog/SINGLE_CHAIN.md: where the job has no memory cgroup of its own (the cluster: every job
# sits in /system.slice/pbs.service), what the admission model does not count is measured on
# the manager's own process tree: the manager, the fork server, reporters, checks, the
# classifier.  Proportional anonymous memory (Pss_Anon + Pss_Shmem of smaps_rollup; RssAnon +
# RssShmem of status where smaps_rollup has no such lines): pages shared copy-on-write between
# the fork server and its children are counted once in all.

def _pss_kib(pid):
    t = _leggi("/proc/%d/smaps_rollup" % pid)
    if t is not None:
        kv = {}
        for r in t.splitlines():
            p = r.split()
            if len(p) >= 2 and p[0].endswith(":") and p[1].isdigit():
                kv[p[0][:-1]] = int(p[1])
        if "Pss_Anon" in kv:
            return kv["Pss_Anon"] + kv.get("Pss_Shmem", 0)
    t = _leggi("/proc/%d/status" % pid)
    if t is None:
        return 0
    kv = {}
    for r in t.splitlines():
        p = r.split()
        if len(p) >= 2 and p[0].endswith(":") and p[1].isdigit():
            kv[p[0][:-1]] = int(p[1])
    return kv.get("RssAnon", 0) + kv.get("RssShmem", 0)


def albero(radice, genitori=None):
    """pid -> proportional anonymous KiB for `radice` and all its descendants (and, into the
    dict `genitori` if given, pid -> parent pid)."""
    figli = {}
    for p in os.listdir("/proc"):
        if not p.isdigit():
            continue
        t = _leggi("/proc/%s/stat" % p)
        try:
            ppid = int(t.rsplit(")", 1)[1].split()[1])
        except (AttributeError, IndexError, ValueError):
            continue
        figli.setdefault(ppid, []).append(int(p))
    out, coda = {}, [radice]
    while coda:
        pid = coda.pop()
        if pid in out:
            continue
        out[pid] = _pss_kib(pid)
        for f in figli.get(pid, ()):
            if genitori is not None:
                genitori[f] = pid
            coda.append(f)
    return out


class FuoriModello:
    """GiB of the process tree outside the processes the model charges (jobs in flight,
    paused and closing sessions, and their own children: the reporters, whose copy the model
    charges), sampled at most every `periodo` seconds."""

    def __init__(self, periodo=5.0):
        self.periodo = periodo
        self.t = -1e18
        self.v = 0.0
        self.picco = 0.0
        self.misurati = {}     # modelled pid -> GiB of it and its descendants (last sample)

    def gb(self, modellati):
        now = time.monotonic()
        if now - self.t >= self.periodo:
            self.t = now
            gen = {}
            a = albero(os.getpid(), gen)

            def modellato(p):
                while p is not None:
                    if p in modellati:
                        return p
                    p = gen.get(p)
                return None
            self.misurati = {}
            fuori = 0
            for p, k in a.items():
                m = modellato(p)
                if m is None:
                    fuori += k
                else:
                    self.misurati[m] = self.misurati.get(m, 0.0) + k / float(1 << 20)
            self.v = fuori / float(1 << 20)
            if self.v > self.picco + 0.5:
                from . import traccia
                traccia.evento("memoria_fuori_modello", "%.2f" % self.v, "%.2f" % (sum(a.values()) / float(1 << 20)))
                self.picco = self.v
        return self.v
