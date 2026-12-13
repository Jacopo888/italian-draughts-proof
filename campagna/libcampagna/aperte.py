"""docs/CAMPAIGN.md 28: `aperte.tsv`, the attempts of the parallel stage that did not close, for the study
of WHY an exit does not close in 15 or 30 minutes.  Rewritten by the guide after every parallel outcome
(atomically; read-only for everybody else).  One line per attempt that ended without a proof, for every
exit that had one (closed later or not, in the current skeleton or not).  Nothing here is deleted: the
attempt's folder keeps esito.txt, statistiche.txt, configurazione.txt, taglia.txt, soglia.txt and
u/parallel.tsv compressed (.zst, or .gz without zstd on the node).
"""
import os

from . import durevole, soglia as SO

COLONNE = ("uscita", "stato_uscita", "prossima_soglia", "tentativo", "soglia_min", "taglia", "core", "tabella_mib",
           "archivio_mib", "secondi", "esito", "motivo", "espansioni", "picco_rss_gb", "archivio_record", "cartella")


def _kv(percorso):
    out = {}
    try:
        for r in open(percorso, errors="replace"):
            k, _, v = r.strip().partition(" ")
            out.setdefault(k, v)
    except OSError:
        pass
    return out


def righe(stadio):
    c = stadio.c
    st, cfg = c.st, c.cfg
    try:
        dentro = set(c.bersagli())
    except (RuntimeError, OSError, ValueError):
        dentro = set()
    oltre = set(SO.oltre_soglia(dentro, st, cfg)) if SO.ordine_soglie(cfg) else set()
    out = []
    for u in sorted(st.parallelo):
        esiti = [e for e in st.esiti.get(u, []) if e[0] == "P"]
        tent = list(zip(st.parallelo[u], esiti))
        if all(e[1] == "NON_PERDE" for _, e in tent):
            continue
        if st.prova(u):
            stato = "chiusa"
        elif u not in dentro:
            stato = "fuori_scheletro"
        elif st.da_verificare(u):
            stato = "da_verificare"
        elif u in oltre:
            stato = "oltre_soglia"
        else:
            stato = st.stato(u, cfg["max_errori"])
        prox = SO.prossima_soglia(st, cfg, u) if SO.ordine_soglie(cfg) and stato not in ("chiusa", "fuori_scheletro") else None
        for (k, core, sec, _, motivo), e in tent:
            if e[1] == "NON_PERDE":
                continue
            d = next((x for x in stadio.cartelle(u, k) if os.path.isdir(x)), None)
            sg = tg = st_ = {}
            soglia = "-"
            if d:
                try:
                    soglia = open(os.path.join(d, "soglia.txt")).read().split()[0]
                except (OSError, IndexError):
                    pass
                try:
                    t0 = open(os.path.join(d, "taglia.txt")).read().split()      # "taglia 1 core 13 tabella ..."
                    tg = dict(zip(t0[0::2], t0[1::2]))
                except OSError:
                    pass
                st_ = _kv(os.path.join(d, "u", "statistiche.txt"))
                sg = _kv(os.path.join(d, "u", "esito.txt"))
            try:
                picco = "%.1f" % (int(st_.get("memoria_picco_rss", "")) / 1e9)
            except ValueError:
                picco = "-"
            try:
                rec = str(int(st_.get("archivio_np", "0")) + int(st_.get("archivio_pe", "0")))
            except ValueError:
                rec = "-"
            out.append((u, stato, "%g" % prox if prox else "-", str(k), soglia, tg.get("taglia", "-"), str(core),
                        tg.get("tabella", "-"), tg.get("archivio", "-"), "%.1f" % sec, e[1],
                        (motivo or (sg.get("motivo") or "-").split(" ")[0] or "-"), str(e[3]), picco, rec,
                        os.path.basename(d) if d else "-"))
    return out


def scrivi(stadio):
    try:
        testo = "\t".join(COLONNE) + "\n" + "".join("\t".join(r) + "\n" for r in righe(stadio))
        durevole.scrivi(stadio.c.p("aperte.tsv"), testo.encode())
        if stadio.c.specchio:
            import shutil
            shutil.copyfile(stadio.c.p("aperte.tsv"), os.path.join(stadio.c.specchio, "aperte.tsv"))
    except OSError as e:
        stadio.c.nota("aperte.tsv non scritto: %s" % e)
