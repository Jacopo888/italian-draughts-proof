"""docs/CAMPAGNA.md 35: the Black campaign on two nodes (four PBS jobs: a guide and a helper per node).

- `dividi`: two shard states from one initial state, disjoint halves of the skeleton's exits (`bersagli.txt`), dealt
  alternately after sorting by piece count (the only cost proxy known before stage 1) and then by SHA-256 of the FEN
  (a fixed, unbiased order inside a piece count).  Each shard is a full state (same CONFIG, skeleton, ledger) with its
  own `bersagli.txt` and `parte.txt`.
- `quadro`: per state, exits not started / running / closed / open (the summary line read at a glance).
- `cedi` / `ricevi`: the manual rebalancing (guides and helpers of both nodes stopped): `cedi` takes exits not started
  out of one state (its bersagli.txt) and writes them with their ledger lines to a small folder; `ricevi` adds them to the
  other state's bersagli.txt and imports those lines.  Nothing proved moves; only work not started.
- The final import (`campagna.py unisci … --paralleli N`) re-checks every imported closure with the unmodified verifier,
  N independent processes at a time; then the single composition (`componi_nero.sh`).
"""
import hashlib
import os
import shutil
import time

from . import durevole, registro


def ordine_divisione(sk):
    """The exits in dealing order: piece count, then SHA-256 of the FEN."""
    return sorted(sk.uscite, key=lambda u: (sk.uscite[u].get("pezzi") or 0, hashlib.sha256(u.encode()).hexdigest()))


def dividi(c, dest, parti=2):
    """Writes <dest>/B_a, <dest>/B_b, ...: copies of the state c with disjoint bersagli.txt.  Only a fresh state (no
    ESITO in its ledger) is divided: the halves must start from the same facts."""
    if any(t[0] == "ESITO" for t in c.reg.righe):
        raise SystemExit("dividi: lo stato ha gia' esiti; si divide solo uno stato iniziale")
    if os.path.exists(c.p("bersagli.txt")):
        raise SystemExit("dividi: lo stato e' gia' un frammento")
    us = ordine_divisione(c.scheletro())
    nomi = "abcdefgh"[:parti]
    out = []
    for i, n in enumerate(nomi):
        d = os.path.join(dest, "B_" + n)
        if os.path.exists(d):
            raise SystemExit("%s esiste gia'" % d)
        shutil.copytree(c.cartella, d, ignore=shutil.ignore_patterns("LOCK", "*.lock", "lanci.log"))
        mie = us[i::parti]
        durevole.scrivi(os.path.join(d, "bersagli.txt"), "".join(u + "\n" for u in mie).encode())
        durevole.scrivi(os.path.join(d, "parte.txt"), ("parte %s di %d; uscite %d; scheletro %s\n" % (
            n, parti, len(mie), c.st.scheletro)).encode())
        out.append((d, mie))
    return out


def non_iniziata(c, u):
    """No work spent on u beyond stage 1 being still to run or done without a parallel attempt."""
    s = c.st.stato(u, c.cfg["max_errori"])
    return s == "non_provata" or (s == "da_gestore" and not c.st.parallelo.get(u) and not c.st.corse2.get(u))


def quadro(c, us=None):
    """(not started, running, closed, open) over the state's exits."""
    from . import soglia as SO
    us = c.bersagli() if us is None else us
    oltre = set(SO.oltre_soglia(us, c.st, c.cfg)) if SO.ordine_soglie(c.cfg) else set()
    n = dict(non_iniziate=0, in_corso=0, chiuse=0, aperte=0)
    for u in us:
        s = c.st.stato(u, c.cfg["max_errori"])
        if c.st.prova(u):
            n["chiuse"] += 1
        elif u in oltre or s in ("persa", "errore", "ferma", "vietata"):
            n["aperte"] += 1
        elif non_iniziata(c, u):
            n["non_iniziate"] += 1
        else:
            n["in_corso"] += 1
    return n


def cedi(c, quante, dest):
    """Moves up to `quante` not-started exits out of state c into the folder dest (cedute.txt + a ledger with their
    lines).  The caller holds the state's lock (no guide running)."""
    if os.path.exists(dest):
        raise SystemExit("%s esiste gia'" % dest)
    if not os.path.exists(c.p("bersagli.txt")):
        raise SystemExit("cedi: lo stato non e' un frammento (manca bersagli.txt)")
    tutte = c.bersagli()
    libere = [u for u in tutte if non_iniziata(c, u)]
    # the ones that have not even started stage 1 first (nothing of theirs to carry), then the others
    libere.sort(key=lambda u: c.st.stato(u, c.cfg["max_errori"]) != "non_provata")
    cedute = libere[-quante:] if quante < len(libere) else libere
    if not cedute:
        raise SystemExit("cedi: nessuna uscita non iniziata")
    os.makedirs(dest)
    r = registro.Registro(dest)
    r.scrivi("SCHELETRO", c.st.scheletro, c.st.gen)
    for t in c.reg.righe:
        if t[0] in ("ESITO", "CORSA2") and t[1] in cedute:
            r.scrivi(*t)
    durevole.scrivi(os.path.join(dest, "cedute.txt"), "".join(u + "\n" for u in cedute).encode())
    resto = [u for u in tutte if u not in set(cedute)]
    traccia = c.p("cedute-%s.txt" % time.strftime("%Y%m%d-%H%M%S"))
    durevole.scrivi(traccia, "".join(u + "\n" for u in cedute).encode())
    durevole.scrivi(c.p("bersagli.txt"), "".join(u + "\n" for u in resto).encode())
    c.nota("cedute %d uscite non iniziate a %s (elenco in %s)" % (len(cedute), dest, os.path.basename(traccia)))
    return cedute


def ricevi(c, cartella):
    """Adds the exits of a `cedi` folder to state c (bersagli.txt) and imports their ledger lines (stage-1 outcomes and
    threshold runs: facts about work, never proofs).  The caller holds the state's lock."""
    if not os.path.exists(c.p("bersagli.txt")):
        raise SystemExit("ricevi: lo stato non e' un frammento (manca bersagli.txt)")
    nuove = [r.split()[0] for r in open(os.path.join(cartella, "cedute.txt")) if r.strip()]
    sk = c.scheletro()
    gia = set(c.bersagli())
    estranee = [u for u in nuove if u not in sk.uscite]
    if estranee:
        raise SystemExit("ricevi: %d uscite non sono dello scheletro corrente (es. %s)" % (len(estranee), estranee[0]))
    doppie = [u for u in nuove if u in gia]
    if doppie:
        raise SystemExit("ricevi: %d uscite sono gia' di questo stato (es. %s)" % (len(doppie), doppie[0]))
    altro = registro.Registro(cartella)
    altro.rileggi()
    visti = {tuple(t) for t in c.reg.righe}
    n = 0
    for t in altro.righe:
        if t[0] in ("ESITO", "CORSA2") and t[1] in nuove and tuple(t) not in visti:
            if t[0] == "ESITO" and t[3] == "NON_PERDE":
                continue                     # never a proof through this path (cedi takes none)
            c.evento(*t)
            n += 1
    durevole.scrivi(c.p("bersagli.txt"), "".join(u + "\n" for u in sorted(gia | set(nuove))).encode())
    durevole.scrivi(c.p("ricevute-%s.txt" % time.strftime("%Y%m%d-%H%M%S")), "".join(u + "\n" for u in nuove).encode())
    c.nota("ricevute %d uscite da %s, %d righe del registro importate" % (len(nuove), cartella, n))
    return nuove, n
