"""Snapshots of the replayed state, and log compaction (DESIGN 4.6, restart cost).

    registro/istantanea.<seq>.<g>.txt

    ISTANTANEA 1 <seq> <g>
    <one line of JSON: the state after replaying every log line with seq <= <seq>,
     plus caches: classes of the upper-graph nodes, file signatures of the
     certificates checked by M2>
    impronta <SHA-256 of the preceding bytes>

Written durably (tmp, fsync, rename, fsync dir) by the manager that owns the
folder, at seq = the last line it wrote; then the log continues in a new
segment (registro.Registro.ruota).  Load: the newest snapshot that

  1. has a correct hash (a damaged snapshot is detected and skipped), and
  2. does not contain lines of an excluded generation: no log file of a
     generation > g starts at a sequence number <= seq (C15: such lines are
     dropped at replay, so a snapshot that includes them is not a state any
     replay can reach);

then replay only the lines with seq > that snapshot's seq.  If no snapshot
qualifies, the full log is replayed; if the log no longer starts at 1
(compacted) that is an error: the manager stops (exit 6).

Compaction (after writing snapshot k): log files whose last line is <= the
seq of snapshot k-1 are removed, and snapshots older than k-1.  So at any time
two snapshots exist plus every line after the older one: a damaged newest
snapshot falls back to the older one with no loss.  A crash during compaction
leaves extra files, never too few (files are removed only once the two
snapshots that cover them are durable).
"""

import hashlib
import json
import os
import re

from . import durevole, prove, traccia
from .registro import file_registro, primo_seq_dopo, ultima_seq
from .conservazione import conserva

_NOME = re.compile(r"^istantanea\.(\d+)\.(\d+)\.txt$")


def elenco(cartella):
    """[(seq, g, path)] of the snapshot files, newest first."""
    d = os.path.join(cartella, "registro")
    out = []
    for nome in os.listdir(d):
        m = _NOME.match(nome)
        if m:
            out.append((int(m.group(1)), int(m.group(2)), os.path.join(d, nome)))
    out.sort(reverse=True)
    return out


def scrivi(cartella, seq, g, dati):
    corpo = "ISTANTANEA 1 %d %d\n%s\n" % (seq, g, json.dumps(dati, separators=(",", ":"), sort_keys=True))
    testo = corpo + "impronta %s\n" % hashlib.sha256(corpo.encode("ascii")).hexdigest()
    p = os.path.join(cartella, "registro", "istantanea.%d.%d.txt" % (seq, g))
    durevole.scrivi_durevole(p, testo, punto="istantanea")
    traccia.evento("istantanea", seq, len(testo))
    return p


def leggi(percorso):
    """(seq, g, dati) or None if damaged."""
    try:
        with open(percorso, "rb") as f:
            testo = f.read().decode("ascii")
    except (OSError, UnicodeDecodeError):
        return None
    corpo, sep, ultima = testo.rstrip("\n").rpartition("\n")
    corpo += "\n"
    if not sep or ultima != "impronta %s" % hashlib.sha256(corpo.encode("ascii")).hexdigest():
        return None
    righe = corpo.split("\n")
    t = righe[0].split()
    if len(t) != 4 or t[:2] != ["ISTANTANEA", "1"]:
        return None
    try:
        return int(t[2]), int(t[3]), json.loads(righe[1])
    except ValueError:
        return None


def carica(cartella, scartate=None):
    """The newest usable snapshot: (seq, g, dati), or None.  `scartate` gets
    (path, reason) of the snapshots skipped."""
    for seq, g, p in elenco(cartella):
        v = leggi(p)
        if v is None:
            if scartate is not None:
                scartate.append((p, "impronta"))
            continue
        if v[:2] != (seq, g):
            if scartate is not None:
                scartate.append((p, "nome_intestazione"))
            continue
        dopo = primo_seq_dopo(cartella, g)
        if dopo is not None and dopo <= seq:
            if scartate is not None:
                scartate.append((p, "generazione_esclusa"))
            continue
        return v
    return None


def compatta(cartella, controlla):
    with conserva(cartella, elimina=True) as libero:
        return _compatta(cartella, controlla) if libero else 0


def _compatta(cartella, controlla):
    """After a new snapshot: remove the log files and snapshots covered by the
    second newest valid snapshot.  `controlla()` raises if the folder is no
    longer ours (M6) and is called before every removal."""
    valide = []
    for seq, g, p in elenco(cartella):
        v = leggi(p)
        dopo = primo_seq_dopo(cartella, g)
        if v is not None and v[:2] == (seq, g) and (dopo is None or dopo > seq):
            valide.append((seq, g, p))
    if len(valide) < 2:
        return 0
    limite = valide[1][0]
    tolti = 0
    for _, p in file_registro(cartella):
        u = ultima_seq(p)
        if u is not None and u <= limite and os.path.getsize(p) > 0:
            controlla()
            prove.punto("compatta")
            os.unlink(p)
            tolti += 1
    for seq, g, p in elenco(cartella):
        if seq < limite:
            controlla()
            os.unlink(p)
            tolti += 1
    durevole.fsync_cartella(os.path.join(cartella, "registro"))
    return tolti
