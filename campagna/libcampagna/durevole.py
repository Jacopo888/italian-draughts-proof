"""Durable writes: temporary file, fsync, rename, fsync of the folder."""

import hashlib
import os
import shutil


def fsync_cartella(cartella):
    fd = os.open(cartella or ".", os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def scrivi(percorso, dati):
    cartella = os.path.dirname(os.path.abspath(percorso))
    os.makedirs(cartella, exist_ok=True)
    tmp = "%s.%d.tmp" % (percorso, os.getpid())
    with open(tmp, "wb") as f:
        f.write(dati)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, percorso)
    fsync_cartella(cartella)


def sha256_file(percorso, blocco=1 << 22):
    h = hashlib.sha256()
    with open(percorso, "rb") as f:
        while True:
            b = f.read(blocco)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def collega_o_copia(sorgente, destinazione):
    """Hard link when possible (same file system: no extra space), else a durable copy.
    The destination appears only complete (temporary name, rename)."""
    if os.path.exists(destinazione):
        return
    cartella = os.path.dirname(os.path.abspath(destinazione))
    os.makedirs(cartella, exist_ok=True)
    tmp = "%s.%d.tmp" % (destinazione, os.getpid())
    # A hard link alone does not flush the producer's data to stable storage.
    with open(sorgente, "rb") as f:
        os.fsync(f.fileno())
    if os.path.lexists(tmp):
        os.unlink(tmp)
    try:
        os.link(sorgente, tmp)
    except OSError:
        shutil.copyfile(sorgente, tmp)
        with open(tmp, "rb+") as f:
            os.fsync(f.fileno())
    os.replace(tmp, destinazione)
    fsync_cartella(cartella)


def pulisci_temporanei(cartella):
    if not os.path.isdir(cartella):
        return
    for n in os.listdir(cartella):
        if n.endswith(".tmp"):
            p = os.path.join(cartella, n)
            if os.path.isdir(p):
                shutil.rmtree(p, ignore_errors=True)
            else:
                try:
                    os.remove(p)
                except OSError:
                    pass
