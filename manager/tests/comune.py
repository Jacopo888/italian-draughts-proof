"""Shared helpers of the manager tests (SOLVER 11.5).

Environment:
  DAMA_RADICE        project root (default: two levels above this file)
  DAMA_SOLVER        dama_solver (default ~/dama-build/manager-solver/dama_solver)
  DAMA_VERIFY        dama_verify (default ~/dama-build/manager-verify/dama_verify)
  DAMA_EGDB_TOOL     egdb_tool   (default ~/dama-build/manager-egdb/egdb_tool)
  DAMA_EGDB_DIR      Kingsrow database folder (tests that need it are skipped without it)
  DAMA_GESTORE_TMP   scratch folder (default ~/dama-build/manager-test)
  DAMA_GESTORE_SCALA scales the sizes of the generated sets (float, default 1)
  DAMA_GESTORE_TIENI=1 keeps the scratch folders
  DAMA_GESTORE_ESEGUI extra options of every `esegui` (e.g. "--esecutore servizio",
                     "--verifica seriale --figli tutti"): the same tests in another mode
  DAMA_GESTORE_CREA  extra options of every `crea` (e.g. "--politica pn --finestra 4"):
                     the same tests with another policy (docs/worklog/MANAGER_FOR_THE_PILOT.md)
"""

import os
import shutil
import subprocess
import sys
import tempfile

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.abspath(os.environ.get("DAMA_RADICE", os.path.join(QUI, "..", "..")))
GESTORE = os.path.join(RADICE, "manager", "dama_gestore.py")
CASA = os.path.expanduser("~")
SOLVER = os.environ.get("DAMA_SOLVER", os.path.join(CASA, "dama-build", "manager-solver", "dama_solver"))
VERIFY = os.environ.get("DAMA_VERIFY", os.path.join(CASA, "dama-build", "manager-verify", "dama_verify"))
EGDB_TOOL = os.environ.get("DAMA_EGDB_TOOL", os.path.join(CASA, "dama-build", "manager-egdb", "egdb_tool"))
EGDB_DIR = os.environ.get("DAMA_EGDB_DIR")
TMP = os.environ.get("DAMA_GESTORE_TMP", os.path.join(CASA, "dama-build", "manager-test"))
ESEGUI = os.environ.get("DAMA_GESTORE_ESEGUI", "").split()
CREA = os.environ.get("DAMA_GESTORE_CREA", "").split()
PN = "pn" in CREA

sys.path.insert(0, os.path.join(RADICE, "ref"))
sys.path.insert(0, os.path.join(RADICE, "manager"))


def scala(n):
    try:
        f = float(os.environ.get("DAMA_GESTORE_SCALA", "1"))
    except ValueError:
        f = 1.0
    return max(1, int(round(n * f)))


class Rapporto:
    def __init__(self, nome):
        self.nome = nome
        self.errori = []
        self.conti = {}

    def conta(self, k, n=1):
        self.conti[k] = self.conti.get(k, 0) + n

    def errore(self, msg):
        self.errori.append(msg)
        print("ERRORE %s" % msg, flush=True)

    def controlla(self, cond, msg):
        if not cond:
            self.errore(msg)
        return cond

    def fine(self):
        for k in sorted(self.conti):
            print("  %s: %d" % (k, self.conti[k]))
        if self.errori:
            print("%s: FALLITO (%d errori)" % (self.nome, len(self.errori)))
            return 1
        print("%s: OK" % self.nome)
        return 0


class Cartella:
    def __init__(self, tag):
        os.makedirs(TMP, exist_ok=True)
        self.path = tempfile.mkdtemp(prefix=tag + "_", dir=TMP)

    def __enter__(self):
        return self.path

    def __exit__(self, *exc):
        if os.environ.get("DAMA_GESTORE_TIENI") != "1":
            shutil.rmtree(self.path, ignore_errors=True)


def gestore(*args, env=None, timeout=None):
    e = dict(os.environ)
    if env:
        e.update(env)
    args = list(args)
    if args and args[0] == "esegui":
        args += ESEGUI
    p = subprocess.run([sys.executable, "-I", "-B", GESTORE] + [str(a) for a in args],
                       capture_output=True, text=True, env=e, timeout=timeout)
    return p.returncode, p.stdout, p.stderr


def crea(stato, *opzioni, risolutore=None):
    rc, out, err = gestore("crea", stato, "--verificatore", VERIFY, "--risolutore", risolutore or SOLVER,
                           *(list(opzioni) + CREA))
    if rc != 0:
        raise RuntimeError("crea: %d %s %s" % (rc, out, err))


def leggi_file_lavoro(stato, id_, nome):
    """A file of a finished job: from lavori/<id>/ or, once packed (pacchi.py), from its pack."""
    from gestore import pacchi
    b = pacchi.leggi_lavoro(stato, id_, nome)
    return None if b is None else b.decode("ascii", "replace")


def rimuovi_copie_nei_pacchi(stato, sha):
    """Remove from every pack the copies of certificate `sha` (a job's certificato.* or a
    child's figli/<sha>.*): rewrites the pack files.  Returns how many copies were removed."""
    import hashlib
    import zlib
    from gestore import durevole, pacchi
    d = os.path.join(stato, "pacchi")
    if not os.path.isdir(d):
        return 0
    tolti = 0
    for f in sorted(os.listdir(d)):
        p = os.path.join(d, f)
        record, _ = pacchi.leggi_file_pacco(p)
        nuovo = []
        for id_, off, n, _ in record:
            with open(p, "rb") as fh:
                fh.seek(off)
                file = pacchi.scomponi(zlib.decompress(fh.read(n)))
            for nome in list(file):
                if (nome.startswith("certificato.") or nome.startswith("figli/" + sha)) and \
                        nome.endswith((".txt", ".bin")):
                    tmp = p + ".controllo"
                    with open(tmp, "wb") as fh:
                        fh.write(file[nome])
                    if durevole.impronta_certificato(tmp) == sha:
                        del file[nome]
                        tolti += 1
                    os.unlink(tmp)
            corpo = b"".join(b"%s %d\n%s" % (k.encode(), len(v), v) for k, v in sorted(file.items()))
            c = zlib.compress(corpo)
            nuovo.append(b"PACCO 1 %s %d %s\n" % (id_.encode(), len(c), hashlib.sha256(c).hexdigest().encode()) + c)
        with open(p, "wb") as fh:
            fh.write(b"".join(nuovo))
    return tolti


def avvia(stato, env=None, extra=()):
    """Start `esegui` in the background; returns the Popen."""
    e = dict(os.environ)
    if env:
        e.update(env)
    return subprocess.Popen([sys.executable, "-I", "-B", GESTORE, "esegui", stato] + list(extra) + ESEGUI,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, env=e)


def rapporto(stato):
    kv = {}
    aperti = []
    try:
        for r in open(os.path.join(stato, "rapporto.txt")).read().splitlines():
            k, _, v = r.partition(" ")
            if k == "aperto":
                aperti.append(v)
            else:
                kv[k] = v
    except OSError:
        return None
    kv["aperti"] = aperti
    return kv


def processi_lavoro(stato):
    """Worker processes of the state folder `stato` still alive: (pid, job folder).

    A `risolvi` process names the state folder in its argv; a job of the fork
    server (`esegui --esecutore servizio`) is a child of `dama_solver servizio`,
    whose working directory is the state folder, and its stdout is the job's
    stdout file. The server itself is listed with folder None."""
    out = []
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            cmd = open("/proc/%s/cmdline" % pid, "rb").read().split(b"\0")
        except OSError:
            continue
        if b"risolvi" in cmd and any(stato.encode() in c for c in cmd):
            uscita = cmd[cmd.index(b"--uscita") + 1] if b"--uscita" in cmd else b""
            out.append((int(pid), os.path.basename(uscita).split(b".")[0]))
        elif len(cmd) > 1 and cmd[1] == b"servizio":
            try:
                if os.readlink("/proc/%s/cwd" % pid) != stato:
                    continue
                o = os.readlink("/proc/%s/fd/1" % pid)
            except OSError:
                continue
            lavoro = None
            if o.endswith("/stdout") and "/lavori/" in o:
                lavoro = os.path.basename(os.path.dirname(o)).split(".")[0].encode()
            out.append((int(pid), lavoro))
    return out


def config(stato):
    kv = {}
    for r in open(os.path.join(stato, "CONFIG")).read().splitlines():
        k, _, v = r.partition(" ")
        kv[k] = v
    return kv


def argomenti_istanza(stato):
    c = config(stato)
    if c["istanza"] == "astratta":
        return ["--grafo", os.path.join(stato, "grafo.txt")]
    if c["database"] == "nessuno":
        return []
    t, _sha, dove = c["database"].split(" ", 2)
    return ["--db", t, os.path.join(stato, dove) if t == "finta" else dove]


def verifica_altrove(stato, tipo, cert_rel, dest):
    """11.5 last point: copy only certificati/ (and the instance files) to a fresh
    folder and run the full check there.  Returns the first output line."""
    c = config(stato)
    if os.path.exists(dest):
        shutil.rmtree(dest)
    shutil.copytree(os.path.join(stato, "certificati"), os.path.join(dest, "certificati"))
    ist = argomenti_istanza(stato)
    nuovi = []
    for a in ist:
        if a.startswith(stato) and os.path.isfile(a):
            b = os.path.join(dest, os.path.basename(a))
            shutil.copy(a, b)
            nuovi.append(b)
        else:
            nuovi.append(a)
    cert = None
    for est in (".txt", ".bin"):
        cand = os.path.join(dest, "certificati", os.path.basename(cert_rel) + est)
        if os.path.exists(cand):
            cert = cand
    if cert is None:
        return "(certificato %s assente da certificati/)" % cert_rel
    p = subprocess.run([VERIFY, "cert", "--richiesta", tipo, c["obiettivo"], c["radice"]] + nuovi +
                       ["--pacchetto", os.path.join(dest, "certificati"), cert], capture_output=True, text=True)
    return (p.stdout.splitlines() or ["(niente) " + p.stderr.strip()])[0]


def esegui_fino_alla_fine(stato, env=None, extra=(), timeout=3600):
    rc, out, err = gestore("esegui", stato, *extra, env=env, timeout=timeout)
    return rc, out, err


def stato_finale(stato):
    """(esito, sha of the final certificate or None) from rapporto.txt."""
    r = rapporto(stato)
    if r is None:
        return None, None
    c = r.get("certificato")
    return r.get("esito"), (os.path.splitext(os.path.basename(c))[0] if c else None)
