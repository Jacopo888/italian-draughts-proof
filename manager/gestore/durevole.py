"""Durable writes (SOLVER 11.1, DESIGN 4.6).

Every file of the state folder is written as a temporary file, fsynced,
renamed, and the directory is fsynced: the rename alone is not enough.

Temporary names are unique per process: <name>.<pid>.<generation>.<counter>.tmp
(clarification C15).  Two managers alive on the same folder for a moment (M6:
LOCK removed by hand) therefore never share a temporary file: neither can
rename the other's half-written file into place, nor lose its own to the
other's rename.  All names still end with ".tmp", so the start-up cleaning of
the next generation removes them.

CONTROLLO, when set by the manager, is called before every rename and after
any OS error of a durable write: it raises registro.Escluso if this manager no
longer owns the folder (M6), so the loss of the lock always ends in the
specified stop, whatever the first symptom.
"""

import itertools
import errno

import hashlib
import os
import time

from . import prove, traccia

CONTROLLO = None        # callable set by the manager (M6), or None
GENERAZIONE = 0         # generation of the manager, part of temporary names
_contatore = itertools.count(1)


def nome_temporaneo(percorso):
    return "%s.%d.%d.%d.tmp" % (percorso, os.getpid(), GENERAZIONE, next(_contatore))


def controlla():
    if CONTROLLO is not None:
        CONTROLLO()


def fsync_cartella(cartella):
    fd = os.open(cartella, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def scrivi_tutto(fd, dati):
    vista = memoryview(dati)
    if prove.attivo("disco_pieno"):
        # test hook (prove.py): the device fills up in the middle of this write
        if len(vista) > 1:
            os.write(fd, vista[:len(vista) // 2])
        raise OSError(errno.ENOSPC, "prova: disco pieno")
    while vista:
        n = os.write(fd, vista)
        if n <= 0:
            raise OSError(errno.EIO, "scrittura senza progresso")
        vista = vista[n:]


def sha_valida(s):
    return isinstance(s, str) and len(s) == 64 and all(c in "0123456789abcdef" for c in s)


def scrivi_durevole(percorso, dati, punto=None):
    """Atomic durable write of `dati` (bytes or str) at `percorso`.

    `punto` names a crash point for the kill tests (prove.punto): the process
    may be killed after the temporary file is complete and before the rename.
    """
    if isinstance(dati, str):
        dati = dati.encode("ascii")
    tmp = nome_temporaneo(percorso)
    t = time.monotonic()
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        try:
            scrivi_tutto(fd, dati)
            os.fsync(fd)
        finally:
            os.close(fd)
        if punto:
            prove.punto(punto)
        controlla()
        os.rename(tmp, percorso)
        fsync_cartella(os.path.dirname(os.path.abspath(percorso)))
        if traccia.attiva():
            d = os.path.basename(os.path.dirname(os.path.abspath(percorso)))
            traccia.evento("durevole", "lavoro" if d.endswith(".tmp") else (d or "-"), len(dati),
                           "%.6f" % (time.monotonic() - t))
    except OSError:
        controlla()  # the folder was taken over: stop with Escluso (M6) ...
        raise        # ... otherwise a genuine error


def copia_durevole(sorgente, destinazione, punto=None):
    with open(sorgente, "rb") as f:
        dati = f.read()
    scrivi_durevole(destinazione, dati, punto)


def sha256_file(percorso):
    h = hashlib.sha256()
    with open(percorso, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def impronta_certificato(percorso):
    """Content hash of a certificate (CERTIFICATE_SPEC 5.1).

    Text: SHA-256 of the bytes with CR LF replaced by LF.  Binary (magic other
    than "CERTIFICATO"): the final 32-byte field, accepted only if it equals the
    SHA-256 of all the preceding bytes (otherwise None: the file is altered).
    A binary file shorter than 40 bytes: SHA-256 of its bytes (9.4 N21).
    """
    with open(percorso, "rb") as f:
        dati = f.read()
    if dati.startswith(b"CERTIFICATO"):
        return hashlib.sha256(dati.replace(b"\r\n", b"\n")).hexdigest()
    if len(dati) < 40:
        return hashlib.sha256(dati).hexdigest()
    coda = dati[-32:].hex()
    if hashlib.sha256(dati[:-32]).hexdigest() != coda:
        return None
    return coda


def trova_certificato(cartella, sha):
    """Path of certificati/<sha>.txt or .bin, or None."""
    for est in (".txt", ".bin"):
        p = os.path.join(cartella, sha + est)
        if os.path.exists(p):
            return p
    return None
