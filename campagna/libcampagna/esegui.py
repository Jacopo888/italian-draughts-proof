"""Stage 1 (single jobs) and stage 2 (the manager) on the machine that holds the state folder.

Restartable at any point: a job folder appears only complete (built in `<id>.tmp`, renamed after
the worker's end); a complete folder without its ESITO in the ledger is taken as the result (never
run again); an exit whose certificate the checker accepted is never given to a job again.
Every child process dies with the driver (PR_SET_PDEATHSIG)."""

import ctypes
import resource
import hashlib
import json
import os
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import time
import functools

from . import certificati, durevole, registro
from .progresso import TracciaRadice

_libc = None


def _muori_col_padre(padre=None):
    global _libc
    try:
        if _libc is None:
            _libc = ctypes.CDLL("libc.so.6", use_errno=True)
        _libc.prctl(1, signal.SIGKILL)       # PR_SET_PDEATHSIG
        if padre is not None and os.getppid() != padre:
            os.kill(os.getpid(), signal.SIGKILL)
    except OSError:
        pass


def prefiglio():
    """Capture the parent BEFORE fork; also closes the fork/prctl parent-death race."""
    return functools.partial(_muori_col_padre, os.getpid())


def verdetto(codice, righe):
    """docs/CAMPAIGN.md 25: what the unmodified checker said.  A verdict exists only when it exited
    normally with one: code 0 and first line VALIDO (accepted), or code 1 and a first line
    `NON_VALIDO <code> ...` other than E_INTERNO (refused).  Anything else (killed by a signal, code 2
    usage/unreadable, code 3 internal error, empty or truncated output) is INTERROTTA: no verdict."""
    if codice == 0 and righe and righe[0] == "VALIDO":
        return "VALIDO"
    if codice == 1 and righe and righe[0].startswith("NON_VALIDO ") and not righe[0].startswith("NON_VALIDO E_INTERNO"):
        return "NON_VALIDO"
    return "INTERROTTA"


def lancia(argv, stdout, stderr, cwd=None):
    with open(stdout, "wb") as o, open(stderr, "wb") as e:
        return subprocess.Popen(argv, stdout=o, stderr=e, stdin=subprocess.DEVNULL, cwd=cwd,
                                preexec_fn=prefiglio())


class Eseguibili:
    """Where things are on this machine (options of `esegui`)."""

    def __init__(self, risolutore, verificatore, gestore=None, egdb_tool=None, db=None, python="python3"):
        self.risolutore, self.verificatore = os.path.abspath(risolutore), os.path.abspath(verificatore)
        self.gestore = gestore          # command line of dama_gestore (e.g. "python3 -I -B .../dama_gestore.py")
        self.egdb_tool = egdb_tool and os.path.abspath(egdb_tool)
        self.db = db and os.path.abspath(db)


class Campagna:
    def __init__(self, cartella, cfg, exe=None, specchio=None, dove=None, ripara=False):
        self.cartella = os.path.abspath(cartella)
        self.cfg, self.exe, self.specchio = cfg, exe, specchio
        self.dove = dove or "%s:%s" % (socket.gethostname().split(".")[0], self.cartella)
        self.reg = registro.Registro(self.cartella)
        if ripara and not self.reg.blocca():
            raise BlockingIOError("un altro driver usa %s" % self.cartella)
        self.pozzo = certificati.Pozzo(os.path.join(self.cartella, "certificati"))
        self.reg.rileggi(ripara=ripara)
        self.st = registro.Stato(self.reg.righe)
        self.fermati = False
        self.processi_runtime = self.memoria_runtime = None
        # docs/CAMPAIGN.md 16: manager states may live in a folder of the node that outlives the
        # job and the shard (one per goal and CONFIG): a retried exit resumes there
        self.parcheggio = None
        # docs/CAMPAIGN.md 21: the parallel worker of this machine (esegui --risolutore-par ...)
        self.risolutore_par = self.core_totali = self.indice_db = None
        self.arresto = None
        self.cpus = None             # docs 21.6: the job's own physical cores (None: no affinity)

    def cartella_gestore(self, i):
        return os.path.join(self.parcheggio, i) if self.parcheggio else self.p("gestori", i)

    # ------------------------------------------------------------ common

    def p(self, *x):
        return os.path.join(self.cartella, *x)

    def evento(self, *campi):
        self.reg.scrivi(*campi)
        self.st.applica(self.reg.righe[-1])
        # docs/CAMPAIGN.md 21.6: automatic stop (CONFIG arresto_automatico 1) on a refused certificate or
        # a lost exit (PERDE / PERDE_INDIZIO): the guide stops by itself, the state stays readable
        if self.cfg.get("arresto_automatico"):
            t = self.reg.righe[-1]
            if t[0] == "VERIFICA" and t[2] == "NON_VALIDO":
                self.ferma("certificato rifiutato dal verificatore: %s" % t[1])
            elif t[0] == "ESITO" and t[3] in ("PERDE_INDIZIO", "PERDE"):
                self.ferma("uscita %s con esito %s (fase %s)" % (t[1], t[3], t[2]))

    def ferma(self, motivo):
        """Stop launching, let the loops end, leave ARRESTO.txt and the summary (docs 21.6)."""
        if self.arresto is None:
            self.arresto = motivo
            self.fermati = True
            durevole.scrivi(self.p("ARRESTO.txt"), (time.strftime("%Y-%m-%d %H:%M:%S") + " " + motivo + "\n").encode())
            self.nota("ARRESTO: " + motivo)

    def controlla_risorse(self):
        """Disk and memory against the plan (CONFIG disco_max_gb, disco_libero_min_gb, memoria_libera_min_gb)."""
        c = self.cfg
        if c.get("disco_max_gb"):
            usati = sum(b for b, _ in self.st.certificati.values()) + sum(b for _, b in self.st.parcheggi.values())
            if usati > c["disco_max_gb"] * 1e9:
                self.ferma("disco fuori piano: %.1f GB di certificati e stati oltre %g" % (usati / 1e9, c["disco_max_gb"]))
        if c.get("disco_libero_min_gb"):
            libero = shutil.disk_usage(self.cartella).free
            if libero < c["disco_libero_min_gb"] * 1e9:
                self.ferma("disco quasi pieno: %.1f GB liberi" % (libero / 1e9))
        if c.get("memoria_libera_min_gb"):
            try:
                kv = {l.split(":")[0]: int(l.split()[1]) for l in open("/proc/meminfo")}
                if kv.get("MemAvailable", 1 << 60) * 1024 < c["memoria_libera_min_gb"] * 1e9:
                    self.ferma("memoria del nodo quasi finita: %.1f GB disponibili" % (kv["MemAvailable"] / 2 ** 20))
            except (OSError, ValueError, IndexError):
                pass

    def scheletro(self):
        from . import scheletro as SK
        if self.st.scheletro is None:
            raise RuntimeError("nessuno scheletro nel registro")
        certificati.controlla_sha(self.st.scheletro)
        sk = SK.leggi(self.p("scheletri", self.st.scheletro + ".txt"))
        if SK.impronta(sk) != self.st.scheletro:
            raise ValueError("impronta scheletro diversa dai bytes")
        prima = next(t[1] for t in self.reg.righe if t[0] == "SCHELETRO")
        radice = self.cfg.get("radice") or SK.leggi(self.p("scheletri", prima + ".txt")).radice
        if sk.radice != radice or sk.obiettivo != self.cfg["obiettivo"] or sk.istanza != self.cfg["istanza"]:
            raise ValueError("scheletro di un'altra richiesta")
        return sk

    def assicura_prove(self):
        """A lost/corrupt closure is an archive error, never permission to redo a solved target.
        docs/CAMPAIGN.md 32 (audit D3): the full check (SHA-256 of every file of every closure) runs once per PBS job;
        the closures already checked by this job are listed in prove_controllate.json with the job's id, and a later
        round of the same job checks only closures not in the list (proofs added since).  A file entering the pool is
        hashed when it is added (Pozzo.aggiungi).  Outside PBS (no PBS_JOBID) every call checks everything."""
        lavoro = os.environ.get("PBS_JOBID")
        f = self.p("prove_controllate.json")
        visti = set()
        if lavoro and os.path.exists(f):
            try:
                d = json.load(open(f))
                if d.get("lavoro") == lavoro:
                    visti = set(d.get("sha", []))
            except (OSError, ValueError):
                visti = set()
        prima = len(visti)
        t0 = time.time()
        for u in self.bersagli():
            p = self.st.prova(u)
            if p and p[1] not in visti:
                try:
                    self.pozzo.chiusura(p[1])
                except (KeyError, ValueError, OSError) as e:
                    raise RuntimeError("certificato perso o corrotto per %s: ripristinare l'archivio (%s)" % (u, e)) from e
                visti.add(p[1])
        if lavoro:
            durevole.scrivi(f, (json.dumps(dict(lavoro=lavoro, sha=sorted(visti))) + "\n").encode())
        self.nota("prove: %d chiusure controllate ora in %.0fs, %d gia' controllate da questo lavoro" % (
            len(visti) - prima, time.time() - t0, prima))

    def bersagli(self):
        """Exits of the current skeleton, restricted to bersagli.txt when present (a shard)."""
        us = sorted(self.scheletro().uscite)
        if os.path.exists(self.p("bersagli.txt")):
            b = {r.split()[0] for r in open(self.p("bersagli.txt")) if r.strip()}
            us = [u for u in us if u in b]
        return us

    def istanza_argv(self, nodo):
        if self.cfg["istanza"] == "astratta":
            return ["--grafo", self.p(self.cfg["grafo"]), "--radice", nodo]
        a = ["--fen", nodo]
        if self.exe.db:
            a += ["--db", "kingsrow2", self.exe.db]
        return a

    def db_argv(self):
        if self.cfg["istanza"] == "astratta":
            return ["--grafo", self.p(self.cfg["grafo"])]
        return ["--db", "kingsrow2", self.exe.db] if self.exe.db else []

    def verifica(self, radice, principale, pacchetto=None, log=None):
        """The unmodified checker: (verdict, premises, seconds)."""
        argv = [self.exe.verificatore, "cert", "--richiesta", "NON_PERDE", self.cfg["obiettivo"], radice] + self.db_argv()
        if pacchetto:
            argv += ["--pacchetto", pacchetto]
        argv.append(principale)
        t0 = time.time()
        r = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, preexec_fn=prefiglio())
        out = r.stdout.decode(errors="replace").splitlines()
        if log:
            with open(log, "a") as f:
                f.write(" ".join(shlex.quote(x) for x in argv) + "\n" + r.stdout.decode(errors="replace")
                        + r.stderr.decode(errors="replace") + "codice %d\n" % r.returncode)
        prem = [l for l in out if l.startswith("PREMESSA")]
        return verdetto(r.returncode, out), prem, time.time() - t0

    def interrotta(self, cosa):
        """A child process ended without a result (killed, no verdict): never an outcome.  While the
        guide is stopping it is expected; otherwise an automatic stop (state readable), or a note."""
        self.nota("INTERROTTO: " + cosa)
        if not self.fermati and self.cfg.get("arresto_automatico"):
            self.ferma("processo interrotto senza esito: " + cosa)

    def riassunto(self):
        """riassunto.txt: small, rewritten after every event batch (fetchable while a job runs)."""
        st = self.st
        try:
            us = self.bersagli()
        except (RuntimeError, OSError):
            us = []
        conta = {}
        esp = 0
        # docs/CAMPAIGN.md 32 (audit D11): one-core seconds (stage 1, manager runs) and team wall seconds (parallel
        # stage) are different units: never added together; the teams also as core-hours (cores x wall, PARALLELO)
        sec1, sec_p, coreh_p = 0.0, 0.0, 0.0
        for u in us:
            s = st.stato(u, self.cfg["max_errori"])
            conta[s] = conta.get(s, 0) + 1
            for fase, _, _, e, t, _ in st.esiti.get(u, []):
                esp += e
                if fase == "P":
                    sec_p += t
                else:
                    sec1 += t
            coreh_p += sum(c * t for _, c, t, _, _ in st.parallelo.get(u, [])) / 3600.0
        r = ["campagna %s obiettivo %s scheletro %s gen %d" % (self.cartella, self.cfg["obiettivo"], st.scheletro, st.gen),
             "aggiornato %s" % time.strftime("%Y-%m-%d %H:%M:%S"),
             "uscite %d %s" % (len(us), " ".join("%s %d" % kv for kv in sorted(conta.items()))),
             "espansioni %d secondi_un_core %.0f secondi_squadre %.0f core_ore_squadre %.1f" % (esp, sec1, sec_p, coreh_p),
             "certificati_nel_pozzo %d" % len([f for f in os.listdir(self.pozzo.cartella) if not f.endswith(".tmp")])]
        from . import soglia as SO
        if SO.ordine_soglie(self.cfg):
            # docs/CAMPAIGN.md 28: exits open beyond the last threshold, and what is due at each threshold
            oltre = SO.oltre_soglia(us, st, self.cfg)
            dovute = {}
            for _, t in SO.da_lavorare_soglie(us, st, self.cfg):
                dovute[t] = dovute.get(t, 0) + 1
            r.append("soglie %s; dovute %s; oltre_soglia %d" % (
                self.cfg.get("soglie"), " ".join("%g:%d" % kv for kv in sorted(dovute.items())) or "-", len(oltre)))
        # docs/CAMPAIGN.md 35: the state's exits at a glance (two-node rebalancing reads this line)
        from . import nodi
        q = nodi.quadro(self, us)
        r.append("quadro non_iniziate %d in_corso %d chiuse %d aperte %d" % (
            q["non_iniziate"], q["in_corso"], q["chiuse"], q["aperte"]))
        if os.path.exists(self.p("parte.txt")):
            r.append(open(self.p("parte.txt")).read().strip())
        if os.path.exists(self.p("rifiutati.txt")):
            # true refusals only: entries whose certificate's LATEST verdict is still NON_VALIDO (a
            # readmitted one has a later VALIDO; `#` lines are annotations)
            veri = {t[1] for t in (l.split() for l in open(self.p("rifiutati.txt")))
                    if len(t) >= 2 and not t[0].startswith("#") and st.verifiche.get(t[1], ("?",))[0] == "NON_VALIDO"}
            if veri:
                r.append("RIFIUTATI dal verificatore %d (vedere rifiutati.txt e diagnosi/)" % len(veri))
        for c in st.composizioni[-3:]:
            r.append("composizione %s radice %s scheletro %s verdetto %s byte %s" % c)
        testo = "\n".join(r) + "\n"
        durevole.scrivi(self.p("riassunto.txt"), testo.encode())
        if self.specchio:
            os.makedirs(self.specchio, exist_ok=True)
            for n in ("riassunto.txt", "registro.log"):
                try:
                    shutil.copyfile(self.p(n), os.path.join(self.specchio, n + ".tmp"))
                    os.replace(os.path.join(self.specchio, n + ".tmp"), os.path.join(self.specchio, n))
                except OSError:
                    pass
        return testo

    def nota(self, testo):
        with open(self.p("lanci.log"), "a") as f:
            f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), testo))
            f.flush()

    # ------------------------------------------------------------ stage 1

    def id1(self, u):
        c = self.cfg
        s = "fase1\n%s\n%s\n%s\n%d %d %d %s\n%s\n" % (u, c["obiettivo"], c["istanza"], c["budget1"], c["tabella1"],
                                                    c["secondi1"], c["modo1"], c["opzioni1"])
        return hashlib.sha256(s.encode()).hexdigest()[:24]

    def argv1(self, u, uscita):
        c = self.cfg
        a = [self.exe.risolutore, "risolvi", "--obiettivo", c["obiettivo"]] + self.istanza_argv(u)
        a += ["--modo", c["modo1"], "--max-espansioni", str(c["budget1"]), "--mib-tabella", str(c["tabella1"])]
        if c["secondi1"]:
            a += ["--max-secondi", str(c["secondi1"])]
        a += shlex.split(c["opzioni1"]) + ["--uscita", uscita]
        return a

    def leggi_esito(self, d):
        """(esito, cert path|None, expansions) of a finished worker folder d (u/ inside)."""
        try:
            codice = int(open(os.path.join(d, "codice")).read().split()[0])
        except (OSError, ValueError, IndexError):
            return "ERRORE", None, 0
        esp = 0
        try:
            for r in open(os.path.join(d, "u", "statistiche.txt")):
                t = r.split()
                if len(t) == 2 and t[0] == "espansioni":
                    esp = int(t[1])
        except (OSError, ValueError):
            pass
        kv = {}
        try:
            for r in open(os.path.join(d, "u", "esito.txt")):
                k, _, v = r.rstrip("\n").partition(" ")
                kv[k] = v
        except OSError:
            return "ERRORE", None, esp
        es = kv.get("esito")
        if es in ("NON_PERDE", "PERDE") and codice == 0:
            t = kv.get("certificato", "").split()
            p = os.path.join(d, "u", t[0]) if t else None
            base = os.path.realpath(os.path.join(d, "u"))
            if p and os.path.commonpath([base, os.path.realpath(p)]) != base:
                return "ERRORE", None, esp
            return es, (p if p and os.path.exists(p) else None), esp
        if es in ("IGNOTO", "PERDE_INDIZIO") and codice == 4:
            return es, None, esp
        return "ERRORE", None, esp

    def raccogli1(self, u, d, secondi):
        """Result of a finished stage-1 folder -> ledger (checker first for a certificate)."""
        es, cert, esp = self.leggi_esito(d)
        if es == "NON_PERDE" and cert:
            sha = certificati.impronta(cert)
            testa = certificati.leggi_testa(cert)
            if (testa.tipo, testa.obiettivo, testa.radice, testa.istanza) != ("NON_PERDE", self.cfg["obiettivo"], u, self.cfg["istanza"]):
                self.evento("ESITO", u, 1, "ERRORE", sha, esp, "%.1f" % secondi, "-")
                return
            if self.st.verifiche.get(sha, ("?",))[0] != "VALIDO":
                v, prem, _ = self.verifica(u, cert, log=os.path.join(d, "verifica.log"))
                if v == "INTERROTTA":
                    self.interrotta("verifica del lavoro singolo %s" % u)
                    return
                self.evento("VERIFICA", sha, v, ";".join(x.replace(" ", "_") for x in prem) or "-",
                            durevole.sha256_file(self.exe.verificatore)[:16])
                if v != "VALIDO":
                    self.evento("ESITO", u, 1, "ERRORE", sha, esp, "%.1f" % secondi, "-")
                    return
            self.pozzo.aggiungi(cert, sha)
            self.evento("CERTIFICATO", sha, os.path.getsize(cert), self.dove)
            self.evento("ESITO", u, 1, "NON_PERDE", sha, esp, "%.1f" % secondi, self.dove)
            try:
                os.remove(cert)              # the pool holds it (hard link or copy)
            except OSError:
                pass
        elif es == "NON_PERDE":
            self.evento("ESITO", u, 1, "ERRORE", "-", esp, "%.1f" % secondi, "-")
        elif es == "PERDE":
            self.evento("ESITO", u, 1, "PERDE_INDIZIO", "-", esp, "%.1f" % secondi, "-")
        else:
            self.evento("ESITO", u, 1, es, "-", esp, "%.1f" % secondi, "-")
        if self.st.esiti[u][-1][1] == "ERRORE":
            # kept aside for diagnosis; a retry (up to max_errori) runs the job again
            k = sum(1 for e in self.st.esiti[u] if e[1] == "ERRORE")
            os.replace(d, "%s.errore%d" % (d, k))

    def fase1(self, processi, max_nuovi=None):
        """Every exit of the skeleton (or shard) not yet tried in stage 1."""
        if processi < 1:
            raise ValueError("processi deve essere positivo")
        self.assicura_prove()
        lav = self.p("lavori")
        os.makedirs(lav, exist_ok=True)
        # Kill between completion marker and rename: keep the finished result.
        for n in os.listdir(lav):
            tmp = os.path.join(lav, n)
            fin = tmp[:-4]
            if n.endswith(".tmp") and os.path.isfile(os.path.join(tmp, "codice")) and not os.path.exists(fin):
                os.replace(tmp, fin)
                durevole.fsync_cartella(lav)
        durevole.pulisci_temporanei(lav)
        da_fare = []
        # docs/CAMPAIGN.md 18.4: exits of fans to be tasted (threshold rule, ordine_mosse assaggio)
        assaggio = []
        if os.path.exists(self.p("assaggio.txt")):
            b = set(self.bersagli())
            assaggio = sorted({r.split()[0] for r in open(self.p("assaggio.txt")) if r.strip()} - b)
        for u in self.bersagli() + assaggio:
            if self.st.stato(u, self.cfg["max_errori"]) != "non_provata":
                continue
            i = self.id1(u)
            if os.path.exists(os.path.join(lav, i, "codice")):     # finished before a kill: take it
                self.nota("ripreso %s %s" % (i, u))
                self.raccogli1(u, os.path.join(lav, i), float(open(os.path.join(lav, i, "secondi")).read() or 0)
                               if os.path.exists(os.path.join(lav, i, "secondi")) else 0.0)
                continue
            da_fare.append((u, i))
        self.riassunto()
        in_volo = {}
        nuovi = 0
        while (da_fare or in_volo) and not self.fermati:
            self.controlla_risorse()
            while da_fare and len(in_volo) < processi and (max_nuovi is None or nuovi < max_nuovi):
                u, i = da_fare.pop(0)
                tmp = os.path.join(lav, i + ".tmp")
                shutil.rmtree(tmp, ignore_errors=True)
                os.makedirs(tmp)
                pr = lancia(self.argv1(u, os.path.join(tmp, "u")), os.path.join(tmp, "stdout"), os.path.join(tmp, "stderr"))
                self.nota("avvio %s %s" % (i, u))
                in_volo[i] = (u, pr, time.time())
                nuovi += 1
            if max_nuovi is not None and nuovi >= max_nuovi and not in_volo:
                break
            time.sleep(0.2)
            for i in list(in_volo):
                u, pr, t0 = in_volo[i]
                rc = pr.poll()
                if rc is None:
                    continue
                del in_volo[i]
                tmp = os.path.join(lav, i + ".tmp")
                sec = time.time() - t0
                if rc < 0:
                    # killed by a signal (the guide stopping, the node's OOM killer): no outcome, the
                    # temporary folder goes and the job runs again (docs/CAMPAIGN.md 25)
                    shutil.rmtree(tmp, ignore_errors=True)
                    self.interrotta("lavoro singolo %s %s (segnale %d)" % (i, u, -rc))
                    continue
                durevole.scrivi(os.path.join(tmp, "secondi"), ("%.1f\n" % sec).encode())
                durevole.scrivi(os.path.join(tmp, "codice"), ("%d\n" % rc).encode())
                fin = os.path.join(lav, i)
                if os.path.exists(fin):
                    shutil.move(fin, fin + ".vecchio.%d.tmp" % os.getpid())
                os.replace(tmp, fin)
                durevole.fsync_cartella(lav)
                self.nota("fine %s codice %d %.1fs" % (i, rc, sec))
                self.raccogli1(u, fin, sec)
                self.riassunto()
        for u, pr, _ in in_volo.values():
            pr.kill()
            pr.wait()
        self.riassunto()

    # ------------------------------------------------------------ stage 2

    def id2(self, u):
        c = self.cfg
        s = "fase2\n%s\n%s\n%d %d\n%s\n%s\n" % (u, c["obiettivo"], c["b0"], c["fattore_max"], c["crea2"], c["lavoratore2"])
        return hashlib.sha256(s.encode()).hexdigest()[:24]

    def gestore_argv(self):
        return shlex.split(self.exe.gestore)

    def crea_gestore(self, u, sg):
        c = self.cfg
        a = self.gestore_argv() + ["crea", sg, "--obiettivo", c["obiettivo"]]
        if c["istanza"] == "astratta":
            a += ["--grafo", self.p(c["grafo"]), "--radice", u]
        else:
            a += ["--fen", u]
            if self.exe.db:
                a += ["--db", "kingsrow2", self.exe.db, "--egdb-tool", self.exe.egdb_tool]
        a += ["--modo", "indizi", "--budget", str(c["b0"]), "--budget-max", str(c["b0"] * c["fattore_max"]),
              "--processi", str(c["processi2"]), "--verificatore", self.exe.verificatore,
              "--risolutore", self.exe.risolutore] + shlex.split(c["crea2"])
        if c["lavoratore2"]:
            a += ["--opzioni-lavoratore", c["lavoratore2"]]
        return a

    def progresso(self, sg):
        """(facts, decided jobs, expansions spent, root solved) from `dama_gestore stato` (read-only)."""
        r = subprocess.run(self.gestore_argv() + ["stato", sg], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           preexec_fn=prefiglio(), timeout=600)
        fatti = decisi = spese = 0
        risolta = False
        for l in r.stdout.decode(errors="replace").splitlines():
            t = l.split()
            if len(t) >= 5 and t[0] == "fatti":
                fatti = int(t[2]) + int(t[4])
            elif len(t) >= 4 and t[0] == "in_volo":
                decisi = int(t[3].rstrip(","))
            elif len(t) >= 2 and t[0] == "lavori":
                decisi = max(decisi, int(t[1]))
            elif len(t) >= 5 and t[0] == "espansioni":
                spese = int(t[4])
            elif len(t) >= 2 and t[0] == "radice_risolta":
                risolta = t[1] != "no"
        return fatti, decisi, spese, risolta

    @staticmethod
    def si_muove(righe, adesso, finestra):
        """Pilot rule (docs/worklog/BOOK_EXITS.md 8.5, `sorveglia`): in the last third of the
        window, the manager's facts (closed nodes) or decided jobs grew."""
        soglia = adesso - finestra / 3.0
        prima = [r for r in righe if r[0] <= soglia]
        if not prima or not righe:
            return True                      # not enough trajectory: extend (as the pilot)
        a0, a1 = prima[-1], righe[-1]
        return a1[1] > a0[1] or a1[2] > a0[2]

    def fase2(self, solo=None, max_bersagli=None):
        """Exits waiting for the manager (and open ones the policy still allows), one at a time."""
        self.assicura_prove()
        if self.cfg.get("ripiego", "vieta") == "soglia":
            return self.fase2_soglia(solo, max_bersagli)
        stadio = self.stadio_parallelo()
        if stadio is not None:
            # docs/CAMPAIGN.md 21: the parallel worker first; the manager gets what it leaves
            stadio.esegui(solo, max_bersagli)
            if self.fermati:
                return
        fatti = 0
        for u in self.bersagli():
            if self.fermati or (max_bersagli is not None and fatti >= max_bersagli):
                break
            if solo and u not in solo:
                continue
            s = self.st.stato(u, self.cfg["max_errori"])
            if s == "da_gestore" and stadio is not None and not stadio.per_gestore(u):
                continue
            if s == "da_gestore" or (s == "aperta" and self.st.corse_gestore(u) < self.cfg["insisti"]):
                self.una_corsa(u)
                fatti += 1
        self.riassunto()

    def soglie_frammento(self):
        """A shard (docs/CAMPAIGN.md 16): thresholds computed by the main state, `exit minutes`."""
        f = self.p("soglie.txt")
        if not os.path.exists(f):
            return None
        out = []
        for r in open(f):
            t = r.split()
            if len(t) == 2:
                out.append((t[0], float(t[1])))
        return out

    def fase2_soglia(self, solo=None, max_bersagli=None):
        """docs/CAMPAIGN.md 16: each exit up to ITS threshold (cumulative minutes, resumed from the
        parked state), fans stopped at their first failure.  Deterministic order (sorted exits)."""
        fatti, provate = 0, set()
        stadio = self.stadio_parallelo()
        if stadio is not None:
            # docs/CAMPAIGN.md 23: the threshold jobs run CONCURRENTLY, as many as the admission allows
            # (lanes, cores, worst-case memory), one at a time per unit (fan or X parent)
            stadio.esegui_soglia(lambda prov: self.lavoro_soglia(solo, prov), max_bersagli)
            self.riassunto()
            return
        while not self.fermati and (max_bersagli is None or fatti < max_bersagli):
            lavoro = self.lavoro_soglia(solo, provate)
            if not lavoro:
                break
            u, t = lavoro[0]
            provate.add(u)
            if stadio is not None:
                stadio.una_soglia(u, t)          # the threshold is the parallel job's time cap
            else:
                self.una_corsa(u, soglia=t)
            fatti += 1
        if stadio is not None:
            stadio.finisci_verifiche()
        self.riassunto()

    def lavoro_soglia(self, solo, provate):
        """[(exit, threshold)] of the threshold rule now, in order, without the exits in `provate`."""
        from . import soglia as SO
        fr = self.soglie_frammento()
        b = set(self.bersagli())
        if fr is not None:
            lavoro = [(u, t) for u, t in fr if u in b and not self.st.prova(u)
                      and not SO.persa(self.st, u, self.cfg["max_errori"])
                      and not (self.st.corse2.get(u) and self.st.corse2[u][-1][2] >= t - SO.EPS)
                      and self.st.stato(u, self.cfg["max_errori"]) in ("da_gestore", "aperta", "ferma")]
        else:
            lavoro = [(u, t) for u, t in SO.da_lavorare(self.scheletro(), self.st, self.cfg) if u in b]
        return [(u, t) for u, t in lavoro if u not in provate and (not solo or u in solo)]

    def stadio_parallelo(self):
        """docs/CAMPAIGN.md 21: the parallel second stage, if CONFIG asks for it (stadio2 parallelo)."""
        if self.cfg.get("stadio2", "gestore") != "parallelo":
            return None
        if not getattr(self, "risolutore_par", None):
            raise RuntimeError("stadio2 parallelo: serve --risolutore-par")
        from .parallelo import Stadio
        if getattr(self, "_stadio", None) is None:
            self._stadio = Stadio(self, self.risolutore_par, self.core_totali or 28, self.indice_db)
            self._stadio.riprendi()
        return self._stadio

    def parcheggia(self, u, cg):
        sg = os.path.join(cg, "stato")
        if not os.path.isdir(sg):
            return
        n = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(sg) for f in fs)
        self.evento("PARCHEGGIO", u, "%s:%s" % (self.dove.split(":")[0], cg), n)
        lim = self.cfg.get("parcheggio_gb", 0) or 0
        if lim > 0:
            self.libera_parcheggio(lim * 1e9, tieni=u)

    def libera_parcheggio(self, limite, tieni=None):
        """Over the disk budget: remove parked states, first the cheapest to redo (fewest minutes),
        then by exit; never the one just parked.  A removed state means a later retry restarts."""
        host = self.dove.split(":")[0]
        qui = {u: v for u, v in self.st.parcheggi.items() if v[0].split(":")[0] == host}
        tot = sum(b for _, b in qui.values())
        minuti = lambda u: self.st.corse2[u][-1][2] if self.st.corse2.get(u) else 0.0
        for u in sorted(qui, key=lambda u: (minuti(u), u)):
            if tot <= limite:
                break
            if u == tieni:
                continue
            cg = qui[u][0].split(":", 1)[1]
            shutil.rmtree(cg, ignore_errors=True)
            self.evento("PARCHEGGIO", u, "-", 0)
            tot -= qui[u][1]

    def una_corsa(self, u, soglia=None):
        c = self.cfg
        i = self.id2(u)
        cg = self.cartella_gestore(i)
        sg = os.path.join(cg, "stato")
        os.makedirs(cg, exist_ok=True)
        traj = os.path.join(cg, "traiettoria.tsv")
        if not os.path.exists(os.path.join(sg, "CONFIG")):
            shutil.rmtree(sg, ignore_errors=True)
            r = subprocess.run(self.crea_gestore(u, sg), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               preexec_fn=prefiglio())
            open(os.path.join(cg, "crea.log"), "wb").write(r.stdout)
            if r.returncode != 0:
                self.evento("ESITO", u, 2, "ERRORE", "-", 0, "0", "-")
                return
            durevole.scrivi(os.path.join(cg, "inizio_corsa"), b"0\n")
        minuti_prima = float(open(os.path.join(cg, "minuti")).read()) if os.path.exists(os.path.join(cg, "minuti")) else 0.0
        if not os.path.exists(os.path.join(cg, "inizio_corsa")):
            durevole.scrivi(os.path.join(cg, "inizio_corsa"), ("%.3f\n" % minuti_prima).encode())
        inizio = float(open(os.path.join(cg, "inizio_corsa")).read())
        righe = []
        if os.path.exists(traj):
            for r in open(traj):
                t = r.split()
                if len(t) >= 3 and float(t[0]) >= inizio:
                    righe.append((float(t[0]), int(t[1]), int(t[2])))
        extra = shlex.split(c["esegui2"])
        traccia = os.path.join(cg, "traccia.%d.tsv" % time.time_ns())
        if "--traccia" in extra:
            traccia = extra[extra.index("--traccia") + 1]
        else:
            extra += ["--traccia", traccia]
        if self.memoria_runtime is not None:
            if "--memoria-gb" in extra:
                extra[extra.index("--memoria-gb") + 1] = str(self.memoria_runtime)
            else:
                extra += ["--memoria-gb", str(self.memoria_runtime)]
        if c.get("tetto"):
            # docs/CAMPAIGN.md 18.3: the physical cap file of the shared core pool (the manager reads
            # it at every admission once it supports --tetto); the first value is this run's own
            from . import tetto as TT
            if TT.leggi(os.path.join(cg, TT.NOME)) is None:
                TT.scrivi(cg, self.processi_runtime or c["processi2"], self.memoria_runtime or 160)
            extra += ["--tetto", os.path.join(cg, TT.NOME)]
        guardia = TracciaRadice(traccia)
        ru0, w0 = resource.getrusage(resource.RUSAGE_CHILDREN), time.time()
        pr = lancia(self.gestore_argv() + ["esegui", sg, "--processi", str(self.processi_runtime or c["processi2"])] + extra,
                    os.path.join(cg, "esegui.%d.out" % int(time.time())), os.path.join(cg, "esegui.err"))
        self.nota("gestore %s %s da %.1f min (corsa da %.1f)" % (i, u, minuti_prima, inizio))
        t0 = time.time()
        # a run resumed after a kill keeps the extensions it already had
        estensioni = min(max(0, int((minuti_prima - inizio) // c["minuti2"])), c["estensioni2"])
        limite = inizio + c["minuti2"] * (1 + estensioni)
        if soglia is not None:
            # docs/CAMPAIGN.md 16: the threshold is on the CUMULATIVE minutes of this manager state
            limite, estensioni = soglia, c["estensioni2"]
        ultimo_campione = 0.0
        ultimo_salvataggio = 0.0
        decisione = None
        while True:
            rc = pr.poll()
            adesso = minuti_prima + (time.time() - t0) / 60.0
            if time.monotonic() - ultimo_salvataggio >= 10:
                durevole.scrivi(os.path.join(cg, "minuti"), ("%.3f\n" % adesso).encode())
                ultimo_salvataggio = time.monotonic()
            if rc is not None:
                break
            if self.fermati:
                pr.terminate()
                self._aspetta(pr)
                durevole.scrivi(os.path.join(cg, "minuti"), ("%.3f\n" % adesso).encode())
                return
            if guardia.ferma(c.get("minuti_fermo2", 30.0)):
                decisione = "FERMA"
                self.nota("gestore %s fermato: nessuna radice nuova da %.1f minuti" % (i, c.get("minuti_fermo2", 30.0)))
                pr.terminate()
                self._aspetta(pr)
                break
            if time.time() - ultimo_campione >= c["campiona2"]:
                ultimo_campione = time.time()
                try:
                    f, d, sp, _ = self.progresso(sg)
                    righe.append((adesso, f, d))
                    with open(traj, "a") as fh:
                        fh.write("%.3f %d %d %d\n" % (adesso, f, d, sp))
                except (subprocess.SubprocessError, ValueError, IndexError):
                    pass
            if adesso >= limite and soglia is not None:
                decisione = "APERTA"
                pr.terminate()
                self._aspetta(pr)
                break
            if adesso >= limite:
                muove = self.si_muove(righe, adesso, adesso - inizio)
                if muove and estensioni < c["estensioni2"]:
                    estensioni += 1
                    limite += c["minuti2"]
                    self.nota("gestore %s esteso a %.0f min (si muove)" % (i, limite - inizio))
                    continue
                decisione = "APERTA" if muove else "FERMA"
                pr.terminate()
                self._aspetta(pr)
                break
            time.sleep(min(5.0, c["campiona2"] / 4.0))
        adesso = minuti_prima + (time.time() - t0) / 60.0
        # core-seconds of this run (manager, its workers and checks, plus the small `stato` reads):
        # one line per run, for the idle-core quota per exit (docs/CAMPAIGN.md 15.2)
        ru1 = resource.getrusage(resource.RUSAGE_CHILDREN)
        with open(os.path.join(cg, "cpu.tsv"), "a") as fh:
            fh.write("%s %.1f %.1f %d\n" % (u, time.time() - w0, ru1.ru_utime + ru1.ru_stime - ru0.ru_utime - ru0.ru_stime,
                                             self.processi_runtime or c["processi2"]))
        durevole.scrivi(os.path.join(cg, "minuti"), ("%.3f\n" % adesso).encode())
        try:
            _, _, spese, _ = self.progresso(sg)
        except (subprocess.SubprocessError, ValueError, IndexError):
            spese = 0
        secondi = "%.0f" % ((adesso - inizio) * 60)
        if decisione and soglia is not None:
            w = c.get("raddoppio_avanza", 0) or 0
            av = 1 if (w > 0 and guardia.avanza(w)) else 0
            self.evento("CORSA2", u, "%g" % soglia, "%.3f" % adesso, av, decisione)
        if decisione:
            self.evento("ESITO", u, 2, decisione, "-", spese, secondi, self.dove)
            if soglia is not None:
                self.parcheggia(u, cg)
            # the next run of this exit (if the policy allows one) starts a new window
            durevole.scrivi(os.path.join(cg, "inizio_corsa"), ("%.3f\n" % adesso).encode())
            return
        rapporto = {}
        try:
            for l in open(os.path.join(sg, "rapporto.txt")):
                k, _, v = l.rstrip("\n").partition(" ")
                rapporto.setdefault(k, v)
        except OSError:
            pass
        es = rapporto.get("esito")
        self.nota("gestore %s finito codice %s esito %s" % (i, rc, es))
        if rc is not None and rc < 0:
            # the manager killed by a signal: not an outcome; its state stays and resumes (docs 25)
            self.interrotta("gestore %s %s (segnale %d)" % (i, u, -rc))
            return
        if rc == 0 and es == "NON_PERDE" and rapporto.get("certificato"):
            self.chiudi2(u, cg, os.path.join(sg, rapporto["certificato"]), spese, secondi)
        elif es in ("PERDE_INDIZIO", "PERDE"):
            self.evento("ESITO", u, 2, "PERDE_INDIZIO", "-", spese, secondi, self.dove)
        elif rc == 4:
            if soglia is not None:
                self.evento("CORSA2", u, "%g" % soglia, "%.3f" % adesso, 0, "FERMA")
            self.evento("ESITO", u, 2, "FERMA", "-", spese, secondi, self.dove)   # nothing left to try
            if soglia is not None:
                self.parcheggia(u, cg)
            durevole.scrivi(os.path.join(cg, "inizio_corsa"), ("%.3f\n" % adesso).encode())
        else:
            self.evento("ESITO", u, 2, "ERRORE", "-", spese, secondi, "-")

    @staticmethod
    def _aspetta(pr, secondi=30):
        try:
            pr.wait(secondi)
        except subprocess.TimeoutExpired:
            pr.kill()
            pr.wait()

    def chiudi2(self, u, cg, cert, spese, secondi):
        """A closed target: its closure into the pool, the root checked in a folder holding only the
        closure, then the manager's state may go (its closure is all the proof needs)."""
        base = os.path.realpath(os.path.join(cg, "stato", "certificati"))
        if os.path.commonpath([base, os.path.realpath(cert)]) != base:
            raise ValueError("certificato del gestore fuori dalla sua cartella")
        sha = os.path.basename(cert).split(".")[0]
        ch = certificati.chiusura_in_cartella(os.path.dirname(cert), sha)
        prova = os.path.join(cg, "chiusura")
        shutil.rmtree(prova, ignore_errors=True)
        byte = certificati.esporta_chiusura(ch, prova)
        v, prem, sec = self.verifica(u, os.path.join(prova, os.path.basename(cert)), pacchetto=prova,
                                     log=os.path.join(cg, "verifica.log"))
        if v == "INTERROTTA":
            self.interrotta("verifica della chiusura del gestore %s" % u)
            return
        self.evento("VERIFICA", sha, v, ";".join(x.replace(" ", "_") for x in prem) or "-",
                    durevole.sha256_file(self.exe.verificatore)[:16])
        if v != "VALIDO":
            self.evento("ESITO", u, 2, "ERRORE", sha, spese, secondi, "-")
            return
        for s, p in ch.items():
            self.pozzo.aggiungi(p, s)
            if s not in self.st.certificati:
                self.evento("CERTIFICATO", s, os.path.getsize(p), self.dove)
        disco = subprocess.run(["du", "-sb", os.path.join(cg, "stato")], stdout=subprocess.PIPE).stdout.decode().split()
        durevole.scrivi(os.path.join(cg, "disco.txt"), ("stato %s chiusura %d certificati %d secondi_verifica %.1f\n" % (
            disco[0] if disco else "?", byte, len(ch), sec)).encode())
        self.evento("ESITO", u, 2, "NON_PERDE", sha, spese, secondi, self.dove)
        shutil.rmtree(prova, ignore_errors=True)
        if not self.cfg.get("tieni_stato_gestore"):
            shutil.rmtree(os.path.join(cg, "stato"), ignore_errors=True)
            if u in self.st.parcheggi:
                self.evento("PARCHEGGIO", u, "-", 0)


def installa_segnali(camp):
    def ferma(*_):
        camp.fermati = True
    signal.signal(signal.SIGTERM, ferma)
    signal.signal(signal.SIGINT, ferma)


def errore(msg):
    print(msg, file=sys.stderr)
    return 2
