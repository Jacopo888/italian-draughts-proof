"""Packs of finished job folders (docs/worklog/MANAGER_FOR_THE_PILOT.md, disk).

After its ESITO line is written and its certificates are copied where the
manager needs them, a job folder lavori/<id>/ (about ten small files plus the
children certificates, 6.9) is appended as ONE compressed record to a pack
file and then removed: one file per ~64 MB instead of ten per job.

    pacchi/pacco.<g>.<k>.dat     (g = generation of the writer, k = 0, 1, ...)

Record: an ASCII header line

    PACCO 1 <id> <length> <sha256 of the compressed bytes>\\n

followed by <length> bytes: zlib of the concatenation, for every file of the
folder (sorted by relative name), of "<name> <size>\\n<bytes>".

Safety:
- a record is appended with one write() and fsynced before the folder is
  removed; a crash in between leaves the folder in place and the next start
  packs it again (a valid record for the same id is never written twice);
- a torn record at the end of a file (crash during the write) fails its
  length or hash check and is ignored; so is a damaged record in the middle
  (the reader skips it by its declared length and counts it);
- nothing in the log cites a pack: packs only hold planning data (figli.txt),
  diagnostics and spare copies of certificates (the M2 recovery path).  Losing
  a pack can change later planning, never the validity of a fact.
- file names carry the generation: two managers alive for a moment (M6) never
  append to the same pack.
"""

import hashlib
import os
import zlib

from . import durevole, prove, traccia

LIMITE_FILE = 64 << 20


def _payload(cartella_lavoro):
    parti = []
    for d, _, fs in os.walk(cartella_lavoro):
        for f in fs:
            p = os.path.join(d, f)
            parti.append(os.path.relpath(p, cartella_lavoro).replace(os.sep, "/"))
    parti.sort()
    out = []
    for nome in parti:
        with open(os.path.join(cartella_lavoro, nome), "rb") as fh:
            dati = fh.read()
        if " " in nome or "\n" in nome:
            continue
        out.append(b"%s %d\n" % (nome.encode("ascii", "replace"), len(dati)))
        out.append(dati)
    return b"".join(out)


def scomponi(payload):
    """dict name -> bytes from a decompressed payload."""
    out = {}
    i = 0
    while i < len(payload):
        j = payload.index(b"\n", i)
        nome, n = payload[i:j].rsplit(b" ", 1)
        n = int(n)
        if n < 0 or j + 1 + n > len(payload):
            raise ValueError("lunghezza del file nel pacco non valida")
        out[nome.decode("ascii")] = payload[j + 1:j + 1 + n]
        i = j + 1 + n
    return out


def leggi_file_pacco(percorso):
    """[(id, offset of data, length, sha)] of the valid records of a pack file, and the damaged count."""
    out = []
    danneggiati = 0
    try:
        f = open(percorso, "rb")
    except OSError:
        return out, 0
    with f:
        dim = os.fstat(f.fileno()).st_size
        pos = 0
        while pos < dim:
            f.seek(pos)
            testa = f.readline(512)
            t = testa.split()
            if not testa.endswith(b"\n") or len(t) != 5 or t[0] != b"PACCO" or t[1] != b"1":
                break  # torn or garbled tail: the rest is not readable
            try:
                n = int(t[3])
            except ValueError:
                break
            inizio = pos + len(testa)
            if n <= 0 or inizio + n > dim:
                break  # torn record at the end
            dati = f.read(n)
            if hashlib.sha256(dati).hexdigest().encode() == t[4]:
                out.append((t[2].decode("ascii"), inizio, n, t[4].decode("ascii")))
            else:
                danneggiati += 1
            pos = inizio + n
    return out, danneggiati


class Pacchi:
    def __init__(self, cartella_stato, g):
        self.dir = os.path.join(cartella_stato, "pacchi")
        os.makedirs(self.dir, exist_ok=True)
        self.g = g
        self.indice = {}        # id -> (path, offset, length)
        self.danneggiati = 0
        self.k = 0
        for nome in sorted(os.listdir(self.dir)):
            if not (nome.startswith("pacco.") and nome.endswith(".dat")):
                continue
            p = os.path.join(self.dir, nome)
            rec, dann = leggi_file_pacco(p)
            self.danneggiati += dann
            for id_, off, n, _ in rec:
                self.indice.setdefault(id_, (p, off, n))
            parti = nome.split(".")
            if len(parti) == 4 and parti[1] == str(g):
                self.k = max(self.k, int(parti[2]) + 1)
        self.fd = None
        self.percorso = None

    def _file(self, n):
        if self.fd is not None and os.fstat(self.fd).st_size + n <= LIMITE_FILE:
            return
        if self.fd is not None:
            os.close(self.fd)
        self.percorso = os.path.join(self.dir, "pacco.%d.%d.dat" % (self.g, self.k))
        self.k += 1
        self.fd = os.open(self.percorso, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
        os.fsync(self.fd)
        durevole.fsync_cartella(self.dir)

    def contiene(self, id_):
        return id_ in self.indice

    def aggiungi(self, id_, cartella_lavoro):
        """Append the folder as one record (idempotent: nothing if a valid record exists)."""
        if id_ in self.indice:
            return
        compresso = zlib.compress(_payload(cartella_lavoro), 6)
        testa = b"PACCO 1 %s %d %s\n" % (id_.encode("ascii"), len(compresso),
                                         hashlib.sha256(compresso).hexdigest().encode("ascii"))
        self._file(len(testa) + len(compresso))
        durevole.controlla()  # M6: an excluded manager stops before appending
        if prove.attivo("pacco"):
            durevole.scrivi_tutto(self.fd, (testa + compresso)[:max(1, (len(testa) + len(compresso)) // 2)])
            os.fsync(self.fd)
            prove.muori()
        inizio = os.fstat(self.fd).st_size + len(testa)
        durevole.scrivi_tutto(self.fd, testa + compresso)
        os.fsync(self.fd)
        self.indice[id_] = (self.percorso, inizio, len(compresso))
        traccia.evento("pacco", id_[:16], len(compresso))

    def leggi(self, id_):
        """dict name -> bytes of the packed folder of id_, or None."""
        v = self.indice.get(id_)
        if v is None:
            return None
        p, off, n = v
        try:
            with open(p, "rb") as f:
                f.seek(off)
                dati = f.read(n)
            return scomponi(zlib.decompress(dati))
        except (OSError, zlib.error, ValueError):
            return None

    def chiudi(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None


def leggi_lavoro(cartella_stato, id_, nome):
    """A file of a job: from lavori/<id>/ if present, else from the packs (None if absent).
    For tools and tests (scans every pack)."""
    p = os.path.join(cartella_stato, "lavori", id_, nome)
    if os.path.exists(p):
        with open(p, "rb") as f:
            return f.read()
    d = os.path.join(cartella_stato, "pacchi")
    if not os.path.isdir(d):
        return None
    for f in sorted(os.listdir(d)):
        if not f.endswith(".dat"):
            continue
        for i, off, n, _ in leggi_file_pacco(os.path.join(d, f))[0]:
            if i == id_:
                with open(os.path.join(d, f), "rb") as fh:
                    fh.seek(off)
                    return scomponi(zlib.decompress(fh.read(n))).get(nome)
    return None
