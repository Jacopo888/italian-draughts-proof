"""CONFIG of a state folder (SOLVER 11.1): immutable after creation.

Text, one `key value` per line, ending with `impronta <SHA-256 of the
preceding bytes>`.  Paths may contain spaces, so a path is always the rest of
its line, after the hash.  Files of the instance (abstract graph, fake table)
are copied into the state folder and named relative to it.
"""

import hashlib

CAMPI = ["istanza", "radice", "obiettivo", "modo", "regole", "grafo", "database", "ablazione",
         "verificatore", "risolutore", "profondita", "budget", "tentativi", "processi", "max_nodi",
         "max_interruzioni", "secondi_lavoro", "opzioni_lavoratore"]
# Version 2 (docs/worklog/MANAGER_FOR_THE_PILOT.md): the job-selection policy and its parameters.
CAMPI_2 = ["politica", "sequenza", "finestra", "crescita", "budget_max", "lemmi", "speculazione"]
# Version 3 (docs/worklog/JOB_CONTINUATION.md): chains of attempts that may continue one
# another (policy pn only).  Written only with `continuazione si`.
CAMPI_3 = ["continuazione", "catena"]
# Version 4 (docs/worklog/ENGINE_DIAGNOSIS.md): written only when one of these is not at its default; a
# version 4 file carries every field of the versions before, whatever the policy.
#   perdite     certifica: a root that the hints say is lost is worked on in mode `certo` until
#               a PERDE certificate closes it (the behaviour of versions 1-3);
#               indizio: the run stops there with outcome PERDE_INDIZIO (no certificate).
#   resoconto   completo: every unsolved attempt ends with the final closure and the
#               children certificates (versions 1-3); leggero: an attempt that a later job of
#               its chain can continue reports only its numbers (policy pn, continuazione si).
#   eredita     si: an unsolved job that reports in full also writes what it proved (its
#               NON_PERDE archive records and its hint positions); the next chain of the
#               same node and, after a split, the jobs of its children load that file
#               (policy pn).  no: every job starts from nothing but its lemmas.
#   dividi      sempre: a node whose attempt at budget_max ends unsolved is split (but for the
#               two more attempts of a converging node); utile: it is split only if its last
#               attempt left at least two open children (work that can run in parallel);
#               otherwise it gets a longer attempt, without limit (policy pn).
CAMPI_4 = ["perdite", "resoconto", "eredita", "dividi"]
# Version 5 (docs/worklog/BOOK_AS_GUIDE.md): written only with a hint file (`crea --libro`), copied
# into the state folder as libro.txt and named by content:
#   libro <sha256> passo <T> fattore <F> livelli <K> lavoratore <si|no> seme <S> semplifica <D>
# A version 5 file carries every field of the versions before.
CAMPI_5 = ["libro"]
LIBRO_CAMPI = ("passo", "fattore", "livelli", "lavoratore", "seme", "semplifica")


class Libro:
    """The libro line of CONFIG version 5 (docs/worklog/BOOK_AS_GUIDE.md)."""
    __slots__ = ("sha",) + LIBRO_CAMPI

    def __init__(self, sha, passo=30, fattore=4, livelli=3, lavoratore="si", seme=0, semplifica=0):
        self.sha, self.passo, self.fattore, self.livelli = sha, passo, fattore, livelli
        self.lavoratore, self.seme, self.semplifica = lavoratore, seme, semplifica

    def testo(self):
        return "libro %s " % self.sha + " ".join("%s %s" % (k, getattr(self, k)) for k in LIBRO_CAMPI)

    def __eq__(self, o):
        return isinstance(o, Libro) and all(getattr(self, k) == getattr(o, k) for k in self.__slots__)

    @staticmethod
    def da_testo(v):
        t = v.split(" ")
        if len(t) != 1 + 2 * len(LIBRO_CAMPI) or len(t[0]) != 64 or any(h not in '0123456789abcdef' for h in t[0]) \
                or tuple(t[1::2]) != LIBRO_CAMPI:
            raise ErroreConfig("CONFIG: riga libro non valida")
        kv = dict(zip(t[1::2], t[2::2]))
        if kv["lavoratore"] not in ("si", "no") or not all(kv[k].isdigit() for k in LIBRO_CAMPI if k != "lavoratore"):
            raise ErroreConfig("CONFIG: riga libro non valida")
        l = Libro(t[0], **{k: (kv[k] if k == "lavoratore" else int(kv[k])) for k in LIBRO_CAMPI})
        if not (1 <= l.passo <= 100000 and 1 <= l.fattore <= 10 ** 6 and 0 <= l.livelli <= 8
                and 0 <= l.seme <= 64 and 0 <= l.semplifica <= 10000):
            raise ErroreConfig("CONFIG: parametri libro fuori intervallo")
        return l
# Version 6 (docs/worklog/SINGLE_CHAIN.md): written only with `catena_unica si`; it carries every
# field of the versions before, the libro line of version 5 being `libro -` without a book.
#   catena_unica  si: with catena 0 and a worker whose table grows in place
#               (--tabella-crescente in opzioni_lavoratore), the attempts of a node form ONE
#               chain for the node's whole life, also beyond budget_max: every job carries the
#               same table identity (TABELLA_UNICA), each continues the previous one until the
#               node is split.  At budget_max and beyond an attempt reports in full and stays
#               suspendable (the split is decided on that full report).  no: versions 1-5.
CAMPI_6 = ["catena_unica"]
CAMPI_7 = ["ferma_anticipi"]
# Version 8 (docs/worklog/MANAGER_STALL.md): written only when one of these is not at its default; a
# version 8 file carries every field of the versions before (`libro -`, `catena_unica no`,
# `ferma_anticipi no` when off).
#   consumo     decisione: sequenza fissa consumes the results in decision order (versions 1-7);
#               stima: sequenza fissa consumes them in the order of an estimated finishing time,
#               fixed when the job is decided: the finishing time of the job consumed last plus the
#               expansions the job adds (its budget, minus the budget of the job it continues).  A
#               function of the log as before: the same jobs and root certificate whatever P, the
#               timing and the interruptions; a long job no longer holds back the results of the
#               shorter jobs decided after it.
#   linea       allunga: a node at budget_max whose last report left fewer than two open children
#               (dividi utile) gets a longer attempt, without limit (versions 4-7); dividi: when
#               exactly one child is open and the node does not converge, the node is split together
#               with that child (two levels: the open child's successors become leaves), so that the
#               forced line is worked on by parallel jobs instead of one ever longer job.
CAMPI_8 = ["consumo", "linea"]
CAMPI_9 = ["alternative_x", "oracolo_x"]
ALTERNATIVE_X = ("parallele", "priorita", "fronte", "kingsrow")
CONSUMI = ("decisione", "stima")
LINEE = ("allunga", "dividi")
TABELLA_UNICA = 18446744073709551615   # --espansioni-tabella of every job of a single chain (UINT64_MAX)
PERDITE = ("certifica", "indizio")
RESOCONTI = ("completo", "leggero")
POLITICHE = ("onde", "pn")
SEQUENZE = ("fissa", "libera")


class ErroreConfig(Exception):
    pass


class Config:
    def __init__(self):
        self.istanza = "dama"          # dama | astratta
        self.radice = None             # canonical FEN or graph id
        self.obiettivo = "W"
        self.modo = "indizi"
        self.regole = None             # rules hash (dama only), from dama_verify impronta-regole
        self.grafo = None              # (sha, "grafo.txt") for the abstract instance
        self.database = None           # None | ("kingsrow2", sha, dir) | ("finta", sha, "tabella.txt")
        self.ablazione = None
        self.verificatore = None       # (sha, path)
        self.risolutore = None         # (sha, path)
        self.profondita = 2
        self.budget = 100000
        self.tentativi = 2
        self.processi = 2
        self.max_nodi = 10000
        self.max_interruzioni = 3
        self.secondi_lavoro = 0
        self.opzioni_lavoratore = []
        # version 2: policy.  "onde" = the minimal manager (SOLVER 11.3, waves);
        # "pn" = proof-number selection with continuous scheduling.
        self.politica = "onde"
        self.sequenza = "fissa"        # fissa: results consumed in launch order (deterministic); libera: on arrival
        self.finestra = 0              # L: decided but not yet consumed jobs at most (pn)
        self.crescita = 2              # budget factor between two attempts of a node (pn)
        self.budget_max = 0            # largest job budget; beyond it the node is split (pn)
        self.lemmi = "no"              # pn: children certificates of earlier attempts as lemmas
        self.speculazione = "no"       # pn: split a node whose job is in flight when nothing else is free
        # version 3: continuation (docs/worklog/JOB_CONTINUATION.md).  "si": the attempts of a node
        # form chains; every job of a chain has the same lemmas and the same table budget
        # (--espansioni-tabella), so a job is the continuation of the previous one: run from the
        # start or continued from its paused session, it gives the same files.
        self.continuazione = "no"
        self.catena = 0                # table budget of a chain: catena x its first budget, at most budget_max (0: budget_max)
        # version 4 (docs/worklog/ENGINE_DIAGNOSIS.md)
        self.perdite = "certifica"
        self.resoconto = "completo"
        self.eredita = "no"
        self.dividi = "sempre"
        # version 5: a Libro (the hint file libro.txt and its parameters) or None
        self.libro = None
        # version 6 (docs/worklog/SINGLE_CHAIN.md)
        self.catena_unica = "no"
        # Physical cancellation only; never cancel a decided job in the fixed sequence.
        self.ferma_anticipi = "no"
        # version 8 (docs/worklog/MANAGER_STALL.md)
        self.consumo = "decisione"
        self.linea = "allunga"
        # Version 9: X move allocation and optional content-addressed score file.
        self.alternative_x = "parallele"
        self.oracolo_x = None

    def versione(self):
        if self.alternative_x != "parallele" or self.oracolo_x is not None:
            return 9
        if self.consumo != "decisione" or self.linea != "allunga":
            return 8
        if self.ferma_anticipi != "no":
            return 7
        if self.catena_unica != "no":
            return 6
        if self.libro is not None:
            return 5
        if self.perdite != "certifica" or self.resoconto != "completo" or self.eredita != "no" \
                or self.dividi != "sempre":
            return 4
        if self.politica == "onde":
            return 1
        return 3 if self.continuazione == "si" else 2

    def testo(self):
        r = ["GESTORE-CONFIG %d" % self.versione(),
             "istanza %s" % self.istanza,
             "radice %s" % self.radice,
             "obiettivo %s" % self.obiettivo,
             "modo %s" % self.modo,
             "regole %s" % (self.regole or "-"),
             "grafo %s" % ("%s %s" % self.grafo if self.grafo else "-"),
             "database %s" % (" ".join(self.database) if self.database else "nessuno"),
             "ablazione %s" % ("-" if self.ablazione is None else self.ablazione),
             "verificatore %s %s" % self.verificatore,
             "risolutore %s %s" % self.risolutore,
             "profondita %d" % self.profondita,
             "budget %d" % self.budget,
             "tentativi %d" % self.tentativi,
             "processi %d" % self.processi,
             "max_nodi %d" % self.max_nodi,
             "max_interruzioni %d" % self.max_interruzioni,
             "secondi_lavoro %d" % self.secondi_lavoro,
             "opzioni_lavoratore %s" % (" ".join(self.opzioni_lavoratore) or "-")]
        if self.versione() >= 2:
            r += ["politica %s" % self.politica, "sequenza %s" % self.sequenza, "finestra %d" % self.finestra,
                  "crescita %d" % self.crescita, "budget_max %d" % self.budget_max, "lemmi %s" % self.lemmi,
                  "speculazione %s" % self.speculazione]
        if self.versione() >= 3:
            r += ["continuazione %s" % self.continuazione, "catena %d" % self.catena]
        if self.versione() >= 4:
            r += ["perdite %s" % self.perdite, "resoconto %s" % self.resoconto, "eredita %s" % self.eredita,
                  "dividi %s" % self.dividi]
        if self.versione() >= 5:
            r += [self.libro.testo() if self.libro is not None else "libro -"]
        if self.versione() >= 6:
            r += ["catena_unica %s" % self.catena_unica]
        if self.versione() >= 7:
            r += ["ferma_anticipi %s" % self.ferma_anticipi]
        if self.versione() >= 8:
            r += ["consumo %s" % self.consumo, "linea %s" % self.linea]
        if self.versione() >= 9:
            r += ["alternative_x %s" % self.alternative_x, "oracolo_x %s" % (self.oracolo_x or "-")]
        corpo = "\n".join(r) + "\n"
        return corpo + "impronta %s\n" % hashlib.sha256(corpo.encode("ascii")).hexdigest()

    @staticmethod
    def leggi(percorso):
        with open(percorso, "rb") as f:
            dati = f.read().decode("ascii")
        corpo, sep, ultima = dati.rstrip("\n").rpartition("\n")
        corpo += "\n"
        if not sep or ultima != "impronta %s" % hashlib.sha256(corpo.encode("ascii")).hexdigest():
            raise ErroreConfig("CONFIG alterato o troncato")
        righe = corpo.splitlines()
        if righe[0] not in ("GESTORE-CONFIG 1", "GESTORE-CONFIG 2", "GESTORE-CONFIG 3", "GESTORE-CONFIG 4",
                            "GESTORE-CONFIG 5", "GESTORE-CONFIG 6", "GESTORE-CONFIG 7", "GESTORE-CONFIG 8",
                            "GESTORE-CONFIG 9"):
            raise ErroreConfig("CONFIG: versione sconosciuta")
        v9 = righe[0] == "GESTORE-CONFIG 9"
        v8 = righe[0] == "GESTORE-CONFIG 8" or v9
        v7 = righe[0] == "GESTORE-CONFIG 7" or v8
        v6 = righe[0] == "GESTORE-CONFIG 6" or v7
        v5 = righe[0] == "GESTORE-CONFIG 5" or v6
        v4 = righe[0] == "GESTORE-CONFIG 4" or v5
        v3 = righe[0] == "GESTORE-CONFIG 3" or v4
        v2 = righe[0] == "GESTORE-CONFIG 2" or v3
        kv = {}
        for r in righe[1:]:
            k, _, v = r.partition(" ")
            kv[k] = v
        if sorted(kv) != sorted(CAMPI + (CAMPI_2 if v2 else []) + (CAMPI_3 if v3 else []) + (CAMPI_4 if v4 else [])
                                + (CAMPI_5 if v5 else []) + (CAMPI_6 if v6 else []) + (CAMPI_7 if v7 else [])
                                + (CAMPI_8 if v8 else []) + (CAMPI_9 if v9 else [])):
            raise ErroreConfig("CONFIG: campi inattesi")
        c = Config()
        c.istanza = kv["istanza"]
        c.radice = kv["radice"]
        c.obiettivo = kv["obiettivo"]
        c.modo = kv["modo"]
        c.regole = None if kv["regole"] == "-" else kv["regole"]
        c.grafo = None if kv["grafo"] == "-" else tuple(kv["grafo"].split(" ", 1))
        if kv["database"] == "nessuno":
            c.database = None
        else:
            t, sha, resto = kv["database"].split(" ", 2)
            c.database = (t, sha, resto)
        c.ablazione = None if kv["ablazione"] == "-" else int(kv["ablazione"])
        c.verificatore = tuple(kv["verificatore"].split(" ", 1))
        c.risolutore = tuple(kv["risolutore"].split(" ", 1))
        for k in ("profondita", "budget", "tentativi", "processi", "max_nodi", "max_interruzioni",
                  "secondi_lavoro"):
            setattr(c, k, int(kv[k]))
        c.opzioni_lavoratore = [] if kv["opzioni_lavoratore"] == "-" else kv["opzioni_lavoratore"].split(" ")
        if v2:
            c.politica, c.sequenza, c.lemmi, c.speculazione = (kv["politica"], kv["sequenza"], kv["lemmi"],
                                                               kv["speculazione"])
            for k in ("finestra", "crescita", "budget_max"):
                setattr(c, k, int(kv[k]))
            if c.politica not in POLITICHE or c.sequenza not in SEQUENZE or c.lemmi not in ("si", "no") \
                    or c.speculazione not in ("si", "no"):
                raise ErroreConfig("CONFIG: valori della politica non validi")
        if v3:
            c.continuazione = kv["continuazione"]
            c.catena = int(kv["catena"])
            if not v4 and (c.politica != "pn" or c.continuazione != "si"):
                raise ErroreConfig("CONFIG: valori della continuazione non validi")
            if c.continuazione not in ("si", "no") or c.catena < 0 or (c.continuazione == "si" and c.politica != "pn"):
                raise ErroreConfig("CONFIG: valori della continuazione non validi")
        if v5 and not (v6 and kv["libro"] == "-"):
            c.libro = Libro.da_testo(kv["libro"])
            if c.istanza != "dama":
                raise ErroreConfig("CONFIG: libro solo con l'istanza dama")
        if v4:
            c.perdite, c.resoconto, c.eredita, c.dividi = kv["perdite"], kv["resoconto"], kv["eredita"], kv["dividi"]
            if c.perdite not in PERDITE or c.resoconto not in RESOCONTI or c.eredita not in ("si", "no") \
                    or c.dividi not in ("sempre", "utile"):
                raise ErroreConfig("CONFIG: valori della versione 4 non validi")
            if not v5 and c.versione() != 4:
                raise ErroreConfig("CONFIG: versione 4 senza opzioni della versione 4")
            if c.politica != "pn" and (c.eredita == "si" or c.dividi == "utile"):
                raise ErroreConfig("CONFIG: eredita e dividi utile richiedono la politica pn")
            if c.resoconto == "leggero" and c.continuazione != "si":
                raise ErroreConfig("CONFIG: resoconto leggero richiede continuazione si")
        if v6:
            c.catena_unica = kv["catena_unica"]
            if c.catena_unica not in (("si", "no") if v7 else ("si",)):
                raise ErroreConfig("CONFIG: versione 6 senza catena_unica si")
            c.controlla_catena_unica()
        if v7:
            c.ferma_anticipi = kv['ferma_anticipi']
            if c.ferma_anticipi not in (('si', 'no') if v8 else ('si',)):
                raise ErroreConfig('CONFIG: versione 7 senza ferma_anticipi si')
            if c.ferma_anticipi == 'si' and (c.politica != 'pn' or c.continuazione != 'si'):
                raise ErroreConfig('CONFIG: ferma_anticipi si richiede politica pn e continuazione si')
        if v8:
            c.consumo, c.linea = kv["consumo"], kv["linea"]
            if c.consumo not in CONSUMI or c.linea not in LINEE:
                raise ErroreConfig("CONFIG: valori della versione 8 non validi")
            if not v9 and c.versione() != 8:
                raise ErroreConfig("CONFIG: versione 8 senza opzioni della versione 8")
            c.controlla_versione_8()
        if v9:
            c.alternative_x = kv["alternative_x"]
            c.oracolo_x = None if kv["oracolo_x"] == "-" else kv["oracolo_x"]
            c.controlla_versione_9()
            if c.versione() != 9:
                raise ErroreConfig("CONFIG: versione 9 senza opzioni della versione 9")
        return c

    def controlla_versione_8(self):
        if self.consumo != "decisione" and not (self.politica == "pn" and self.sequenza == "fissa"):
            raise ErroreConfig("CONFIG: consumo stima richiede politica pn e sequenza fissa")
        if self.linea == "dividi" and not (self.politica == "pn" and self.dividi == "utile"):
            raise ErroreConfig("CONFIG: linea dividi richiede politica pn e dividi utile")

    def controlla_versione_9(self):
        if self.alternative_x not in ALTERNATIVE_X:
            raise ErroreConfig("CONFIG: alternative_x non valida")
        if self.alternative_x != "parallele" and (self.politica != "pn" or self.sequenza != "fissa"):
            raise ErroreConfig("--alternative-x richiede politica pn e sequenza fissa")
        if self.alternative_x == "kingsrow" and self.oracolo_x is None:
            raise ErroreConfig("--alternative-x kingsrow richiede --oracolo-x")
        if self.oracolo_x is not None:
            if self.alternative_x == "parallele" or self.istanza != "dama":
                raise ErroreConfig("--oracolo-x richiede --alternative-x priorita, fronte o kingsrow "
                                   "e l'istanza dama")
            if len(self.oracolo_x) != 64 or any(c not in "0123456789abcdef" for c in self.oracolo_x):
                raise ErroreConfig("CONFIG: impronta oracolo_x non valida")

    def tabella_crescente(self):
        """N of --tabella-crescente N in the worker options, else None."""
        o = self.opzioni_lavoratore
        if "--tabella-crescente" in o and o.index("--tabella-crescente") + 1 < len(o):
            try:
                return int(o[o.index("--tabella-crescente") + 1])
            except ValueError:
                return None
        return None

    def controlla_catena_unica(self):
        n = self.tabella_crescente()
        if self.catena_unica == "si" and not (self.politica == "pn" and self.continuazione == "si"
                                              and self.catena == 0 and n is not None and 1 <= n <= TABELLA_UNICA):
            raise ErroreConfig("CONFIG: catena_unica si richiede politica pn, continuazione si, catena 0 "
                               "e --tabella-crescente fra le opzioni del lavoratore")

    def database_dichiarato(self):
        """Value of the `database` header line for certificates with `foglia` records."""
        if self.istanza == "astratta":
            return "grafo"
        if self.database is None:
            return None
        return "%s %s" % (self.database[0], self.database[1])
