"""Launching and polling jobs: the only place that knows where a job runs.

Interface (the manager uses nothing else):

    e = Esecutore(...)
    h = e.avvia(argv, cartella, cwd)  # start the worker; it writes into `cartella`
                                      # (stdout, stderr there too); returns a handle
    e.controlla(h)                    # None while running; else Fine(codice, segnale)
    e.annulla(h)                      # kill it (idempotent)

A job is self-contained: its argv refers only to absolute executables and to
files under `cwd` (the state folder), and all its output goes to `cartella`.
The manager validates the files in `cartella` after the end, so a PBS
implementation (DESIGN phase 6) only needs a shared filesystem: `avvia` would
write a job script that runs argv and then writes the exit code atomically to
`cartella/codice`, submit it with qsub and return the PBS id; `controlla`
would read `cartella/codice` (or qstat for a job that vanished); `annulla`
would qdel.  `EsecutoreLocale` below runs local processes.
"""

import ctypes
import math
import os
import signal
import subprocess
import time

PR_SET_PDEATHSIG = 1


class Fine:
    __slots__ = ("codice", "segnale", "wall", "ru", "sessione")

    def __init__(self, codice, segnale, wall=None, ru=None, sessione=None):
        self.codice, self.segnale = codice, segnale
        self.wall, self.ru = wall, ru    # seconds since the launch, os.wait4 rusage (measurement only)
        # EsecutoreServizio, request `sessione` (docs/worklog/JOB_CONTINUATION.md): the job's
        # files are complete and its search is paused where it stopped (a Sessione)
        self.sessione = sessione

    def __repr__(self):
        return "Fine(codice=%r, segnale=%r)" % (self.codice, self.segnale)


def _figlio_muore_col_padre(ppid):
    def f():
        # Linux: the worker gets SIGKILL when the manager dies, so no orphan
        # keeps writing after a crash (it would write only into its own
        # temporary folder anyway, see Gestore._lancia).
        try:
            libc = ctypes.CDLL(None, use_errno=True)
            libc.prctl(PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0)
        except Exception:
            pass
        if os.getppid() != ppid:
            os._exit(99)
    return f


class Gestito:
    __slots__ = ("p", "inizio", "scadenza", "wall", "ru")


class EsecutoreLocale:
    def __init__(self, secondi_max=0):
        self.secondi_max = secondi_max

    def avvia(self, argv, cartella, cwd, sospendibile=False, sessione=None):
        # no sessions here: every job runs from the start (the same files)
        out = open(os.path.join(cartella, "stdout"), "wb")
        err = open(os.path.join(cartella, "stderr"), "wb")
        try:
            p = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                 preexec_fn=_figlio_muore_col_padre(os.getpid()), close_fds=True)
        finally:
            out.close()
            err.close()
        h = Gestito()
        h.p = p
        h.wall = h.ru = None
        h.inizio = time.monotonic()
        h.scadenza = h.inizio + self.secondi_max if self.secondi_max else None
        return h

    def controlla(self, h):
        if h.p.returncode is None:
            # os.wait4 instead of Popen.poll: same exit status, plus the
            # process's own CPU time and peak RSS for the trace
            try:
                pid, status, ru = os.wait4(h.p.pid, os.WNOHANG)
            except ChildProcessError:
                # reaped elsewhere: the exit status is lost, count it as an interruption
                h.p.returncode = -1
                return Fine(None, "stato_perso", time.monotonic() - h.inizio)
            if pid == 0:
                if h.scadenza is not None and time.monotonic() > h.scadenza:
                    self.annulla(h)
                    return Fine(None, "tempo_gestore", time.monotonic() - h.inizio)
                return None
            h.p.returncode = os.waitstatus_to_exitcode(status)
            h.ru = ru
            h.wall = time.monotonic() - h.inizio
        r = h.p.returncode
        if r < 0:
            return Fine(None, str(-r), h.wall, h.ru)
        return Fine(r, None, h.wall, h.ru)

    def annulla(self, h):
        if h.p.returncode is None and h.p.poll() is None:
            try:
                h.p.kill()
            except ProcessLookupError:
                pass
        try:
            h.p.wait(timeout=30)
        except subprocess.TimeoutExpired:
            pass

    def pid(self, h):
        return h.p.pid

    def attendi(self, secondi):
        """Pause of the manager's polling loop."""
        time.sleep(secondi)

    def chiudi(self):
        pass


# ---------------------------------------------------------------- fork server

class ErroreServizio(Exception):
    pass


class Rusage:
    """The fields of os.wait4's rusage that the trace uses, as reported by the server."""
    __slots__ = ("ru_utime", "ru_stime", "ru_maxrss")

    def __init__(self, u, s, rss):
        self.ru_utime, self.ru_stime, self.ru_maxrss = u, s, rss


class GestitoServizio:
    __slots__ = ("tag", "pid", "inizio", "scadenza", "fine", "servizio", "ucciso", "fresca", "continuazione",
                 "risposta_assente_da", "memoria_minima_kib")


class Sessione:
    """A job of the server paused at the end of its budget (request `sessione`,
    docs/worklog/JOB_CONTINUATION.md): its files are complete, its search waits
    where it stopped.  `memoria_kib`: what it holds (Pss_Anon, measured at the
    pause); `dati`: expansions, path length, inside a closure, pending results."""
    __slots__ = ("tag", "pid", "memoria_kib", "viva", "servizio", "dati", "inizio")

    def __init__(self, tag, pid, memoria_kib, servizio, dati):
        self.tag, self.pid, self.memoria_kib, self.servizio, self.dati = tag, pid, memoria_kib, servizio, dati
        self.viva = True
        self.inizio = time.monotonic()


class EsecutoreServizio:
    """Jobs as children of one `dama_solver servizio` process (docs/worklog/CHAIN_PROFILE.md).

    The server opens the instance and the database once and forks a child for
    every request, so a job starts from the same state as a fresh `risolvi`
    process (same files, same certificates) without paying the opening (about
    3 s and 0.7 GiB of private index with the 2-10 piece database), and the
    children share the index pages. Same interface and same guarantees as
    EsecutoreLocale: the server dies with the manager (PR_SET_PDEATHSIG) and
    its children with the server; a job killed, or lost with a dead server,
    ends as an interruption (codice None), which the manager runs again (C10).
    The server is started at the first job and again after a death.
    `classifica` serves the classification requests of istanza.Dama.
    """

    def __init__(self, risolutore, argomenti, cwd, secondi_max=0):
        self.risolutore = risolutore
        self.argomenti = list(argomenti)   # instance options, the same in every job
        self.cwd = cwd
        self.secondi_max = secondi_max
        self.p = None
        self.buf = b""
        self.per_tag = {}
        self.n = 0
        self.avvii = 0
        self.sessioni = {}             # tag -> Sessione paused (docs/worklog/JOB_CONTINUATION.md)
        self.in_chiusura = {}          # abandoned, still resident until chiusa or observed death
        self.rifiutate = 0             # continuations refused by the session (then run from the start)
        self.da_scrivere = bytearray()
        self.tempo_protocollo = 30.0   # acknowledgement / reaped child without a reply; not a search timeout
        self.prossimo_controllo = 0.0

    # ---------------------------------------------------------- server
    def _servizio(self):
        if self.p is not None and self.p.poll() is None:
            return
        self._morto()
        self.avvii += 1
        self.p = subprocess.Popen([self.risolutore, "servizio"] + self.argomenti, cwd=self.cwd,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  preexec_fn=_figlio_muore_col_padre(os.getpid()), close_fds=True)
        self.buf = b""
        os.set_blocking(self.p.stdout.fileno(), False)
        os.set_blocking(self.p.stdin.fileno(), False)
        scadenza = time.monotonic() + 600
        while True:
            for r in self._righe(attendi=0.5):
                if r.startswith("pronto "):
                    return
            if self.p.poll() is not None or time.monotonic() > scadenza:
                codice = self.p.poll()
                self._chiudi_servizio()
                raise ErroreServizio("dama_solver servizio non e' partito (codice %s)" % codice)

    def _righe(self, attendi=0.0):
        """Lines available on the server's stdout (waits at most `attendi` s for the first)."""
        import select
        if self.p is None:
            return []
        self._svuota_scrittura()
        fd = self.p.stdout.fileno()
        if attendi:
            select.select([fd], [self.p.stdin.fileno()] if self.da_scrivere else [], [], attendi)
            self._svuota_scrittura()
        while True:
            try:
                b = os.read(fd, 1 << 16)
            except BlockingIOError:
                break
            except OSError:
                b = b""
            if not b:
                if self.p.poll() is None:
                    self._guasto("canale_chiuso")
                else:
                    self._morto()
                break
            self.buf += b
            if len(self.buf) > (1 << 20):
                self._guasto("protocollo")
                self.buf = b""
                break
        out = []
        while b"\n" in self.buf:
            r, _, self.buf = self.buf.partition(b"\n")
            out.append(r.decode("ascii", "replace"))
        return out

    def _leggi(self, attendi=0.0):
        for r in self._righe(attendi):
            try:
                self._risposta(r)
            except (ValueError, IndexError, OverflowError):
                self._guasto("protocollo")
                break
        self._controlla_protocollo()

    def _risposta(self, r):
        t = r.split()
        if len(t) >= 3 and t[0] == "avviato" and t[1] in self.per_tag:
            self.per_tag[t[1]].pid = int(t[2])
        elif len(t) >= 10 and t[0] == "sospeso" and t[1] in self.per_tag:
            h = self.per_tag[t[1]]
            codice = int(t[2])
            ru = Rusage(float(t[3]), float(t[4]), int(t[5]))
            if not math.isfinite(ru.ru_utime) or not math.isfinite(ru.ru_stime) or ru.ru_maxrss < 0:
                raise ValueError("rusage non valido")
            wall = time.monotonic() - h.inizio
            s = Sessione(t[1], h.pid, int(t[10]) if len(t) > 10 else 0, h.servizio, t[11:])
            if s.memoria_kib < 0:
                raise ValueError("memoria non valida")
            del self.per_tag[t[1]]
            self.sessioni[t[1]] = s
            if h.ucciso or codice < 0:
                self.abbandona(s)
                h.fine = Fine(None, h.ucciso or str(-codice), wall, ru)
            else:
                h.fine = Fine(codice, None, wall, ru, sessione=s)
        elif len(t) >= 2 and t[0] == "chiusa":
            s = self.sessioni.pop(t[1], None)
            s = self.in_chiusura.pop(t[1], None) or s
            if s is not None:
                s.viva = False
        elif len(t) >= 2 and t[0] == "rifiutato" and t[1] in self.per_tag:
            h = self.per_tag.pop(t[1])
            if h.fresca is not None and not h.ucciso:
                # the session is gone or refused: the same job from the start (same files)
                self.rifiutate += 1
                self.n += 1
                tag = "r%d" % self.n
                richiesta = [h.fresca[0], tag] + h.fresca[1:]
                h.tag, h.pid, h.fresca, h.continuazione = tag, None, None, False
                h.memoria_minima_kib = 0
                self.per_tag[tag] = h
                self._scrivi(richiesta)
            else:
                h.fine = Fine(None, h.ucciso or "rifiutato", time.monotonic() - h.inizio)
        elif len(t) >= 7 and t[0] == "fine" and t[1] in self.per_tag:
            h = self.per_tag[t[1]]
            codice = int(t[2])
            ru = Rusage(float(t[3]), float(t[4]), int(t[5]))
            if not math.isfinite(ru.ru_utime) or not math.isfinite(ru.ru_stime) or ru.ru_maxrss < 0:
                raise ValueError("rusage non valido")
            del self.per_tag[t[1]]
            wall = time.monotonic() - h.inizio
            if h.ucciso:
                h.fine = Fine(None, h.ucciso, wall, ru)
            elif codice < 0:
                h.fine = Fine(None, str(-codice), wall, ru)
            else:
                h.fine = Fine(codice, None, wall, ru)

    def _guasto(self, motivo):
        if self.p is not None and self.p.poll() is None:
            self.p.kill()
            self.p.wait()
        self._morto(motivo)

    def _controlla_protocollo(self):
        now = time.monotonic()
        if now < self.prossimo_controllo or self.p is None:
            return
        self.prossimo_controllo = now + min(1.0, self.tempo_protocollo / 4)
        for h in list(self.per_tag.values()):
            if h.pid is None:
                if now - h.inizio > self.tempo_protocollo:
                    self._guasto("avvio_assente")
                    return
            elif not self._figlio_vivo(h.pid):
                if h.risposta_assente_da is None:
                    h.risposta_assente_da = now
                elif now - h.risposta_assente_da > self.tempo_protocollo:
                    self._guasto("risposta_assente")
                    return
            else:
                h.risposta_assente_da = None
        for tag, s in list(self.sessioni.items()):
            if not self._figlio_vivo(s.pid):
                s.viva = False
                del self.sessioni[tag]
        for tag, s in list(self.in_chiusura.items()):
            if not self._figlio_vivo(s.pid):
                del self.in_chiusura[tag]
            elif now - s.inizio > self.tempo_protocollo:
                # Still alive long after `abbandona` (e.g. releasing a large address space,
                # or a request the server never saw): kill it directly and keep counting its
                # memory until it is observed dead.  Tearing the server down would lose every
                # running job and would stop counting a process that may still be resident.
                try:
                    os.kill(s.pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass
                s.inizio = now

    def _figlio_vivo(self, pid):
        if pid is None or self.p is None:
            return False
        try:
            with open("/proc/%d/stat" % pid) as f:
                fields = f.read().rsplit(")", 1)[1].split()
            return fields[0] not in ("Z", "X") and int(fields[1]) == self.p.pid
        except (OSError, ValueError, IndexError):
            return False

    def _morto(self, motivo="servizio"):
        """The server is gone: every request still pending is an interruption, every
        paused session is lost (its next job runs from the start: the same files)."""
        for tag, h in list(self.per_tag.items()):
            if h.servizio is self.p:
                h.fine = Fine(None, h.ucciso or motivo, time.monotonic() - h.inizio)
                del self.per_tag[tag]
        for tag, s in list(self.sessioni.items()):
            if s.servizio is self.p:
                s.viva = False
                del self.sessioni[tag]
        for tag, s in list(self.in_chiusura.items()):
            if s.servizio is self.p:
                del self.in_chiusura[tag]
        self.da_scrivere.clear()

    def _chiudi_servizio(self):
        if self.p is None:
            return
        try:
            self.p.stdin.close()
        except OSError:
            pass
        try:
            self.p.wait(timeout=30)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait()
        self._morto()
        self.p.stdout.close()
        self.p = None

    def _invia(self, campi):
        for c in campi:
            if "\t" in c or "\n" in c:
                raise ErroreServizio("argomento con tabulazione o a capo: %r" % c)
        self._servizio()
        self.n += 1
        tag = "r%d" % self.n
        h = GestitoServizio()
        h.tag, h.pid, h.fine, h.servizio, h.ucciso = tag, None, None, self.p, None
        h.fresca, h.continuazione = None, False
        h.inizio = time.monotonic()
        h.risposta_assente_da = None
        h.memoria_minima_kib = 0
        h.scadenza = h.inizio + self.secondi_max if self.secondi_max else None
        self.per_tag[tag] = h
        try:
            self._scrivi([campi[0], tag] + campi[1:])
        except ErroreServizio:
            self.per_tag.pop(tag, None)
            raise
        if self.p.poll() is not None:
            self._leggi()
        return h

    def _scrivi(self, campi):
        """Queue one request. A stopped server must not block the event loop."""
        for c in campi:
            if "\t" in c or "\n" in c:
                raise ErroreServizio("argomento con tabulazione o a capo")
        data = ("\t".join(campi) + "\n").encode("utf-8")
        if len(data) > (1 << 20):
            raise ErroreServizio("richiesta del servizio oltre 1 MiB")
        self.da_scrivere.extend(data)
        self._svuota_scrittura()

    def _svuota_scrittura(self):
        if self.p is None:
            return
        try:
            while self.da_scrivere:
                n = os.write(self.p.stdin.fileno(), self.da_scrivere)
                if n <= 0:
                    raise OSError("scrittura senza progresso")
                del self.da_scrivere[:n]
        except BlockingIOError:
            pass
        except OSError:
            self._guasto("servizio")

    # ---------------------------------------------------------- jobs
    def avvia(self, argv, cartella, cwd, sospendibile=False, sessione=None):
        """sospendibile: request `sessione` (the job pauses at the end of its budget and
        its Fine carries a Sessione); sessione: a paused Sessione this job continues
        (same options but a larger budget and another folder), when it is still alive;
        otherwise, or if the session refuses, the job runs from the start (same files)."""
        if argv[0] != self.risolutore or argv[1] != "risolvi" or os.path.abspath(cwd) != os.path.abspath(self.cwd):
            raise ErroreServizio("richiesta non adatta al servizio: %s" % " ".join(argv[:2]))
        self._servizio()
        out, err = os.path.join(cartella, "stdout"), os.path.join(cartella, "stderr")
        fresca = ["sessione" if sospendibile else "lavoro", out, err] + argv[2:]
        if sessione is not None and sessione.viva and sessione.servizio is self.p and \
                self.sessioni.get(sessione.tag) is sessione:
            del self.sessioni[sessione.tag]
            sessione.viva = False
            h = self._invia(["continua", sessione.tag, out, err] + argv[2:])
            h.fresca, h.continuazione = fresca, True
            h.memoria_minima_kib = sessione.memoria_kib
            return h
        return self._invia(fresca)

    def abbandona(self, sessione):
        """Kill a paused session (idempotent)."""
        if self.sessioni.get(sessione.tag) is sessione:
            del self.sessioni[sessione.tag]
            if sessione.servizio is self.p and self.p is not None and self.p.poll() is None:
                sessione.inizio = time.monotonic()
                self.in_chiusura[sessione.tag] = sessione
                self._scrivi(["abbandona", sessione.tag])
        sessione.viva = False

    def memoria_in_chiusura_kib(self):
        self._leggi()
        return sum(s.memoria_kib for s in self.in_chiusura.values())

    def controlla(self, h):
        if h.fine is None:
            self._leggi()
        if h.fine is not None:
            return h.fine
        if h.scadenza is not None and time.monotonic() > h.scadenza:
            self.annulla(h, "tempo_gestore")
            return h.fine
        return None

    def annulla(self, h, motivo="annullato"):
        scadenza = time.monotonic() + 30
        while h.fine is None and time.monotonic() < scadenza:
            if h.pid is not None and not h.ucciso:
                h.ucciso = motivo
                try:
                    if self._figlio_vivo(h.pid):
                        os.kill(h.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            self._leggi(attendi=0.05)
        if h.fine is None:
            # the server does not answer: stop it (its children die with it)
            if self.p is not None:
                self.p.kill()
            self._chiudi_servizio()
            if h.fine is None:
                h.fine = Fine(None, motivo, time.monotonic() - h.inizio)

    def pid(self, h):
        return h.pid

    def attendi(self, secondi):
        """Pause of the polling loop that ends as soon as the server writes a line
        (a job's end is seen at once instead of at the next tick)."""
        if self.p is None:
            time.sleep(secondi)
            return
        if b"\n" in self.buf:
            return
        import select
        try:
            select.select([self.p.stdout.fileno()], [self.p.stdin.fileno()] if self.da_scrivere else [], [], secondi)
        except (OSError, ValueError):
            time.sleep(secondi)

    def classifica(self, testo):
        """`dama_solver classifica` through the server: (code, stdout, stderr)."""
        base = os.path.join(self.cwd, "classifica.%d.%d" % (os.getpid(), self.n + 1))
        fi, fo, fe = base + ".in.tmp", base + ".out.tmp", base + ".err.tmp"
        with open(fi, "w") as f:
            f.write(testo)
        try:
            h = self._invia(["classifica", fi, fo, fe])
            while h.fine is None:
                self._leggi(attendi=0.05)
            codice = h.fine.codice if h.fine.codice is not None else -1
            out = open(fo).read() if os.path.exists(fo) else ""
            err = open(fe).read() if os.path.exists(fe) else ""
            return codice, out, err
        finally:
            for f in (fi, fo, fe):
                try:
                    os.unlink(f)
                except OSError:
                    pass

    def chiudi(self):
        for h in list(self.per_tag.values()):
            self.annulla(h)
        self._chiudi_servizio()
