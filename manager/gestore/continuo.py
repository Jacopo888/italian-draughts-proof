"""The continuous proof-number manager (CONFIG `politica pn`,
docs/worklog/MANAGER_FOR_THE_PILOT.md).

Same state folder, invariants M1-M7, workers, checker and composition as the
minimal manager (principale.Gestore, SOLVER 11); what changes is which job
runs next and when:

* No waves.  Two loops share the process:
  - the physical loop launches the jobs already decided (LAVORO lines) and the
    queued checks as slots free up, collects finished jobs (ESITO, copies,
    early checks), packs their folders;
  - the logical machine consumes results, evaluates G, closes the root,
    and decides the next step (one PASSO group: a LAVORO line, or the NODO
    lines of a split).  It is a deterministic function of the log:

        c = 0 (results consumed), n = 0 (jobs decided)
        repeat:
            wait until every certificate the logical state needs is checked
            if the root is decided in S_c: compose, check, end
            if n - c < L and the policy finds a step: log it (PASSO k c ...)
            elif job n_{c+1} has its ESITO: consume it, c += 1
            elif c == n: end IGNOTO
            else: wait

    S_c is built only from the first c jobs in launch order (sequenza fissa):
    jobs finishing early wait for their turn, so the decided jobs and the root
    certificate depend on CONFIG and the workers' results only, not on P, on the
    timing or on interruptions -- the guarantee the waves gave, with a window of
    L jobs instead of a barrier.  With `sequenza libera` results are consumed
    as they arrive: the outcome is the same, the certificate may differ.
  - restart: c = the c of the last PASSO line, the first c jobs are consumed
    again (from the log and the packs), and the machine goes on: the same steps
    as without the interruption.

* What the logical state is made of (history independent):
  facts   = verified certificates that are the main certificate of a consumed
            job, or a child certificate (6.9) of a consumed job for a node of G,
            or the root's composition;
  history = for each (node, mode) the consumed attempts, with the job's own
            numbers (figli.txt: root pn, dn, expansions; per child pn, dn,
            expansions, state, certificate);
  in flight = decided jobs not yet consumed (flags for the selection).

* What is kept from an unsolved attempt, and why it is sound:
  - its numbers (root and per child): only order the work and size budgets;
    never written in a certificate;
  - its children certificates: facts once checked, if the child is or enters G
    (as before), and lemmas for the next attempts of the same node (CONFIG
    lemmi si): a later job cites them through `rif`/`uscita`, and its
    certificate is checked together with them (CERTIFICATE_SPEC 4.3, the checker
    re-checks the whole closure), so nothing unchecked can become a fact (M1).
"""

import collections
import hashlib
import heapq
import os
import shutil

from . import alternative_x, contabilita, durevole, libro_guida, politica, traccia
from .istanza import INDIZIO, terminale
from .conservazione import conserva
from .politica import INF
from .config import TABELLA_UNICA
from .principale import (ESCE_ALLARME, ESCE_IGNOTO, ESCE_RISOLTO, ESCE_USO, Fermata, Gestore, id_lavoro, sha256_testo)
from .superiore import APERTO, INTERNO


class Dati:
    """figli.txt of a job (SOLVER 2.6)."""
    __slots__ = ("pn", "dn", "esp", "figli")

    def __init__(self):
        self.pn = self.dn = 1
        self.esp = 0
        self.figli = {}   # nodo -> (stato, cert|None, pn, dn, esp)


def leggi_figli(testo):
    d = Dati()
    for r in testo.splitlines():
        t = r.split()
        if not t:
            continue
        if t[0] == "radice" and len(t) % 2 == 0:
            kv = dict(zip(t[2::2], t[3::2]))
            try:
                d.pn, d.dn, d.esp = int(kv.get("pn", 1)), int(kv.get("dn", 1)), int(kv.get("espansioni", 0))
            except ValueError:
                pass
        elif t[0] == "nodo" and len(t) % 2 == 0:
            kv = dict(zip(t[2::2], t[3::2]))
            try:
                cert = kv.get("certificato", "-")
                d.figli[t[1]] = (kv.get("stato", "-"), cert if durevole.sha_valida(cert) else None,
                                 int(kv.get("pn", 1)), int(kv.get("dn", 1)), int(kv.get("espansioni", 0)))
            except ValueError:
                continue
    return d


def stretto(v):
    """A job's own number as a finite estimate >= 1 (its INF and huge sums capped)."""
    return max(1, min(int(v), INF - 1))


class GestoreContinuo(Gestore):

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.dati = {}                  # id -> Dati (jobs with ESITO whose figli.txt was read)
        self.consumati = set()
        self.c = 0
        self.storia = {}                # (nodo, modo) -> [Lavoro] consumed, by attempt
        self.in_volo = collections.Counter()   # nodo -> decided, not consumed jobs
        self.figli_di = {}              # child node -> [(tipo, sha, job id)] of consumed jobs
        self.richiesti = {}             # sha -> (nodo, tipo): certificates the logical state needs
        self.mancano = set()            # of those, without a final verdict yet
        self.logici = set()             # of those, VALIDO: usable facts
        self.esauriti = set()
        self.genitori = {}              # node -> [parents in NODO order]
        self.coda_fisica = collections.deque()
        self.da_consumare = collections.deque()   # sequenza libera: ESITO order
        # CONFIG consumo stima (docs/worklog/MANAGER_STALL.md): decided jobs not consumed yet, by their
        # estimated finishing time (V, decision index, id); V is fixed when the job is decided: the
        # V of the job consumed last (`orologio`) plus the expansions the job adds.
        self.coda_stima = []
        self.orologio = 0
        self.versione = 0
        self.cache_val = None
        self.passi_scritti = 0
        self.esito_finale = None
        # paused sessions (docs/worklog/JOB_CONTINUATION.md): job id -> esecutore.Sessione.  Purely
        # physical: whether a job continues a session or runs from the start, its files are
        # the same, so nothing here reaches the log, the facts or the root certificate.
        self.sessioni = {}
        self.sessioni_tracciate = None
        self.cache_ordine = None
        self.punteggi_x = None
        self.tetto = None
        from .anticipo_catene import AnticipoCatene
        self.catene = AnticipoCatene(self)
        self.prova_abbandoni = 0.0
        try:   # test hook: abandon each session with this probability (outcome must not change)
            self.prova_abbandoni = float(os.environ.get("DAMA_GESTORE_PROVA_ABBANDONI", "0"))
        except ValueError:
            pass

    # ------------------------------------------------------------ start

    def costruisci_superiore(self):
        super().costruisci_superiore()
        for n, gen in self.st.nodi:
            if gen is not None:
                lst = self.genitori.setdefault(n, [])
                if gen not in lst:
                    lst.append(gen)

    def inizializza(self):
        """After replay: job folders, packs, figli data, the logical cursor."""
        st = self.st
        # folders of jobs with ESITO still in place (crash before packing): pack them
        for id_ in st.ordine_lavori:
            if id_ in st.esiti and os.path.isdir(self.p("lavori", id_)):
                self.carica_dati(id_)
                self.impacchetta(id_)
        # jobs decided without ESITO: an earlier result in place (M4) or to run
        for id_ in st.ordine_lavori:
            if id_ in st.esiti:
                continue
            if os.path.isdir(self.p("lavori", id_)):
                self.registra(id_)
            else:
                self.coda_fisica.append(id_)
        for id_ in st.ordine_lavori:
            self.in_volo[st.lavori[id_].nodo] += 1
        if self.consumo_stima():
            # the same interleaving as the machine that wrote the log: every job is queued with the
            # clock of the c consumptions before its step, and consumption follows the queue
            for id_ in st.ordine_lavori:
                self.consuma_fino_a(st.c_lavoro.get(id_, 0))
                self.accoda_stima(id_)
            self.consuma_fino_a(st.ultimo_c)
        elif self.cfg.sequenza == "fissa":
            # the machine was at c = the c of the last step it logged
            for id_ in st.ordine_lavori[:st.ultimo_c]:
                if id_ not in st.esiti:
                    break     # cannot happen with an intact log: wait for it like any other
                self.consuma(id_)
        else:
            self.da_consumare.extend(i for i in st.esiti if i in st.lavori)

    # ------------------------------------------------------------ figli data and packs

    def extra_istantanea(self):
        """figli.txt of every job with ESITO, parsed: a restart from the snapshot does
        not decompress the packs again (the data of a finished job never changes)."""
        out = {}
        for id_, d in self.dati.items():
            if d is not None and id_ in self.st.esiti:
                out[id_] = [d.pn, d.dn, d.esp, [[n] + list(v) for n, v in sorted(d.figli.items())]]
        return {"dati_figli": out}

    def espansioni_spese(self):
        """From the root line of figli.txt (the job's expansions) instead of reopening
        every pack for statistiche.txt."""
        tot = 0
        for id_ in self.st.esiti:
            d = self.carica_dati(id_) if id_ in self.st.lavori else None
            tot += d.esp if d is not None else 0
        return tot

    def carica_dati(self, id_):
        if id_ in self.dati:
            return self.dati[id_]
        cache = self.extra.get("dati_figli", {})
        if id_ in cache:
            pn, dn, esp, figli = cache[id_]
            d = Dati()
            d.pn, d.dn, d.esp = pn, dn, esp
            d.figli = {f[0]: tuple(f[1:]) for f in figli}
            self.dati[id_] = d
            return d
        testo = None
        f = self.p("lavori", id_, "figli.txt")
        if os.path.exists(f):
            testo = open(f, "rb").read()
        elif self.pacchi is not None and self.pacchi.contiene(id_):
            testo = (self.pacchi.leggi(id_) or {}).get("figli.txt")
        d = leggi_figli(testo.decode("ascii", "replace")) if testo else None
        self.dati[id_] = d
        return d

    def impacchetta(self, id_):
        """A collected job folder becomes one pack record, then is removed."""
        if self.pacchi is None or not self.usa_pacchi:
            return
        d = self.p("lavori", id_)
        if not os.path.isdir(d):
            return
        self.pacchi.aggiungi(id_, d)
        durevole.controlla()
        with conserva(self.cartella, elimina=True) as libero:
            if libero:
                shutil.rmtree(d, ignore_errors=True)

    def raccogli(self, id_):
        """Physical collection after ESITO (registra): early checks, figli data, pack.
        The logical state uses none of this before the job is consumed."""
        lav = self.st.lavori[id_]
        esito, sha, _ = self.st.esiti[id_]
        if sha is not None and esito in ("NON_PERDE", "PERDE"):
            self.verifica_e_fatto(lav.nodo, esito, sha)
        d = self.carica_dati(id_)
        if d is not None:
            for nodo, (stato, cert, _, _, _) in sorted(d.figli.items()):
                tipo = {"DIMOSTRATO": "NON_PERDE", "CONFUTATO": "PERDE"}.get(stato)
                if tipo and cert and nodo in self.G.nodi:
                    self.raccogli_figlio(id_, nodo, tipo, cert)
        self.impacchetta(id_)
        if self.cfg.sequenza == "libera":
            self.da_consumare.append(id_)

    # ------------------------------------------------------------ logical state

    def richiedi(self, sha, nodo, tipo, id_=None, figlio=False):
        """The logical state needs the verdict on certificate sha (root nodo, type tipo)."""
        if sha in self.richiesti:
            if self.richiesti[sha] != (nodo, tipo):
                self.controlla_richiesta(nodo, tipo, sha)
            return
        self.richiesti[sha] = (nodo, tipo)
        if figlio and not self.copia_figlio(id_, sha):
            return
        self.mancano.add(sha)
        self.verifica_e_fatto(nodo, tipo, sha, genere="figlio" if figlio else "lavoro")

    def risolvi_requisiti(self):
        """True when every certificate the logical state needs has a final verdict."""
        for sha in sorted(self.mancano):
            if sha in self.st.verifiche:
                self.mancano.discard(sha)
                if self.st.verifiche[sha][0] == "VALIDO" and sha not in self.esclusi:
                    nodo, tipo = self.richiesti[sha]
                    self.fatto(nodo, tipo, sha)
                    self.logici.add(sha)
                    self.versione += 1
            elif sha in self.esclusi:
                self.mancano.discard(sha)
            elif sha not in self.attese and sha not in self.in_verifica:
                nodo, tipo = self.richiesti[sha]
                self.verifica_e_fatto(nodo, tipo, sha)
        return not self.mancano

    def consumo_stima(self):
        """CONFIG consumo stima (docs/worklog/MANAGER_STALL.md)."""
        return self.cfg.sequenza == "fissa" and getattr(self.cfg, "consumo", "decisione") == "stima"

    def costo_stimato(self, lav):
        """Expansions a decided job adds: its budget, minus the budget of the job it continues."""
        p = self.st.lavori.get(lav.prec) if lav.prec else None
        return max(1, lav.budget - (p.budget if p is not None else 0))

    def accoda_stima(self, id_):
        lav = self.st.lavori[id_]
        heapq.heappush(self.coda_stima, (self.orologio + self.costo_stimato(lav), lav.indice, id_))

    def consuma_fino_a(self, c):
        """Restart with consumo stima: consume the queue's head until c jobs are consumed."""
        while self.c < c and self.coda_stima:
            id_ = self.coda_stima[0][2]
            if id_ not in self.st.esiti:
                return    # cannot happen with an intact log: wait for it like any other
            self.consuma(id_)

    def consuma(self, id_):
        st = self.st
        lav = st.lavori[id_]
        if self.consumo_stima():
            v, _, testa = heapq.heappop(self.coda_stima)
            assert testa == id_, (testa, id_)
            self.orologio = v
        self.consumati.add(id_)
        if self.cfg.sequenza == "fissa":
            self.c += 1
        self.in_volo[lav.nodo] -= 1
        s = self.storia.setdefault((lav.nodo, lav.modo), [])
        s.append(lav)
        s.sort(key=lambda l: l.tentativo)
        esito, sha, _ = st.esiti[id_]
        if sha is not None and esito in ("NON_PERDE", "PERDE"):
            self.richiedi(sha, lav.nodo, esito, id_)
        d = self.carica_dati(id_)
        if d is not None:
            for nodo, (stato, cert, _, _, _) in sorted(d.figli.items()):
                tipo = {"DIMOSTRATO": "NON_PERDE", "CONFUTATO": "PERDE"}.get(stato)
                if not tipo or not cert:
                    continue
                self.figli_di.setdefault(nodo, []).append((tipo, cert, id_))
                if nodo in self.G.nodi:
                    self.richiedi(cert, nodo, tipo, id_, figlio=True)
        self.versione += 1
        traccia.evento("consumo", id_[:16], self.c, len(self.consumati))

    def fatti_validi(self):
        out = {}
        for n, t, sha in self.st.fatti:
            if sha in self.esclusi or sha in self.st.potati:
                continue
            if self.st.verifiche.get(sha, ("?",))[0] != "VALIDO":
                continue
            if not self.corrisponde(n, t, sha):
                continue
            if sha not in self.logici and sha not in self.st.composizioni:
                continue
            d = out.setdefault(n, {})
            if t not in d or sha < d[t]:
                d[t] = sha
        return out

    def valuta(self):
        if self.cache_val is None or self.cache_val[0] != self.versione:
            with traccia.fase("valuta", len(self.G)):
                # M5 over every verified fact in the log, used by the logical state or not
                self.controlla_conflitti(Gestore.fatti_validi(self))
                fatti = self.fatti_validi()
                st = self.G.stati(fatti)
                np_ = self.G.punto_fisso_np(st)
                pe = self.G.punto_fisso_pe(st)
            self.cache_val = (self.versione, fatti, st, np_, pe)
            if contabilita.attiva():
                rilevanti = set(self.G.rilevanti(st, np_, pe))
                prima = getattr(self, '_rilevanza_tracciata', {})
                adesso = {n: (st[n], int(n in np_), int(n in pe), int(n in rilevanti)) for n in st}
                for n, v in adesso.items():
                    if prima.get(n) != v:
                        traccia.evento('rilevanza', n, *v)
                self._rilevanza_tracciata = adesso
        return self.cache_val[1:]

    def n_decisi(self):
        return len(self.st.ordine_lavori)

    def n_consumati(self):
        return self.c if self.cfg.sequenza == "fissa" else len(self.consumati)

    # ------------------------------------------------------------ policy

    def attempts(self, n, modo):
        return self.storia.get((n, modo), [])

    def ultimo_esito(self, l):
        return self.st.esiti.get(l.id, ("?",))[0]

    def bloccato(self, n):
        return any(self.st.fallito(l.id) for m in ("indizi", "certo") for l in self.attempts(n, m))

    def indizio(self, n):
        """A hint node: probably lost for X; worked on only in mode certo."""
        if self.cfg.modo != "indizi":
            return False
        if self.G.nodi[n].term == INDIZIO:
            return True
        base = self.attempts(n, "indizi")
        if base:
            return self.ultimo_esito(base[-1]) == "PERDE_INDIZIO"
        # docs/worklog/ENGINE_DIAGNOSIS.md (CONFIG perdite indizio): a node never worked on that the job of
        # a split parent found INDIZIO (figli.txt) is a hint as well: the same evidence as a
        # job of its own ended PERDE_INDIZIO (a loss for X if the database labels are right
        # does not depend on the path).  Without this its estimate would be the parent's
        # number, huge but finite, and the sums above it would saturate to "cannot be
        # proved" with no hint to show for it.
        return self.indizio_dal_genitore(n)

    def indizio_dal_genitore(self, n):
        for p in self.genitori.get(n, []):
            for l in self.attempts(p, "indizi"):
                d = self.dati.get(l.id)
                if d is not None and n in d.figli and d.figli[n][0] == "INDIZIO":
                    return True
        return False

    def seme(self, n):
        """(pn, dn, expansions) of n in the latest consumed attempt of a parent that saw it."""
        for p in self.genitori.get(n, []):
            for m in (self.cfg.modo, "certo"):
                for l in reversed(self.attempts(p, m)):
                    d = self.dati.get(l.id)
                    if d is not None and n in d.figli:
                        _, _, pn, dn, esp = d.figli[n]
                        return pn, dn, esp
        return None

    def stima(self, n):
        """(pn, dn) of an open leaf from the evidence (docstring of politica.py)."""
        if n in self.esauriti or self.bloccato(n):
            return (INF, INF)
        if self.indizio(n):
            certo = self.attempts(n, "certo")
            if certo:
                d = self.dati.get(certo[-1].id)
                return (INF, stretto(d.dn) if d else 1)
            return (INF, 1)
        base = self.attempts(n, self.cfg.modo)
        if base:
            d = self.dati.get(base[-1].id)
            if d is not None and self.ultimo_esito(base[-1]) == "IGNOTO":
                return (stretto(d.pn), stretto(d.dn))
            return (1, 1)
        s = self.seme(n)
        if s is not None:
            return (stretto(s[0]), stretto(s[1]))
        return (1, 1)

    def budget_iniziale(self, n, modo):
        c = self.cfg
        if modo == "certo" and self.cfg.modo == "indizi":
            # certifying a hint: at least the budget that found it
            b = max([c.budget] + [l.budget for l in self.attempts(n, "indizi")])
            return min(b, c.budget_max)
        s = self.seme(n)
        b = c.budget
        if s is not None:
            # the parent's search spent s[2] expansions below n without settling it:
            # a job of its own starts at twice that, rounded to B0 * g^k
            while b < 2 * s[2] and b < c.budget_max:
                b *= c.crescita
        return min(b, c.budget_max)

    def lemmi_per(self, n):
        """SHA-256 of a lemma file with the children certificates of n's consumed attempts
        (None if there are none).  The file and the certificates it cites are made durable
        here, before the LAVORO line that names it."""
        scelti = {}
        for m in ("indizi", "certo"):
            for l in self.attempts(n, m):
                d = self.dati.get(l.id)
                if d is None:
                    continue
                for figlio, (stato, cert, _, _, _) in d.figli.items():
                    tipo = {"DIMOSTRATO": "NON_PERDE", "CONFUTATO": "PERDE"}.get(stato)
                    if not tipo or not cert or cert in self.esclusi:
                        continue
                    k = (figlio, tipo)
                    if k not in scelti or cert < scelti[k][0]:
                        scelti[k] = (cert, l.id)
        righe = []
        for (figlio, tipo), (cert, id_) in sorted(scelti.items()):
            if self.cert_path(cert) is None and not self.copia_figlio(id_, cert):
                continue
            x = self.cfg.obiettivo
            righe.append("lemma %s %s %s sha256:%s %s %s %s" % (tipo, x, figlio, cert, tipo, x, figlio))
        if not righe:
            return None
        testo = "LEMMI 1\n" + "\n".join(righe) + "\nfine\n"
        sha = sha256_testo(testo)
        os.makedirs(self.p("lemmi"), exist_ok=True)
        f = self.p("lemmi", sha + ".txt")
        if not os.path.exists(f):
            durevole.scrivi_durevole(f, testo)
        return sha

    def eredita_per(self, n):
        """CONFIG eredita si (docs/worklog/ENGINE_DIAGNOSIS.md): SHA-256 of the list file naming the archives a
        new chain of node n loads, or None.  The archives: the one written by the latest
        consumed attempt of n itself that wrote one (its previous chain), then those of the
        latest such attempt of every parent of n in G (the node that was split), in the order
        of the NODO lines.  A function of the logical state.  The list file is made durable
        here, before the LAVORO line that names it; the archives it names were made durable
        before the ESITO lines of their jobs."""
        if self.cfg.eredita != "si":
            return None
        scelti = []
        for nodo in [n] + list(self.genitori.get(n, [])):
            ultimo = None
            for m in ("indizi", "certo"):
                for l in self.attempts(nodo, m):
                    if l.id in self.st.archivi and (ultimo is None or l.indice > ultimo.indice):
                        ultimo = l
            if ultimo is not None and self.st.archivi[ultimo.id] not in scelti:
                scelti.append(self.st.archivi[ultimo.id])
        if not scelti:
            return None
        testo = "ARCHIVI 1\n" + "".join("archivio %s\n" % s for s in scelti) + "fine\n"
        sha = sha256_testo(testo)
        os.makedirs(self.p("eredita"), exist_ok=True)
        f = self.p("eredita", sha + ".txt")
        if not os.path.exists(f):
            durevole.scrivi_durevole(f, testo)
        return sha

    def stima_foglia(self):
        """stima, scaled by the book hints when CONFIG has them (docs/worklog/BOOK_AS_GUIDE.md)."""
        g = libro_guida.guida_di(self)
        return self.stima if g is None else g.avvolgi(self.stima)

    def dividi(self, n, al_tetto=False, figli=None):
        if figli is None:
            figli = self.ist.successori(n)
        g = libro_guida.guida_di(self)
        if g is not None:   # docs/worklog/BOOK_AS_GUIDE.md: the book's choice first
            figli = g.ordina(n, figli)
        righe = [("NODO", [c, n]) for c in figli]
        aperto = self.linea_forzata(n) if al_tetto else None
        if aperto is not None and aperto in figli:
            # CONFIG linea dividi (docs/worklog/MANAGER_STALL.md): the only open child is split in the
            # same step, unless it is a terminal or already a node of G (a transposition keeps its
            # own history there)
            if aperto not in self.G.nodi:
                cl = self.ist.classifica([aperto])[aperto]
                if terminale(cl, self.ist.tratto(aperto), self.cfg.obiettivo, self.cfg.modo) is None:
                    nipoti = self.ist.successori(aperto)
                    if g is not None:
                        nipoti = g.ordina(aperto, nipoti)
                    righe += [("NODO", [c, aperto]) for c in nipoti]
                    traccia.evento("linea_forzata", n, aperto, len(nipoti))
        nn = len({c for t, (c, _) in righe if c not in self.G.nodi})
        if len(self.G) + nn > self.cfg.max_nodi:
            return None
        return righe

    def linea_forzata(self, n):
        """CONFIG linea dividi (docs/worklog/MANAGER_STALL.md): the only open child of node n when n is
        at budget_max or beyond, its last attempt ended unsolved at its budget, it does not
        converge (2.3) and its report left exactly one child APERTO or NON_VISITATO: a split of n
        alone would hand the same search to that child.  None otherwise.  A function of the
        logical state."""
        c = self.cfg
        if getattr(c, "linea", "allunga") != "dividi" or c.dividi != "utile" or self.indizio(n):
            return None
        storia = self.attempts(n, c.modo)
        if not storia:
            return None
        last = storia[-1]
        if self.ultimo_esito(last) != "IGNOTO" or last.budget < c.budget_max or self.finito_prima(last):
            return None
        if self.converge(storia) and last.budget < c.budget_max * c.crescita ** 2:
            return None
        d = self.dati.get(last.id)
        if d is None:
            return None
        aperti = [k for k, v in sorted(d.figli.items()) if v[0] in ("APERTO", "NON_VISITATO")]
        return aperti[0] if len(aperti) == 1 else None

    def decidi_foglia(self, n):
        """The step for open leaf n: [LAVORO] or the NODO lines of a split, or None (exhausted)."""
        c = self.cfg
        modo = "certo" if self.indizio(n) else c.modo
        storia = self.attempts(n, modo)
        if not storia:
            b, t = self.budget_iniziale(n, modo), 1
        else:
            last = storia[-1]
            e = self.ultimo_esito(last)
            if e == "IGNOTO":
                if c.dividi == "utile" and self.finito_prima(last):
                    # the attempt stopped before its budget (archive full, depth, ...): a longer
                    # one would stop at the same point; only a split can go on
                    return self.dividi(n)
                if last.budget >= c.budget_max and last.tabella and last.budget < last.tabella                         and not self.catena_unica():
                    # a chain beyond the cap (CONFIG dividi utile) goes on to its last job, which
                    # reports in full: a split is decided only on a full report
                    b = min(last.tabella, last.budget * c.crescita)
                elif last.budget >= c.budget_max:
                    # at the cap: split, unless the node is converging (then at most two
                    # more attempts beyond the cap) -- docs/worklog/MANAGER_FOR_THE_PILOT.md 2.3;
                    # CONFIG dividi utile: unless a split gives no parallel work
                    if not self.oltre_il_tetto(storia):
                        return self.dividi(n, al_tetto=True)
                    self.traccia_motivo_oltre(n, storia)
                    traccia.evento("oltre_il_massimo", n, last.budget * c.crescita)
                    b = last.budget * c.crescita
                else:
                    b = min(c.budget_max, last.budget * c.crescita)
            else:
                b = last.budget   # NON_PERDE / PERDE whose certificate was lost (M2): run again
            t = last.tentativo + 1
        cont = c.continuazione == "si"
        tabella = prec = None
        if cont and storia and storia[-1].tabella and self.ultimo_esito(storia[-1]) == "IGNOTO" \
                and storia[-1].budget < b <= storia[-1].tabella:
            # docs/worklog/JOB_CONTINUATION.md: the next job of the chain.  Same lemmas and table
            # budget as the previous attempt, a larger budget: the job that the previous one,
            # paused at the end of its budget, becomes when continued.  Its lemmas are those of
            # the chain's first job: the children the chain has certified are in its archive.
            lemmi, tabella, prec = storia[-1].lemmi, storia[-1].tabella, storia[-1].id
            ered = storia[-1].eredita
        else:
            lemmi = None
            ered = self.eredita_per(n)
            if c.lemmi == "si" and any(self.attempts(n, m) for m in ("indizi", "certo")):
                lemmi = self.lemmi_per(n)
            if cont:   # a new chain (or the same job again, M2)
                same = storia and self.ultimo_esito(storia[-1]) != "IGNOTO" and storia[-1].tabella
                tabella = storia[-1].tabella if same else self.tabella_catena(b)
        id_ = id_lavoro(n, c.obiettivo, modo, b, t, lemmi, tabella, ered)
        righe = [id_, n, modo, str(b), str(t), lemmi or "-"]
        if cont or c.eredita == "si":
            righe += [str(tabella) if tabella else "-", prec or "-"]
        if c.eredita == "si":
            righe += [ered or "-"]
        return [("LAVORO", righe)]

    def traccia_motivo_oltre(self, n, storia):
        """docs/worklog/MANAGER_STALL.md: why a node at budget_max or beyond gets a longer attempt
        instead of a split -- converging (2.3) or, with dividi utile, fewer than two open
        children in its last report -- with the states of those children.  Measurement only."""
        if not traccia.attiva():
            return
        last = storia[-1]
        d = self.dati.get(last.id)
        stati = collections.Counter(v[0] for v in d.figli.values()) if d is not None else {}
        aperti = [k for k, v in sorted(d.figli.items()) if v[0] in ("APERTO", "NON_VISITATO")] if d is not None else []
        traccia.evento("motivo_oltre", n, last.budget, int(self.converge(storia)), len(aperti),
                       " ".join("%s:%d" % kv for kv in sorted(stati.items())) or "-",
                       " ".join("%s:%d:%d:%d" % (k, d.figli[k][2], d.figli[k][3], d.figli[k][4]) for k in aperti) or "-",
                       "%d:%d:%d" % (d.pn, d.dn, d.esp) if d is not None else "-")

    def finito_prima(self, lav):
        """An unsolved attempt that used less than its budget: it was stopped by something else
        (archive full, pending results, depth), and so would any longer attempt."""
        d = self.dati.get(lav.id)
        return d is not None and d.esp < lav.budget

    def oltre_il_tetto(self, storia):
        """The latest attempt of a node, at budget_max or beyond, ended unsolved: True for one
        more, longer attempt instead of a split.  CONFIG dividi sempre: a converging node, at
        most two attempts beyond the cap (2.3).  CONFIG dividi utile (docs/worklog/ENGINE_DIAGNOSIS.md):
        also every node whose last attempt left fewer than two open children: a split would
        hand the same search to one child, with nothing kept and nothing run in parallel.
        A function of the logical state."""
        c = self.cfg
        last = storia[-1]
        if self.converge(storia) and last.budget < c.budget_max * c.crescita ** 2:
            return True
        if c.dividi != "utile":
            return False
        d = self.dati.get(last.id)
        if d is None or not d.figli:
            return False
        aperti = sum(1 for stato, _, _, _, _ in d.figli.values() if stato in ("APERTO", "NON_VISITATO"))
        if aperti == 1 and self.linea_forzata(storia[-1].nodo) is not None:
            return False   # CONFIG linea dividi: split the node and its only open child
        return aperti < 2

    def tabella_catena(self, b):
        """Table budget (--espansioni-tabella) of a chain whose first job has budget b: catena x b,
        at most budget_max, at least b; catena 0: budget_max.  The attempts beyond budget_max of a
        converging node (2.3) start chains of their own."""
        c = self.cfg
        if self.catena_unica():
            # docs/worklog/SINGLE_CHAIN.md: one table identity for the node's whole life; the worker's
            # table grows with the expansions, whatever this number (it is only an identity)
            return TABELLA_UNICA
        cap = max(c.budget_max, b)
        if c.dividi == "utile" and b > c.budget_max:
            # the attempts beyond the cap form chains of the same factor (they continue one
            # another), instead of being each a chain of its own
            return b * max(1, c.catena or 4)
        return cap if c.catena == 0 else max(b, min(cap, b * c.catena))

    def converge(self, storia):
        """The last two attempts ended IGNOTO and the smaller of the root's own numbers
        went down with the larger budget: the job's proof or disproof tree is closing."""
        if len(storia) < 2 or any(self.ultimo_esito(l) != "IGNOTO" for l in storia[-2:]):
            return False
        d1, d2 = self.dati.get(storia[-2].id), self.dati.get(storia[-1].id)
        if d1 is None or d2 is None:
            return False
        return min(stretto(d2.pn), stretto(d2.dn)) < min(stretto(d1.pn), stretto(d1.dn))

    def libero(self, n):
        if self.cfg.perdite == "indizio" and self.indizio(n):
            return False   # docs/worklog/ENGINE_DIAGNOSIS.md: a hint is never worked on (no job in mode certo)
        return self.in_volo[n] <= 0 and n not in self.esauriti

    def radice_senza_prova(self, st, np_, pe):
        """CONFIG perdite indizio: "PERDE_INDIZIO" when the hints (database labels of loss, jobs
        ended PERDE_INDIZIO, nodes that the job of a split parent found INDIZIO) together with
        the certified losses refute the root: the root is in the least fixed point of "lost
        if the hints are right" (Superiore.punto_fisso_indizi); None otherwise.  A function
        of the logical state.  (A root that cannot be proved for other reasons -- blocked or
        exhausted nodes -- ends IGNOTO as always, when no job is left: hints are never worked
        on, see libero.)"""
        cache = getattr(self, "_cache_senza_prova", None)
        if cache is not None and cache[0] == self.versione:
            return cache[1]
        indizi = [n for n, s in st.items() if s == APERTO and self.indizio(n)]
        esito = None
        if indizi or pe:
            cattivi = self.G.punto_fisso_indizi(st, pe, indizi)
            if self.G.radice in cattivi:
                esito = "PERDE_INDIZIO"
                traccia.evento("radice_senza_prova", esito, len(indizi), self.n_consumati())
        self._cache_senza_prova = (self.versione, esito)
        return esito

    def traccia_radice(self, st, np_, pe, num=None):
        """docs/worklog/MANAGER_STALL.md: one trace line `radice` with the root's proof and disproof
        numbers and the counts of the upper graph on every new logical state the machine
        evaluates, the first one and the one that closes the root included (so every run writes
        at least one; a decided root shows pn 0 or dn 0).  Calls on an unchanged state are not
        repeated.  Measurement only: computed only with --traccia, written only to the trace
        (never fsynced, never read back), no effect on any decision."""
        if not traccia.attiva():
            return
        chiave = (self.versione, len(self.esauriti))
        if getattr(self, "_radice_tracciata", None) == chiave:
            return
        self._radice_tracciata = chiave
        if num is None:
            num = politica.numeri(self.G, st, np_, pe, self.stima_foglia(), INTERNO, APERTO)
        pn, dn = num.get(self.G.radice, (INF, INF))
        aperti = sum(1 for s in st.values() if s == APERTO)
        divisi = sum(1 for s in st.values() if s == INTERNO)
        traccia.evento("radice", "inf" if pn >= INF else pn, "inf" if dn >= INF else dn, aperti,
                       len(self.G.rilevanti(st, np_, pe)), len(np_), len(pe), divisi,
                       self.n_consumati(), self.n_decisi())

    def non_consumati(self):
        """Decided jobs not consumed yet, in decision order."""
        return [i for i in self.st.ordine_lavori if i not in self.consumati]

    def testa(self):
        """The decided job the logical machine waits for when it cannot decide (None in
        sequenza libera, where nothing is waited for in order)."""
        if self.cfg.sequenza != "fissa" or self.c >= self.n_decisi():
            return None
        if self.consumo_stima():
            return self.coda_stima[0][2]
        return self.st.ordine_lavori[self.c]

    def traccia_nessun_passo(self, st, np_, pe):
        """docs/worklog/MANAGER_STALL.md: the policy found no step while jobs are in flight.  One
        trace line `nessun_passo` per logical state: the head of the sequence and, for every open
        node reachable through undecided nodes, why it gets no job now (flagged by a decided job
        that has its result / is still running, a hint, exhausted, or skipped by the descent).
        With DAMA_GESTORE_DIAGNOSI=1 also one `diag_foglia` line per such node.  Measurement only."""
        if not traccia.attiva():
            return
        chiave = (self.versione, len(self.esauriti), self.n_decisi(), len(self.st.esiti))
        if getattr(self, "_nessun_passo_tracciato", None) == chiave:
            return
        self._nessun_passo_tracciato = chiave
        num = politica.numeri(self.G, st, np_, pe, self.stima_foglia(), INTERNO, APERTO)
        visitati = set(politica._visita(self.G, st, politica._ordinatore(self.G, np_, pe, num),
                                        INTERNO, APERTO))
        attesa = {}
        for i in self.non_consumati():
            attesa.setdefault(self.st.lavori[i].nodo, []).append(i)
        conti = collections.Counter()
        dettaglio = os.environ.get("DAMA_GESTORE_DIAGNOSI") == "1"
        for n in self.G.rilevanti(st, np_, pe):
            if n not in visitati:
                perche = "saltato"
            elif self.cfg.perdite == "indizio" and self.indizio(n):
                perche = "indizio"
            elif n in self.esauriti or self.bloccato(n):
                perche = "esaurito"
            elif n in attesa:
                perche = "segnato_finito" if all(i in self.st.esiti for i in attesa[n]) else "segnato_in_corso"
            else:
                perche = "libero"
            conti[perche] += 1
            if dettaglio:
                p, d = num.get(n, (INF, INF))
                traccia.evento("diag_foglia", n, "inf" if p >= INF else p, "inf" if d >= INF else d, perche,
                               " ".join("%s:%d" % (i[:16], int(i in self.st.esiti)) for i in attesa.get(n, [])) or "-")
        h = self.testa()
        lav = self.st.lavori[h] if h is not None else None
        traccia.evento("nessun_passo", self.n_consumati(), self.n_decisi(),
                       int(self.n_decisi() - self.n_consumati() >= self.cfg.finestra),
                       h[:16] if h else "-", lav.nodo if lav else "-", lav.budget if lav else 0,
                       lav.tentativo if lav else 0, int(h in self.st.esiti) if h else 0,
                       sum(1 for i in self.non_consumati() if i in self.st.esiti),
                       " ".join("%s:%d" % kv for kv in sorted(conti.items())) or "-")

    def decidi(self, st, np_, pe):
        """One step, or None if the policy has nothing to start now."""
        while True:
            num = politica.numeri(self.G, st, np_, pe, self.stima_foglia(), INTERNO, APERTO)
            ordinati = None
            # Keep a turn of ordinary PN selection. The preferred turns also
            # backtrack through every alternative if the better leaves are busy.
            if self.cfg.alternative_x != "parallele" and self.n_decisi() % 4 != 3:
                def ordine_prova(figli):
                    alternative_x.ordina(figli, self.G, num, self.punteggi_x,
                                         forte=self.cfg.alternative_x == "kingsrow")
                ordinati = politica._ordinatore(self.G, np_, pe, num, ordine_prova)
            n = politica.seleziona(self.G, st, np_, pe, num, self.libero, INTERNO, APERTO, ordinati)
            if n is None and self.n_decisi() == self.n_consumati():
                # nothing in flight: any relevant open node with a finite number
                cand = [k for k in self.G.rilevanti(st, np_, pe) if self.libero(k)
                        and (num.get(k, (INF, INF))[0] < INF or num.get(k, (INF, INF))[1] < INF)
                        and not (self.cfg.perdite == "indizio" and self.indizio(k))]
                n = cand[0] if cand else None
            if n is None and self.cfg.speculazione == "si":
                m = politica.seleziona(self.G, st, np_, pe, num, lambda k: k not in self.esauriti,
                                       INTERNO, APERTO)
                if m is not None and self.in_volo[m] > 0 and not self.indizio(m) and not self.bloccato(m):
                    righe = self.dividi(m)
                    if righe:
                        return righe
            if n is None:
                return None
            if ordinati is not None and self.cfg.alternative_x == "fronte":
                righe = self.allarga_mossa(n, st, num, ordinati)
                if righe:
                    return righe
            righe = self.decidi_foglia(n)
            if righe:
                return righe
            self.esauriti.add(n)   # cannot be split within max_nodi

    def allarga_mossa(self, n, st, num, ordinati):
        """Parallelize a promising, expensive cold start through the opponent's replies."""
        c = self.cfg
        pn, dn = num[n]
        if (self.G.nodi[n].tratto == c.obiettivo or not 0 < pn <= dn or pn >= INF
                or self.indizio(n) or any(self.st.lavori_di(n, m) for m in ("indizi", "certo"))):
            return None
        budget = self.budget_iniziale(n, c.modo)
        if budget <= c.budget or budget * 4 < c.budget_max:
            return None
        for p in self.genitori.get(n, ()):
            if (st[p] != INTERNO or self.G.nodi[p].tratto != c.obiettivo
                    or not 0 < num.get(p, (INF, INF))[0] < INF):
                continue
            mosse = ordinati(p)
            if len(mosse) > 1 and mosse[0] == n:
                figli = self.ist.successori(n)
                if len(set(figli).difference(self.G.nodi)) < 2:
                    return None
                righe = self.dividi(n, figli=figli)
                if righe:
                    traccia.evento("allarga_mossa", p, n, budget, pn, dn, len(righe))
                return righe
        return None

    def applica_passo(self, righe):
        k = self.st.passi
        for v in self.reg.gruppo_passo(k, self.n_consumati(), righe):
            self.st.applica(v)
        self.passi_scritti += 1
        archi = [cc for t, cc in righe if t == "NODO"]
        for t, cc in righe:
            if t == "LAVORO":
                self.in_volo[cc[1]] += 1
                self.coda_fisica.append(cc[0])
                if self.consumo_stima():
                    self.accoda_stima(cc[0])
                traccia.evento("decisione", cc[0][:16], cc[1], cc[2], cc[3], cc[4], self.n_consumati())
        if archi:
            nuovi = list(dict.fromkeys(f for f, _ in archi if f not in self.G.nodi))
            with traccia.fase("classifica", len(nuovi)):
                cl = self.ist.classifica(nuovi)
            for f in nuovi:
                self.G.aggiungi(f, None, cl[f])
            for f, gen in archi:
                lst = self.genitori.setdefault(f, [])
                if gen not in lst:
                    lst.append(gen)
            for gen in dict.fromkeys(gen for _, gen in archi):
                self.G.segna_interno(gen)
            for f in nuovi:
                for tipo, cert, id_ in self.figli_di.get(f, []):
                    self.richiedi(cert, f, tipo, id_, figlio=True)
            self.versione += 1
            traccia.evento("divisione", archi[0][1], len(archi), self.n_consumati())

    # ------------------------------------------------------------ the logical machine

    def avanza(self):
        """Advance the logical machine as far as possible without waiting; an exit
        code when the run is over, else None."""
        while True:
            if self.cfg.sequenza == "libera":
                while self.da_consumare:
                    id_ = self.da_consumare.popleft()
                    if id_ not in self.consumati and id_ in self.st.esiti:
                        self.consuma(id_)
            if not self.risolvi_requisiti():
                return None
            fatti, st, np_, pe = self.valuta()
            self.traccia_radice(st, np_, pe)   # every new logical state, the first and the last included
            with traccia.fase("chiudi_radice"):
                tipo, sha = self.chiudi_radice(fatti, st, np_, pe)
            if tipo is not None:
                self.fine_risolta(tipo, sha, st)
                return ESCE_RISOLTO
            if self.cfg.perdite == "indizio":
                # docs/worklog/ENGINE_DIAGNOSIS.md: the hints say that the root cannot be proved NON_PERDE.
                # The run ends here (a function of the logical state only); certifying the
                # loss in mode `certo` is another problem, started on purpose (perdite certifica).
                fine = self.radice_senza_prova(st, np_, pe)
                if fine is not None:
                    self.rapporto(fine, None, st, self.situazioni(st, np_, pe))
                    return ESCE_IGNOTO
            if self.cfg.sequenza == "libera":
                self.annulla_inutili(st, np_, pe)
            if self.n_decisi() - self.n_consumati() < self.cfg.finestra:
                with traccia.fase("pianifica"):
                    righe = self.decidi(st, np_, pe)
                if righe:
                    self.applica_passo(righe)
                    continue
            if self.cfg.sequenza == "fissa" and self.c < self.n_decisi():
                id_ = self.testa()
                if id_ in self.st.esiti:
                    self.consuma(id_)
                    continue
                self.traccia_nessun_passo(st, np_, pe)
                return None
            if self.n_decisi() == self.n_consumati():
                self.rapporto("IGNOTO", None, st, self.situazioni(st, np_, pe))
                return ESCE_IGNOTO
            self.traccia_nessun_passo(st, np_, pe)
            return None

    def annulla_inutili(self, st, np_, pe):
        """sequenza libera only: a decided job whose node is no longer reachable from
        the root through undecided nodes is cancelled (ESITO ANNULLATO).  Not in
        sequenza fissa: there a result that exists or not depending on timing would
        change the deterministic sequence of the logical machine."""
        if self.cache_val is None or getattr(self, "_annullati_versione", None) == self.versione:
            return
        self._annullati_versione = self.versione
        vivi, coda = {self.G.radice}, [self.G.radice]
        while coda:
            k = coda.pop()
            if k in np_ or k in pe or st[k] != INTERNO:
                continue
            for c in self.G.nodi[k].succ:
                if c not in vivi:
                    vivi.add(c)
                    coda.append(c)
        for id_ in self.st.ordine_lavori:
            if id_ in self.st.esiti:
                continue
            n = self.st.lavori[id_].nodo
            if n in vivi and n not in np_ and n not in pe:
                continue
            h = self.attivi.pop(id_, None)
            if h is not None:
                self.esec.annulla(h)
                shutil.rmtree(self.cartella_tmp(id_), ignore_errors=True)
                traccia.evento("fine", id_[:16], 0, 0, 0, 0, None, "annullato", len(self.attivi))
            elif os.path.isdir(self.p("lavori", id_)):
                continue  # a complete result in place: collected normally
            self.scrivi([("ESITO", [id_, "ANNULLATO", "-", "-"])])
            traccia.evento("annullato", id_[:16], n)
            self.da_consumare.append(id_)

    def ferma_lavori(self):
        """Jobs still running when the run ends (root closed while jobs were in flight):
        killed, and their temporary folders removed (a restart would remove them anyway).
        Paused sessions are abandoned."""
        for id_ in list(self.attivi):
            contabilita.ferma(self, id_, self.attivi.pop(id_), 'fine_esecuzione')
            shutil.rmtree(self.cartella_tmp(id_), ignore_errors=True)
        for id_ in list(self.sessioni):
            self.abbandona(id_, "fine")
        self.catene.chiudi()

    # ------------------------------------------------------------ paused sessions
    # docs/worklog/JOB_CONTINUATION.md.  A job whose budget may still grow within its chain runs
    # as a `sessione` of the fork server: at the end of its budget it writes its files as any
    # job and stays paused where its search stopped.  The next job of the chain (LAVORO with
    # `prec` = that job) continues it instead of starting again.  Which sessions are kept is a
    # matter of memory only: a job whose session is gone runs from the start, with the same files.

    def sessioni_attive(self):
        from .esecutore import EsecutoreServizio
        return self.cfg.continuazione == "si" and self.max_sessioni > 0 and isinstance(self.esec, EsecutoreServizio)

    def modo_avvio(self, id_, lav):
        if not self.sessioni_attive() or not lav.tabella:
            return {}
        s = self.sessioni.pop(lav.prec, None) if lav.prec else None
        if s is not None:
            traccia.evento("continua", id_[:16], lav.prec[:16], s.memoria_kib, int(s.viva))
        return {"sospendibile": self.continua_nella_catena(lav), "sessione": s}

    def memoria_sessioni_gb(self, salvo=None, includi_chiusure=True):
        in_chiusura = getattr(self.esec, "memoria_in_chiusura_kib", lambda: 0)() if includi_chiusure else 0
        return (sum(s.memoria_kib for i, s in self.sessioni.items() if i != salvo) + in_chiusura) / float(1 << 20)

    def abbandona(self, id_, motivo):
        s = self.sessioni.pop(id_, None)
        if s is not None:
            self.esec.abbandona(s)
            traccia.evento("abbandono", id_[:16], motivo, s.memoria_kib)

    def prossimo_oltre(self, id_):
        """True when the next attempt of the node of job id_ (consumed, latest attempt of its
        node and mode) cannot continue it: a split, or a budget beyond its table budget.  The
        same rule as decidi_foglia, on the logical state."""
        lav = self.st.lavori[id_]
        storia = self.attempts(lav.nodo, lav.modo)
        if not storia or storia[-1].id != id_ or self.ultimo_esito(lav) != "IGNOTO":
            return True
        c = self.cfg
        if c.dividi == "utile" and self.finito_prima(lav):
            return True
        if lav.budget >= c.budget_max and lav.tabella and lav.budget < lav.tabella and not self.catena_unica():
            b = min(lav.tabella, lav.budget * c.crescita)
        elif lav.budget >= c.budget_max:
            if not self.oltre_il_tetto(storia):
                return True
            b = lav.budget * c.crescita
        else:
            b = min(c.budget_max, lav.budget * c.crescita)
        return b > (lav.tabella or 0)

    def inutile(self, id_):
        """A paused session that no job will continue."""
        motivo = self.motivo_inutile(id_)
        if motivo:
            traccia.evento("sessione_inutile", id_[:16], motivo)
        return bool(motivo)

    def motivo_inutile(self, id_, sessione=True):
        lav = self.catene.lavoro(id_)
        if sessione and not self.continua_nella_catena(lav):
            return "fine_catena"
        for l in self.st.lavori_di(lav.nodo, lav.modo):
            if l.tentativo > lav.tentativo:
                return "successore_diverso" if l.prec != id_ else None
        if self.cache_val is not None:
            _, st, np_, pe = self.cache_val[1:]
            n = lav.nodo
            if n in np_ or n in pe or st.get(n) != APERTO or n in self.esauriti or self.bloccato(n):
                return "stato_logico"
            if getattr(self.cfg, 'ferma_anticipi', 'no') == 'si' and self.cache_val[0] == self.versione:
                # A leaf may remain open outside the current frontier. A later split can
                # reconnect it: this is a physical cost heuristic, never a logical discard.
                # The already-decided successor above still retains its session.
                cache = getattr(self, '_sessioni_rilevanti', None)
                if cache is None or cache[0] != self.versione:
                    cache = self._sessioni_rilevanti = (self.versione, set(self.G.rilevanti(st, np_, pe)))
                if n not in cache[1]:
                    return 'non_raggiungibile'
        if sessione and id_ in self.consumati and self.prossimo_oltre(id_):
            return "prossimo_oltre"
        return None

    def ordine_sessioni(self):
        """Sessions from the least to the most promising: no longer useful first, then by the
        rank of their node in the selection order of the policy (2.2, flags ignored), then
        larger first."""
        if self.cache_ordine is None or self.cache_ordine[0] != self.versione:
            rango = {}
            if self.cache_val is not None:
                _, st, np_, pe = self.cache_val[1:]
                num = politica.numeri(self.G, st, np_, pe, self.stima_foglia(), INTERNO, APERTO)
                rango = politica.ordine_foglie(self.G, st, np_, pe, num, INTERNO, APERTO)
            self.cache_ordine = (self.versione, rango)
        rango = self.cache_ordine[1]
        chiave = {i: (0 if self.inutile(i) else 1, -rango.get(self.catene.lavoro(i).nodo, len(rango) + 1),
                      -s.memoria_kib, i) for i, s in self.sessioni.items()}
        if self.gestione_sessioni == "costo":
            for i, s in self.sessioni.items():
                lav = self.catene.lavoro(i)
                try:
                    spese = max(0, int(s.dati[0]))
                except (IndexError, ValueError, TypeError):
                    spese = lav.budget
                continua = any(l.prec == i for l in self.st.lavori_di(lav.nodo, lav.modo)
                               if l.tentativo > lav.tentativo)
                chiave[i] = (0 if self.inutile(i) else 1, spese / max(1, s.memoria_kib),
                             int(continua), -rango.get(lav.nodo, len(rango) + 1), i)
        return sorted(self.sessioni, key=lambda i: chiave[i])

    def gestisci_sessioni(self):
        """Dead sessions forgotten, useless ones abandoned, then at most `max_sessioni` and, with
        --memoria-gb, room for the jobs in flight (the least promising go first)."""
        if not self.sessioni:
            self.traccia_sessioni()
            return
        for id_ in list(self.sessioni):
            s = self.sessioni[id_]
            if not s.viva:
                del self.sessioni[id_]
                traccia.evento("sessione_persa", id_[:16])
            elif self.inutile(id_):
                self.abbandona(id_, "inutile")
        if self.prova_abbandoni > 0:
            import random
            for id_ in list(self.sessioni):
                if random.random() < self.prova_abbandoni:
                    self.abbandona(id_, "prova")
        if len(self.sessioni) > self.max_sessioni:
            for id_ in self.ordine_sessioni()[:len(self.sessioni) - self.max_sessioni]:
                self.abbandona(id_, "numero")
        if self.memoria_gb and self.tetto is None:
            ordine = None
            while self.sessioni and self.uso_memoria(prevista=True) > self.memoria_gb:
                ordine = ordine or self.ordine_sessioni()
                self.abbandona(ordine.pop(0), "memoria")
        self.traccia_sessioni()

    def traccia_sessioni(self):
        v = (len(self.sessioni), sum(s.memoria_kib for s in self.sessioni.values()))
        if v != self.sessioni_tracciate:
            self.sessioni_tracciate = v
            traccia.evento("sessioni", v[0], v[1])

    def uso_memoria(self, salvo=None, prevista=False):
        """GB: jobs in flight (model), checks in flight, paused sessions (measured)."""
        def costo(i):
            lav = self.catene.lavoro(i)
            return self.memoria_tentativo(lav, self.budget_riservato(lav))
        uso = sum(max(costo(i),
                      getattr(h, "memoria_minima_kib", 0) / float(1 << 20))
                  for i, h in list(self.attivi.items()) + list(self.anticipati.items()))
        uso += self.memoria_sessioni_gb(salvo, not prevista)
        if self.catene.attivo():
            uso += sum(max(0, costo(i) - s.memoria_kib / float(1 << 20))
                       for i, s in self.sessioni.items() if i != salvo)
        uso += 0.4 * len(self.in_verifica)
        # A batch cgroup may cover several managers. A lease charges only
        # this manager's process tree, in addition to its own model.
        m = self.misura.gb() if self.memoria_gb and self.tetto is None else None
        if m is not None:
            # measured non-reclaimable memory of the job's cgroup (gestore/memoria.py): also what
            # the model does not count (manager, server, checks, a worker above its model).
            # Memory the model leaves out on purpose leaves the measurement as well: the
            # session a job continues (its memory becomes the job's) and, for `prevista`,
            # sessions already abandoned and being released.
            if salvo is not None and salvo in self.sessioni:
                m -= self.sessioni[salvo].memoria_kib / float(1 << 20)
            if prevista:
                m -= getattr(self.esec, "memoria_in_chiusura_kib", lambda: 0)() / float(1 << 20)
            uso = max(uso, m)
        elif self.memoria_gb and (self.tetto is not None or
                                  getattr(self, "cfg", None) is not None and self.sessioni_attive()):
            uso += self.fuori_modello_gb()
            # a job above its model (measured with its children at the last sample) counts
            # what it holds: the model is an estimate, the measurement a floor
            pid = getattr(self.esec, "pid", lambda h: None)
            mis = getattr(getattr(self, "fuori", None), "misurati", {})
            for i, h in list(self.attivi.items()) + list(self.anticipati.items()):
                m = mis.get(pid(h))
                if m is not None:
                    uso += max(0.0, m - max(costo(i), getattr(h, "memoria_minima_kib", 0) / float(1 << 20)))
        return uso

    def fuori_modello_gb(self):
        """docs/worklog/SINGLE_CHAIN.md: without a memory cgroup of the job, the measured memory of the
        manager's process tree outside the processes the model charges (manager, fork server,
        reporters, checks): added to the model, sampled every few seconds."""
        if getattr(self, "fuori", None) is None:
            from .memoria import FuoriModello
            self.fuori = FuoriModello()
        e = self.esec
        pid = getattr(e, "pid", lambda h: None)
        modellati = {pid(h) for h in list(self.attivi.values()) + list(self.anticipati.values())}
        modellati |= {s.pid for s in self.sessioni.values()}
        modellati |= {s.pid for s in getattr(e, "in_chiusura", {}).values()}
        return self.fuori.gb(modellati)

    def budget_riservato(self, lav):
        """The budget whose memory a job (or the session it leaves) is charged at admission.
        Without --anticipa: its own.  With --anticipa (the chain runs ahead, MANAGER_REVIEW):
        the chain's end, so that a new chain is opened only if it could be run to its end --
        the table budget of a chain, or with a single chain budget_max (the run-ahead stops
        there; beyond it each attempt is charged its own budget).  Charging only the next step
        was tried and removed (docs/worklog/SINGLE_CHAIN.md 2.3, job 36834): the chains run ahead
        filled the memory and starved the decided jobs."""
        if not (self.catene.attivo() and lav.tabella):
            return lav.budget
        if self.catena_unica():
            return max(lav.budget, self.cfg.budget_max)
        return lav.tabella

    def memoria_libera_per(self, id_):
        """--memoria-gb with sessions: the paused sessions count as well; to make room the
        least promising are abandoned (never the one this job continues, whose memory
        becomes the job's).  Still only when jobs start, never which jobs."""
        if not self.memoria_gb:
            return True
        if self.tetto is not None:
            def entra():
                uso = self.uso_memoria()
                # Removing a paused reservation and adding it back in a different
                # sum can differ by rounding even when the charge is identical.
                return self.memoria_dopo(id_, uso) <= max(uso, self.memoria_gb) + 1e-9
            if entra():
                return True
            if id_ not in self.st.lavori:
                return False      # run-ahead: only within the lease
            # A lowered lease alone never drops sessions (gestisci_sessioni). A decided job
            # that does not fit makes room as without a lease; with nothing in flight it
            # starts anyway, or a lease below the paused sessions would stop the run for ever.
            # The head of the sequence is what the logical machine waits for: open chains
            # give way to it even with work in flight (job 37084: run-ahead continuations,
            # which reuse a paid reservation, kept a new head chain out for 85 s).
            salvo = self.catene.lavoro(id_).prec
            testa = id_ == self.testa()
            ordine = None
            while not entra():
                if self.catene.attivo() and (self.attivi or self.anticipati) and not testa:
                    return False
                ordine = ordine if ordine is not None else [i for i in self.ordine_sessioni() if i != salvo]
                if not ordine:
                    break
                self.abbandona(ordine.pop(0), "memoria")
            return entra() or self.niente_in_volo()
        lav = self.catene.lavoro(id_)
        salvo = lav.prec if lav.prec in self.sessioni else None
        need = self.memoria_tentativo(lav, self.budget_riservato(lav))
        if salvo is not None:
            need = max(need, self.sessioni[salvo].memoria_kib / float(1 << 20))
        ordine = None
        while self.uso_memoria(salvo, prevista=True) + need > self.memoria_gb:
            altre = [i for i in self.sessioni if i != salvo]
            if not altre:
                break
            if self.catene.attivo() and (self.attivi or self.anticipati):
                break   # keep open chains while something runs: a chain that ends makes room
            # (with nothing running, waiting could last for ever: a kept session that is
            # neither continued nor run ahead would block every new chain)
            ordine = ordine or [i for i in self.ordine_sessioni() if i != salvo]
            self.abbandona(ordine.pop(0), "memoria")
        if self.niente_in_volo():
            return True
        return self.uso_memoria(salvo) + need <= self.memoria_gb

    def niente_in_volo(self):
        return not self.attivi and not self.anticipati and not self.in_verifica \
            and not getattr(self.esec, "in_chiusura", {})

    def memoria_dopo(self, id_, uso):
        """Estimate after one physical launch, crediting the session it continues."""
        lav = self.catene.lavoro(id_)
        need = self.memoria_tentativo(lav, self.budget_riservato(lav))
        s = self.sessioni.get(lav.prec)
        if s is None:
            return uso + need
        return self.uso_memoria(lav.prec) + max(need, s.memoria_kib / float(1 << 20))

    def dopo_la_fine(self, id_, fine, continuato=False):
        """A job ended paused: its session is kept if a job may continue it."""
        s = getattr(fine, "sessione", None)
        if continuato or s is not None:
            # measurement: the job's run continued a paused session (1) or started from scratch (0)
            traccia.evento("esito_sessione", id_[:16], int(continuato), int(s is not None), fine.codice)
        if s is None:
            return
        tieni = self.sessioni_attive() and self.st.esiti.get(id_, ("?",))[0] == "IGNOTO" and not self.inutile(id_)
        traccia.evento("sospeso", id_[:16], s.memoria_kib, " ".join(s.dati), int(tieni))
        if tieni:
            self.sessioni[id_] = s
        else:
            self.esec.abbandona(s)

    def situazioni(self, st, np_, pe):
        out = {}
        for n in self.G.rilevanti(st, np_, pe):
            if self.bloccato(n):
                out[n] = ("bloccato",)
            elif n in self.esauriti:
                out[n] = ("esaurito",)
            elif self.indizio(n):
                out[n] = ("indizio",)
            else:
                out[n] = ("lavoro",)
        return out

    # ------------------------------------------------------------ the physical loop

    def prossimo_fisico(self):
        """Choose execution order without changing LAVORO or the logical cursor."""
        if self.tetto is not None:
            testa = self.testa()
            if testa in self.coda_fisica and testa not in self.st.esiti and testa not in self.attivi:
                return testa
        if self.gestione_sessioni == "costo" or self.catene.attivo():
            # (run-ahead reserves memory for open chains: a decided continuation must not
            # wait behind a new chain that waits for that memory)
            for id_ in self.coda_fisica:
                lav = self.st.lavori[id_]
                s = self.sessioni.get(lav.prec)
                if id_ not in self.st.esiti and s is not None and s.viva:
                    return id_
        return self.coda_fisica[0]

    def prepara(self, id_):
        """Before launching: a lemma file the job needs must be intact."""
        libro_guida.guida_di(self)  # includes changes made after the initial cached read
        lav = self.st.lavori[id_]
        if lav.eredita:
            # docs/worklog/ENGINE_DIAGNOSIS.md: the list file intact, every archive it names present.  (The
            # archive must match its content address too: it can affect hints and decisions,
            # including a PERDE_INDIZIO with no certificate for the checker to reject.)
            f = self.p("eredita", lav.eredita + ".txt")
            ok = os.path.exists(f) and durevole.sha256_file(f) == lav.eredita
            nomi = self.archivi_eredita(lav.eredita) if ok else []
            ok = ok and bool(nomi) and all(os.path.isfile(self.p("archivi", s + ".bin")) and
                                          durevole.sha256_file(self.p("archivi", s + ".bin")) == s for s in nomi)
            if not ok:
                self.allarme("archivi_mancanti", id_, lav.eredita)
                self.scrivi([("ESITO", [id_, "ERRORE", "-", "-"])])
                if self.cfg.sequenza == "libera":
                    self.da_consumare.append(id_)
                return False
        if not lav.lemmi:
            return True
        f = self.p("lemmi", lav.lemmi + ".txt")
        ok = os.path.exists(f) and hashlib.sha256(open(f, "rb").read()).hexdigest() == lav.lemmi
        ok = ok and all(self.cert_path(s) is not None for s in self.certificati_lemmi(lav.lemmi))
        if not ok:
            self.allarme("lemmi_mancanti", id_, lav.lemmi)
            self.scrivi([("ESITO", [id_, "ERRORE", "-", "-"])])
            if self.cfg.sequenza == "libera":
                self.da_consumare.append(id_)
        return ok

    def passo_fisico(self):
        if self.tetto is not None:
            self.aggiorna_tetto()
        self.catene.adotta()
        self.catene.annulla_inutili()
        if self.gestione_sessioni == "costo":
            # Reap completed attempts before admission: their active reservation
            # must not evict another session while the finished reply is waiting.
            self.raccogli_fisici()
        while self.da_verificare and self.occupati() < self.processi:
            if self.tetto is not None and self.uso_memoria() + 0.4 > self.memoria_gb and not self.niente_in_volo():
                break
            self.lancia_verifica(self.da_verificare.pop(0))
        if self.tetto is None:
            self.catene.avvia()
        testa_ferma = self.avvia_decisi()
        if self.tetto is not None:
            # At small leases a run-ahead job can hide the entire logical
            # queue. Keep the same candidates and use only spare capacity,
            # and none while the head waits for memory (it would take what frees up).
            if not testa_ferma:
                self.catene.avvia()
            self.tetto.pubblica(self.domanda_tetto)
        self.esec.attendi(0.02)
        self.raccogli_fisici()

    def avvia_decisi(self):
        """Launch decided jobs; True if the head of the sequence waits for memory."""
        while self.coda_fisica and self.occupati() < self.processi:
            id_ = self.prossimo_fisico()
            if id_ not in self.st.esiti and id_ not in self.attivi and not os.path.isdir(self.p("lavori", id_)) \
                    and not self.memoria_libera_per(id_):
                # memory admission (--memoria-gb): wait for a job to end
                return self.tetto is not None and id_ == self.testa()
            self.coda_fisica.remove(id_)
            if id_ in self.st.esiti or id_ in self.attivi or id_ in self.anticipati:
                continue
            if os.path.isdir(self.p("lavori", id_)):
                self.registra(id_)        # an earlier result in place (M4)
                continue
            if self.prepara(id_):
                self.lancia(id_)

    def aggiorna_tetto(self):
        if self.tetto.aggiorna():
            self.processi, self.memoria_gb = self.tetto.limiti
            traccia.evento("tetto", self.processi, self.memoria_gb, self.occupati())

    def domanda_tetto(self):
        pronti = [i for i in self.coda_fisica if i not in self.st.esiti and i not in self.attivi
                  and i not in self.anticipati and not os.path.isdir(self.p("lavori", i))]
        domanda = len(self.attivi) + len(self.in_verifica) + len(self.da_verificare) + len(pronti)
        uso = self.uso_memoria()
        if self.da_verificare:
            prossima = uso + 0.4
        elif pronti:
            # Use the physical queue's continuation preference, without mutating it.
            i = self.prossimo_fisico()
            prossima = self.memoria_dopo(i if i in pronti else pronti[0], uso)
        else:
            prossima = uso
        return self.occupati(), domanda, uso, prossima

    def raccogli_fisici(self):
        for sha in sorted(self.in_verifica):
            self.controlla_verifica(sha)
        for id_ in sorted(self.attivi):
            fine = self.esec.controlla(self.attivi[id_])
            if fine is None:
                continue
            continuato = bool(getattr(self.attivi[id_], "continuazione", False))
            del self.attivi[id_]
            ru = fine.ru
            traccia.evento("fine", id_[:16], "%.4f" % (fine.wall or 0), "%.4f" % (ru.ru_utime if ru else 0),
                           "%.4f" % (ru.ru_stime if ru else 0), ru.ru_maxrss if ru else 0,
                           fine.codice, fine.segnale, len(self.attivi))
            if self.concludi(id_, fine):
                self.coda_fisica.appendleft(id_)
            elif self.cfg.sequenza == "libera" and id_ in self.st.esiti:
                self.da_consumare.append(id_)   # also ESITO ERRORE after K interruptions
            # concludi may pack and remove the folder. Its files remain available via packs;
            # the measurement is instead taken inside chiudi_cartella, before registration.
            self.dopo_la_fine(id_, fine, continuato)
        self.catene.raccogli()
        self.gestisci_sessioni()

    def esegui(self):
        with traccia.fase("avvio"):
            self.avvia()
            if self.tetto is not None:
                if self.cfg.sequenza != "fissa":
                    raise Fermata(ESCE_USO, "--tetto richiede sequenza fissa")
                self.aggiorna_tetto()
                if self.tetto.limiti is None:
                    raise Fermata(ESCE_USO, "--tetto: file iniziale mancante o non valido")
            if self.cfg.oracolo_x is not None:
                try:
                    punteggi, sha = libro_guida.leggi(self.p("oracolo-x.txt"))
                except (OSError, UnicodeDecodeError, libro_guida.ErroreLibro) as e:
                    raise Fermata(ESCE_ALLARME, "oracolo-x.txt: %s" % e)
                if sha != self.cfg.oracolo_x:
                    raise Fermata(ESCE_ALLARME, "oracolo-x.txt diverso da quello di CONFIG")
                self.punteggi_x = punteggi
        traccia.evento("inizio", "%.3f" % __import__("time").time(), os.getpid(), self.g, self.processi,
                       type(self.esec).__name__, "pn", self.cfg.sequenza, self.cfg.finestra)
        with traccia.fase("onda_iniziale"):
            if not self.st.nodi:
                self.onda_iniziale()
        with traccia.fase("costruisci_superiore"):
            self.costruisci_superiore()
        with traccia.fase("raccolta_iniziale"):
            self.inizializza()
        try:
            while True:
                r = self.avanza()
                if r is not None:
                    self.forse_istantanea(forza=True)   # the next start replays nothing
                    return r
                self.forse_istantanea()
                self.passo_fisico()
        finally:
            self.ferma_lavori()
            self.ferma_verifiche()
