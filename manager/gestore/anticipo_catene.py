"""Physical run-ahead within an immutable chain; no journal writes or usable facts.

The ordinary logical machine must decide the exact content-addressed LAVORO before
any speculative folder is registered. Losing all this state changes only cost.
"""
import os
import shutil

from . import contabilita, traccia
from .principale import Lavoro, EsitoNonValido, id_lavoro


class AnticipoCatene:
    def __init__(self, g):
        self.g = g
        self.lavori = {}

    def attivo(self):
        return self.g.anticipa_attivo and self.g.cfg.sequenza == "fissa" and self.g.sessioni_attive()

    def lavoro(self, id_):
        return self.g.st.lavori.get(id_) or self.lavori[id_]

    def successivo(self, id_):
        g = self.g
        last = self.lavoro(id_)
        if not g.continua_nella_catena(last) or g.inutile(id_):
            return None
        if g.catena_unica() and last.budget >= g.cfg.budget_max:
            return None   # docs/worklog/SINGLE_CHAIN.md: from the cap on, split or not is decided on the full report
        folder = g.p("lavori", id_)
        try:
            from .continuo import leggi_figli
            if id_ in g.st.esiti:
                esito, dati = g.st.esiti[id_][0], g.dati.get(id_)
            else:
                esito = g.leggi_esito(folder, last)[0]
                with open(os.path.join(folder, "figli.txt")) as f:
                    dati = leggi_figli(f.read())
            if esito != "IGNOTO" or dati is None or dati.esp < last.budget:
                return None
        except (OSError, UnicodeError, EsitoNonValido):
            return None
        budget = min(last.tabella, last.budget * g.cfg.crescita)
        if last.budget < g.cfg.budget_max:
            budget = min(budget, g.cfg.budget_max)
        if g.catena_unica() and budget >= g.cfg.budget_max:
            # docs/worklog/SINGLE_CHAIN.md 2.6: the attempt at the cap reports in full and stays paused
            # with a table of up to the cap until the logical machine decides split or longer;
            # run ahead, 23 such sessions held 124 GiB at full frontier (job 36847)
            return None
        t = last.tentativo + 1
        nid = id_lavoro(last.nodo, g.cfg.obiettivo, last.modo, budget, t, last.lemmi, last.tabella, last.eredita)
        if nid in g.st.lavori or nid in g.anticipati or os.path.isdir(g.p("lavori", nid)):
            return None
        return Lavoro(nid, last.nodo, last.modo, budget, t, last.onda, last.lemmi,
                      tabella=last.tabella, prec=id_, eredita=last.eredita)

    def avvia(self):
        g = self.g
        if not self.attivo():
            return
        # Sessions that just reported go on before another chain is opened.
        for id_ in sorted(g.sessioni):
            if g.occupati() >= g.processi:
                return
            lav = self.successivo(id_)
            if lav is None:
                continue
            self.lavori[lav.id] = lav
            if g.memoria_libera_per(lav.id):
                g.lancia(lav.id, lav)
                traccia.evento("anticipo_definizione", lav.id[:16], lav.nodo, lav.modo, lav.budget, lav.tentativo)

    def adotta(self):
        g = self.g
        for id_ in list(g.anticipati):
            if id_ in g.st.lavori:
                g.attivi[id_] = g.anticipati.pop(id_)
                traccia.evento("anticipo_adottato", id_[:16])
        for id_ in list(self.lavori):
            if id_ in g.st.lavori:
                del self.lavori[id_]   # the journal now owns the only descriptor

    def annulla_inutili(self):
        """Unplanned work has no logical result to preserve. Decided work is never killed
        here, even when its node is irrelevant: the fixed sequence still needs its result."""
        g = self.g
        if getattr(g.cfg, 'ferma_anticipi', 'no') != 'si':
            return
        for id_, h in list(g.anticipati.items()):
            if id_ in g.st.lavori or not g.motivo_inutile(id_, sessione=False):
                continue
            if g.esec.controlla(h) is not None:
                continue  # normal collection also releases a session already reported paused
            contabilita.ferma(g, id_, h, 'anticipo_inutile')
            traccia.evento('anticipo_incompleto', id_[:16], self.lavori[id_].budget)
            traccia.evento('anticipo_annullato', id_[:16])
            shutil.rmtree(g.cartella_tmp(id_), ignore_errors=True)
            del g.anticipati[id_]

    def raccogli(self):
        g = self.g
        for id_ in sorted(g.anticipati):
            h = g.anticipati[id_]
            fine = g.esec.controlla(h)
            if fine is None:
                continue
            del g.anticipati[id_]
            ru = fine.ru
            traccia.evento("fine", id_[:16], "%.4f" % (fine.wall or 0), "%.4f" % (ru.ru_utime if ru else 0),
                           "%.4f" % (ru.ru_stime if ru else 0), ru.ru_maxrss if ru else 0,
                           fine.codice, fine.segnale, len(g.attivi), "anticipo")
            if fine.codice is None:
                shutil.rmtree(g.cartella_tmp(id_), ignore_errors=True)
                continue
            g.chiudi_cartella(id_, fine)
            traccia.evento("esito_sessione", id_[:16], int(h.continuazione), int(fine.sessione is not None), fine.codice)
            if fine.sessione is not None:
                g.sessioni[id_] = fine.sessione
            try:
                from .continuo import leggi_figli
                with open(g.p("lavori", id_, "figli.txt")) as f:
                    esp = leggi_figli(f.read()).esp
            except (OSError, UnicodeError):
                esp = self.lavori[id_].budget
            traccia.evento("anticipo_misura", id_[:16], esp, int(h.continuazione),
                           ru.ru_utime if ru else 0, ru.ru_stime if ru else 0)
            traccia.evento("anticipo_completo", id_[:16])

    def chiudi(self):
        g = self.g
        for id_, h in list(g.anticipati.items()):
            contabilita.ferma(g, id_, h, 'anticipo_scartato')
            traccia.evento("anticipo_incompleto", id_[:16], self.lavori[id_].budget)
            shutil.rmtree(g.cartella_tmp(id_), ignore_errors=True)
            del g.anticipati[id_]
        # Completed unplanned folders stay recoverable, like wave anticipations.
        # Never unlink a generation-independent folder during an exclusion's cleanup.
