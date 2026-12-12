"""A helper job for the parallel second stage on the SAME node (docs/CAMPAGNA.md 26).

The guide keeps being the only writer of the ledger and the only one that checks certificates.  A
helper (`campagna.py aiuta`, another PBS job on the same node, its own cores and memory) only RUNS
parallel jobs the guide has published and leaves the results in the guide's own job folders:

    <state>/aiuto/coda.txt          written by the guide (atomic): `<unit> <exit> <attempt> <minutes>`,
                                    the threshold jobs due now that the guide has not started
    <state>/aiuto/unita/<unit>      a claim, created with O_EXCL by whoever runs a job of that unit
                                    (guide or helper): `<owner> <host> <pid> <exit> <attempt> <minutes>`;
                                    one job per unit at a time, never the same job twice
    <state>/parallelo/<id>-t<k>     the job folder (same name as the guide's own); the helper writes
                                    `fine.txt` (exit code) when its worker process has exited
    <state>/aiuto/fine              written by the guide when stage 2 is over: the helper stops

The guide collects a helper's folder like one of its own (PARALLELO, ESITO P, CORSA2, background
check), then removes the claim.  A claim whose owner process is gone (helper killed) and whose folder
holds no result is cleared by the guide: folder deleted, the job is due again.  A helper that gets
SIGTERM terminates its workers, deletes its unfinished folders and its claims.
"""
import hashlib
import os
import socket
import time

from . import durevole


def chiave_unita(un):
    return hashlib.sha256(un.encode()).hexdigest()[:20]


class Aiuto:
    def __init__(self, cartella_stato, chi):
        self.d = os.path.join(cartella_stato, "aiuto")
        self.unita = os.path.join(self.d, "unita")
        os.makedirs(self.unita, exist_ok=True)
        self.chi = chi                                   # "guida" or "aiutante-<job>"
        self.host = socket.gethostname().split(".")[0]

    # ------------------------------------------------------------ claims

    def prendi(self, chiave, u, k, minuti):
        p = os.path.join(self.unita, chiave)
        try:
            fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        except FileExistsError:
            return False
        os.write(fd, ("%s %s %d %s %d %g\n" % (self.chi, self.host, os.getpid(), u, k, minuti)).encode())
        os.fsync(fd)
        os.close(fd)
        return True

    def rilascia(self, chiave):
        try:
            os.unlink(os.path.join(self.unita, chiave))
        except FileNotFoundError:
            pass

    def prese(self):
        """{unit key: (owner, host, pid, exit, attempt, minutes)} of every claim."""
        out = {}
        for n in os.listdir(self.unita):
            try:
                t = open(os.path.join(self.unita, n)).read().split()
                out[n] = (t[0], t[1], int(t[2]), t[3], int(t[4]), float(t[5]))
            except (OSError, ValueError, IndexError):
                continue                 # being written: seen at the next look
        return out

    def presa(self, chiave):
        return os.path.exists(os.path.join(self.unita, chiave))

    def vivo(self, host, pid, chi):
        """The owner of a claim is alive (same node only: claims of another host are never cleared)."""
        if host != self.host:
            return True
        try:
            cmd = open("/proc/%d/cmdline" % pid, "rb").read().replace(b"\0", b" ").decode(errors="replace")
        except OSError:
            return False
        return ("aiuta" in cmd) if chi.startswith("aiutante") else ("esegui" in cmd)

    # ------------------------------------------------------------ queue

    def pubblica(self, voci):
        """voci: [(unit, exit, attempt, minutes, size index)] due and not started by the guide (the size index,
        docs/CAMPAGNA.md 30: a threshold may come back with another size, minutes alone do not tell it)."""
        testo = "".join("%s %s %d %g %d\n" % (chiave_unita(un), u, k, t, j) for un, u, k, t, j in voci)
        durevole.scrivi(os.path.join(self.d, "coda.txt"), testo.encode())

    def coda(self):
        out = []
        try:
            for r in open(os.path.join(self.d, "coda.txt")):
                t = r.split()
                if len(t) in (4, 5):
                    out.append((t[0], t[1], int(t[2]), float(t[3]), int(t[4]) if len(t) == 5 else None))
        except OSError:
            pass
        return out

    def finito(self):
        return os.path.exists(os.path.join(self.d, "fine"))

    def segna_fine(self, si=True):
        p = os.path.join(self.d, "fine")
        if si:
            durevole.scrivi(p, (time.strftime("%Y-%m-%d %H:%M:%S") + "\n").encode())
        elif os.path.exists(p):
            os.unlink(p)
