"""Second stage with the parallel worker (docs/CAMPAIGN.md 21).  CONFIG stadio2 = parallelo.

An exit beyond stage 1 goes to ONE `dama_solver_par risolvi --threads N` job per attempt (attempts =
CONFIG core2p / tabella2p / secondi2p / picco2p_gb, in order).  Decisions of 18 November:

- the job is finished when `u/esito.txt` is complete (written last; its last line `impronta` is the
  SHA-256 of the lines before it), not when the process exits: the next job starts then;
- verification in BACKGROUND (option B): the certificate header is checked at once, then
  `ESITO <exit> P NON_PERDE <sha>` ("closed, to be verified"); one unmodified-verifier process at a time
  (`--memoria 4096`) gives `VERIFICA <sha> VALIDO|NON_VALIDO`; only VALIDO makes the exit proved (and
  puts the certificate in the pool); NON_VALIDO reopens it, keeps the files under `diagnosi/` and lists
  it in `rifiutati.txt`; at restart every closed exit without a verdict is verified again;
- `PARALLELO <exit> <attempt> <cores> <seconds> <package> <reason>`: the package is the SHA-256 of the
  list of the job's files with their hashes (`pacchetto.txt`); a finished job is never run again (the
  outcome is not repeatable from run to run: the ledger keeps the first one); a killed job (folder
  without a complete `esito.txt`) is deleted and run again from the start;
- admission: sum over running jobs of (declared peak - database pages) + database pages once
  <= memoria2p_gb, and sum of cores <= the job's cores minus one (the verification lane);
- to the manager: exits not closed after the last attempt (an `archivio_pieno` is just "not closed":
  the next attempt runs, from zero), PERDE_INDIZIO (to confirm).

Threshold rule (CONFIG ripiego soglia): the threshold is the job's time cap; the worker keeps no state,
so a doubled threshold starts again from zero.  Order "soglie" (docs/CAMPAIGN.md 28): the size of an
attempt is the one of its threshold (i-th threshold, i-th size), written in `taglia.txt` of the folder;
the folder of attempt k keeps its name (`cartella`).  A collected job keeps its folder (esito,
statistics, configuration) with `u/parallel.tsv` compressed (zstd, else gzip) once its process has
exited; the hash in pacchetto.txt is the one of the uncompressed file.  Where a resume would plug in: `argv_par` (an option to
re-read the previous attempt's archive, if the worker gets one) and `cartella(u, k)` (the previous
attempt's folder holds it).
"""
import hashlib
import os
import shlex
import shutil
import subprocess
import time

from . import certificati, durevole


def valori(cfg, k):
    return cfg[k].split(",")


def taglie(cfg):
    """[(cores, table MiB, seconds, peak GB)] of the attempts."""
    return [(int(a), int(b), float(c), float(d)) for a, b, c, d in
            zip(valori(cfg, "core2p"), valori(cfg, "tabella2p"), valori(cfg, "secondi2p"), valori(cfg, "picco2p_gb"))]


def esito_completo(percorso):
    """{key: value} of a complete esito.txt (last line `impronta` = SHA-256 of the lines before), or None."""
    try:
        b = open(percorso, "rb").read()
    except OSError:
        return None
    if not b.endswith(b"\n"):
        return None
    righe = b.split(b"\n")[:-1]
    if not righe or not righe[-1].startswith(b"impronta "):
        return None
    corpo = b"".join(r + b"\n" for r in righe[:-1])
    if hashlib.sha256(corpo).hexdigest() != righe[-1].split()[1].decode(errors="replace"):
        return None
    kv = {}
    for r in righe[:-1]:
        k, _, v = r.decode(errors="replace").partition(" ")
        kv.setdefault(k, v)
    return kv


def pacchetto(d):
    """SHA-256 of `<relative path> <sha256>` of every file under d, sorted; written to pacchetto.txt."""
    righe = []
    for r, _, fs in os.walk(d):
        for f in fs:
            p = os.path.join(r, f)
            if f == "pacchetto.txt" and r == d:
                continue
            righe.append("%s %s\n" % (os.path.relpath(p, d), durevole.sha256_file(p)))
    testo = "".join(sorted(righe))
    durevole.scrivi(os.path.join(d, "pacchetto.txt"), testo.encode())
    return hashlib.sha256(testo.encode()).hexdigest()


def nome_cartella(cfg, u, k):
    """Folder name of attempt k of exit u under CONFIG cfg (the formula of docs/CAMPAIGN.md 21)."""
    t = taglie(cfg)
    s = "par\n%s\n%s\n%d\n%s\n%s\n" % (u, cfg["obiettivo"], k, cfg["opzioni2p"], t[min(k, len(t)) - 1])
    return hashlib.sha256(s.encode()).hexdigest()[:24] + "-t%d" % k


def configurazioni_storiche(cartella):
    """The CONFIGs in force before every explicit change (docs/CAMPAIGN.md 28: config_storia/<sha>.json):
    folders of attempts launched under them keep the names those CONFIGs gave."""
    import json
    d = os.path.join(cartella, "config_storia")
    out = []
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if f.endswith(".json"):
            try:
                out.append(json.load(open(os.path.join(d, f))))
            except (OSError, ValueError):
                pass
    return out


def compressore(percorso):
    """argv that compresses a file in place (the original goes only after a complete output)."""
    if shutil.which("zstd"):
        return ["zstd", "-q", "-3", "-T1", "-f", "--rm", percorso]
    return ["gzip", "-1", "-f", percorso]


class Stadio:
    """The parallel stage of one campaign state on one node (one driver)."""

    def __init__(self, camp, risolutore_par, core_totali, indice_db=None):
        self.c = camp
        self.exe = risolutore_par
        self.core_totali = core_totali
        self.indice_db = indice_db
        self.in_volo = {}            # folder -> (exit, attempt, process, start, cores, peak)
        # processes past a NON_PERDE esito.txt, collected but still alive: they still hold their cores
        # and memory and COUNT for the admission until they exit (hard cap, docs/CAMPAIGN.md 21.5)
        self.residenti = {}          # pid -> (process, cores, peak)
        self.coda_verifiche = []     # (exit, sha, certificate path, folder)
        self.verifica = None         # (process, exit, sha, cert, folder, log)
        # docs/CAMPAIGN.md 21.6: fixed lanes, one socket each, inside the job's own physical cores; the
        # background checks on the cores left.  None: no topology (laptop tests), admission by counts.
        self.corsie, self.riserva = None, None
        self.cpu_vivi = {}           # pid -> lane index
        self.dir_vivi = {}           # pid -> job folder of a live process (residenti), docs 28
        self.da_comprimere = []      # job folders whose parallel.tsv is compressed once their process exited
        self.compressione = None     # (process, folder) of the compression running (one at a time)
        self.storiche = configurazioni_storiche(camp.cartella)
        camp._stadio = self                # docs/CAMPAIGN.md 31: Kingsrow runs on the reserve cores (kingsrow.ambiente)
        # docs/CAMPAIGN.md 33: Kingsrow attempts whose lists are being prepared in a background thread on their own
        # (reserved) lane: folder -> dict; they count for admission and lanes like a live team
        self.preparazioni = {}
        self.avviate, self.annullate = [], []   # folders started / dropped by the last avanza_preparazioni
        # docs/CAMPAIGN.md 29: lanes for every team size (core2p), each inside one socket; a team starts only on a
        # lane disjoint from every live team (no core given twice); the helper tries the sockets from the last
        # one (with a single search per job, guide and helper never pick the same socket)
        if getattr(camp, "cpus", None):
            from . import affinita
            lanes, self.riserva = affinita.corsie_per_taglia(camp.cpus, [t[0] for t in taglie(camp.cfg)], camp.topo)
            if getattr(camp, "aiutante", False):
                lanes = sorted(lanes, key=lambda x: (x[0], -camp.topo[x[1][0]][0]))
            self.corsie = lanes
            camp.nota("corsie del secondo stadio: %s; riserva %s" % (
                " | ".join("%d:%s" % (c, ",".join(map(str, l))) for c, l in self.corsie),
                ",".join(map(str, self.riserva)) or "-"))

    # ------------------------------------------------------------ jobs

    def taglia(self, k):
        """Size of attempt k: the configured ones in order, then the last one again (threshold rule)."""
        t = taglie(self.c.cfg)
        return t[min(k, len(t)) - 1]

    def indice_taglia(self, k, secondi=None, u=None, j=None):
        """Which size an attempt uses: order "soglie" (docs/CAMPAIGN.md 28, 30) the size of its place in the plan of
        attempts (from the ledger: the i-th threshold has the i-th size), or `j` when the guide says it (helper
        queue); otherwise the size of attempt k."""
        from . import soglia as SO
        if j is not None:
            return j
        if secondi is not None and SO.ordine_soglie(self.c.cfg):
            if u is not None:
                return SO.taglia_dovuta(self.c.st, self.c.cfg, u)
            return SO.indice_soglia(self.c.cfg, secondi / 60.0) + 1
        return k

    def cartella(self, u, k):
        return self.c.p("parallelo", nome_cartella(self.c.cfg, u, k))

    def cartelle(self, u, k):
        """The folder of attempt k under the CONFIG in force and under every earlier one (an explicit change
        of CONFIG renames the folders of the attempts launched after it, not the older ones)."""
        out = [self.cartella(u, k)]
        for cfg in self.storiche:
            try:
                d = self.c.p("parallelo", nome_cartella(cfg, u, k))
            except (KeyError, ValueError, IndexError):
                continue
            if d not in out:
                out.append(d)
        return out

    def argv_par(self, u, k, secondi=None, j=None):
        j = self.indice_taglia(k, secondi, u, j)
        core, tab, sec, _ = self.taglia(j)
        sec = secondi if secondi is not None else sec
        a = [self.exe, "risolvi", "--obiettivo", self.c.cfg["obiettivo"]] + self.c.istanza_argv(u)
        if self.gemelli():
            core *= 2                                  # docs/CAMPAIGN.md 34: one thread per hardware thread of the lane
        a += ["--modo", "indizi", "--threads", str(core), "--mib-tabella", str(tab),
              "--max-secondi", "%d" % sec, "--max-secondi-totali", "%d" % (sec + 600)]
        if self.indice_db:
            a += ["--indice-db", self.indice_db]
        opz = shlex.split(self.c.cfg["opzioni2p"])
        cap = [x for x in str(self.c.cfg.get("espansioni2p") or "").split(",") if x.strip()]
        cap = int(float(cap[min(j, len(cap)) - 1])) if cap else 0
        if cap > 0:
            # docs/CAMPAIGN.md 30: expansion cap of this size; --resoconto finale, because the light report of an
            # exhausted expansion budget merges the compact team archive into arch (5 times the bytes per record)
            out, i = [], 0
            while i < len(opz):
                if opz[i] in ("--max-espansioni", "--resoconto"):
                    i += 2
                    continue
                out.append(opz[i])
                i += 1
            opz = out + ["--max-espansioni", str(cap), "--resoconto", "finale"]
        a += opz
        arch = self.c.cfg.get("archivio2p")
        if arch:
            v = arch.split(",")
            a += ["--mib-archivio", v[min(j, len(v)) - 1]]       # after opzioni2p: this one counts
        return a + ["--uscita", os.path.join(self.cartella(u, k), "u")]

    def gemelli(self):
        """docs/CAMPAIGN.md 34: CONFIG gemelli2p 1 and a known topology (on a node; never on the laptop tests)."""
        return bool(int(self.c.cfg.get("gemelli2p", 0)) and getattr(self.c, "topo", None) and self.corsie is not None)

    def vivi(self):
        """[(cores, peak)] of every worker process still alive: running, or past its esito.txt."""
        for pid, v in list(self.residenti.items()):
            if v[0].poll() is not None:
                self.c.nota("parallelo uscito pid %d t %.3f" % (pid, time.time()))
                self.cpu_vivi.pop(pid, None)
                self.dir_vivi.pop(pid, None)
                del self.residenti[pid]
        return ([(v[4], v[5]) for v in self.in_volo.values()] + [(v[1], v[2]) for v in self.residenti.values()]
                + [(p["core"], p["picco"]) for p in self.preparazioni.values()])

    def memoria_in_uso(self, vivi=None):
        db = self.c.cfg["db_pagine_gb"]
        vivi = self.vivi() if vivi is None else vivi
        return sum(pk - db for _, pk in vivi) + (db if vivi else 0)

    def tetto_core(self):
        return max(1, self.core_totali - 1)          # one core for the background checks

    def corsia_libera(self, core=None):
        """Index of a lane of `core` cores (any size if None) disjoint from the cores of every live team; None
        without topology (admission by counts), False if none is free."""
        if self.corsie is None:
            return None
        occupati = set()
        for i in self.cpu_vivi.values():
            occupati.update(self.corsie[i][1])
        for i, (c, l) in enumerate(self.corsie):
            if (core is None or c == core) and not occupati.intersection(l):
                return i
        return False

    def ammissibile(self, core, picco):
        vivi = self.vivi()
        if self.corsia_libera(core) is False:
            return False
        if not vivi:
            return True                     # one job always runs (its declared peak is the user's choice)
        db = self.c.cfg["db_pagine_gb"]
        mem = self.memoria_in_uso(vivi) + (picco - db)
        return mem <= self.c.cfg["memoria2p_gb"] and sum(c for c, _ in vivi) + core <= self.tetto_core()

    def memoria_nel_piano(self, d, picco):
        """The job's measured peak (statistiche.txt memoria_picco_rss) against its declared peak."""
        try:
            for r in open(os.path.join(d, "u", "statistiche.txt")):
                t = r.split()
                if len(t) == 2 and t[0] == "memoria_picco_rss":
                    gb = int(t[1]) / 1e9
                    if gb > picco * self.c.cfg.get("picco_tolleranza", 1.25) and self.c.cfg.get("arresto_automatico"):
                        self.c.ferma("memoria fuori piano: picco %.1f GB, dichiarato %g" % (gb, picco))
        except (OSError, ValueError):
            pass

    def guardia(self):
        """Stop the driver if the live worker processes exceed what the admission allows, or the node's
        load is far beyond this job's cores (a runaway launch, docs/CAMPAIGN.md 21.5)."""
        vivi = self.vivi()
        figli = 0
        try:
            for n in os.listdir("/proc"):
                if n.isdigit():
                    try:
                        st = open("/proc/%s/stat" % n).read()
                        if int(st[st.rfind(")") + 2:].split()[1]) == os.getpid():
                            cmd = open("/proc/%s/cmdline" % n, "rb").read().split(b"\0")[:1]
                            if cmd and os.path.basename(cmd[0].decode(errors="replace")) == os.path.basename(self.exe):
                                figli += 1
                    except (OSError, ValueError, IndexError):
                        pass
        except OSError:
            pass
        massimo = max(1, self.tetto_core() // min(t[0] for t in taglie(self.c.cfg)))
        problema = None
        if len(vivi) > 1 and (sum(c for c, _ in vivi) > self.tetto_core()
                              or self.memoria_in_uso(vivi) > self.c.cfg["memoria2p_gb"]):
            problema = "processi vivi oltre il tetto: %d (core %d, memoria %.0f GB)" % (
                len(vivi), sum(c for c, _ in vivi), self.memoria_in_uso(vivi))
        elif figli > massimo:
            problema = "processi del lavoratore figli della guida: %d, massimo %d" % (figli, massimo)
        elif os.getloadavg()[0] > self.c.cfg.get("carico_massimo", 4.0) * max(self.core_totali, 1):
            problema = "carico del nodo %.0f oltre %g volte i %d core del lavoro" % (
                os.getloadavg()[0], self.c.cfg.get("carico_massimo", 4.0), self.core_totali)
        if problema:
            self.c.nota("GUARDIA: " + problema)
            for v in list(self.in_volo.values()):
                v[2].terminate()
            if self.c.cfg.get("arresto_automatico"):
                self.c.ferma("guardia: " + problema)
            raise RuntimeError("guardia del secondo stadio: " + problema)

    def lancia(self, u, k, secondi=None, j=None):
        from .esegui import _muori_col_padre
        from . import affinita
        d = self.cartella(u, k)
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)
        j = self.indice_taglia(k, secondi, u, j)
        core, tab, sec, picco = self.taglia(j)
        corsia = self.corsia_libera(core)
        if corsia is False:
            raise RuntimeError("nessuna corsia libera da %d core (ammissione non chiesta?)" % core)
        cpus = self.corsie[corsia][1] if isinstance(corsia, int) else None
        from . import kingsrow
        if kingsrow.da_preparare(self.c, u, k, core, j):
            # docs/CAMPAIGN.md 33: the lists are prepared in a thread on this lane (reserved meanwhile: a negative key
            # in cpu_vivi); the driver's loop goes on collecting results; the team starts in avanza_preparazioni
            import threading
            self._chiave = getattr(self, "_chiave", 0) - 1
            p = dict(u=u, k=k, secondi=secondi, j=j, core=core, picco=picco, corsia=corsia, cpus=cpus, t0=time.time(),
                     chiave=self._chiave, esito=None)
            if isinstance(corsia, int):
                self.cpu_vivi[self._chiave] = corsia
            p["thread"] = threading.Thread(target=lambda: p.__setitem__("esito", kingsrow.prepara(self.c, u, cpus, j)),
                                           daemon=True)
            self.preparazioni[d] = p
            p["thread"].start()
            self.c.nota("kingsrow %s tentativo %d: preparazione delle liste avviata (corsia %s)" % (u, k, corsia))
            return True
        return self._avvia(d, u, k, secondi, j, core, picco, corsia, cpus)

    def avanza_preparazioni(self):
        """docs/CAMPAIGN.md 33: preparations whose thread ended: the team starts with the lists on disk (or the plain
        worker with the reason), or, if the driver is stopping, nothing starts and the folder goes.  Sets
        self.avviate / self.annullate (folders)."""
        self.avviate, self.annullate = [], []
        for d, p in list(self.preparazioni.items()):
            if p["thread"].is_alive():
                continue
            del self.preparazioni[d]
            self.cpu_vivi.pop(p["chiave"], None)
            ok, perche = p["esito"] or (False, "preparazione interrotta")
            self.c.nota("kingsrow %s tentativo %d: preparazione %s in %.0fs: %s" % (
                p["u"], p["k"], "riuscita" if ok else "NON riuscita", time.time() - p["t0"], perche))
            if getattr(self.c, "fermati", False) or not self._avvia(d, p["u"], p["k"], p["secondi"], p["j"], p["core"],
                                                                    p["picco"], p["corsia"], p["cpus"], False, perche):
                shutil.rmtree(d, ignore_errors=True)
                self.annullate.append(d)
                continue
            self.avviate.append(d)

    def chiudi_preparazioni(self, attesa=120.0):
        """Stopping: wait for the preparation threads (their Kingsrow group is killed at once by the stop flag),
        drop their folders; returns [(exit, attempt)] dropped."""
        out = []
        t0 = time.time()
        for d, p in list(self.preparazioni.items()):
            p["thread"].join(max(0.0, attesa - (time.time() - t0)))
            del self.preparazioni[d]
            self.cpu_vivi.pop(p["chiave"], None)
            shutil.rmtree(d, ignore_errors=True)
            self.c.nota("fermata durante la preparazione di Kingsrow di %s (tentativo %d di %s): nulla lanciato" % (
                os.path.basename(d), p["k"], p["u"]))
            out.append((p["u"], p["k"]))
        return out

    def _avvia(self, d, u, k, secondi, j, core, picco, corsia, cpus, calcola=True, motivo=None):
        from .esegui import _muori_col_padre
        from . import affinita, kingsrow
        _, tab, sec, _ = self.taglia(j)
        padre = os.getpid()
        # docs/CAMPAIGN.md 31: replacement lever and Kingsrow's root order (computed once per exit on the lane's own
        # cores before the team starts: here, or in the background, docs 33); any failure gives the plain worker
        extra, nota_kr = kingsrow.ambiente(self.c, u, k, core, cpus, calcola, motivo, j, uscita=os.path.join(d, "u"))
        if nota_kr:
            self.c.nota(nota_kr)
        if getattr(self.c, "fermati", False):
            # stopped while Kingsrow ran: nothing is launched, the folder goes (the attempt runs again at the restart)
            shutil.rmtree(d, ignore_errors=True)
            self.c.nota("fermata prima dell'avvio di %s (tentativo %d di %s): nulla lanciato" % (os.path.basename(d), k, u))
            return False
        durevole.scrivi(os.path.join(d, "ambiente.txt"), "".join("%s=%s\n" % kv for kv in sorted(extra.items())).encode())
        env = dict(os.environ)
        for v in [x for x in env if x.startswith("DAMA_GARA_") or x in ("DAMA_SATURA_RIMPIAZZO", "DAMA_TT_BUCKET_GATE")]:
            del env[v]                                 # only what CONFIG asks, nothing inherited by accident
        env.update(extra)

        if cpus and self.gemelli():
            cpus = affinita.gemelli(cpus, self.c.topo)  # docs/CAMPAIGN.md 34: the lane's cores and their twins

        def prima():
            _muori_col_padre(padre)
            if cpus:
                os.sched_setaffinity(0, cpus)          # inherited by every thread of the team
        with open(os.path.join(d, "stdout"), "wb") as o, open(os.path.join(d, "stderr"), "wb") as e:
            pr = subprocess.Popen(self.argv_par(u, k, secondi, j), stdout=o, stderr=e, stdin=subprocess.DEVNULL,
                                  preexec_fn=prima, env=env)
        if isinstance(corsia, int):
            self.cpu_vivi[pr.pid] = corsia
        if secondi is not None:
            durevole.scrivi(os.path.join(d, "soglia.txt"), ("%g\n" % (secondi / 60.0)).encode())
        arch = (self.c.cfg.get("archivio2p") or "-").split(",")
        durevole.scrivi(os.path.join(d, "taglia.txt"), ("taglia %d core %d tabella %d archivio %s picco %g\n" % (
            j, core, tab, arch[min(j, len(arch)) - 1], picco)).encode())
        permessi = affinita.permessi(pr.pid)
        durevole.scrivi(os.path.join(d, "affinita.txt"), ("corsia %s permessi %s\n" % (corsia, permessi)).encode())
        self.c.nota("parallelo avvio %s tentativo %d %s core %d tetto %ds corsia %s cpu %s pid %d t %.3f taglia %d" % (
            os.path.basename(d), k, u, core, secondi if secondi is not None else sec, corsia, permessi, pr.pid,
            time.time(), j))
        self.in_volo[d] = (u, k, pr, time.time(), core, picco)
        return True

    def raccogli(self, d, u, k, secondi, kv):
        """A job folder with a complete esito.txt -> PARALLELO + ESITO P (+ the background check)."""
        c = self.c
        core = self.taglia(k)[0]
        try:                                    # the size the job really had (docs/CAMPAIGN.md 28)
            core = int(open(os.path.join(d, "taglia.txt")).read().split()[3])
        except (OSError, ValueError, IndexError):
            pass
        es = kv.get("esito", "ERRORE")
        motivo = (kv.get("motivo") or "-").split()[0] if es == "IGNOTO" else "-"
        sha_p = pacchetto(d)
        esp = 0
        try:
            for r in open(os.path.join(d, "u", "statistiche.txt")):
                t = r.split()
                if len(t) == 2 and t[0] == "espansioni":
                    esp = int(t[1])
        except (OSError, ValueError):
            pass
        c.evento("PARALLELO", u, k, core, "%.1f" % secondi, sha_p, motivo)
        if es != "NON_PERDE" or self.c.cfg.get("comprimi_chiuse", 1):
            self.da_comprimere.append(d)
        sec = "%.1f" % secondi
        if es == "NON_PERDE":
            t = kv.get("certificato", "").split()
            cert = os.path.join(d, "u", t[0]) if t else None
            base = os.path.realpath(os.path.join(d, "u"))
            if (not cert or not os.path.exists(cert) or os.path.commonpath([base, os.path.realpath(cert)]) != base):
                c.evento("ESITO", u, "P", "ERRORE", "-", esp, sec, "-")
                return "ERRORE"
            sha = certificati.impronta(cert)
            testa = certificati.leggi_testa(cert)
            if (testa.tipo, testa.obiettivo, testa.radice, testa.istanza) != ("NON_PERDE", c.cfg["obiettivo"], u,
                                                                               c.cfg["istanza"]):
                c.evento("ESITO", u, "P", "ERRORE", sha, esp, sec, "-")
                return "ERRORE"
            c.evento("ESITO", u, "P", "NON_PERDE", sha, esp, sec, c.dove)     # closed, to be verified
            self.coda_verifiche.append((u, sha, cert, d))
            return "NON_PERDE"
        if es in ("IGNOTO", "PERDE_INDIZIO"):
            c.evento("ESITO", u, "P", es, "-", esp, sec, "-")
            return es
        c.evento("ESITO", u, "P", "ERRORE", "-", esp, sec, "-")
        return "ERRORE"

    def controlla_volo(self):
        """A NON_PERDE esito.txt complete (certificate and self-check written before it): collected at
        once, the background check starts, the process stays counted until it exits.  Any other
        outcome (IGNOTO at a stop point, PERDE_INDIZIO) is collected only when the process has exited:
        nothing gains from hurrying it, and no esito.txt written at a pause can be taken as final."""
        self.avanza_preparazioni()
        finiti = []
        for d in list(self.in_volo):
            u, k, pr, t0, core, picco = self.in_volo[d]
            kv = esito_completo(os.path.join(d, "u", "esito.txt"))
            rc = pr.poll()
            if rc is None and (kv is None or kv.get("esito") != "NON_PERDE"):
                continue
            del self.in_volo[d]
            if rc is not None and rc < 0 and (kv is None or kv.get("esito") != "NON_PERDE"):
                # killed by a signal without a final result: not an outcome; the folder (no complete
                # esito.txt, or an IGNOTO written at a pause) is deleted and the job runs again
                shutil.rmtree(d, ignore_errors=True)
                self.cpu_vivi.pop(pr.pid, None)
                self.c.interrotta("lavoro parallelo %s %s (segnale %d)" % (os.path.basename(d), u, -rc))
                finiti.append((u, k, "INTERROTTO", {}))
                continue
            if kv is None:                  # exited without a complete esito.txt: an error of the job
                kv = {"esito": "ERRORE"}
            if rc is None:
                self.residenti[pr.pid] = (pr, core, picco)
                self.dir_vivi[pr.pid] = d
            else:
                self.cpu_vivi.pop(pr.pid, None)
                self.c.nota("parallelo uscito pid %d t %.3f" % (pr.pid, time.time()))
            self.c.nota("parallelo raccolto %s pid %d t %.3f" % (os.path.basename(d), pr.pid, time.time()))
            self.memoria_nel_piano(d, picco)
            sec = time.time() - t0
            es = self.raccogli(d, u, k, sec, kv)
            self.c.nota("parallelo fine %s tentativo %d %s %s %.1fs" % (os.path.basename(d), k, u, es, sec))
            finiti.append((u, k, es, kv))
        return finiti

    # ------------------------------------------------------------ parallel.tsv (docs/CAMPAIGN.md 28)

    def avanza_compressioni(self, attendi=False):
        """Compress u/parallel.tsv of collected folders whose worker process has exited, one at a time, on
        the cores of the background checks.  The package hash (pacchetto.txt) was taken before."""
        if self.compressione is not None:
            pr, d = self.compressione
            if attendi:
                pr.wait()
            if pr.poll() is None:
                return
            self.compressione = None
            if pr.returncode != 0:
                self.c.nota("compressione di %s/u/parallel.tsv non riuscita (codice %s): il file resta com'e'" % (
                    os.path.basename(d), pr.returncode))
        vivi = set(self.in_volo) | set(self.dir_vivi.values())
        for d in list(self.da_comprimere):
            f = os.path.join(d, "u", "parallel.tsv")
            if not os.path.exists(f):
                self.da_comprimere.remove(d)
                continue
            # a helper's worker (inizio.txt) may still be writing: wait for its fine.txt
            if d in vivi or (os.path.exists(os.path.join(d, "inizio.txt")) and not os.path.exists(os.path.join(d, "fine.txt"))):
                continue
            self.da_comprimere.remove(d)
            riserva = self.riserva or None
            padre = os.getpid()

            def prima():
                from .esegui import _muori_col_padre
                _muori_col_padre(padre)
                if riserva:
                    os.sched_setaffinity(0, riserva)
            try:
                pr = subprocess.Popen(compressore(f), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                      preexec_fn=prima)
            except OSError:
                return
            self.compressione = (pr, d)
            return

    def finisci_compressioni(self):
        """Before the guide ends normally: every pending compression whose process has exited is done."""
        while not self.c.fermati:
            vivi = set(self.dir_vivi.values())
            resto = [d for d in self.da_comprimere if d not in vivi
                     and os.path.exists(os.path.join(d, "u", "parallel.tsv"))
                     and not (os.path.exists(os.path.join(d, "inizio.txt")) and not os.path.exists(os.path.join(d, "fine.txt")))]
            if self.compressione is None and not resto:
                break
            self.avanza_compressioni(attendi=True)

    # ------------------------------------------------------------ background verification

    def avanza_verifiche(self):
        """Advance the background check; returns the exits whose certificate was refused (reopened)."""
        c = self.c
        rifiutate = []
        if self.verifica is not None:
            pr, u, sha, cert, d, log = self.verifica
            if pr.poll() is None:
                return rifiutate
            self.verifica = None
            out = open(log, errors="replace").read().splitlines() if os.path.exists(log) else []
            from .esegui import verdetto
            v = verdetto(pr.returncode, out)
            if v == "INTERROTTA":
                # no verdict (killed, internal error, empty log): the exit stays "closed, to be verified"
                # and the check runs again (now, or at the restart): never a refusal (docs/CAMPAIGN.md 25)
                c.interrotta("verifica in sottofondo di %s %s (codice %s)" % (u, sha[:16], pr.returncode))
                if not c.fermati:
                    self.coda_verifiche.append((u, sha, cert, d))
                return rifiutate
            ok = v == "VALIDO"
            prem = [l for l in out if l.startswith("PREMESSA")]
            c.evento("VERIFICA", sha, v, ";".join(x.replace(" ", "_") for x in prem) or "-",
                     durevole.sha256_file(c.exe.verificatore)[:16])
            if ok:
                c.pozzo.aggiungi(cert, sha)
                c.evento("CERTIFICATO", sha, os.path.getsize(cert), c.dove)
                c.nota("parallelo VALIDO %s %s" % (u, sha[:16]))
            else:
                diag = c.p("diagnosi")
                os.makedirs(diag, exist_ok=True)
                dest = os.path.join(diag, os.path.basename(d) + "-" + sha[:16])
                if os.path.exists(d) and not os.path.exists(dest):
                    os.replace(d, dest)
                with open(c.p("rifiutati.txt"), "a") as f:
                    f.write("%s %s %s\n" % (u, sha, dest))
                c.nota("parallelo RIFIUTATO %s %s: uscita riaperta, file in %s" % (u, sha[:16], dest))
                rifiutate.append(u)
            c.riassunto()
        if self.coda_verifiche and self.verifica is None:
            u, sha, cert, d = self.coda_verifiche.pop(0)
            log = os.path.join(d, "verifica.log")
            argv = [c.exe.verificatore, "cert", "--richiesta", "NON_PERDE", c.cfg["obiettivo"], u] + c.db_argv() + [
                "--memoria", str(c.cfg["verifica_memoria_mib"]), cert]
            from .esegui import prefiglio
            riserva = self.riserva or None
            padre = os.getpid()

            def prima():
                from .esegui import _muori_col_padre
                _muori_col_padre(padre)
                if riserva:
                    os.sched_setaffinity(0, riserva)
            with open(log, "wb") as f:
                pr = subprocess.Popen(argv, stdout=f, stderr=subprocess.STDOUT, preexec_fn=prima)
            self.verifica = (pr, u, sha, cert, d, log)
        return rifiutate

    def verifiche_pendenti(self):
        return bool(self.coda_verifiche) or self.verifica is not None

    def riprendi(self):
        """Restart: verify again every closed exit without a verdict; collect finished folders without
        an ESITO P; delete folders of killed jobs (they run again from the start)."""
        c = self.c
        base = c.p("parallelo")
        os.makedirs(base, exist_ok=True)
        noti = {}
        for u in set(c.st.esiti) | set(c.bersagli()):
            for k in range(1, max(len(taglie(c.cfg)), c.st.tentativi_par(u) + 1) + 1):
                for d in self.cartelle(u, k):
                    noti.setdefault(os.path.basename(d), (u, k))
        for n in sorted(os.listdir(base)):
            if n not in noti:
                continue
            u, k = noti[n]
            d = os.path.join(base, n)
            fatti = [x for x in c.st.parallelo.get(u, []) if x[0] == k]
            kv = esito_completo(os.path.join(d, "u", "esito.txt"))
            if fatti:
                # docs/CAMPAIGN.md 28: an attempt that did not close keeps its parallel.tsv, compressed
                if not c.st.prova(u) and os.path.exists(os.path.join(d, "u", "parallel.tsv")):
                    self.da_comprimere.append(d)
                continue
            if self.aiuto_su(u, k):
                continue                                    # a helper's job: raccogli_aiuto decides
            if kv is None:
                shutil.rmtree(d, ignore_errors=True)        # killed before its esito.txt: from the start
                continue
            c.nota("parallelo ripreso %s tentativo %d %s" % (n, k, u))
            es = self.raccogli(d, u, k, 0.0, kv)
            self.corsa_soglia(d, u, es)
        for u in sorted(set(c.st.esiti)):
            for sha in c.st.da_verificare(u):
                trovato = None
                for k in range(1, max(len(taglie(c.cfg)), c.st.tentativi_par(u) + 1) + 1):
                    for d in self.cartelle(u, k):
                        kv = esito_completo(os.path.join(d, "u", "esito.txt"))
                        if kv and kv.get("certificato"):
                            cert = os.path.join(d, "u", kv["certificato"].split()[0])
                            if os.path.exists(cert) and certificati.impronta(cert) == sha:
                                trovato = (cert, d)
                if trovato:
                    self.coda_verifiche.append((u, sha, trovato[0], trovato[1]))
                else:
                    c.evento("VERIFICA", sha, "NON_VALIDO", "certificato_perso", "-")
                    with open(c.p("rifiutati.txt"), "a") as f:
                        f.write("%s %s perso\n" % (u, sha))

    # ------------------------------------------------------------ the stage

    def da_fare(self, solo=None):
        """[(exit, next attempt)] in order: beyond stage 1, not proved, no verdict pending, attempts left,
        last attempt not archivio_pieno nor PERDE_INDIZIO (those go to the manager)."""
        c, st = self.c, self.c.st
        out = []
        for u in c.bersagli():
            if solo and u not in solo:
                continue
            if st.stato(u, c.cfg["max_errori"]) != "da_gestore" or st.corse_gestore(u):
                continue
            ult = st.ultimo_par(u)
            if ult and ult[0] == "PERDE_INDIZIO":     # archivio_pieno: just not closed, next attempt
                continue
            k = st.tentativi_par(u) + 1
            if k > len(taglie(c.cfg)):
                continue
            out.append((u, k))
        return out

    def esegui(self, solo=None, max_bersagli=None):
        c = self.c
        self.riprendi()
        avviati = 0
        in_coda = [x for x in self.da_fare(solo) if x[0] not in {v[0] for v in self.in_volo.values()}]
        while not c.fermati:
            c.controlla_risorse()
            if c.fermati:
                break
            while in_coda and (max_bersagli is None or avviati < max_bersagli):
                u, k = in_coda[0]
                core, _, _, picco = self.taglia(k)
                if not self.ammissibile(core, picco):
                    break
                in_coda.pop(0)
                self.lancia(u, k)
                avviati += 1
            self.guardia()
            for u, k, es, kv in self.controlla_volo():
                c.riassunto()
                # a second attempt for an exit not closed by the first (bigger table), if any
                if es in ("IGNOTO", "ERRORE"):
                    if k < len(taglie(c.cfg)) and (max_bersagli is None or avviati < max_bersagli):
                        in_coda.append((u, k + 1))
            for u in self.avanza_verifiche():
                k = c.st.tentativi_par(u) + 1
                if k <= len(taglie(c.cfg)) and (not solo or u in solo):
                    in_coda.append((u, k))            # reopened: the next attempt
            self.avanza_compressioni()
            if not in_coda and not self.in_volo and not self.preparazioni and not self.verifiche_pendenti():
                break
            time.sleep(0.2)
        if c.fermati:
            for d, v in list(self.in_volo.items()):
                v[2].terminate()
            self.chiudi_preparazioni()
            self.finisci_verifiche_dopo_arresto()
        for p, _, _ in self.residenti.values():
            try:
                p.wait(60)
            except subprocess.TimeoutExpired:
                p.kill()
        self.vivi()
        if not c.fermati:
            self.finisci_compressioni()
        c.riassunto()

    def una_soglia(self, u, minuti):
        """Threshold rule: one job with the threshold as its time cap, from zero (no state kept by the
        worker).  Writes CORSA2 like a manager run (minutes = the threshold reached)."""
        c = self.c
        k = c.st.tentativi_par(u) + 1
        self.lancia(u, k, minuti * 60)
        while True:
            fin = self.controlla_volo()
            self.avanza_verifiche()
            if fin:
                _, _, es, kv = fin[0]
                break
            if c.fermati:
                return None
            time.sleep(0.2)
        while self.residenti and self.vivi():      # sequential rule: the next job waits for this exit
            time.sleep(0.2)
        if es in ("IGNOTO", "ERRORE"):
            c.evento("CORSA2", u, "%g" % minuti, "%.3f" % minuti, 0, "APERTA")
        elif es == "PERDE_INDIZIO":
            c.evento("CORSA2", u, "%g" % minuti, "%.3f" % minuti, 0, "FERMA")
        return es

    def esegui_soglia(self, lavoro, max_bersagli=None):
        """Threshold rule with the parallel stage (docs/CAMPAIGN.md 23): every exit due gets a job whose
        time cap is its threshold, from zero; jobs run together as far as the admission allows (free
        lane, cores, worst-case memory, live processes counted until they exit).  Two exits of the same
        unit (the active fan holding them, else their X parent) never run together: a unit stops at its
        first exit over the threshold, as in the sequential rule.  Each outcome writes CORSA2 like a
        manager run (IGNOTO/ERROR: APERTA; PERDE_INDIZIO: FERMA).  `lavoro(provate)` gives the
        [(exit, threshold)] due now."""
        from . import soglia as SO, aperte
        from .aiuto import Aiuto, chiave_unita
        c = self.c
        provate, unita_in_volo, soglie = set(), {}, {}
        avviati = 0
        piano = None
        self.aiuto = Aiuto(c.cartella, "guida") if getattr(c, "con_aiuto", False) else None
        if self.aiuto:
            self.aiuto.segna_fine(False)
            for chiave, (chi, host, pid, u, k, t) in self.aiuto.prese().items():
                if chi == "guida" and not self.aiuto.vivo(host, pid, chi):
                    self.aiuto.rilascia(chiave)              # left by a previous guide (stopped)
        while not c.fermati:
            c.controlla_risorse()
            if c.fermati:
                break
            self.guardia()
            if piano is None:
                piano = lavoro(provate)
                sk = c.scheletro()
                fans = {p: SO.ventaglio(sk, p) for p in SO.attive(c.st)}
                pd = SO.padri(sk)
            if self.aiuto:
                raccolte, n = self.raccogli_aiuto()
                if n:
                    provate.update(raccolte)        # as the guide's own: one job per exit in a pass
                    c.riassunto()
                    piano = None
                    continue
            for u, t in list(piano):
                if max_bersagli is not None and avviati >= max_bersagli:
                    break
                un = SO.unita(sk, c.st, u, fans, pd, c.cfg)
                if un in unita_in_volo.values():
                    continue
                if self.aiuto and self.aiuto.presa(chiave_unita(un)):
                    continue                                # the helper runs this unit now
                k = c.st.tentativi_par(u) + 1
                j = self.indice_taglia(k, t * 60, u)
                core, _, _, picco = self.taglia(j)
                if not self.ammissibile(core, picco):
                    break
                if self.aiuto and not self.aiuto.prendi(chiave_unita(un), u, k, t):
                    continue
                if not self.lancia(u, k, t * 60, j):
                    if self.aiuto:
                        self.aiuto.rilascia(chiave_unita(un))
                    break
                provate.add(u)
                unita_in_volo[u] = un
                soglie[u] = t
                piano.remove((u, t))
                avviati += 1
            if self.aiuto and piano is not None:
                self.aiuto.pubblica([(SO.unita(sk, c.st, u, fans, pd, c.cfg), u, c.st.tentativi_par(u) + 1, t,
                                      self.indice_taglia(c.st.tentativi_par(u) + 1, t * 60, u)) for u, t in piano])
            for u, _, es, kv in self.controlla_volo():
                t = soglie.pop(u)
                un = unita_in_volo.pop(u, None)
                if self.aiuto and un is not None:
                    self.aiuto.rilascia(chiave_unita(un))
                if es == "INTERROTTO":
                    provate.discard(u)
                    piano = None
                    continue
                if es in ("IGNOTO", "ERRORE"):
                    c.evento("CORSA2", u, "%g" % t, "%.3f" % t, 0, "APERTA")
                elif es == "PERDE_INDIZIO":
                    c.evento("CORSA2", u, "%g" % t, "%.3f" % t, 0, "FERMA")
                c.riassunto()
                aperte.scrivi(self)
                piano = None                       # the ledger changed: what is due is computed again
            for u in self.avanza_verifiche():
                piano = None
            self.avanza_compressioni()
            altrui = bool(self.aiuto and self.aiuto.prese())
            if (not self.in_volo and not self.preparazioni and not self.verifiche_pendenti() and not self.residenti
                    and not altrui):
                if piano is None:
                    continue
                if not piano or (max_bersagli is not None and avviati >= max_bersagli):
                    break
            time.sleep(0.2)
        if c.fermati:
            if self.aiuto:
                self.aiuto.pubblica([])             # the helper starts nothing while the guide is away
            for d, v in list(self.in_volo.items()):
                v[2].terminate()
                if self.aiuto and v[0] in unita_in_volo:
                    self.aiuto.rilascia(chiave_unita(unita_in_volo[v[0]]))
            for u, _ in self.chiudi_preparazioni():            # docs/CAMPAIGN.md 33
                if self.aiuto and u in unita_in_volo:
                    self.aiuto.rilascia(chiave_unita(unita_in_volo[u]))
            self.finisci_verifiche_dopo_arresto()
        else:
            self.finisci_verifiche()
            if self.aiuto:
                self.aiuto.pubblica([])
                self.aiuto.segna_fine(True)
        for p, _, _ in list(self.residenti.values()):
            try:
                p.wait(60)
            except subprocess.TimeoutExpired:
                p.kill()
        self.vivi()
        if not c.fermati:
            self.finisci_compressioni()
        aperte.scrivi(self)

    def corsa_soglia(self, d, u, es):
        """Threshold rule: a collected job that did not close writes its CORSA2 (threshold from soglia.txt)."""
        f = os.path.join(d, "soglia.txt")
        if es in ("NON_PERDE", None) or not os.path.exists(f):
            return
        t = float(open(f).read())
        self.c.evento("CORSA2", u, "%g" % t, "%.3f" % t, 0, "FERMA" if es == "PERDE_INDIZIO" else "APERTA")

    def aiuto_su(self, u, k):
        """A helper (alive or not) holds a claim on this exit and attempt (docs/CAMPAIGN.md 26)."""
        a = getattr(self, "aiuto", None)
        if a is None:
            from .aiuto import Aiuto
            if not os.path.isdir(self.c.p("aiuto")):
                return False
            a = Aiuto(self.c.cartella, "guida")
        for chi, host, pid, u2, k2, _ in a.prese().values():
            if chi.startswith("aiutante") and (u2, k2) == (u, k):
                return True
        return False

    def raccogli_aiuto(self):
        """Results of the helper's jobs (folders with a complete esito.txt whose worker has exited, or a
        NON_PERDE), collected like the guide's own; claims of dead helpers without a result cleared.
        Returns ([exits collected], how many claims were freed)."""
        a = self.aiuto
        n = 0
        raccolte = []
        mie = set()
        for chiave, (chi, host, pid, u, k, t) in a.prese().items():
            if chi == "guida" and host == a.host and pid == os.getpid():
                mie.add(chiave)
                continue
            d = self.cartella(u, k)
            kv = esito_completo(os.path.join(d, "u", "esito.txt"))
            finito = os.path.exists(os.path.join(d, "fine.txt"))
            vivo = a.vivo(host, pid, chi)
            if kv is not None and (kv.get("esito") == "NON_PERDE" or finito) and not any(
                    x[0] == k for x in self.c.st.parallelo.get(u, [])):
                rc = int(open(os.path.join(d, "fine.txt")).read().split()[0]) if finito else 0
                if rc < 0 and kv.get("esito") != "NON_PERDE":
                    shutil.rmtree(d, ignore_errors=True)       # killed: not an outcome
                else:
                    # wall seconds: from secondi.txt (worker exited), else since the helper's start mark
                    # (a NON_PERDE collected while its process still lingers)
                    sec = 0.0
                    for f, da in (("secondi.txt", 0.0), ("inizio.txt", time.time())):
                        try:
                            sec = abs(da - float(open(os.path.join(d, f)).read()))
                            break
                        except (OSError, ValueError):
                            pass
                    self.c.nota("parallelo dell'aiutante raccolto %s tentativo %d %s" % (os.path.basename(d), k, u))
                    es = self.raccogli(d, u, k, sec, kv)
                    self.corsa_soglia(d, u, es)
                    raccolte.append(u)
                a.rilascia(chiave)
                n += 1
            elif not vivo and not (kv is not None and kv.get("esito") == "NON_PERDE"):
                shutil.rmtree(d, ignore_errors=True)
                a.rilascia(chiave)
                self.c.nota("presa di un aiutante scomparso tolta: %s %s tentativo %d (si rifa')" % (
                    os.path.basename(d), u, k))
                n += 1
            elif any(x[0] == k for x in self.c.st.parallelo.get(u, [])):
                a.rilascia(chiave)                              # already collected (e.g. at a restart)
                n += 1
        return raccolte, n

    def per_gestore(self, u):
        """The exit goes on to the manager: attempts over, archive full, or PERDE_INDIZIO to confirm."""
        st = self.c.st
        if st.da_verificare(u):
            return False
        ult = st.ultimo_par(u)
        return st.tentativi_par(u) >= len(taglie(self.c.cfg)) or (ult is not None and ult[0] == "PERDE_INDIZIO")

    def finisci_verifiche_dopo_arresto(self):
        """After an automatic stop: the check already running is completed (its verdict is a fact);
        the queued ones stay for the restart (closed exits without a verdict are checked again)."""
        if self.verifica is not None:
            self.verifica[0].wait()
            # the guide stays stopping (fermati): a checker killed by the same signal is INTERROTTA,
            # recorded nowhere; nothing new is launched (the queue is set aside meanwhile)
            coda, self.coda_verifiche = self.coda_verifiche, []
            self.avanza_verifiche()
            self.coda_verifiche = coda

    def finisci_verifiche(self):
        while self.verifiche_pendenti() and not self.c.fermati:
            self.avanza_verifiche()
            time.sleep(0.2)


def aiuta(camp, risolutore_par, core_totali, indice_db=None, chi=None, attesa_fine=1800.0):
    """docs/CAMPAIGN.md 26: the helper.  Never writes the ledger nor ARRESTO.txt: runs the guide's
    published threshold jobs into the guide's own folders, writes secondi.txt and fine.txt when a worker
    exits.  Starts nothing while ARRESTO.txt exists or the queue is empty; ends at SIGTERM (its workers
    terminated, unfinished folders and claims removed) or when aiuto/fine stays for `attesa_fine` s."""
    from .aiuto import Aiuto
    chi = chi or os.environ.get("PBS_JOBID", str(os.getpid())).split(".")[0]
    a = Aiuto(camp.cartella, chi if chi.startswith("aiutante") else "aiutante-" + chi)
    log = os.path.join(a.d, "lanci-%s.log" % a.chi)

    def nota(testo):
        with open(log, "a") as f:
            f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), testo))

    def ferma(motivo):
        nota("ARRESTO dell'aiutante: " + motivo)
        camp.fermati = True
    camp.nota, camp.ferma = nota, ferma
    s = Stadio(camp, risolutore_par, core_totali, indice_db)
    mie = {}                       # folder -> (claim key, process, start)
    attese = {}                    # folder -> claim key: Kingsrow lists being prepared (docs/CAMPAIGN.md 33)
    t_fine = None
    nota("aiutante %s pid %d avviato su %s" % (a.chi, os.getpid(), camp.cartella))
    # docs/CAMPAIGN.md 28: the folder names and sizes come from CONFIG; after an explicit change the helper
    # launches nothing more and ends when its own jobs are over (it is restarted with the new CONFIG)
    config_avvio = durevole.sha256_file(camp.p("CONFIG.json"))
    while not camp.fermati:
        cambiata = durevole.sha256_file(camp.p("CONFIG.json")) != config_avvio
        if cambiata and not mie and not attese:
            nota("CONFIG cambiata dall'avvio: l'aiutante esce (rilanciarlo con la CONFIG nuova)")
            break
        for d, (chiave, pr, t0) in list(mie.items()):
            rc = pr.poll()
            if rc is None:
                continue
            del mie[d]
            s.in_volo.pop(d, None)
            s.cpu_vivi.pop(pr.pid, None)
            kv = esito_completo(os.path.join(d, "u", "esito.txt"))
            if rc < 0 and (kv is None or kv.get("esito") != "NON_PERDE"):
                shutil.rmtree(d, ignore_errors=True)
                a.rilascia(chiave)
                nota("lavoro interrotto %s (segnale %d), presa tolta" % (os.path.basename(d), -rc))
                nota("parallelo uscito pid %d t %.3f" % (pr.pid, time.time()))
                continue
            durevole.scrivi(os.path.join(d, "secondi.txt"), ("%.1f\n" % (time.time() - t0)).encode())
            durevole.scrivi(os.path.join(d, "fine.txt"), ("%d\n" % rc).encode())
            nota("parallelo uscito pid %d t %.3f" % (pr.pid, time.time()))
        s.avanza_preparazioni()
        for d in s.avviate:
            if d in attese:
                durevole.scrivi(os.path.join(d, "inizio.txt"), ("%.3f" % time.time()).encode())
                mie[d] = (attese.pop(d), s.in_volo[d][2], time.time())
        for d in s.annullate:
            if d in attese:
                a.rilascia(attese.pop(d))
        if a.finito() and not mie and not attese:
            t_fine = t_fine or time.time()
            if time.time() - t_fine > attesa_fine:
                break
        else:
            t_fine = None
        if not os.path.exists(camp.p("ARRESTO.txt")) and not cambiata:
            prese = a.prese()
            for chiave, u, k, t, j in a.coda():
                if chiave in prese:
                    continue
                j = s.indice_taglia(k, t * 60, None, j)
                core, _, _, picco = s.taglia(j)
                if not s.ammissibile(core, picco):
                    break
                if not a.prendi(chiave, u, k, t):
                    continue
                d = s.cartella(u, k)
                # the queue may be stale: the item must still be there and its folder must not exist
                # (a folder is the guide's, or a result not yet collected): never a job run twice
                if not any(v[:4] == (chiave, u, k, t) for v in a.coda()) or os.path.exists(d):
                    a.rilascia(chiave)
                    continue
                if not s.lancia(u, k, t * 60, j):
                    a.rilascia(chiave)
                    break
                if d in s.in_volo:
                    durevole.scrivi(os.path.join(d, "inizio.txt"), ("%.3f" % time.time()).encode())
                    mie[d] = (chiave, s.in_volo[d][2], time.time())
                else:
                    attese[d] = chiave                # docs/CAMPAIGN.md 33: Kingsrow lists being prepared
                prese = a.prese()
        time.sleep(0.5)
    s.chiudi_preparazioni()
    for d, chiave in list(attese.items()):
        a.rilascia(chiave)
    for d, (chiave, pr, _) in list(mie.items()):
        pr.terminate()
    for d, (chiave, pr, _) in list(mie.items()):
        try:
            pr.wait(60)
        except subprocess.TimeoutExpired:
            pr.kill()
            pr.wait()
        nota("parallelo uscito pid %d t %.3f" % (pr.pid, time.time()))
        kv = esito_completo(os.path.join(d, "u", "esito.txt"))
        if kv is not None and kv.get("esito") == "NON_PERDE":
            durevole.scrivi(os.path.join(d, "fine.txt"), ("%d\n" % pr.returncode).encode())
            continue                              # a result: the guide collects it
        shutil.rmtree(d, ignore_errors=True)
        a.rilascia(chiave)
        nota("lavoro fermato %s, presa tolta" % os.path.basename(d))
    nota("aiutante %s finito" % a.chi)
    return 0
