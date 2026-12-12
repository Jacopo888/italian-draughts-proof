"""Physical lease and demand files for a continuous manager in a shared pool."""

from dataclasses import dataclass
import math
import os
import stat
import tempfile
import time


def _campi(percorso, intestazione, nomi):
    try:
        with os.fdopen(os.open(percorso, os.O_RDONLY | os.O_NONBLOCK), "rb") as f:
            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
                return None
            dati = f.read(1025)
        if len(dati) > 1024:
            return None
        righe = dati.decode("ascii").splitlines()
    except (OSError, UnicodeError):
        return None
    if not righe or righe[0] != intestazione or len(righe) != 1 + len(nomi):
        return None
    coppie = [r.split() for r in righe[1:]]
    if any(len(c) != 2 or c[0] != nome for c, nome in zip(coppie, nomi)):
        return None
    return [c[1] for c in coppie]


def leggi(percorso):
    campi = _campi(percorso, "TETTO 1", ("processi", "memoria_gb"))
    if campi is not None:
        try:
            p, m = int(campi[0]), float(campi[1])
            if 1 <= p <= 28 and 0 < m <= 160:
                return p, m
        except ValueError:
            pass
    return None


@dataclass(frozen=True)
class Domanda:
    pid: int
    istante_ns: int
    processi: int
    memoria_gb: float
    occupati: int
    domanda: int
    riservata_gb: float
    prossima_gb: float


def percorso_domanda(percorso):
    return os.fspath(percorso) + ".domanda"


def leggi_domanda(percorso):
    campi = _campi(percorso_domanda(percorso), "DOMANDA 1", tuple(Domanda.__annotations__))
    if campi is None:
        return None
    try:
        valori = [tipo(v) for tipo, v in zip(Domanda.__annotations__.values(), campi)]
    except ValueError:
        return None
    if not all(v >= 0 and (not isinstance(v, float) or math.isfinite(v)) for v in valori):
        return None
    d = Domanda(*valori)
    return d if d.pid > 0 and 1 <= d.processi <= 28 and 0 < d.memoria_gb <= 160 and d.occupati <= 28 else None


class Tetto:
    def __init__(self, percorso):
        self.percorso = os.path.abspath(percorso)
        self.limiti = None
        self.ultima_lettura = -math.inf
        self.ultima_domanda = -math.inf

    def aggiorna(self):
        adesso = time.monotonic()
        if adesso - self.ultima_lettura < 0.2:
            return False
        self.ultima_lettura = adesso
        letti = leggi(self.percorso)
        if letti is None or letti == self.limiti:
            return False
        self.limiti = letti
        self.ultima_domanda = -math.inf
        return True

    def pubblica(self, campiona):
        adesso = time.monotonic()
        if adesso - self.ultima_domanda < 0.5:
            return
        self.ultima_domanda = adesso
        occupati, domanda, riservata, prossima = campiona()
        d = Domanda(os.getpid(), time.monotonic_ns(), *self.limiti, occupati, domanda, riservata, prossima)
        testo = "DOMANDA 1\n" + "".join(f"{k} {v}\n" for k, v in vars(d).items())
        percorso = percorso_domanda(self.percorso)
        tmp = None
        try:
            fd, tmp = tempfile.mkstemp(dir=os.path.dirname(percorso), prefix=os.path.basename(percorso) + ".")
            with os.fdopen(fd, "w", encoding="ascii") as f:
                f.write(testo)
            os.replace(tmp, percorso)
            tmp = None
        except OSError as e:
            # Leave the last acknowledgement in place. The driver keeps its lease.
            from . import traccia
            traccia.evento("tetto_domanda_errore", e.errno)
        finally:
            if tmp is not None:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
