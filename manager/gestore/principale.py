"""The minimal proof manager of SOLVER 11 (phase 4).

    crea    <stato> ...    create a state folder (CONFIG)
    esegui  <stato> ...    run (or resume) until the root is solved or no job is possible
    stato   <stato>        progress, read-only (works while a manager runs)

See manager/README.md for the state folder, the invariants M1-M7 and the
algorithm; SOLVER 11 (and its "Clarifications" sections) is the specification.
"""

import argparse
import errno
import fcntl
import hashlib
import math
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

from . import durevole, foglie, istantanea, pacchi, prove, traccia
from .config import ALTERNATIVE_X, Config, ErroreConfig
from .conservazione import conserva
from .esecutore import EsecutoreLocale, EsecutoreServizio, ErroreServizio, _figlio_muore_col_padre
from .istanza import INDIZIO, Dama, ErroreIstanza, GrafoAstratto, classe_da_stringa
from .registro import Escluso, Registro, RegistroCorrotto, file_registro, leggi_generazione, pulisci, rileggi
from .superiore import APERTO, FATTO_NP, FATTO_PE, INTERNO, TERM_BUONO, TERM_CATTIVO, Superiore

# exit codes of `esegui`
ESCE_RISOLTO, ESCE_USO, ESCE_INTERNO, ESCE_IGNOTO, ESCE_ESCLUSO, ESCE_ALLARME = 0, 2, 3, 4, 5, 6

ESITI = ("NON_PERDE", "PERDE", "PERDE_INDIZIO", "IGNOTO")
OPZIONI_RISERVATE = {"--obiettivo", "--fen", "--grafo", "--radice", "--db", "--ablazione", "--modo",
                     "--max-espansioni", "--certificati-figli", "--uscita", "--lemmi", "--pacchetto-lemmi",
                     "--certifica-perde", "--espansioni-tabella", "--resoconto", "--archivio-leggi",
                     "--archivio-scrivi", "--libro-suggerimenti", "--libro-passo", "--libro-fattore",
                     "--libro-livelli"}
_contatore_pacchetti = iter(range(1, 1 << 62))


class Fermata(Exception):
    """Stop with an exit code and a message (alarm, usage, internal)."""

    def __init__(self, codice, messaggio):
        super().__init__(messaggio)
        self.codice = codice


class EsitoNonValido(Exception):
    pass


def senza_database(percorso):
    """True for a text certificate that declares `database nessuno` and cites no other
    certificate: the checker needs no database for it (no `foglia` record is allowed,
    CERTIFICATE_SPEC 2.5), so dama_verify is run without --db and does not open it."""
    if not percorso.endswith(".txt"):
        return False
    try:
        with open(percorso, "rb") as f:
            for r in f:
                t = r.split()
                if not t:
                    continue
                if t[0] == b"database":
                    nessuno = t[1:] == [b"nessuno"]
                elif t[0] == b"rif":
                    return False
                elif t[0] in (b"uscita", b"scelta", b"tutte", b"foglia", b"fine"):
                    return nessuno
    except (OSError, UnboundLocalError):
        return False
    return False


def sha256_testo(s):
    return hashlib.sha256(s.encode("ascii")).hexdigest()


def id_lavoro(fen, x, modo, budget, tentativo, lemmi=None, tabella=None, eredita=None):
    """SOLVER 11.1: SHA-256 of (FEN, goal, mode, budget, attempt); with a lemma
    file (policy pn, C6) its SHA-256 is part of the id too, with a table budget
    (--espansioni-tabella, docs/worklog/JOB_CONTINUATION.md) that budget, and with
    inherited archives (docs/worklog/ENGINE_DIAGNOSIS.md) the SHA-256 of their list."""
    t = "%s\n%s\n%s\n%d\n%d\n" % (fen, x, modo, budget, tentativo)
    if lemmi:
        t += "lemmi %s\n" % lemmi
    if tabella:
        t += "tabella %d\n" % tabella
    if eredita:
        t += "eredita %s\n" % eredita
    return sha256_testo(t)


def budget_tentativo(b0, tentativo):
    """11.3 step 6: attempt t has budget B0 * 2^(t-1) expansions."""
    return b0 << (tentativo - 1)


# ====================================================================== state

class Lavoro:
    __slots__ = ("id", "nodo", "modo", "budget", "tentativo", "onda", "lemmi", "indice", "tabella", "prec", "eredita")

    def __init__(self, id_, nodo, modo, budget, tentativo, onda, lemmi=None, indice=0, tabella=None, prec=None,
                 eredita=None):
        self.id, self.nodo, self.modo, self.budget, self.tentativo, self.onda = (
            id_, nodo, modo, budget, tentativo, onda)
        self.lemmi = lemmi             # SHA-256 of the lemma file (policy pn) or None
        self.indice = indice           # position in the order of LAVORO lines (0-based)
        # docs/worklog/JOB_CONTINUATION.md (CONFIG continuazione si): the budget the worker's
        # table is sized for (--espansioni-tabella), and the job this one continues (same
        # node, mode, lemmas and table budget, smaller budget).  Neither changes what the
        # job is: run from the start or continued, it gives the same files.
        self.tabella = tabella
        self.prec = prec
        # docs/worklog/ENGINE_DIAGNOSIS.md (CONFIG eredita si): SHA-256 of the list file eredita/<sha>.txt
        # naming the archives (archivi/<sha>.bin) the job loads before its search, or None
        self.eredita = eredita


class Stato:
    """Everything the log says, rebuilt by replay (M3: replaying twice gives the same state)."""

    def __init__(self):
        self.nodi = []                 # (nodo, genitore|None) in log order
        self.onde = -1                 # last wave number
        self.lavori = {}               # id -> Lavoro
        self.ordine_lavori = []
        self.per_nodo = {}             # (nodo, modo) -> [Lavoro]
        self.esiti = {}              # id -> (esito, sha certificato|None, sha esito|None)
        self.interruzioni = {}         # id -> count of ALLARME lavoro_interrotto
        self.verifiche = {}            # sha -> (VALIDO|NON_VALIDO, sha verificatore, premesse|codice)
        self.fatti = set()             # (nodo, tipo, sha)
        self.composizioni = {}         # sha -> radice
        self.allarmi = []
        self.duplicati = 0
        self.passi = 0                 # PASSO groups (policy pn)
        self.ultimo_c = 0              # c of the last PASSO group: jobs consumed when it was decided
        self.c_lavoro = {}             # id -> c of the PASSO group that decided the job (pn)
        self.potati = set()            # certificates removed on purpose (POTATURA)
        self.archivi = {}              # job id -> sha of the archive it wrote (ARCHIVIO, docs/worklog/ENGINE_DIAGNOSIS.md)
        self.richieste_rifiutate = set()  # (node, type, sha): a valid certificate reused for another request
        self.ultima_seq = 0            # seq of the last line applied
        self.config_sha = None        # optional third AVVIO field, retained through snapshots

    def applica(self, v):
        c = v.campi
        self.ultima_seq = max(self.ultima_seq, v.seq)
        if v.tipo == "AVVIO" and len(c) >= 3:
            if self.config_sha is not None and self.config_sha != c[2]:
                raise RegistroCorrotto("identità di CONFIG diversa nel registro")
            self.config_sha = c[2]
        elif v.tipo == "ONDA":
            self.onde = max(self.onde, int(c[0]))
        elif v.tipo == "PASSO":
            self.passi = max(self.passi, int(c[0]) + 1)
            self.ultimo_c = int(c[1])
        elif v.tipo == "POTATURA":
            self.potati.add(c[0])
        elif v.tipo == "ARCHIVIO":
            self.archivi[c[0]] = c[1]
        elif v.tipo == "NODO":
            self.nodi.append((c[0], None if c[1] == "-" else c[1]))
        elif v.tipo == "LAVORO":
            if c[0] in self.lavori:
                self.duplicati += 1
            else:
                lemmi = c[5] if len(c) > 5 and c[5] != "-" else None
                tabella = int(c[6]) if len(c) > 6 and c[6] != "-" else None
                prec = c[7] if len(c) > 7 and c[7] != "-" else None
                eredita = c[8] if len(c) > 8 and c[8] != "-" else None
                self.lavori[c[0]] = Lavoro(c[0], c[1], c[2], int(c[3]), int(c[4]), self.onde, lemmi,
                                           len(self.ordine_lavori), tabella, prec, eredita)
                self.ordine_lavori.append(c[0])
                self.per_nodo.setdefault((c[1], c[2]), []).append(self.lavori[c[0]])
                self.c_lavoro[c[0]] = self.ultimo_c
        elif v.tipo == "ESITO":
            if c[0] in self.esiti:
                self.duplicati += 1          # M3: a duplicated ESITO is ignored
            else:
                self.esiti[c[0]] = (c[1], None if c[2] == "-" else c[2], None if c[3] == "-" else c[3])
        elif v.tipo == "VERIFICA":
            if c[0] in self.verifiche:
                self.duplicati += 1
            else:
                self.verifiche[c[0]] = (c[1], c[2], c[3])
        elif v.tipo == "FATTO":
            if (c[0], c[1], c[2]) in self.fatti:
                self.duplicati += 1
            self.fatti.add((c[0], c[1], c[2]))
        elif v.tipo == "COMPOSIZIONE":
            self.composizioni[c[0]] = c[1]
        elif v.tipo == "ALLARME":
            self.allarmi.append(" ".join(c))
            if c[0] == "certificato_richiesta_errata":
                self.richieste_rifiutate.add(tuple(c[1:4]))
            if c[0] == "lavoro_interrotto":
                self.interruzioni[c[1]] = self.interruzioni.get(c[1], 0) + 1

    @staticmethod
    def da_registro(voci):
        s = Stato()
        for v in voci:
            s.applica(v)
        return s

    # ---- snapshots (istantanea.py): the same state as a replay of the lines up to ultima_seq
    def a_dati(self):
        return {"nodi": self.nodi, "onde": self.onde, "config_sha": self.config_sha,
                "lavori": [[l.id, l.nodo, l.modo, l.budget, l.tentativo, l.onda, l.lemmi]
                           + ([l.tabella, l.prec] + ([l.eredita] if l.eredita else [])
                              if l.tabella or l.prec or l.eredita else [])
                           for l in (self.lavori[i] for i in self.ordine_lavori)],
                "archivi": self.archivi,
                "esiti": [[k, v[0], v[1], v[2]] for k, v in self.esiti.items()],
                "interruzioni": self.interruzioni, "verifiche": self.verifiche,
                "fatti": sorted(self.fatti), "composizioni": self.composizioni, "allarmi": self.allarmi,
                "c_lavoro": [self.c_lavoro.get(i, 0) for i in self.ordine_lavori],
                "duplicati": self.duplicati, "passi": self.passi, "ultimo_c": self.ultimo_c,
                "potati": sorted(self.potati), "ultima_seq": self.ultima_seq}

    @staticmethod
    def da_dati(d):
        s = Stato()
        s.nodi = [(n, g) for n, g in d["nodi"]]
        s.config_sha = d.get("config_sha")
        s.onde = d["onde"]
        for i, v in enumerate(d["lavori"]):
            id_, nodo, modo, budget, t, onda, lemmi = v[:7]
            tabella, prec = (v[7], v[8]) if len(v) > 8 else (None, None)
            s.lavori[id_] = Lavoro(id_, nodo, modo, budget, t, onda, lemmi, i, tabella, prec, v[9] if len(v) > 9 else None)
            s.ordine_lavori.append(id_)
            s.per_nodo.setdefault((nodo, modo), []).append(s.lavori[id_])
        s.c_lavoro = dict(zip(s.ordine_lavori, d.get("c_lavoro", [])))
        s.esiti = {k: (a, b, c) for k, a, b, c in d["esiti"]}
        s.interruzioni = dict(d["interruzioni"])
        s.verifiche = {k: tuple(v) for k, v in d["verifiche"].items()}
        s.fatti = {tuple(f) for f in d["fatti"]}
        s.composizioni = dict(d["composizioni"])
        s.allarmi = list(d["allarmi"])
        s.richieste_rifiutate = {tuple(a.split()[1:4]) for a in s.allarmi
                                if a.startswith("certificato_richiesta_errata ")}
        s.duplicati, s.passi, s.ultimo_c, s.ultima_seq = d["duplicati"], d["passi"], d["ultimo_c"], d["ultima_seq"]
        s.potati = set(d["potati"])
        s.archivi = dict(d.get("archivi", {}))
        return s

    def lavori_di(self, nodo, modo):
        return sorted(self.per_nodo.get((nodo, modo), []), key=lambda l: l.tentativo)

    def fallito(self, id_):
        """ERRORE, or a main certificate refused by the checker (M1: alarm, no automatic retry)."""
        e = self.esiti.get(id_)
        if e is None:
            return False
        if e[0] == "ERRORE":
            return True
        lav = self.lavori.get(id_)
        if lav is not None and (lav.nodo, e[0], e[1]) in self.richieste_rifiutate:
            return True
        return e[1] is not None and self.verifiche.get(e[1], ("?",))[0] == "NON_VALIDO"


def carica_stato(cartella, scartate=None, note=None):
    """State of a folder: the newest usable snapshot plus the log lines after it, or
    the whole log.  Returns (Stato, extra) where extra holds the snapshot's caches."""
    snap = istantanea.carica(cartella, note)
    if snap is not None:
        seq, _, dati = snap
        st = Stato.da_dati(dati["stato"])
        for v in rileggi(cartella, scartate, da=seq + 1):
            st.applica(v)
        return st, dati
    return Stato.da_registro(rileggi(cartella, scartate)), {}


# ====================================================================== manager

class Gestore:
    def __init__(self, cartella, processi=None, esecutore="processo", verifica="parallela", figli="grafo",
                 anticipa="no", istantanea_ogni=0, controllo_completo=False, pacchi="no", compatta="no",
                 memoria_gb=0):
        self.cartella = os.path.abspath(cartella)
        self.memoria_gb = memoria_gb   # admission by estimated memory (0: off)
        from .memoria import Misura
        self.misura = Misura()         # measured job cgroup memory (None off a cgroup): max with the model
        self.max_sessioni = 0          # paused sessions kept (GestoreContinuo, docs/worklog/JOB_CONTINUATION.md)
        self.gestione_sessioni = "ordine"  # physical scheduling only; experimental cost-based alternative
        # restart cost and disk (docs/worklog/MANAGER_FOR_THE_PILOT.md); none changes jobs, facts or the root:
        #   istantanea_ogni N: a snapshot of the state every N log lines, then log compaction
        #   controllo_completo: M2 re-hashes every certificate at start (else files whose size
        #     and mtime match the snapshot's signature are not re-read)
        #   pacchi "si": finished job folders are packed (pacchi.py) and removed
        #   compatta "si": when the root is solved, certificates outside its closure are pruned
        self.istantanea_ogni = istantanea_ogni
        self.controllo_completo = controllo_completo
        self.usa_pacchi = pacchi == "si"
        self.compatta_alla_fine = compatta == "si"
        self.pacchi = None
        self.extra = {}
        self.integri = set()           # certificates whose file is known to have the right hash
        self.rif_noti = {}             # sha -> references (of an intact file)
        self.ultima_istantanea = 0
        self.processi_richiesti = processi
        self.tipo_esecutore = esecutore
        # How certificates are checked (docs/worklog/CHAIN_PROFILE.md); none of these changes
        # the facts available at an evaluation, hence the jobs and the root certificate:
        #   verifica "parallela": dama_verify runs in the same pool of P slots as the
        #     workers, without stopping the main loop (VERIFICA/FATTO lines may come in
        #     another order); "seriale": one check at a time inside the loop (before).
        #   figli "grafo": a child certificate (6.9) is copied and checked only when its
        #     node is in the upper graph G (now or when it enters G); facts of nodes
        #     outside G are never used. "tutti": every child certificate (before).
        self.modo_verifica = verifica
        self.modo_figli = figli
        self.da_verificare = []        # [(nodo, tipo, sha, genere)] in arrival order
        self.in_verifica = {}          # sha -> running check
        self.attese = {}               # sha -> [(nodo, tipo)] waiting for its VERIFICA
        self.figli_noti = {}           # nodo -> [(tipo, sha, job id)] child certificates not yet needed
        # anticipa "si": slots left idle at the end of a wave run the next attempt
        # of the nodes whose last job ended IGNOTO (attempt t < R), before it is
        # planned. Such a job has no LAVORO line: its folder lavori/<id> is used
        # only if a later wave plans the same id (the earlier-result path of
        # M4), so the log, the facts and the root certificate do not change.
        self.anticipa_attivo = anticipa == "si"
        self.anticipati = {}           # id -> handle of a job launched before being planned
        self.reg = None
        self.ist = None
        self.esec = None
        self.attivi = {}
        self.esclusi = set()           # certificates missing or altered (M2)
        self.esito_senza_prova = None  # CONFIG perdite indizio: outcome when the root cannot be proved

    # ------------------------------------------------------------ paths

    def p(self, *parti):
        return os.path.join(self.cartella, *parti)

    def cert_path(self, sha):
        return durevole.trova_certificato(self.p("certificati"), sha)

    # ------------------------------------------------------------ start (11.4)

    def avvia(self):
        self.g = None
        if not os.path.exists(self.p("CONFIG")):
            raise Fermata(ESCE_USO, "%s non è una cartella di stato (manca CONFIG)" % self.cartella)
        # LOCK is recreated if someone removed it by hand: M6 then relies on GENERAZIONE.
        self.fd_lock = os.open(self.p("LOCK"), os.O_RDWR | os.O_CREAT, 0o644)
        try:
            fcntl.flock(self.fd_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            if e.errno in (errno.EWOULDBLOCK, errno.EAGAIN, errno.EACCES):
                raise Fermata(ESCE_ESCLUSO, "un altro gestore è attivo su %s" % self.cartella)
            raise
        try:
            self.cfg = Config.leggi(self.p("CONFIG"))
        except (ErroreConfig, UnicodeDecodeError, ValueError) as e:
            raise Fermata(ESCE_USO, "CONFIG: %s" % e)
        self.controlla_eseguibili()
        # The generation is taken by creating registro/registro.<g>.log exclusively:
        # two managers can never share a generation, even if LOCK was removed by
        # hand while both were starting (C15).
        g = max([leggi_generazione(self.cartella)] + [h for h, _ in file_registro(self.cartella)]) + 1
        while True:
            try:
                os.close(os.open(self.p("registro", "registro.%d.log" % g),
                                 os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644))
                break
            except FileExistsError:
                g += 1
        durevole.fsync_cartella(self.p("registro"))
        self.g = g
        durevole.GENERAZIONE = g
        if self.generazione_superata():
            raise Escluso("un gestore più recente è partito insieme a questo")
        durevole.scrivi_durevole(self.p("GENERAZIONE"), "%d\n" % g)
        if not self.posseduto():
            raise Escluso("un gestore più recente è partito insieme a questo")
        try:
            scartate, note = [], []
            self.st, self.extra = carica_stato(self.cartella, scartate, note)
        except RegistroCorrotto as e:
            raise Fermata(ESCE_ALLARME, "registro: %s" % e)
        config_sha = durevole.sha256_file(self.p("CONFIG"))
        if self.st.config_sha is not None and self.st.config_sha != config_sha:
            raise Fermata(ESCE_ALLARME, "CONFIG diversa da quella del registro")
        self.reg = Registro(self.cartella, g, self.st.ultima_seq + 1, posseduto=self.posseduto)
        self.ultima_istantanea = self.st.ultima_seq
        # from now on every durable write checks that the folder is still ours (M6)
        durevole.CONTROLLO = self.reg.controlla_generazione
        self.scrivi([("AVVIO", [str(g), str(os.getpid()), config_sha])])
        if scartate:
            print("gestore: %d righe di una generazione esclusa ignorate" % len(scartate), file=sys.stderr)
        for p, perche in note:
            print("gestore: istantanea %s scartata (%s)" % (os.path.basename(p), perche), file=sys.stderr)
        self.processi = self.processi_richiesti or self.cfg.processi
        self.pulisci_temporanei()
        if self.usa_pacchi or os.path.isdir(self.p("pacchi")):
            self.pacchi = pacchi.Pacchi(self.cartella, g)
        if self.tipo_esecutore == "servizio":
            self.esec = EsecutoreServizio(self.cfg.risolutore[1], self.argomenti_servizio(), self.cartella,
                                          self.cfg.secondi_lavoro)
        else:
            self.esec = EsecutoreLocale(self.cfg.secondi_lavoro)
        self.ist = self.crea_istanza()
        self.controlla_certificati()

    def posseduto(self):
        """M6: GENERAZIONE is ours and LOCK is still the file we locked (not removed
        and recreated by hand for another manager)."""
        try:
            if leggi_generazione(self.cartella) != self.g or self.generazione_superata():
                return False
            a, b = os.stat(self.p("LOCK")), os.fstat(self.fd_lock)
        except (OSError, ValueError):
            return False
        return (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino)

    def generazione_superata(self):
        """A log file of a higher generation exists: a newer manager has started."""
        return any(h > self.g for h, _ in file_registro(self.cartella))

    def controlla_eseguibili(self):
        for nome in ("verificatore", "risolutore"):
            sha, percorso = getattr(self.cfg, nome)
            if not os.path.exists(percorso) or durevole.sha256_file(percorso) != sha:
                raise Fermata(ESCE_USO, "%s cambiato o assente (%s): serve una cartella di stato nuova"
                              % (nome, percorso))
        if self.cfg.grafo and durevole.sha256_file(self.p("grafo.txt")) != self.cfg.grafo[0]:
            raise Fermata(ESCE_USO, "grafo.txt alterato")
        if self.cfg.database and self.cfg.database[0] == "finta":
            with open(self.p("tabella.txt"), "rb") as f:
                if hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest() != self.cfg.database[1]:
                    raise Fermata(ESCE_USO, "tabella.txt alterata")

    def pulisci_temporanei(self):
        for d in ("", "certificati", "composizione", "registro", "lemmi", "archivi", "eredita"):
            if not os.path.isdir(self.p(d)):
                continue
            for nome in os.listdir(self.p(d)):
                if nome.endswith(".tmp"):
                    os.unlink(self.p(d, nome))
        for nome in os.listdir(self.p("lavori")):
            if nome.endswith(".tmp"):
                shutil.rmtree(self.p("lavori", nome), ignore_errors=True)

    def crea_istanza(self):
        if self.cfg.istanza == "astratta":
            return GrafoAstratto(self.p("grafo.txt"))
        servizio = self.esec if isinstance(self.esec, EsecutoreServizio) else None
        return Dama(self.cfg.verificatore[1], self.cfg.risolutore[1], self.db_argomenti(), self.cfg.ablazione,
                    servizio)

    def argomenti_servizio(self):
        """Instance options of every job (argv_lavoro), for `dama_solver servizio`."""
        a = list(self.db_argomenti())
        if self.cfg.istanza != "astratta" and self.cfg.ablazione is not None:
            a += ["--ablazione", str(self.cfg.ablazione)]
        o = self.cfg.opzioni_lavoratore
        for k in ("--lettore-db", "--batch-db"):
            if k in o and o.index(k) + 1 < len(o):
                a += [k, o[o.index(k) + 1]]
        return a

    def db_argomenti(self):
        if self.cfg.istanza == "astratta":
            return ["--grafo", self.p("grafo.txt")]
        if self.cfg.database is None:
            return []
        t, _, dove = self.cfg.database
        return ["--db", t, self.p("tabella.txt") if t == "finta" else dove]

    # ------------------------------------------------------------ M2

    def certificati_citati(self):
        out = {}
        for id_, e in self.st.esiti.items():
            if e[1]:
                out.setdefault(e[1], ("lavoro", id_))
        for sha in self.st.verifiche:
            out.setdefault(sha, ("verifica", None))
        for _, _, sha in self.st.fatti:
            out.setdefault(sha, ("fatto", None))
        for sha in self.st.composizioni:
            out.setdefault(sha, ("composizione", None))
        for id_ in self.st.ordine_lavori:
            lem = self.st.lavori[id_].lemmi
            if lem:
                for sha in self.certificati_lemmi(lem):
                    out.setdefault(sha, ("lemma", id_))
        for sha in self.st.potati:
            out.pop(sha, None)       # removed on purpose (POTATURA): no longer cited
        return out

    def certificati_lemmi(self, sha_lemmi):
        """sha256 of the certificates cited by the lemma file lemmi/<sha>.txt ([] if absent)."""
        cache = self.__dict__.setdefault("_cache_lemmi", {})
        if sha_lemmi not in cache:
            out = []
            try:
                for r in open(self.p("lemmi", sha_lemmi + ".txt"), "rb").read().decode("ascii").splitlines():
                    t = r.split()
                    if len(t) == 8 and t[0] == "lemma" and t[4].startswith("sha256:"):
                        out.append(t[4][7:])
            except (OSError, UnicodeDecodeError):
                pass
            cache[sha_lemmi] = out
        return cache[sha_lemmi]

    def sorgenti_copia(self, sha):
        """Copies of a certificate kept in the job folders or in the packs (for M2 recovery)."""
        out = []
        for id_, e in self.st.esiti.items():
            d = self.p("lavori", id_)
            if e[1] == sha:
                f = self.file_certificato_lavoro(d)
                if f:
                    out.append(f)
            for est in (".txt", ".bin"):
                f = os.path.join(d, "figli", sha + est)
                if os.path.exists(f):
                    out.append(f)
        for est in (".txt",):
            f = self.p("composizione", sha + est)
            if os.path.exists(f):
                out.append(f)
        return out

    def copia_da_pacchi(self, sha, dest_senza_est):
        """Restore certificate `sha` from a packed job folder; returns the path written or None."""
        if self.pacchi is None:
            return None
        for id_ in self.st.ordine_lavori:
            if not self.pacchi.contiene(id_):
                continue
            e = self.st.esiti.get(id_)
            cand = ["figli/%s.txt" % sha, "figli/%s.bin" % sha]
            if e and e[1] == sha:
                cand += ["certificato.txt", "certificato.bin"]
            dati = None
            for nome in cand:
                if dati is None:
                    dati = self.pacchi.leggi(id_)
                    if dati is None:
                        break
                b = dati.get(nome)
                if b is None:
                    continue
                tmp = self.p("certificati", "ripristino.%d.tmp" % os.getpid())
                with open(tmp, "wb") as fh:
                    fh.write(b)
                ok = durevole.impronta_certificato(tmp) == sha
                os.unlink(tmp)
                if ok:
                    dest = dest_senza_est + os.path.splitext(nome)[1]
                    durevole.scrivi_durevole(dest, b, punto="certificato")
                    return dest
        return None

    def file_integro(self, sha, f, firme):
        """M2 for one file: right hash.  With a snapshot signature (size, mtime) and
        without --controllo-completo, an unchanged file is not read again."""
        if f is None:
            return False
        if not self.controllo_completo and sha in firme:
            try:
                s = os.stat(f)
                if [s.st_size, s.st_mtime_ns, s.st_ctime_ns] == list(firme[sha]):
                    return True
            except OSError:
                return False
        return durevole.impronta_certificato(f) == sha

    def controlla_certificati(self):
        """M2: every certificate cited in the log exists with the right hash."""
        firme = self.extra.get("firme", {})
        # references are a function of the content, hence of the hash: a file whose
        # signature matches the snapshot's has the references recorded there
        rif = self.extra.get("riferimenti", {})
        for sha in firme:
            self.rif_noti.setdefault(sha, rif.get(sha, []))
        presenti = {}
        with os.scandir(self.p("certificati")) as it:
            for e in it:
                s, est = os.path.splitext(e.name)
                if est in (".txt", ".bin") and (s not in presenti or est == ".txt"):
                    presenti[s] = e.path
        for sha in sorted(self.certificati_citati()):
            f = presenti.get(sha)
            if self.file_integro(sha, f, firme):
                self.integri.add(sha)
                continue
            self.rif_noti.pop(sha, None)
            ripristinato = False
            for s in self.sorgenti_copia(sha):
                if durevole.impronta_certificato(s) == sha:
                    est = os.path.splitext(s)[1]
                    if f and os.path.splitext(f)[1] != est:
                        os.unlink(f)
                    durevole.copia_durevole(s, self.p("certificati", sha + est))
                    self.allarme("certificato_ripristinato", sha)
                    ripristinato = True
                    break
            if not ripristinato:
                d = self.copia_da_pacchi(sha, self.p("certificati", sha))
                if d is not None:
                    if f and f != d:
                        os.unlink(f)   # an altered file with the other suffix
                    self.allarme("certificato_ripristinato", sha)
                    ripristinato = True
            if ripristinato:
                self.integri.add(sha)
            if not ripristinato:
                self.esclusi.add(sha)
                self.allarme("certificato_alterato", sha, "fatto_non_risolto")
        # A certificate whose references reach an excluded one is excluded too
        # (only text certificates can carry references here: compositions).
        cambiato = True
        while cambiato:
            cambiato = False
            for sha in self.certificati_citati():
                if sha in self.esclusi:
                    continue
                if any(r in self.esclusi or self.cert_path(r) is None for r in self.riferimenti(sha)):
                    self.esclusi.add(sha)
                    self.allarme("certificato_con_riferimento_escluso", sha, "fatto_non_risolto")
                    cambiato = True

    def riferimenti(self, sha):
        """References of a certificate, text or binary (a job certificate citing
        lemmas may be binary).  Cached for intact files: the references are part of
        the content, which the hash names."""
        if sha in self.rif_noti:
            return self.rif_noti[sha]
        f = self.cert_path(sha)
        if f is None:
            return []
        out = foglie.riferimenti(f)
        if sha in self.integri:
            self.rif_noti[sha] = out
        return out

    # ------------------------------------------------------------ log helpers

    def scrivi(self, righe):
        for v in self.reg.scrivi(righe):
            self.st.applica(v)

    def allarme(self, *campi):
        campi = [pulisci(c).replace(" ", "_") or "-" for c in campi]
        self.scrivi([("ALLARME", campi)])
        print("ALLARME %s" % " ".join(campi), file=sys.stderr, flush=True)

    # ------------------------------------------------------------ upper graph

    def costruisci_superiore(self):
        """G from the NODO lines (an expanded node is a parent in some NODO line)."""
        self.G = Superiore(self.ist, self.cfg.obiettivo, self.cfg.modo)
        nodi = []
        visti = set()
        for n, _ in self.st.nodi:
            if n not in visti:
                visti.add(n)
                nodi.append(n)
        # classes are a function of CONFIG only: the snapshot's cache saves the
        # classification of every node at a restart
        cache = self.extra.get("classi", {})
        classi = {n: classe_da_stringa(cache[n]) for n in nodi if n in cache}
        classi.update(self.ist.classifica([n for n in nodi if n not in classi]))
        genitore = {}
        for n, gen in self.st.nodi:
            genitore.setdefault(n, gen)
        for n in nodi:
            self.G.aggiungi(n, genitore[n], classi[n])
        for n in {gen for _, gen in self.st.nodi if gen is not None}:
            self.G.segna_interno(n)

    def onda_iniziale(self):
        """11.3 step 1: breadth-first visit to depth D, transpositions merged."""
        r = self.cfg.radice
        righe = [("NODO", [r, "-"])]
        classi = self.ist.classifica([r])
        G = Superiore(self.ist, self.cfg.obiettivo, self.cfg.modo)
        G.aggiungi(r, None, classi[r])
        livello = [r]
        for _ in range(self.cfg.profondita):
            nuovi = []
            for n in livello:
                if G.nodi[n].term is not None:
                    continue  # terminal of 3.1 (hint leaves included): a leaf of G
                for c in self.ist.successori(n):
                    righe.append(("NODO", [c, n]))
                    if c not in G.nodi and c not in nuovi:
                        nuovi.append(c)
            cl = self.ist.classifica(nuovi)
            for c in nuovi:
                G.aggiungi(c, None, cl[c])
            livello = nuovi
        if getattr(self.cfg, "libro", None) is not None:   # docs/worklog/BOOK_AS_GUIDE.md: seed lines
            from . import libro_guida
            libro_guida.semina_onda(self, G, righe, livello)
        for v in self.reg.gruppo_onda(0, righe):
            self.st.applica(v)

    # ------------------------------------------------------------ facts

    def fatti_validi(self):
        """node -> {tipo: smallest sha} over facts whose certificate is present (M1, M2)."""
        out = {}
        for n, t, sha in self.st.fatti:
            if sha in self.esclusi or sha in self.st.potati:
                continue
            if self.st.verifiche.get(sha, ("?",))[0] != "VALIDO":
                continue
            if not self.corrisponde(n, t, sha):
                continue
            d = out.setdefault(n, {})
            if t not in d or sha < d[t]:
                d[t] = sha
        return out

    def controlla_conflitti(self, fatti):
        """M5: opposite claims on the same (node, goal) stop the manager."""
        # Also examine old log claims that fail the stricter root binding.
        # They must never become usable facts, but conflicting recorded claims
        # are still an alarm, including certificates covering a non-root node.
        fatti = {n: dict(d) for n, d in fatti.items()}
        for n, tipo, sha in self.st.fatti:
            if sha not in self.esclusi and sha not in self.st.potati and \
                    self.st.verifiche.get(sha, ("?",))[0] == "VALIDO":
                fatti.setdefault(n, {}).setdefault(tipo, sha)
        for n, d in sorted(fatti.items()):
            conflitto = "NON_PERDE" in d and "PERDE" in d
            g = self.G.nodi.get(n)
            if g is not None:
                if g.term == "BUONO" and "PERDE" in d:
                    conflitto = True
                if g.term == "CATTIVO" and "NON_PERDE" in d:
                    conflitto = True
            if conflitto:
                self.allarme("conflitto", n, ",".join("%s:%s" % kv for kv in sorted(d.items())))
                raise Fermata(ESCE_ALLARME, "fatti opposti per %s: allarme della base fidata o delle premesse" % n)

    # ------------------------------------------------------------ verification (M1)

    def corrisponde(self, nodo, tipo, sha):
        """Bind a cached full verdict to its type, goal and root (M1)."""
        cache = self.__dict__.setdefault("_identita_certificati", {})
        if sha not in cache:
            f = self.cert_path(sha)
            if f is None:
                return False
            cache[sha] = foglie.identita(f)
        return cache[sha] == (tipo, self.cfg.obiettivo, foglie.chiave(nodo))

    def controlla_richiesta(self, nodo, tipo, sha):
        if self.corrisponde(nodo, tipo, sha):
            return True
        if (nodo, tipo, sha) not in self.st.richieste_rifiutate:
            self.allarme("certificato_richiesta_errata", nodo, tipo, sha)
        return False

    def comando_verifica(self, tipo, radice, percorso, pacchetto):
        cmd = [self.cfg.verificatore[1], "cert", "--richiesta", tipo, self.cfg.obiettivo, radice]
        # without --db when the certificate needs no database (not with --verifica seriale,
        # which keeps the old behaviour as the reference of the measurements)
        if (pacchetto or self.modo_verifica == "seriale" or self.cfg.istanza == "astratta"
                or not senza_database(percorso)):
            cmd += self.db_argomenti()
        if pacchetto:
            cmd += ["--pacchetto", pacchetto if isinstance(pacchetto, str) else self.p("certificati")]
        return cmd + [percorso]

    def pacchetto_chiusura(self, sha):
        """A folder with hard links to the certificates reachable from `sha` through
        `rif` lines (the closure that the checker visits, CERTIFICATE_SPEC 4.3): the
        package of the full check of a composition, instead of the whole
        certificati/ folder, every file of which the checker would hash.
        Under lavori/ with a .tmp name, so a restart removes a leftover one."""
        d = self.p("lavori", "pacchetto.%d.g%d.%d.tmp" % (os.getpid(), self.g, next(_contatore_pacchetti)))
        shutil.rmtree(d, ignore_errors=True)
        os.mkdir(d)
        visti, coda = {sha}, [sha]
        while coda:
            s = coda.pop()
            f = self.cert_path(s)
            if f is None:
                continue  # the checker reports E_RIF_MANCANTE
            os.link(f, os.path.join(d, os.path.basename(f)))
            for r in self.riferimenti(s):
                if r not in visti:
                    visti.add(r)
                    coda.append(r)
        return d

    def esito_verifica(self, tipo, radice, sha, codice, out, err):
        """VERIFICA (and ALLARME) from the checker's answer; True if VALIDO."""
        righe = out.splitlines()
        if codice not in (0, 1) or not righe:
            raise Fermata(ESCE_INTERNO, "dama_verify: codice %d: %s" % (codice, err.strip()[:300]))
        if codice == 0 and righe[0] == "VALIDO":
            prem = [r[len("PREMESSA "):].replace(" ", "_") for r in righe if r.startswith("PREMESSA ")]
            self.scrivi([("VERIFICA", [sha, "VALIDO", self.cfg.verificatore[0], ";".join(prem) or "-"])])
            return True
        if codice == 1 and righe[0].startswith("NON_VALIDO"):
            c = righe[0].split()[1] if len(righe[0].split()) > 1 else "?"
            self.scrivi([("VERIFICA", [sha, "NON_VALIDO", self.cfg.verificatore[0], c])])
            self.allarme("certificato_non_valido", sha, c, radice)
            return False
        raise Fermata(ESCE_INTERNO, "dama_verify: uscita inattesa: %s" % righe[0][:200])

    def verifica(self, tipo, radice, sha, pacchetto=False, genere="lavoro"):
        """dama_verify cert in full mode; writes VERIFICA (and ALLARME if not valid)."""
        if sha in self.st.verifiche:
            return self.st.verifiche[sha][0] == "VALIDO"
        f = self.cert_path(sha)
        if f is None or durevole.impronta_certificato(f) != sha:
            self.esclusi.add(sha)
            self.allarme("certificato_alterato", sha, "prima_della_verifica")
            return False
        dir_pacchetto = None
        if not pacchetto and self.riferimenti(sha):
            pacchetto = True   # a job certificate that cites lemmas: checked with its closure
        if pacchetto and (self.modo_verifica != "seriale" or genere != "composizione"):
            pacchetto = dir_pacchetto = self.pacchetto_chiusura(sha)
        try:
            codice, out, err, wall, ru = traccia.esegui_misurato(self.comando_verifica(tipo, radice, f, pacchetto))
        finally:
            if dir_pacchetto:
                shutil.rmtree(dir_pacchetto, ignore_errors=True)
        righe = out.splitlines()
        traccia.evento("verifica", sha[:16], genere, tipo, os.path.getsize(f), "%.4f" % wall, "%.4f" % ru.ru_utime,
                       "%.4f" % ru.ru_stime, ru.ru_maxrss, righe[0].split()[0] if righe else codice)
        return self.esito_verifica(tipo, radice, sha, codice, out, err)

    def fatto(self, nodo, tipo, sha):
        if self.st.verifiche.get(sha, ("?",))[0] != "VALIDO" or not self.controlla_richiesta(nodo, tipo, sha):
            return
        if (nodo, tipo, sha) not in self.st.fatti:
            prove.punto("verifica")  # crash point: VERIFICA written, FATTO not yet
            self.scrivi([("FATTO", [nodo, tipo, sha])])

    def verifica_e_fatto(self, nodo, tipo, sha, genere="lavoro"):
        if sha in self.esclusi:
            return
        if self.modo_verifica == "parallela" and sha not in self.st.verifiche:
            # queued: checked in the pool by esegui_onda, FATTO written when it ends
            if sha not in self.attese:
                self.attese[sha] = []
                self.da_verificare.append((nodo, tipo, sha, genere))
            if (nodo, tipo) not in self.attese[sha]:
                self.attese[sha].append((nodo, tipo))
            return
        if self.verifica(tipo, nodo, sha, genere=genere):
            self.fatto(nodo, tipo, sha)

    def lancia_verifica(self, compito):
        nodo, tipo, sha, genere = compito
        if sha in self.esclusi or sha in self.st.verifiche:
            self.chiudi_attese(sha, sha in self.st.verifiche and self.st.verifiche[sha][0] == "VALIDO")
            return
        f = self.cert_path(sha)
        if f is None or durevole.impronta_certificato(f) != sha:
            self.esclusi.add(sha)
            self.allarme("certificato_alterato", sha, "prima_della_verifica")
            self.attese.pop(sha, None)
            return
        out, err = tempfile.TemporaryFile(), tempfile.TemporaryFile()
        # a job certificate that cites lemmas (policy pn) is checked with its closure
        pacchetto = self.pacchetto_chiusura(sha) if self.riferimenti(sha) else False
        p = subprocess.Popen(self.comando_verifica(tipo, nodo, f, pacchetto), stdin=subprocess.DEVNULL, stdout=out,
                             stderr=err, preexec_fn=_figlio_muore_col_padre(os.getpid()), close_fds=True)
        self.in_verifica[sha] = (p, compito, time.monotonic(), out, err, os.path.getsize(f), pacchetto)

    def controlla_verifica(self, sha):
        p, (nodo, tipo, _, genere), t0, out, err, byte, pacchetto = self.in_verifica[sha]
        pid, status, ru = os.wait4(p.pid, os.WNOHANG)
        if pid == 0:
            return
        p.returncode = codice = os.waitstatus_to_exitcode(status)
        del self.in_verifica[sha]
        if pacchetto:
            shutil.rmtree(pacchetto, ignore_errors=True)
        out.seek(0)
        err.seek(0)
        testo, e = out.read().decode("utf-8", "replace"), err.read().decode("utf-8", "replace")
        out.close()
        err.close()
        righe = testo.splitlines()
        traccia.evento("verifica", sha[:16], genere, tipo, byte, "%.4f" % (time.monotonic() - t0),
                       "%.4f" % ru.ru_utime, "%.4f" % ru.ru_stime, ru.ru_maxrss,
                       righe[0].split()[0] if righe else codice)
        if codice < 0:
            # the checker was killed (not by us): check again later
            self.da_verificare.append((nodo, tipo, sha, genere))
            return
        self.chiudi_attese(sha, self.esito_verifica(tipo, nodo, sha, codice, testo, e))

    def chiudi_attese(self, sha, valido):
        for nodo, tipo in self.attese.pop(sha, []):
            if valido:
                self.fatto(nodo, tipo, sha)

    def ferma_verifiche(self):
        for sha, (p, compito, _, out, err, _, pacchetto) in list(self.in_verifica.items()):
            try:
                p.kill()
            except ProcessLookupError:
                pass
            p.wait()
            out.close()
            err.close()
            if pacchetto:
                shutil.rmtree(pacchetto, ignore_errors=True)
            del self.in_verifica[sha]

    # ------------------------------------------------------------ jobs

    def argv_lavoro(self, lav, uscita):
        c = self.cfg
        a = [c.risolutore[1], "risolvi", "--obiettivo", c.obiettivo]
        if c.istanza == "astratta":
            a += ["--grafo", self.p("grafo.txt"), "--radice", lav.nodo]
        else:
            a += ["--fen", lav.nodo] + self.db_argomenti()
            if c.ablazione is not None:
                a += ["--ablazione", str(c.ablazione)]
        a += ["--modo", lav.modo, "--max-espansioni", str(lav.budget), "--certificati-figli"]
        if lav.tabella:
            a += ["--espansioni-tabella", str(lav.tabella)]
            if c.resoconto == "leggero":
                # docs/worklog/ENGINE_DIAGNOSIS.md: a job that a later job of its chain can continue reports
                # only its numbers; the last job of the chain reports in full and ends.  With a
                # single chain (docs/worklog/SINGLE_CHAIN.md) the jobs at budget_max and beyond report in
                # full but stay suspendable (`completo`): a longer attempt may still continue
                # them.  A function of the LAVORO line and CONFIG, the same as resoconto_pieno.
                a += ["--resoconto", "leggero" if not self.resoconto_pieno(lav) else
                      "completo" if self.catena_unica() else "finale"]
        if lav.lemmi:
            a += ["--lemmi", self.p("lemmi", lav.lemmi + ".txt")]
        if lav.eredita:
            # docs/worklog/ENGINE_DIAGNOSIS.md: what earlier jobs proved (the previous chain of the node, the
            # last attempts of its split parents), loaded before the search
            a += ["--archivio-leggi", ",".join(self.p("archivi", s + ".bin") for s in self.archivi_eredita(lav.eredita))]
        if c.eredita == "si" and self.resoconto_pieno(lav):
            a += ["--archivio-scrivi", os.path.join(uscita, "archivio.bin")]
        if getattr(c, "libro", None) is not None and c.libro.lavoratore == "si":
            # docs/worklog/BOOK_AS_GUIDE.md: the same hints for the worker's initial numbers
            a += ["--libro-suggerimenti", self.p("libro.txt"), "--libro-passo", str(c.libro.passo),
                  "--libro-fattore", str(c.libro.fattore), "--libro-livelli", str(c.libro.livelli)]
        a += c.opzioni_lavoratore
        return a + ["--uscita", uscita]

    def resoconto_pieno(self, lav):
        """The job reports in full at the end of its budget (not a light report).  Single chain:
        from budget_max on, where the next step (split or longer attempt) is decided on the
        full report."""
        if self.catena_unica() and lav.tabella:
            return self.cfg.resoconto != "leggero" or lav.budget >= self.cfg.budget_max
        return not (self.cfg.resoconto == "leggero" and self.continua_nella_catena(lav))

    def catena_unica(self):
        return getattr(self.cfg, "catena_unica", "no") == "si"

    def continua_nella_catena(self, lav):
        """Whether the next budget can still use this table (before seeing the result).  Single
        chain: always, unless the node is split (decided later, on the result)."""
        if self.catena_unica() and lav.tabella:
            return True
        if not lav.tabella or lav.budget >= lav.tabella:
            return False
        prossimo = min(lav.tabella, lav.budget * self.cfg.crescita) if lav.budget >= self.cfg.budget_max else \
            min(self.cfg.budget_max, lav.budget * self.cfg.crescita)
        return prossimo <= lav.tabella

    def archivi_eredita(self, sha_lista):
        """sha256 of the archives named by the list file eredita/<sha>.txt ([] if absent)."""
        cache = self.__dict__.setdefault("_cache_eredita", {})
        if sha_lista not in cache:
            out = []
            try:
                with open(self.p("eredita", sha_lista + ".txt"), "rb") as f:
                    righe = f.read().decode("ascii").splitlines()
                for r in righe:
                    t = r.split()
                    if len(t) == 2 and t[0] == "archivio" and durevole.sha_valida(t[1]):
                        out.append(t[1])
            except (OSError, UnicodeDecodeError):
                return []
            cache[sha_lista] = out
        return cache[sha_lista]

    def raccogli_archivio(self, id_, d, esito):
        """CONFIG eredita si: the file archivio.bin of a finished job folder.  Of an unsolved
        job it becomes archivi/<sha>.bin (durable) and an ARCHIVIO line names it, before the
        ESITO line; of any other job it is of no use.  It never stays in the folder (packs).
        Idempotent: a restart finds the file moved and the line written."""
        f = os.path.join(d, "archivio.bin")
        if not os.path.exists(f):
            return
        if esito == "IGNOTO" and id_ not in self.st.archivi:
            sha = durevole.sha256_file(f)
            os.makedirs(self.p("archivi"), exist_ok=True)
            dest = self.p("archivi", sha + ".bin")
            if not os.path.exists(dest):
                durevole.copia_durevole(f, dest)
            self.scrivi([("ARCHIVIO", [id_, sha])])
        os.unlink(f)

    def modo_avvio(self, id_, lav):
        """Extra arguments of Esecutore.avvia (sessions: GestoreContinuo)."""
        return {}

    def cartella_tmp(self, id_):
        return self.p("lavori", "%s.g%d.tmp" % (id_, self.reg.g))

    def lancia(self, id_, lav=None):
        anticipo = lav is not None
        lav = lav or self.st.lavori[id_]
        tmp = self.cartella_tmp(id_)
        shutil.rmtree(tmp, ignore_errors=True)
        os.mkdir(tmp)
        argv = self.argv_lavoro(lav, tmp)
        rich = ("RICHIESTA-LAVORO 1\nid %s\nnodo %s\nobiettivo %s\nmodo %s\nbudget %d\ntentativo %d\n"
                "generazione %d\nargv %s\n" % (id_, lav.nodo, self.cfg.obiettivo, lav.modo, lav.budget,
                                               lav.tentativo, self.reg.g, " ".join(argv)))
        durevole.scrivi_durevole(os.path.join(tmp, "richiesta.txt"), rich)
        from . import contabilita
        if contabilita.attiva():
            traccia.evento('avvio_contabilita', id_[:16], lav.nodo, lav.modo, lav.budget, lav.tentativo)
        h = self.esec.avvia(argv, tmp, self.cartella, **self.modo_avvio(id_, lav))
        if anticipo:
            self.anticipati[id_] = h
            traccia.evento("lancio", id_[:16], lav.nodo, lav.modo, lav.budget, lav.tentativo, len(self.attivi),
                           "anticipo")
            return
        self.attivi[id_] = h
        traccia.evento("lancio", id_[:16], lav.nodo, lav.modo, lav.budget, lav.tentativo, len(self.attivi))
        print("lavoro %s %s %s budget %d tentativo %d" % (id_[:12], lav.nodo, lav.modo, lav.budget,
                                                          lav.tentativo), flush=True)
        prove.punto("lavoro")

    def chiudi_cartella(self, id_, fine):
        """After the worker's end: exit code into the folder, folder renamed to lavori/<id>."""
        tmp = self.cartella_tmp(id_)
        durevole.scrivi_durevole(os.path.join(tmp, "codice"), "%d\n" % fine.codice)
        dest = self.p("lavori", id_)
        try:
            durevole.controlla()
            if os.path.exists(dest):
                # never delete in place: move the old folder aside under a name of
                # this process only, then remove it (an excluded manager may be
                # renaming its own copy of the same job at the same moment)
                vecchia = durevole.nome_temporaneo(dest)
                os.rename(dest, vecchia)
                shutil.rmtree(vecchia, ignore_errors=True)
            os.rename(tmp, dest)
            durevole.fsync_cartella(self.p("lavori"))
        except OSError:
            durevole.controlla()
            raise

        from . import contabilita
        contabilita.completa(self, id_, fine)

    def file_certificato_lavoro(self, d):
        try:
            for r in open(os.path.join(d, "esito.txt"), "rb").read().decode("ascii").splitlines():
                t = r.split()
                if t and t[0] == "certificato" and len(t) >= 2:
                    f = os.path.join(d, t[1])
                    return f if os.path.exists(f) else None
        except (OSError, UnicodeDecodeError):
            pass
        return None

    def leggi_esito(self, d, lav):
        """Validate a finished job folder; returns (esito, cert path|None, cert sha|None, esito sha)."""
        try:
            codice = int(open(os.path.join(d, "codice")).read().strip())
            dati = open(os.path.join(d, "esito.txt"), "rb").read()
            testo = dati.decode("ascii")
        except (OSError, ValueError, UnicodeDecodeError) as e:
            raise EsitoNonValido("file mancanti o illeggibili: %s" % e)
        esha = hashlib.sha256(dati).hexdigest()
        if codice == 2:
            raise EsitoNonValido("errore d'uso del lavoratore (codice 2)")
        if codice == 3:
            raise EsitoNonValido("errore interno o autoverifica fallita (codice 3)")
        corpo, _, ultima = testo.rstrip("\n").rpartition("\n")
        corpo += "\n"
        if not testo.endswith("\n") or ultima != "impronta %s" % sha256_testo(corpo):
            raise EsitoNonValido("esito.txt troncato o alterato")
        righe = corpo.splitlines()
        if not righe or righe[0] != "ESITO-RISOLUTORE 1":
            raise EsitoNonValido("esito.txt: intestazione")
        kv = {}
        for r in righe[1:]:
            k, _, v = r.partition(" ")
            if k in kv:
                raise EsitoNonValido("esito.txt: chiave ripetuta %s" % k)
            kv[k] = v
        if kv.get("radice") != lav.nodo or kv.get("obiettivo") != self.cfg.obiettivo or kv.get("modo") != lav.modo:
            raise EsitoNonValido("esito.txt: radice, obiettivo o modo diversi dalla richiesta")
        esito = kv.get("esito")
        if esito not in ESITI:
            raise EsitoNonValido("esito.txt: esito sconosciuto %r" % esito)
        certo = esito in ("NON_PERDE", "PERDE")
        if codice != (0 if certo else 4):
            raise EsitoNonValido("codice d'uscita %d incoerente con l'esito %s" % (codice, esito))
        if not certo:
            if "certificato" in kv:
                raise EsitoNonValido("certificato con esito %s" % esito)
            return esito, None, None, esha
        t = kv.get("certificato", "").split()
        if len(t) < 3 or t[1] != "sha256" or "/" in t[0] or t[0] in (".", ".."):
            raise EsitoNonValido("esito.txt: riga certificato")
        f = os.path.join(d, t[0])
        if not os.path.exists(f):
            raise EsitoNonValido("certificato mancante")
        sha = durevole.impronta_certificato(f)
        if sha != t[2]:
            raise EsitoNonValido("impronta del certificato diversa da esito.txt (file troncato o alterato)")
        return esito, f, sha, esha

    def registra(self, id_):
        """ESITO of a job whose folder lavori/<id> is complete, then collection."""
        lav = self.st.lavori[id_]
        d = self.p("lavori", id_)
        try:
            esito, f, sha, esha = self.leggi_esito(d, lav)
        except EsitoNonValido as e:
            self.allarme("esito_non_valido", id_, str(e))
            esha = None
            try:
                esha = durevole.sha256_file(os.path.join(d, "esito.txt"))
            except OSError:
                pass
            esito, f, sha = "ERRORE", None, None
        if sha is not None:
            dest = os.path.join(self.p("certificati"), sha + os.path.splitext(f)[1])
            if not (os.path.exists(dest) and durevole.impronta_certificato(dest) == sha):
                durevole.copia_durevole(f, dest, punto="certificato")
            self.esclusi.discard(sha)  # a lost certificate regenerated with the same content (M2)
            self.integri.add(sha)
        if self.cfg.eredita == "si":
            self.raccogli_archivio(id_, d, esito)
        prove.punto("esito")
        self.scrivi([("ESITO", [id_, esito, sha or "-", esha or "-"])])
        print("esito %s %s %s" % (id_[:12], lav.nodo, esito), flush=True)
        self.raccogli(id_)

    def raccogli(self, id_):
        """11.3 step 3 (idempotent): verify the main and the children certificates, write the facts."""
        lav = self.st.lavori[id_]
        esito, sha, _ = self.st.esiti[id_]
        if sha is not None and esito in ("NON_PERDE", "PERDE"):
            self.verifica_e_fatto(lav.nodo, esito, sha)
        d = self.p("lavori", id_)
        try:
            testo = open(os.path.join(d, "figli.txt"), "rb").read().decode("ascii")
        except (OSError, UnicodeDecodeError):
            return
        for r in testo.splitlines():
            t = r.split()
            if len(t) < 2 or t[0] != "nodo" or len(t) % 2 != 0:
                continue
            kv = dict(zip(t[2::2], t[3::2]))
            tipo = {"DIMOSTRATO": "NON_PERDE", "CONFUTATO": "PERDE"}.get(kv.get("stato"))
            csha = kv.get("certificato", "-")
            if tipo is None or not durevole.sha_valida(csha):
                continue
            if self.modo_figli == "grafo" and t[1] not in self.G.nodi:
                # not needed now: kept in its job folder, checked if the node enters G
                noti = self.figli_noti.setdefault(t[1], [])
                if (tipo, csha, id_) not in noti:
                    noti.append((tipo, csha, id_))
                continue
            self.raccogli_figlio(id_, t[1], tipo, csha)

    def figli_entrati(self, nodi):
        """Child certificates of nodes that have just entered G (modo_figli "grafo")."""
        for n in nodi:
            for tipo, csha, id_ in self.figli_noti.pop(n, []):
                self.raccogli_figlio(id_, n, tipo, csha)

    def raccogli_figlio(self, id_, nodo, tipo, csha):
        """A child certificate (6.9) of job id_ for `nodo`: copied to certificati/, checked, fact."""
        if not self.copia_figlio(id_, csha):
            return
        self.verifica_e_fatto(nodo, tipo, csha, genere="figlio")

    def copia_figlio(self, id_, csha):
        """Child certificate csha of job id_ into certificati/ (from the job folder or its
        pack); False (with an alarm) if no intact copy exists."""
        if not durevole.sha_valida(csha):
            self.allarme("certificato_figlio_mancante_o_alterato", id_, csha)
            return False
        d = self.p("lavori", id_)
        if csha not in self.st.verifiche and self.cert_path(csha) is None:
            src = None
            for est in (".txt", ".bin"):
                s = os.path.join(d, "figli", csha + est)
                if os.path.exists(s):
                    src = s
            if src is None and self.pacchi is not None and self.pacchi.contiene(id_):
                dati = self.pacchi.leggi(id_) or {}
                for est in (".txt", ".bin"):
                    b = dati.get("figli/%s%s" % (csha, est))
                    if b is not None:
                        dest = self.p("certificati", csha + est)
                        durevole.scrivi_durevole(dest, b, punto="certificato")
                        if durevole.impronta_certificato(dest) == csha:
                            self.integri.add(csha)
                            return True
                        os.unlink(dest)
            if src is None or durevole.impronta_certificato(src) != csha:
                self.allarme("certificato_figlio_mancante_o_alterato", id_, csha)
                return False
            durevole.copia_durevole(src, self.p("certificati", csha + os.path.splitext(src)[1]),
                                    punto="certificato")
            self.integri.add(csha)
        elif csha in self.esclusi:
            for est in (".txt", ".bin"):
                s = os.path.join(d, "figli", csha + est)
                if os.path.exists(s) and durevole.impronta_certificato(s) == csha:
                    durevole.copia_durevole(s, self.p("certificati", csha + est), punto="certificato")
                    self.esclusi.discard(csha)
                    break
        return True

    def concludi(self, id_, fine):
        """End of a worker process (killed / finished)."""
        if fine.codice is None:
            shutil.rmtree(self.cartella_tmp(id_), ignore_errors=True)
            n = self.st.interruzioni.get(id_, 0) + 1
            self.allarme("lavoro_interrotto", id_, fine.segnale, str(n))
            if n < self.cfg.max_interruzioni:
                return True  # run it again
            self.scrivi([("ESITO", [id_, "ERRORE", "-", "-"])])
            return False
        self.chiudi_cartella(id_, fine)
        self.registra(id_)
        return False

    def occupati(self):
        return len(self.attivi) + len(self.in_verifica) + len(self.anticipati)

    # Copy-on-write margin of the reporter (docs/worklog/SINGLE_CHAIN.md): a suspendable job that reports
    # in full forks a reporter, which modifies a private copy of the search (final closure,
    # extraction).  Fraction of the table counted twice; 1.0 = the whole table (the worst case).
    COPIA_RELATORE = 1.0

    def memoria_lavoro(self, budget, tabella=None, pieno=False, copia=False):
        """Estimated peak memory (GB) of a worker with this budget: the model of
        docs/worklog/WORKER_PER_JOB_COST.md section 6, M(B) = T(B) + R(B).  T is the table:
        with --mib-tabella-max M, 24 bytes per expansion in multiples of 16 MiB (at least
        16, at most M) of the table budget (`tabella`, --espansioni-tabella, else the
        budget); with --mib-tabella M, M.  R (archive, final closure, rest):
        0.35 GB up to 10^6, 1.4 at 10^7, 2.5 at 10^8 (log-linear in between), at most
        2.2 * mib_archivio."""
        tb = tabella or budget
        o = self.cfg.opzioni_lavoratore

        def opz(k, d=None):
            return int(o[o.index(k) + 1]) if k in o and o.index(k) + 1 < len(o) else d
        mx, mt, ma = opz("--mib-tabella-max"), opz("--mib-tabella"), opz("--mib-archivio", 1024)
        n_cresce = self.cfg.tabella_crescente()
        if n_cresce:
            # docs/worklog/GROWING_TABLE.md: the table starts at the 24-byte rule on N (multiples
            # of 16 MiB) and doubles at N, 2N, 4N... expansions (before the next expansion),
            # up to the largest size of that sequence within the cap; a full report goes on
            # for the extraction (B + E expansions).  The table budget (`tabella`) plays no role.
            tetto = mx if mx is not None else (mt if mt is not None else 1024)
            mib = max(16, -(-24 * n_cresce // (16 << 20)) * 16)
            fine = budget + ((opz("--max-espansioni-estrazione") or max(10000, budget // 10)) if pieno else 0)
            soglia = n_cresce
            while soglia < fine and mib * 2 <= tetto:
                mib, soglia = mib * 2, soglia * 2
            t = min(mib, tetto) / 1024.0
            if copia:
                t *= 1.0 + self.COPIA_RELATORE
        elif mx is not None:
            t = min(mx, max(16, -(-24 * tb // (16 << 20)) * 16)) / 1024.0
        else:
            t = (mt if mt is not None else 1024) / 1024.0
        import math
        x = math.log10(max(budget, 1))
        r = 0.35 if x <= 6 else (0.35 + 1.05 * (x - 6) if x <= 7 else 1.4 + 1.1 * min(1.0, x - 7))
        return t + min(r, 2.2 * ma / 1024.0)

    def memoria_tentativo(self, lav, budget=None):
        """memoria_lavoro of job lav (or of the attempt of its chain with `budget`): with a
        growing table the size follows the expansions, and a suspendable job that reports in
        full is charged the copy-on-write of its reporter."""
        from types import SimpleNamespace
        b = lav.budget if budget is None else budget
        if not self.cfg.tabella_crescente():
            return self.memoria_lavoro(b, lav.tabella)
        come = SimpleNamespace(budget=b, tabella=lav.tabella)
        pieno = self.resoconto_pieno(come)
        sessioni = getattr(self, "sessioni_attive", lambda: False)()
        # the reporter's copy is charged to the attempt itself (when it is admitted), not to
        # the reservation of a later attempt of its chain
        riserva = self.memoria_lavoro(b, lav.tabella, pieno=pieno,
                                     copia=b == lav.budget and pieno and sessioni and self.continua_nella_catena(come))
        # A later chain budget must never hide the reporter of the current attempt.
        return max(riserva, self.memoria_tentativo(lav)) if b != lav.budget else riserva

    def memoria_libera_per(self, id_):
        """esegui --memoria-gb G: a job starts only if the estimated memory of the jobs in
        flight, of the checks in flight (0.4 GB each) and of the new job stays under G
        (always when nothing else runs).  Only when jobs start, never which jobs: the log,
        the facts and the root certificate do not change."""
        if not self.memoria_gb or not self.attivi:
            return True
        uso = sum(self.memoria_tentativo(self.st.lavori[i]) for i in self.attivi if i in self.st.lavori)
        uso += 0.4 * len(self.in_verifica)
        m = self.misura.gb()
        if m is not None:
            uso = max(uso, m)   # the model is an estimate; the cgroup is what kills the job
        lav = self.st.lavori[id_]
        return uso + self.memoria_tentativo(lav) <= self.memoria_gb

    def esegui_onda(self, ids):
        """Run the jobs `ids` and every queued check; return when all have ended."""
        coda = list(ids)
        traccia.evento("onda", self.st.onde, len(coda))
        # jobs launched in advance: adopted if planned now, otherwise stopped
        for id_ in sorted(self.anticipati):
            if id_ in coda:
                coda.remove(id_)
                self.attivi[id_] = self.anticipati.pop(id_)
                traccia.evento("adozione", id_[:16])
            elif coda:
                self.esec.annulla(self.anticipati.pop(id_))
                shutil.rmtree(self.cartella_tmp(id_), ignore_errors=True)
                traccia.evento("fine", id_[:16], 0, 0, 0, 0, None, "anticipo_inutile", len(self.attivi))
        try:
            while coda or self.attivi or self.da_verificare or self.in_verifica:
                while self.da_verificare and self.occupati() < self.processi:
                    self.lancia_verifica(self.da_verificare.pop(0))
                while coda and self.occupati() < self.processi and self.memoria_libera_per(coda[0]):
                    self.lancia(coda.pop(0))
                if not coda and self.anticipa_attivo and self.occupati() < self.processi:
                    self.anticipa(self.processi - self.occupati())
                self.esec.attendi(0.02)
                for sha in sorted(self.in_verifica):
                    self.controlla_verifica(sha)
                self.controlla_anticipati()
                for id_ in sorted(self.attivi):
                    fine = self.esec.controlla(self.attivi[id_])
                    if fine is None:
                        continue
                    del self.attivi[id_]
                    ru = fine.ru
                    traccia.evento("fine", id_[:16], "%.4f" % (fine.wall or 0), "%.4f" % (ru.ru_utime if ru else 0),
                                   "%.4f" % (ru.ru_stime if ru else 0), ru.ru_maxrss if ru else 0,
                                   fine.codice, fine.segnale, len(self.attivi))
                    if self.concludi(id_, fine):
                        coda.append(id_)
        except BaseException:
            self.ferma_anticipati()
            raise
        finally:
            self.ferma_lavori()
            self.ferma_verifiche()

    def ferma_lavori(self):
        for id_, h in list(self.attivi.items()):
            self.esec.annulla(h)
            del self.attivi[id_]

    def anticipa(self, n):
        """Launch at most n next attempts of nodes whose last job ended IGNOTO (anticipa "si")."""
        fatti = {k for k, _, _ in self.st.fatti}
        for id_ in self.st.ordine_lavori:
            if n <= 0:
                return
            lav = self.st.lavori[id_]
            if self.st.esiti.get(id_, ("?",))[0] != "IGNOTO" or lav.tentativo >= self.cfg.tentativi:
                continue
            if lav.nodo in fatti or self.st.lavori_di(lav.nodo, lav.modo)[-1] is not lav:
                continue
            t = lav.tentativo + 1
            b = budget_tentativo(self.cfg.budget, t)
            nid = id_lavoro(lav.nodo, self.cfg.obiettivo, lav.modo, b, t)
            if nid in self.st.lavori or nid in self.anticipati or os.path.isdir(self.p("lavori", nid)):
                continue
            self.lancia(nid, Lavoro(nid, lav.nodo, lav.modo, b, t, self.st.onde))
            n -= 1

    def controlla_anticipati(self):
        for id_ in sorted(self.anticipati):
            fine = self.esec.controlla(self.anticipati[id_])
            if fine is None:
                continue
            del self.anticipati[id_]
            ru = fine.ru
            traccia.evento("fine", id_[:16], "%.4f" % (fine.wall or 0), "%.4f" % (ru.ru_utime if ru else 0),
                           "%.4f" % (ru.ru_stime if ru else 0), ru.ru_maxrss if ru else 0,
                           fine.codice, fine.segnale, len(self.attivi), "anticipo")
            if fine.codice is None:
                shutil.rmtree(self.cartella_tmp(id_), ignore_errors=True)
            else:
                # a complete folder without LAVORO: an earlier result if a wave plans this id (M4)
                self.chiudi_cartella(id_, fine)

    def ferma_anticipati(self):
        for id_, h in list(self.anticipati.items()):
            self.esec.annulla(h)
            shutil.rmtree(self.cartella_tmp(id_), ignore_errors=True)
            del self.anticipati[id_]

    # ------------------------------------------------------------ planning (11.3 step 6)

    def situazione(self, nodo, modo):
        """('lavoro', modo, t) | ('dividi',) | ('indizio',) | ('bloccato',)."""
        tutti = [l for m in ("indizi", "certo") for l in self.st.lavori_di(nodo, m)]
        if any(self.st.fallito(l.id) for l in tutti):
            return ("bloccato",)
        lav = self.st.lavori_di(nodo, modo)
        if not lav:
            return ("lavoro", modo, 1)
        ultimo = lav[-1]
        e = self.st.esiti.get(ultimo.id, ("?",))[0]
        if e == "IGNOTO":
            if ultimo.tentativo < self.cfg.tentativi:
                return ("lavoro", modo, ultimo.tentativo + 1)
            return ("dividi",)
        if e == "PERDE_INDIZIO":
            return ("indizio",)
        # NON_PERDE / PERDE without a usable fact (certificate lost, M2): run it again
        return ("lavoro", modo, ultimo.tentativo + 1)

    def pianifica(self, st, np_, pe):
        self.esito_senza_prova = None
        rel = self.G.rilevanti(st, np_, pe)
        base = self.cfg.modo
        sit = {}
        indizi = []
        for n in rel:
            if self.G.nodi[n].term == INDIZIO and not self.st.lavori_di(n, "certo"):
                s = ("indizio",)
            else:
                s = self.situazione(n, base)
                if s == ("indizio",) and self.st.lavori_di(n, "certo"):
                    s = self.situazione(n, "certo")
            if s == ("indizio",):
                indizi.append(n)
            sit[n] = s
        # Hints only guide: a hint node is worked on (mode `certo`) only when the
        # root cannot be closed NON_PERDE even if every other workable open node
        # turned out good (11.3 step 6, clarification C9).
        lavorabili = [n for n, s in sit.items() if s[0] in ("lavoro", "dividi")]
        if self.G.radice not in self.G.punto_fisso_np(st, lavorabili):
            if self.cfg.perdite == "indizio":
                # docs/worklog/ENGINE_DIAGNOSIS.md: the root can no longer be proved NON_PERDE; the run
                # ends instead of certifying the loss (PERDE_INDIZIO when the hints refute
                # the root, IGNOTO when blocked nodes stand in the way)
                cattivi = self.G.punto_fisso_indizi(st, pe, indizi)
                self.esito_senza_prova = "PERDE_INDIZIO" if self.G.radice in cattivi else "IGNOTO"
                return [], sit
            for n in indizi:
                sit[n] = self.situazione(n, "certo")
        righe, nuovi = [], 0
        for n in rel:
            s = sit[n]
            if s[0] == "lavoro":
                _, m, t = s
                b = budget_tentativo(self.cfg.budget, t)
                righe.append(("LAVORO", [id_lavoro(n, self.cfg.obiettivo, m, b, t), n, m, str(b), str(t)]))
            elif s[0] == "dividi":
                figli = self.ist.successori(n)
                nn = len([c for c in set(figli) if c not in self.G.nodi])
                if len(self.G) + nuovi + nn > self.cfg.max_nodi:
                    sit[n] = ("esaurito",)
                    continue
                nuovi += nn
                righe.extend(("NODO", [c, n]) for c in figli)
        return righe, sit

    # ------------------------------------------------------------ root (11.3 steps 4-5, M7)

    def intestazione(self):
        return {"istanza": "astratta" if self.cfg.istanza == "astratta" else "dama",
                "regole": self.cfg.regole, "database_foglia": self.cfg.database_dichiarato()}

    def chiudi_radice(self, fatti, st, np_, pe):
        r = self.G.radice
        if r in fatti:
            tipo = "NON_PERDE" if "NON_PERDE" in fatti[r] else "PERDE"
            return tipo, fatti[r][tipo]
        tipo = "NON_PERDE" if r in np_ else ("PERDE" if r in pe else None)
        if tipo is None:
            return None, None
        testo, _ = self.G.componi(tipo, st, np_, pe, fatti, self.intestazione())
        sha = sha256_testo(testo)
        self.reg.controlla_generazione()
        for d in ("composizione", "certificati"):
            dest = self.p(d, sha + ".txt")
            if not (os.path.exists(dest) and durevole.impronta_certificato(dest) == sha):
                durevole.scrivi_durevole(dest, testo, punto="certificato")
        # written from facts that are all present now (M2 exclusions do not carry over)
        self.esclusi.discard(sha)
        self.integri.add(sha)
        prove.punto("composizione")
        if sha not in self.st.verifiche:
            if not self.verifica(tipo, r, sha, pacchetto=True, genere="composizione"):
                raise Fermata(ESCE_ALLARME, "certificato di composizione %s rifiutato dal verificatore" % sha)
        elif self.st.verifiche[sha][0] != "VALIDO":
            raise Fermata(ESCE_ALLARME, "certificato di composizione %s rifiutato dal verificatore" % sha)
        if sha not in self.st.composizioni:
            self.scrivi([("COMPOSIZIONE", [sha, r])])
        if (r, tipo, sha) not in self.st.fatti:
            prove.punto("verifica")
            self.scrivi([("FATTO", [r, tipo, sha])])
        return tipo, sha

    # ------------------------------------------------------------ main loop

    def esegui(self):
        with traccia.fase("avvio"):
            self.avvia()
        traccia.evento("inizio", "%.3f" % time.time(), os.getpid(), self.g, self.processi, type(self.esec).__name__)
        with traccia.fase("onda_iniziale"):
            if not self.st.nodi:
                self.onda_iniziale()
        with traccia.fase("costruisci_superiore"):
            self.costruisci_superiore()
        # 11.4: verify certificates with ESITO but without VERIFICA (idempotent collection)
        with traccia.fase("raccolta_iniziale"):
            for id_ in self.st.ordine_lavori:
                if id_ in self.st.esiti:
                    self.raccogli(id_)
        while True:
            # jobs with LAVORO and no ESITO: a folder already in place is an
            # earlier result (M4); the others are (re)run.
            pendenti = []
            for id_ in self.st.ordine_lavori:
                if id_ in self.st.esiti:
                    continue
                if os.path.isdir(self.p("lavori", id_)):
                    self.registra(id_)
                else:
                    pendenti.append(id_)
            if pendenti or self.da_verificare or self.in_verifica:
                self.esegui_onda(pendenti)
                continue
            with traccia.fase("valuta", len(self.G)):
                fatti = self.fatti_validi()
                self.controlla_conflitti(fatti)
                st = self.G.stati(fatti)
                np_ = self.G.punto_fisso_np(st)
                pe = self.G.punto_fisso_pe(st)
            with traccia.fase("chiudi_radice"):
                tipo, sha = self.chiudi_radice(fatti, st, np_, pe)
            if tipo is not None:
                self.fine_risolta(tipo, sha, st)
                self.forse_istantanea(forza=True)
                return ESCE_RISOLTO
            with traccia.fase("pianifica"):
                righe, sit = self.pianifica(st, np_, pe)
            if not righe:
                self.rapporto(self.esito_senza_prova or "IGNOTO", None, st, sit)
                self.forse_istantanea(forza=True)
                return ESCE_IGNOTO
            self.forse_istantanea()
            for v in self.reg.gruppo_onda(self.st.onde + 1, righe):
                self.st.applica(v)
            archi = [c for t, c in righe if t == "NODO"]
            nuovi = list(dict.fromkeys(f for f, _ in archi if f not in self.G.nodi))
            with traccia.fase("classifica", len(nuovi)):
                cl = self.ist.classifica(nuovi)
            with traccia.fase("espandi_superiore"):
                for f in nuovi:
                    self.G.aggiungi(f, None, cl[f])
                for gen in dict.fromkeys(gen for _, gen in archi):
                    self.G.segna_interno(gen)
            self.figli_entrati(nuovi)

    # ------------------------------------------------------------ report

    def rapporto(self, esito, sha, st, sit, spese=None):
        r = ["RAPPORTO-GESTORE 1", "radice %s" % self.cfg.radice, "obiettivo %s" % self.cfg.obiettivo,
             "esito %s" % esito]
        if sha:
            f = self.cert_path(sha)
            r.append("certificato %s" % os.path.relpath(f, self.cartella))
            # DESIGN 8 quater: leaves of the proof with 9 and 10 pieces (trusted database labels)
            r.append(foglie.riga_rapporto(foglie.conta(foglie.chiusura(sha, self.cert_path))))
        r += riepilogo(self.cartella, self.st, self.cfg, self.pacchi,
                       spese if spese is not None else self.espansioni_spese())
        if sit is not None:
            for n in sorted(sit):
                s = sit[n]
                ultimo = None
                for m in ("indizi", "certo"):
                    for l in self.st.lavori_di(n, m):
                        ultimo = (m, l.tentativo, self.st.esiti.get(l.id, ("?",))[0])
                r.append("aperto %s situazione %s ultimo %s" % (
                    n, s[0], "-" if ultimo is None else "%s/%d/%s" % ultimo))
        testo = "\n".join(r) + "\n"
        self.reg.controlla_generazione()
        durevole.scrivi_durevole(self.p("rapporto.txt"), testo)
        print(testo, end="", flush=True)

    def fine_risolta(self, tipo, sha, st):
        """Root solved: optional final pruning, then the report."""
        spese = self.espansioni_spese() if self.compatta_alla_fine else None
        if self.compatta_alla_fine:
            with traccia.fase("compatta"):
                self.compatta(sha)
        self.rapporto(tipo, sha, st, None, spese)

    def espansioni_spese(self):
        return sum(espansioni_lavoro(self.cartella, i, self.pacchi) for i in self.st.esiti)

    # ------------------------------------------------------------ pruning (disk)

    def compatta(self, sha_radice):
        with conserva(self.cartella, elimina=True) as libero:
            return self._compatta(sha_radice) if libero else 0

    def _compatta(self, sha_radice):
        """Keep only what the proof of the root cites (DESIGN 4.7): the closure of the
        root certificate.  Every other certificate the log cites gets a POTATURA line
        (written and fsynced BEFORE any file is removed: a crash in between only leaves
        extra files, and M2 ignores pruned certificates); then the files, the packs and
        the lemma files are removed.  Idempotent."""
        tenere = set()
        for p in foglie.chiusura(sha_radice, self.cert_path):
            tenere.add(os.path.splitext(os.path.basename(p))[0])
        if sha_radice not in tenere:
            return 0
        presenti = set()
        for nome in os.listdir(self.p("certificati")):
            if not nome.endswith(".tmp"):
                presenti.add(os.path.splitext(nome)[0])
        da_potare = sorted((set(self.certificati_citati()) | presenti) - tenere - self.st.potati)
        nuovi = da_potare
        for i in range(0, len(nuovi), 1000):
            self.scrivi([("POTATURA", [s]) for s in nuovi[i:i + 1000]])
        prove.punto("potatura")
        tolti = 0
        for nome in os.listdir(self.p("composizione")):
            presenti.add(os.path.splitext(nome)[0])
        for s in sorted(presenti - tenere):
            for d in ("certificati", "composizione"):
                for est in (".txt", ".bin"):
                    f = self.p(d, s + est)
                    if os.path.exists(f):
                        durevole.controlla()
                        os.unlink(f)
                        tolti += 1
        for d in ("pacchi", "lemmi", "archivi", "eredita"):
            if os.path.isdir(self.p(d)):
                if d == "pacchi" and self.pacchi is not None:
                    self.pacchi.chiudi()
                    self.pacchi = None
                for nome in os.listdir(self.p(d)):
                    durevole.controlla()
                    os.unlink(self.p(d, nome))
                    tolti += 1
        for nome in os.listdir(self.p("lavori")):
            if not nome.endswith(".tmp") and self.st.esiti.get(nome) is not None:
                durevole.controlla()
                shutil.rmtree(self.p("lavori", nome), ignore_errors=True)
                tolti += 1
        for d in ("certificati", "composizione", "lavori"):
            durevole.fsync_cartella(self.p(d))
        traccia.evento("compatta", len(nuovi), tolti)
        return tolti

    def extra_istantanea(self):
        """More caches for the snapshot (the pn manager adds the parsed figli.txt)."""
        return {}

    def solo_compatta(self):
        """`dama_gestore compatta`: lock, replay, M2, then prune to the root's closure."""
        self.avvia()
        r = self.fatti_validi().get(self.cfg.radice)
        if not r:
            raise Fermata(ESCE_USO, "la radice non è risolta: niente da compattare")
        tipo = "NON_PERDE" if "NON_PERDE" in r else "PERDE"
        n = self.compatta(r[tipo])
        print("compattata %s: %d file tolti, restano %d certificati" % (
            self.cartella, n, len([f for f in os.listdir(self.p("certificati")) if not f.endswith(".tmp")])))
        return 0

    # ------------------------------------------------------------ snapshots (restart cost)

    def forse_istantanea(self, forza=False):
        """Every `istantanea_ogni` log lines: a snapshot of the replayed state, a new
        log segment, then the compaction of what two snapshots cover (istantanea.py)."""
        if not self.istantanea_ogni or self.reg is None:
            return
        nuove = self.reg.seq - 1 - self.ultima_istantanea
        soglia = self.istantanea_ogni
        if forza:
            # at the end: if no snapshot was loaded, or the log grew since the last one
            soglia = min(soglia, 100) if "stato" in self.extra else 0
        if nuove < soglia:
            return
        seq = self.reg.seq - 1
        with traccia.fase("istantanea"):
            classi = {}
            G = getattr(self, "G", None)
            if G is not None:
                classi = {n: str(v.classe) for n, v in G.nodi.items()}
            firme, rif = {}, {}
            for sha in self.integri:
                f = self.cert_path(sha)
                if f is not None:
                    try:
                        s = os.stat(f)
                        firme[sha] = [s.st_size, s.st_mtime_ns, s.st_ctime_ns]
                    except OSError:
                        continue
                    r = self.riferimenti(sha)
                    if r:
                        rif[sha] = r
            self.reg.controlla_generazione()
            dati = {"stato": self.st.a_dati(), "classi": classi, "firme": firme, "riferimenti": rif}
            dati.update(self.extra_istantanea())
            istantanea.scrivi(self.cartella, seq, self.reg.g, dati)
            self.ultima_istantanea = seq
            self.reg.ruota()
            istantanea.compatta(self.cartella, self.reg.controlla_generazione)

    def chiudi(self):
        self.ferma_lavori()
        self.ferma_verifiche()
        self.ferma_anticipati()
        if self.esec is not None:
            self.esec.chiudi()
        if self.ist is not None:
            self.ist.chiudi()
        if self.reg is not None:
            self.reg.chiudi()


# ====================================================================== summary / stato

def espansioni_lavoro(cartella, id_, pac=None):
    try:
        p = os.path.join(cartella, "lavori", id_, "statistiche.txt")
        if os.path.exists(p):
            testo = open(p).read()
        elif pac is not None and pac.contiene(id_):
            testo = (pac.leggi(id_) or {}).get("statistiche.txt", b"").decode("ascii", "replace")
        else:
            return 0
        for r in testo.splitlines():
            t = r.split()
            if len(t) == 2 and t[0] == "espansioni":
                return int(t[1])
    except (OSError, ValueError):
        pass
    return 0


def riepilogo(cartella, st, cfg, pac=None, spese=None):
    interni = {g for _, g in st.nodi if g is not None}
    nodi = {n for n, _ in st.nodi}
    per_esito = {}
    for id_ in st.ordine_lavori:
        e = st.esiti.get(id_, ("in_coda",))[0]
        per_esito[e] = per_esito.get(e, 0) + 1
    fatti_np = len({(n, s) for n, t, s in st.fatti if t == "NON_PERDE"})
    fatti_pe = len({(n, s) for n, t, s in st.fatti if t == "PERDE"})
    certs = [f for f in os.listdir(os.path.join(cartella, "certificati")) if not f.endswith(".tmp")]
    budget = sum(st.lavori[i].budget for i in st.esiti if i in st.lavori)
    if spese is None:
        spese = sum(espansioni_lavoro(cartella, i, pac) for i in st.esiti)
    falliti = sum(1 for i in st.esiti if st.fallito(i))
    return ["grafo nodi %d interni %d foglie %d" % (len(nodi), len(interni & nodi), len(nodi - interni)),
            "onde %d" % (st.onde + 1),
            "politica %s passi %d potati %d" % (cfg.politica, st.passi, len(st.potati)),
            "lavori %d %s" % (len(st.ordine_lavori), " ".join("%s %d" % kv for kv in sorted(per_esito.items()))),
            "lavori_falliti %d" % falliti,
            "fatti NON_PERDE %d PERDE %d" % (fatti_np, fatti_pe),
            "verifiche %d non_valide %d" % (len(st.verifiche),
                                            sum(1 for v in st.verifiche.values() if v[0] != "VALIDO")),
            "certificati %d" % len(certs),
            "espansioni budget_assegnato %d spese %d" % (budget, spese),
            "allarmi %d" % len(st.allarmi)]


def comando_stato(cartella, tutte_le_foglie=False):
    cartella = os.path.abspath(cartella)
    cfg = Config.leggi(os.path.join(cartella, "CONFIG"))
    st, _ = carica_stato(cartella)
    pac = None
    if os.path.isdir(os.path.join(cartella, "pacchi")):
        pac = pacchi.Pacchi(cartella, -1)   # read-only use (never appends)
    attivo = "no"
    fd = os.open(os.path.join(cartella, "LOCK"), os.O_RDWR)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(fd, fcntl.LOCK_UN)
    except OSError:
        attivo = "si"
    finally:
        os.close(fd)
    print("cartella %s" % cartella)
    print("radice %s obiettivo %s modo %s" % (cfg.radice, cfg.obiettivo, cfg.modo))
    print("generazione %d gestore_attivo %s" % (leggi_generazione(cartella), attivo))
    for r in riepilogo(cartella, st, cfg, pac):
        print(r)
    if cfg.politica == "pn":
        consumati = sum(1 for i in st.ordine_lavori if i in st.esiti)
        print("in_volo %d (decisi %d, con esito %d), sequenza %s finestra %d" % (
            len(st.ordine_lavori) - consumati, len(st.ordine_lavori), consumati, cfg.sequenza, cfg.finestra))

    def trova(sha):
        return durevole.trova_certificato(os.path.join(cartella, "certificati"), sha)
    radice = []
    for n, t, s in st.fatti:
        if n != cfg.radice or s in st.potati or st.verifiche.get(s, ("?",))[0] != "VALIDO":
            continue
        p = trova(s)
        if p is not None and foglie.identita(p) == (t, cfg.obiettivo, foglie.chiave(n)):
            radice.append((t, s))
    if radice:
        t, s = min(radice, key=lambda x: x[1])
        print("radice_risolta %s %s" % (t, s))
        # DESIGN 8 quater: leaves of the proof with 9 and 10 pieces (database trusted there)
        print(foglie.riga_rapporto(foglie.conta(foglie.chiusura(s, trova))))
    else:
        print("radice_risolta no")
    if tutte_le_foglie:
        # over the certificates of every current fact (no proof yet): an upper bound
        shas = sorted({s for _, _, s in st.fatti if s not in st.potati
                       and st.verifiche.get(s, ("?",))[0] == "VALIDO"})
        percorsi = set()
        for s in shas:
            percorsi.update(foglie.chiusura(s, trova))
        print("fatti_" + foglie.riga_rapporto(foglie.conta(sorted(percorsi))))
    for a in st.allarmi[-5:]:
        print("allarme %s" % a)
    try:
        print(open(os.path.join(cartella, "rapporto.txt")).read().splitlines()[3])
    except (OSError, IndexError):
        pass
    return 0


# ====================================================================== esporta

def comando_esporta(cartella, dest, con_pacchi=False):
    with conserva(cartella):
        return _comando_esporta(cartella, dest, con_pacchi)


def _comando_esporta(cartella, dest, con_pacchi=False):
    """Copy the durable part of a state folder to `dest` (another disk: /work, /beegfs),
    while a manager may be running, so that `esegui` can resume there.

    Order matters: snapshots, then the log, then certificati/: a certificate is
    always made durable before a log line cites it, so the copied certificates are a
    superset of those the copied log cites (M2 then finds them).  A log segment
    being appended may be copied with a torn tail, which replay discards.  Packs
    (planning data, spare copies) only with --pacchi; without them a resumed run is
    valid but plans with less information.  Untrusted: the copy is checked like any
    state folder when a manager starts on it (M2, replay, CRCs)."""
    cartella, dest = os.path.abspath(cartella), os.path.abspath(dest)
    if os.path.exists(os.path.join(dest, "CONFIG")):
        raise Fermata(ESCE_USO, "%s contiene già una cartella di stato" % dest)
    for d in ("registro", "certificati", "lavori", "composizione", "lemmi"):
        os.makedirs(os.path.join(dest, d), exist_ok=True)
    n = byte = 0

    def copia(rel):
        nonlocal n, byte
        s = os.path.join(cartella, rel)
        if not os.path.isfile(s) or rel.endswith(".tmp"):
            return
        with open(s, "rb") as f:
            dati = f.read()
        durevole.scrivi_durevole(os.path.join(dest, rel), dati)
        n += 1
        byte += len(dati)
    for f in ("CONFIG", "GENERAZIONE", "grafo.txt", "tabella.txt", "libro.txt", "oracolo-x.txt", "rapporto.txt"):
        copia(f)
    reg = sorted(os.listdir(os.path.join(cartella, "registro")))
    for f in [x for x in reg if x.startswith("istantanea.")] + [x for x in reg if x.startswith("registro.")]:
        copia(os.path.join("registro", f))
    for d in ("certificati", "composizione", "lemmi", "archivi", "eredita") + (("pacchi",) if con_pacchi else ()):
        if os.path.isdir(os.path.join(cartella, d)):
            os.makedirs(os.path.join(dest, d), exist_ok=True)
            for f in sorted(os.listdir(os.path.join(cartella, d))):
                copia(os.path.join(d, f))
    if con_pacchi:
        # complete job folders not packed yet (results of an earlier generation, M4)
        for nome in sorted(os.listdir(os.path.join(cartella, "lavori"))):
            s = os.path.join(cartella, "lavori", nome)
            if nome.endswith(".tmp") or not os.path.isfile(os.path.join(s, "codice")):
                continue
            for d, _, fs in os.walk(s):
                os.makedirs(os.path.join(dest, os.path.relpath(d, cartella)), exist_ok=True)
                for f in fs:
                    copia(os.path.relpath(os.path.join(d, f), cartella))
    with open(os.path.join(dest, "LOCK"), "a"):
        pass
    print("esportata %s in %s: %d file, %d byte" % (cartella, dest, n, byte))
    return 0


# ====================================================================== crea

def comando_crea(a):
    cartella = os.path.abspath(a.stato)
    if os.path.exists(os.path.join(cartella, "CONFIG")):
        raise Fermata(ESCE_USO, "%s contiene già una cartella di stato" % cartella)
    for e in (a.verificatore, a.risolutore):
        if not os.access(e, os.X_OK):
            raise Fermata(ESCE_USO, "non eseguibile: %s" % e)
    c = Config()
    c.obiettivo = a.obiettivo
    c.modo = a.modo
    c.profondita, c.budget, c.tentativi, c.processi = a.profondita, a.budget, a.tentativi, a.processi
    c.max_nodi, c.max_interruzioni, c.secondi_lavoro = a.max_nodi, a.max_interruzioni, a.secondi_lavoro
    c.opzioni_lavoratore = a.opzioni_lavoratore.split() if a.opzioni_lavoratore else []
    for o in c.opzioni_lavoratore:
        if o in OPZIONI_RISERVATE:
            raise Fermata(ESCE_USO, "opzione riservata al gestore: %s" % o)
    if c.budget < 1 or c.tentativi < 1 or c.processi < 1 or c.profondita < 0 or c.max_interruzioni < 1:
        raise Fermata(ESCE_USO, "parametri non validi")
    c.politica = a.politica
    if c.politica == "pn":
        c.sequenza = a.sequenza
        c.finestra = a.finestra if a.finestra is not None else 2 * c.processi
        c.crescita = a.crescita
        # without --budget-max the largest attempt is the minimal manager's last one: B0 * 2^(R-1)
        c.budget_max = a.budget_max if a.budget_max is not None else c.budget * (2 ** (c.tentativi - 1))
        c.lemmi = a.lemmi
        c.speculazione = a.speculazione
        if c.finestra < 1 or c.crescita < 2 or c.budget_max < c.budget:
            raise Fermata(ESCE_USO, "parametri della politica pn non validi (finestra >= 1, crescita >= 2, "
                                    "budget-max >= budget)")
        c.continuazione = a.continuazione
        c.catena = a.catena
        if c.catena < 0:
            raise Fermata(ESCE_USO, "--catena >= 0")
    elif a.continuazione == "si":
        raise Fermata(ESCE_USO, "--continuazione si richiede --politica pn")
    c.perdite = a.perdite
    c.resoconto = a.resoconto
    c.eredita = a.eredita
    if c.eredita == "si" and c.politica != "pn":
        raise Fermata(ESCE_USO, "--eredita si richiede --politica pn")
    c.dividi = a.dividi
    if c.dividi == "utile" and c.politica != "pn":
        raise Fermata(ESCE_USO, "--dividi utile richiede --politica pn")
    if c.resoconto == "leggero" and c.continuazione != "si":
        raise Fermata(ESCE_USO, "--resoconto leggero richiede --continuazione si")
    if c.perdite == "indizio" and c.modo != "indizi":
        raise Fermata(ESCE_USO, "--perdite indizio richiede --modo indizi")
    c.catena_unica = a.catena_unica
    c.ferma_anticipi = a.ferma_anticipi
    if c.ferma_anticipi == 'si' and (c.politica != 'pn' or c.continuazione != 'si'):
        raise Fermata(ESCE_USO, '--ferma-anticipi si richiede --politica pn e --continuazione si')
    try:
        c.controlla_catena_unica()
    except ErroreConfig as e:
        raise Fermata(ESCE_USO, str(e).replace("CONFIG: catena_unica si", "--catena-unica si"))
    c.consumo, c.linea = a.consumo, a.linea
    try:
        c.controlla_versione_8()
    except ErroreConfig as e:
        raise Fermata(ESCE_USO, str(e).replace("CONFIG: consumo stima", "--consumo stima")
                      .replace("CONFIG: linea dividi", "--linea dividi"))
    c.alternative_x = a.alternative_x
    if a.oracolo_x:
        from . import libro_guida
        try:
            c.oracolo_x = libro_guida.leggi(a.oracolo_x)[1]
        except (OSError, UnicodeDecodeError, libro_guida.ErroreLibro) as e:
            raise Fermata(ESCE_USO, "--oracolo-x: %s" % e)
    if a.grafo:
        c.istanza = "astratta"
    try:
        c.controlla_versione_9()
    except ErroreConfig as e:
        raise Fermata(ESCE_USO, str(e))
    if a.libro:
        from . import libro_guida
        if c.politica != "pn" or a.grafo:
            raise Fermata(ESCE_USO, "--libro richiede --politica pn e l'istanza dama")
        if not (1 <= a.libro_passo <= 100000 and 1 <= a.libro_fattore <= 10 ** 6 and 0 <= a.libro_livelli <= 8):
            raise Fermata(ESCE_USO, "--libro-passo 1..100000, --libro-fattore 1..10^6, --libro-livelli 0..8")
        try:
            _, sha = libro_guida.leggi(a.libro)
        except (OSError, UnicodeDecodeError, libro_guida.ErroreLibro) as e:
            raise Fermata(ESCE_USO, "--libro: %s" % e)
        if not (0 <= a.libro_seme <= 64 and 0 <= a.libro_semplifica <= 10000):
            raise Fermata(ESCE_USO, "--libro-seme 0..64, --libro-semplifica 0..10000")
        from .config import Libro
        c.libro = Libro(sha, a.libro_passo, a.libro_fattore, a.libro_livelli, a.libro_lavoratore, a.libro_seme,
                        a.libro_semplifica)
    vp, rp = os.path.abspath(a.verificatore), os.path.abspath(a.risolutore)
    c.verificatore = (durevole.sha256_file(vp), vp)
    c.risolutore = (durevole.sha256_file(rp), rp)
    os.makedirs(cartella, exist_ok=True)
    for d in ("registro", "certificati", "lavori", "composizione"):
        os.makedirs(os.path.join(cartella, d), exist_ok=True)
    if c.libro is not None:
        try:
            durevole.copia_durevole(a.libro, os.path.join(cartella, "libro.txt"))
            sha_copia = libro_guida.leggi(os.path.join(cartella, "libro.txt"))[1]
        except (OSError, UnicodeDecodeError, libro_guida.ErroreLibro) as e:
            raise Fermata(ESCE_USO, "--libro: %s" % e)
        if sha_copia != c.libro.sha:
            raise Fermata(ESCE_USO, "--libro: il contenuto è cambiato durante la copia")
    if c.oracolo_x is not None:
        try:
            copia = os.path.join(cartella, "oracolo-x.txt")
            durevole.copia_durevole(a.oracolo_x, copia)
            sha_copia = libro_guida.leggi(copia)[1]
        except (OSError, UnicodeDecodeError, libro_guida.ErroreLibro) as e:
            raise Fermata(ESCE_USO, "--oracolo-x: %s" % e)
        if sha_copia != c.oracolo_x:
            raise Fermata(ESCE_USO, "--oracolo-x: il contenuto è cambiato durante la copia")
    if a.grafo:
        if a.db or a.fen or a.ablazione is not None:
            raise Fermata(ESCE_USO, "--grafo esclude --fen, --db e --ablazione")
        c.istanza = "astratta"
        durevole.copia_durevole(a.grafo, os.path.join(cartella, "grafo.txt"))
        c.grafo = (durevole.sha256_file(os.path.join(cartella, "grafo.txt")), "grafo.txt")
        ist = GrafoAstratto(os.path.join(cartella, "grafo.txt"))
        c.radice = ist.canonica(a.radice)
    else:
        if not a.fen:
            raise Fermata(ESCE_USO, "serve --fen oppure --grafo e --radice")
        c.istanza = "dama"
        c.ablazione = a.ablazione
        p = subprocess.run([vp, "impronta-regole"], capture_output=True, text=True)
        if p.returncode != 0:
            raise Fermata(ESCE_USO, "dama_verify impronta-regole: %s" % p.stderr.strip())
        c.regole = p.stdout.split()[0]
        dbarg = []
        if a.db:
            tipo, dove = a.db
            if tipo == "finta":
                durevole.copia_durevole(dove, os.path.join(cartella, "tabella.txt"))
                with open(os.path.join(cartella, "tabella.txt"), "rb") as f:
                    sha = hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()
                c.database = ("finta", sha, "tabella.txt")
                dbarg = ["--db", "finta", os.path.join(cartella, "tabella.txt")]
            elif tipo == "kingsrow2":
                if not a.egdb_tool:
                    raise Fermata(ESCE_USO, "--db kingsrow2 richiede --egdb-tool (impronta del manifesto)")
                p = subprocess.run([a.egdb_tool, "manifesto", dove], capture_output=True, text=True)
                righe = [r.split() for r in p.stdout.splitlines() if r.startswith("sha256 ")]
                if p.returncode != 0 or not righe:
                    raise Fermata(ESCE_USO, "egdb_tool manifesto: %s" % p.stderr.strip())
                c.database = ("kingsrow2", righe[-1][1], os.path.abspath(dove))
                dbarg = ["--db", "kingsrow2", os.path.abspath(dove)]
            else:
                raise Fermata(ESCE_USO, "database sconosciuto: %s" % tipo)
        ist = Dama(vp, rp, dbarg, c.ablazione)
        try:
            c.radice = ist.canonica(a.fen)
        except ErroreIstanza as e:
            raise Fermata(ESCE_USO, "FEN della radice: %s" % e)
        finally:
            ist.chiudi()
    with open(os.path.join(cartella, "LOCK"), "a"):
        pass
    durevole.scrivi_durevole(os.path.join(cartella, "GENERAZIONE"), "0\n")
    durevole.scrivi_durevole(os.path.join(cartella, "CONFIG"), c.testo())
    print("creata %s radice %s obiettivo %s" % (cartella, c.radice, c.obiettivo))
    return 0


# ====================================================================== CLI

def main(argv=None):
    ap = argparse.ArgumentParser(prog="dama_gestore", description="Gestore minimo (SOLVER 11)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("crea")
    c.add_argument("stato")
    # docs/worklog/BOOK_AS_GUIDE.md: book hints, untrusted guidance (CONFIG version 5); off by default
    c.add_argument("--libro", help="pn, dama: hint file (tools/libro/libro.py suggerimenti), copied as libro.txt")
    c.add_argument("--libro-passo", type=int, default=30)
    c.add_argument("--libro-fattore", type=int, default=4)
    c.add_argument("--libro-livelli", type=int, default=3)
    c.add_argument("--libro-lavoratore", choices=("si", "no"), default="si",
                   help="si: the jobs get the same hints (--libro-suggerimenti); no: the manager only")
    c.add_argument("--libro-seme", type=int, default=0,
                   help="the initial wave goes on this many levels along book lines (0: off)")
    c.add_argument("--libro-semplifica", type=int, default=0,
                   help="at X nodes, book moves within this score of the best come first by fastest simplification")
    c.add_argument("--obiettivo", choices=("W", "B"), required=True)
    c.add_argument("--fen")
    c.add_argument("--grafo")
    c.add_argument("--radice")
    c.add_argument("--db", nargs=2, metavar=("TIPO", "PERCORSO"))
    c.add_argument("--egdb-tool")
    c.add_argument("--ablazione", type=int)
    c.add_argument("--modo", choices=("indizi", "certo"), default="indizi")
    c.add_argument("--profondita", type=int, default=2)
    c.add_argument("--budget", type=int, default=100000)
    c.add_argument("--tentativi", type=int, default=2)
    c.add_argument("--processi", type=int, default=2)
    c.add_argument("--max-nodi", type=int, default=10000)
    c.add_argument("--max-interruzioni", type=int, default=3)
    c.add_argument("--secondi-lavoro", type=int, default=0)
    c.add_argument("--opzioni-lavoratore", default="")
    c.add_argument("--verificatore", required=True)
    c.add_argument("--risolutore", required=True)
    c.add_argument("--politica", choices=("onde", "pn"), default="onde",
                   help="onde: the minimal manager (waves, split by depth); pn: proof-number selection, "
                        "continuous scheduling (docs/worklog/MANAGER_FOR_THE_PILOT.md)")
    c.add_argument("--sequenza", choices=("fissa", "libera"), default="fissa",
                   help="pn: fissa = results consumed in launch order (same jobs and root certificate whatever "
                        "P and timing); libera = consumed on arrival (same outcome, certificate may differ)")
    c.add_argument("--finestra", type=int, help="pn: decided but not yet consumed jobs at most (default 2 P)")
    c.add_argument("--crescita", type=int, default=2, help="pn: budget factor between attempts of a node")
    c.add_argument("--budget-max", type=int, help="pn: largest job budget, then split (default B0 2^(R-1))")
    c.add_argument("--lemmi", choices=("si", "no"), default="si",
                   help="pn: children certificates of earlier attempts of a node passed as lemmas")
    c.add_argument("--speculazione", choices=("si", "no"), default="no",
                   help="pn: split a node whose job is in flight when no other node is free")
    c.add_argument("--continuazione", choices=("si", "no"), default="no",
                   help="pn: the attempts of a node form chains (same lemmas, same table budget), so that a "
                        "retry can continue the paused previous attempt (docs/worklog/JOB_CONTINUATION.md)")
    c.add_argument("--catena", type=int, default=0,
                   help="pn with --continuazione si: the table of a chain is sized for catena x its first "
                        "budget (0: for budget-max)")
    c.add_argument("--catena-unica", choices=("si", "no"), default="no",
                   help="pn, --continuazione si, --catena 0, worker with --tabella-crescente: one chain per "
                        "node for its whole life, also beyond budget-max (docs/worklog/SINGLE_CHAIN.md)")
    c.add_argument('--ferma-anticipi', choices=('si', 'no'), default='no',
                   help='pn, continuazione si: stop unplanned run-ahead on a node that became useless')
    c.add_argument("--consumo", choices=("decisione", "stima"), default="decisione",
                   help="pn, sequenza fissa: decisione = results consumed in decision order; stima = in the "
                        "order of an estimated finishing time fixed at decision (still a function of the log: "
                        "the same jobs and root certificate whatever P and timing; docs/worklog/MANAGER_STALL.md)")
    c.add_argument("--linea", choices=("allunga", "dividi"), default="allunga",
                   help="pn, dividi utile: a node at budget-max with one open child gets a longer attempt "
                        "(allunga) or is split together with that child (dividi; docs/worklog/MANAGER_STALL.md)")
    c.add_argument("--alternative-x", choices=ALTERNATIVE_X, default="parallele",
                   help="pn, sequenza fissa: prefer promising X moves, optionally expanding costly "
                        "unstarted replies (fronte)")
    c.add_argument("--oracolo-x", help="SUGGERIMENTI 1 scores for --alternative-x (Black-positive, manager only)")
    c.add_argument("--perdite", choices=("certifica", "indizio"), default="certifica",
                   help="certifica: a root that the hints say is lost is worked on in mode certo until a PERDE "
                        "certificate closes it; indizio: the run stops there with outcome PERDE_INDIZIO "
                        "(docs/worklog/ENGINE_DIAGNOSIS.md)")
    c.add_argument("--resoconto", choices=("completo", "leggero"), default="completo",
                   help="pn with --continuazione si: leggero = an attempt that a later job of its chain can "
                        "continue reports only its numbers (no final closure, no children certificates); the "
                        "last job of the chain reports in full (docs/worklog/ENGINE_DIAGNOSIS.md)")
    c.add_argument("--eredita", choices=("si", "no"), default="no",
                   help="pn: an unsolved job that reports in full also writes what it proved (archive records, "
                        "hints); the next chain of its node and the jobs of its children after a split load it "
                        "(docs/worklog/ENGINE_DIAGNOSIS.md)")
    c.add_argument("--dividi", choices=("sempre", "utile"), default="sempre",
                   help="pn: sempre = a node unsolved at budget-max is split; utile = only if its last attempt "
                        "left at least two open children, otherwise it gets a longer attempt "
                        "(docs/worklog/ENGINE_DIAGNOSIS.md)")
    e = sub.add_parser("esegui")
    e.add_argument("stato")
    e.add_argument("--processi", type=int)
    e.add_argument("--tetto", help="pn, sequenza fissa: elastic worker and memory lease (TETTO 1 file)")
    e.add_argument("--esecutore", choices=("processo", "servizio"), default="processo",
                   help="processo: one dama_solver process per job; servizio: children of one dama_solver "
                        "servizio (database opened once; same results)")
    e.add_argument("--verifica", choices=("parallela", "seriale"), default="parallela",
                   help="parallela: dama_verify in the pool of P slots, checks first; seriale: one at a time")
    e.add_argument("--figli", choices=("grafo", "tutti"), default="grafo",
                   help="grafo: children certificates checked only for nodes of G; tutti: all of them")
    e.add_argument("--anticipa", choices=("no", "si"), default="no",
                   help="si: anticipate likely attempts (onde); run ahead within immutable session chains (pn)")
    e.add_argument("--traccia", help="file of timing events (measurement only, docs/worklog/CHAIN_PROFILE.md)")
    e.add_argument("--pacchi", choices=("si", "no"),
                   help="finished job folders packed into pacchi/ and removed (default: si with pn, no with onde)")
    e.add_argument("--istantanea", type=int, default=0, metavar="N",
                   help="a snapshot of the state every N log lines, then log compaction (0: never)")
    e.add_argument("--controllo-completo", action="store_true",
                   help="M2 re-hashes every certificate at start, even those unchanged since the snapshot")
    e.add_argument("--compatta", choices=("si", "no"), default="no",
                   help="when the root is solved, prune every certificate outside its closure, packs, lemmas")
    e.add_argument("--memoria-gb", type=float, default=0,
                   help="start a job only if the estimated memory of the jobs and checks in flight stays "
                        "under this many GB (model of docs/worklog/WORKER_PER_JOB_COST.md 6; 0: off)")
    e.add_argument("--sessioni", type=int, default=0, metavar="N",
                   help="pn, CONFIG continuazione si, --esecutore servizio: keep up to N paused sessions of "
                        "unsolved jobs, so that the next attempt continues them (0: none; same results)")
    e.add_argument("--gestione-sessioni", choices=("ordine", "costo"), default="ordine",
                   help="physical execution only: costo starts ready continuations first and evicts sessions "
                        "with the least replay work per resident byte (same logical decisions)")
    s = sub.add_parser("stato")
    s.add_argument("stato")
    s.add_argument("--foglie", action="store_true",
                   help="also count the leaves by pieces over the certificates of every current fact")
    k = sub.add_parser("compatta", help="prune a solved state folder to the closure of the root certificate")
    k.add_argument("stato")
    x = sub.add_parser("esporta", help="copy the durable part of a state folder (log, certificates, report)")
    x.add_argument("stato")
    x.add_argument("destinazione")
    x.add_argument("--pacchi", action="store_true", help="also the packs (planning data, spare copies)")
    a = ap.parse_args(argv)
    gestore_attivo = [None]
    try:
        if a.cmd == "crea":
            if a.grafo and not a.radice:
                raise Fermata(ESCE_USO, "--grafo richiede --radice")
            return comando_crea(a)
        if a.cmd == "stato":
            return comando_stato(a.stato, a.foglie)
        if a.cmd == "esporta":
            return comando_esporta(a.stato, a.destinazione, a.pacchi)
        if a.cmd == "compatta":
            g = Gestore(a.stato)
            gestore_attivo[0] = g
            try:
                return g.solo_compatta()
            finally:
                g.chiudi()
        if a.traccia:
            traccia.apri(a.traccia)
        if a.processi is not None and a.processi < 1:
            raise Fermata(ESCE_USO, "--processi >= 1")
        if not math.isfinite(a.memoria_gb) or a.memoria_gb < 0:
            raise Fermata(ESCE_USO, "--memoria-gb deve essere finita e >= 0")
        politica, sequenza = "onde", None
        try:
            letta = Config.leggi(os.path.join(a.stato, "CONFIG"))
            politica, sequenza = letta.politica, letta.sequenza
        except (OSError, ErroreConfig, UnicodeDecodeError, ValueError):
            pass  # reported by Gestore.avvia
        if a.tetto is not None:
            # before the state is opened: a refused lease leaves no AVVIO in the journal
            from .tetto import leggi as leggi_tetto
            if politica != "pn" or sequenza not in (None, "fissa"):
                raise Fermata(ESCE_USO, "--tetto richiede politica pn e sequenza fissa")
            if leggi_tetto(a.tetto) is None:
                raise Fermata(ESCE_USO, "--tetto: file iniziale mancante o non valido")
        pac = a.pacchi or ("si" if politica == "pn" else "no")
        if politica == "pn":
            from .continuo import GestoreContinuo
            classe = GestoreContinuo
        else:
            classe = Gestore
        g = classe(a.stato, a.processi, a.esecutore, a.verifica, a.figli, a.anticipa, a.istantanea,
                   a.controllo_completo, pac, a.compatta, a.memoria_gb)
        if a.tetto is not None:
            from .tetto import Tetto
            g.tetto = Tetto(a.tetto)
        g.max_sessioni = max(0, a.sessioni)
        g.gestione_sessioni = a.gestione_sessioni
        gestore_attivo[0] = g

        def termina(signum, frame):
            raise Fermata(ESCE_ESCLUSO, "segnale %d" % signum)
        signal.signal(signal.SIGTERM, termina)
        try:
            return g.esegui()
        finally:
            g.chiudi()
            traccia.evento("chiusura")
            traccia.chiudi()
    except Fermata as f:
        print("gestore: %s" % f, file=sys.stderr)
        return f.codice
    except Escluso as x:
        print("gestore: escluso: %s" % x, file=sys.stderr)
        return ESCE_ESCLUSO
    except OSError as x:
        # an unexpected OS error: if the folder is no longer ours it is the
        # first symptom of an exclusion (M6) and the stop is the specified one
        g = gestore_attivo[0]
        if g is not None and g.g is not None and not g.posseduto():
            print("gestore: escluso (%s)" % x, file=sys.stderr)
            return ESCE_ESCLUSO
        raise
    except (ErroreIstanza, ErroreConfig, ErroreServizio) as x:
        # as for OSError: a temporary file removed by a newer manager is a symptom of exclusion (C15)
        g = gestore_attivo[0]
        if g is not None and g.g is not None and not g.posseduto():
            print("gestore: escluso (%s)" % x, file=sys.stderr)
            return ESCE_ESCLUSO
        print("gestore: %s" % x, file=sys.stderr)
        return ESCE_INTERNO
