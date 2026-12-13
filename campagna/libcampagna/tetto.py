"""The physical cap of one manager run, for the shared core pool (docs/CAMPAIGN.md 17.1, 18.3).

NOT used by the real manager yet: reading the cap while running is a manager change (another
engineer's area).  This is the campaign side, ready to plug in:

- the file: `<manager folder>/tetto.txt`, next to the manager's state (never inside it), written
  atomically (temporary file + rename), text:

      TETTO 1
      processi <P>          workers the executor may run from now on (new admissions only)
      memoria_gb <G>        memory limit of the executor's model from now on

- who writes it: the campaign driver of the node (one per 28-core job), with `ripartisci`;
- who reads it: the manager's executor, at every admission (`dama_gestore esegui --tetto FILE`,
  to be added); a run already admitted keeps its worker; the logical CONFIG (P = 28, window,
  sequence) never changes, so decided jobs, verdicts and certificates do not depend on the cap
  (measured: 37070, six identical root certificates at 7, 14 and 28 workers).
"""
import os

from . import durevole

NOME = "tetto.txt"


def scrivi(cartella_gestore, processi, memoria_gb):
    if not (1 <= int(processi) <= 28) or not (0 < float(memoria_gb) <= 160):
        raise ValueError("tetto: processi 1..28, memoria_gb (0, 160]")
    testo = "TETTO 1\nprocessi %d\nmemoria_gb %g\n" % (int(processi), float(memoria_gb))
    durevole.scrivi(os.path.join(cartella_gestore, NOME), testo.encode())


def leggi(percorso):
    """(processi, memoria_gb) or None (missing or malformed: the reader keeps its last value)."""
    try:
        r = open(percorso).read().split("\n")
    except OSError:
        return None
    if len(r) < 3 or r[0] != "TETTO 1":
        return None
    try:
        k1, p = r[1].split()
        k2, g = r[2].split()
        if (k1, k2) != ("processi", "memoria_gb"):
            return None
        return int(p), float(g)
    except ValueError:
        return None


def ripartisci(attivi, nuclei=28, minimo=7, memoria_gb=160.0):
    """Deterministic split of one job's cores among its running targets, in START order (oldest
    first): each gets `minimo` (while cores last), the cores left go to the oldest; memory in
    proportion to cores.  Targets beyond nuclei // minimo wait (cap 0, not listed)."""
    out = {}
    posti = attivi[:max(1, nuclei // minimo)]
    if not posti:
        return out
    resto = nuclei - minimo * len(posti)
    for k, u in enumerate(posti):
        p = minimo + (resto if k == 0 else 0)
        out[u] = (p, round(memoria_gb * p / nuclei, 1))
    return out
