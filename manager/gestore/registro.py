"""Append-only log with CRCs (RISOLUTORE 11.1) and generations (M6).

Line: "<seq> <g> <tipo> <campi> <crc32>" where crc32 is the CRC-32 of the line
up to (not including) the space before it, 8 lowercase hex digits.  One file
per generation: registro/registro.<g>.log.  seq is global and consecutive.

Groups: a group of lines is written with one write() and one fsync.  A group
that must be all-or-nothing (a wave: NODO and LAVORO lines) starts with
"ONDA <k> <n>", n = number of lines that follow in the group; a torn group at
the end of a file is discarded on replay (clarification C3 of RISOLUTORE 11).

Replay: in every file, a final line without LF or with a wrong CRC is the tail
of an interruption and is discarded (with the incomplete ONDA group it belongs
to); a wrong line in the middle is an error that stops the manager.

Excluded generations (M6, clarification C15): every manager writes
"AVVIO <g> <pid>" as the first line of its file, right after its replay.  A
manager of an older generation that is still alive may append a few lines
after that (it checks its generation before each write, but the check and the
write are not atomic).  Those lines carry sequence numbers >= the first one of
the next generation's file; replay drops them (they come from a manager that
had already lost the folder, and the newer one never saw them).  The limit of
a file is the smallest first sequence number of all the later files.

Segments (docs/GESTORE_PER_IL_PILOTA.md): a generation may continue its log in
registro.<g>.<k>.log (k = 1, 2, ...) after a snapshot (istantanea.py); files
are ordered by (g, k).  Lines covered by a snapshot may be removed with the
files that hold only them (compaction): replay then starts after the
snapshot's sequence number (`da`), and a gap is an error.

Group headers: "ONDA <k> <n>" (wave policy) and "PASSO <k> <c> <n>" (one step
of the continuous policy: n lines follow; c = number of jobs consumed when the
step was decided).  Both are all-or-nothing.
"""

import os
import re
import time
import zlib

from . import durevole, prove, traccia

TIPI = {"NODO", "LAVORO", "ESITO", "VERIFICA", "FATTO", "COMPOSIZIONE", "ALLARME", "ONDA", "AVVIO", "PASSO",
        "POTATURA", "ARCHIVIO"}
GRUPPI = {"ONDA": 1, "PASSO": 2}   # header type -> index of the field holding n
_FILE = re.compile(r"^registro\.(\d+)(?:\.(\d+))?\.log$")


class RegistroCorrotto(Exception):
    pass


class Escluso(Exception):
    """A newer manager generation exists (M6): this manager must stop."""


def crc(testo):
    return "%08x" % (zlib.crc32(testo.encode("ascii")) & 0xFFFFFFFF)


def pulisci(testo):
    """Free text for a field: printable ASCII, no newline."""
    return "".join(c if 32 <= ord(c) < 127 else "?" for c in str(testo))


class Voce:
    __slots__ = ("seq", "g", "tipo", "campi")

    def __init__(self, seq, g, tipo, campi):
        self.seq, self.g, self.tipo, self.campi = seq, g, tipo, campi

    def __repr__(self):
        return "%d %d %s %s" % (self.seq, self.g, self.tipo, " ".join(self.campi))


def _analizza(riga):
    """Parse a line (without LF); None if malformed or CRC wrong."""
    try:
        riga.encode("ascii")
    except UnicodeEncodeError:
        return None
    corpo, sp, c = riga.rpartition(" ")
    if not sp or crc(corpo) != c:
        return None
    t = corpo.split(" ")
    if len(t) < 3 or not t[0].isdigit() or not t[1].isdigit() or t[2] not in TIPI:
        return None
    return Voce(int(t[0]), int(t[1]), t[2], t[3:])


def segmenti(cartella):
    """[(g, k, path)] of the log files, ordered by (generation, segment)."""
    d = os.path.join(cartella, "registro")
    out = []
    for nome in os.listdir(d):
        m = _FILE.match(nome)
        if m:
            out.append((int(m.group(1)), int(m.group(2) or 0), os.path.join(d, nome)))
    out.sort()
    return out


def file_registro(cartella):
    """[(g, path)] of the log files in replay order (generation, then segment)."""
    return [(g, p) for g, _, p in segmenti(cartella)]


def _leggi_file(percorso):
    """Valid entries of one file: torn tail and torn final ONDA group discarded."""
    with open(percorso, "rb") as f:
        dati = f.read()
    testo = dati.decode("ascii", errors="replace")
    righe = testo.split("\n")
    # righe[-1] is "" if the file ends with LF, else the torn tail (always discarded)
    analizzate = [_analizza(r) for r in righe[:-1]]
    if analizzate and analizzate[-1] is None:
        analizzate.pop()  # final line with a wrong CRC: tail of an interruption
    if any(v is None for v in analizzate):
        i = analizzate.index(None)
        raise RegistroCorrotto("%s: riga %d errata in mezzo al registro" % (percorso, i + 1))
    i = 0
    tenute = []
    while i < len(analizzate):
        v = analizzate[i]
        if v.tipo in GRUPPI:
            try:
                n = int(v.campi[GRUPPI[v.tipo]])
            except (IndexError, ValueError):
                raise RegistroCorrotto("%s: intestazione di gruppo %s malformata" % (percorso, v.tipo))
            if n < 0:
                raise RegistroCorrotto("%s: lunghezza del gruppo negativa" % percorso)
            gruppo = analizzate[i:i + 1 + n]
            if len(gruppo) < 1 + n:
                break  # torn group: only possible at the end of the file
            if any(x.tipo not in ("NODO", "LAVORO") for x in gruppo[1:]):
                raise RegistroCorrotto("%s: gruppo %s %s malformato" % (percorso, v.tipo, v.campi[0]))
            tenute.extend(gruppo)
            i += 1 + n
        else:
            tenute.append(v)
            i += 1
    return tenute


def ultima_seq(percorso):
    """Sequence number of the last valid line of a log file (None if none): reads the tail only."""
    try:
        with open(percorso, "rb") as f:
            f.seek(0, 2)
            n = f.tell()
            f.seek(max(0, n - 65536))
            coda = f.read()
    except OSError:
        return None
    for r in reversed(coda.decode("ascii", errors="replace").split("\n")[:-1]):
        v = _analizza(r)
        if v is not None:
            return v.seq
    return None


def rileggi(cartella, scartate=None, da=1):
    """Replay the log files; returns the list of valid entries with seq >= da.

    `scartate`, a list, receives the lines of excluded generations dropped by
    the rule above.  With da > 1 (replay after a snapshot taken at da - 1),
    lines before `da` are skipped and files holding only such lines may be
    missing (compaction); the first kept line must be `da` exactly."""
    per_file = []
    for g, p in file_registro(cartella):
        u = ultima_seq(p) if da > 1 else None
        if u is not None and u < da:
            # wholly covered by the snapshot: only its first line matters (it bounds
            # the earlier files of other generations, which are covered too)
            per_file.append((g, p, []))
        else:
            per_file.append((g, p, _leggi_file(p)))
    voci = []
    atteso = da
    for k, (g, percorso, tenute) in enumerate(per_file):
        # later files of other generations bound this one (excluded lines);
        # later segments of the same generation simply continue it
        seguenti = [t[0].seq for gg, _, t in per_file[k + 1:] if t and gg != g]
        limite = min(seguenti) if seguenti else None
        for v in tenute:
            if v.g != g:
                raise RegistroCorrotto("%s: riga %d con generazione %d" % (percorso, v.seq, v.g))
            if limite is not None and v.seq >= limite:
                if scartate is not None:
                    scartate.append(v)
                continue
            if v.seq < da:
                continue
            if v.seq != atteso:
                raise RegistroCorrotto("%s: numero di sequenza %d, atteso %d" % (percorso, v.seq, atteso))
            atteso += 1
            voci.append(v)
    return voci


def prima_seq(percorso):
    """Sequence number of the first valid line of a log file (None if none): reads the head only."""
    try:
        with open(percorso, "rb") as f:
            testa = f.read(65536)
    except OSError:
        return None
    for r in testa.decode("ascii", errors="replace").split("\n")[:-1]:
        v = _analizza(r)
        if v is not None:
            return v.seq
    return None


def primo_seq_dopo(cartella, g):
    """Smallest first sequence number of a non-empty log file of a generation > g (None if none)."""
    out = None
    for h, p in file_registro(cartella):
        if h <= g:
            continue
        s = prima_seq(p)
        if s is not None and (out is None or s < out):
            out = s
    return out


def leggi_generazione(cartella):
    with open(os.path.join(cartella, "GENERAZIONE"), "rb") as f:
        return int(f.read().decode("ascii").strip())


class Registro:
    """Writer for the current generation g."""

    def __init__(self, cartella, g, prossimo_seq, posseduto=None):
        self.cartella = cartella
        self.posseduto = posseduto  # callable: does this manager still own the folder (M6)?
        self.g = g
        self.seq = prossimo_seq
        self.segmento = 0
        self.percorso = os.path.join(cartella, "registro", "registro.%d.log" % g)
        self.fd = None
        self._apri()

    def _apri(self):
        nuovo = not os.path.exists(self.percorso)
        self.fd = os.open(self.percorso, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
        if nuovo:
            os.fsync(self.fd)
            durevole.fsync_cartella(os.path.dirname(self.percorso))

    def ruota(self):
        """Continue the log of this generation in a new segment registro.<g>.<k>.log
        (after a snapshot: the old segments can then be compacted away)."""
        self.controlla_generazione()
        os.close(self.fd)
        self.segmento += 1
        self.percorso = os.path.join(self.cartella, "registro", "registro.%d.%d.log" % (self.g, self.segmento))
        self._apri()

    def controlla_generazione(self):
        """M6: before every write, a higher GENERAZIONE (or a LOCK that is not
        ours any more) stops this manager."""
        try:
            g = leggi_generazione(self.cartella)
        except (OSError, ValueError):
            g = None
        if g != self.g or (self.posseduto is not None and not self.posseduto()):
            raise Escluso("generazione %d sostituita" % self.g)

    def scrivi(self, righe):
        """Append a group of lines [(tipo, [campi...]), ...] with one fsync."""
        if not righe:
            return []
        self.controlla_generazione()
        testo = []
        voci = []
        for tipo, campi in righe:
            assert tipo in TIPI
            campi = [pulisci(c) for c in campi]
            for c in campi:
                if not c or " " in c:
                    raise ValueError("campo vuoto o con spazi: %r" % (c,))
            corpo = "%d %d %s %s" % (self.seq, self.g, tipo, " ".join(campi)) if campi else \
                "%d %d %s" % (self.seq, self.g, tipo)
            testo.append(corpo + " " + crc(corpo) + "\n")
            voci.append(Voce(self.seq, self.g, tipo, list(campi)))
            self.seq += 1
        dati = "".join(testo).encode("ascii")
        prove.pausa("dopo_controllo")
        if prove.attivo("riga"):
            durevole.scrivi_tutto(self.fd, dati[:max(1, len(dati) // 2)])
            os.fsync(self.fd)
            prove.muori()
        t = time.monotonic()
        try:
            durevole.scrivi_tutto(self.fd, dati)
            os.fsync(self.fd)
        except OSError:
            self.controlla_generazione()
            raise
        traccia.evento("registro", len(voci), len(dati), "%.6f" % (time.monotonic() - t))
        return voci

    def gruppo_onda(self, k, righe):
        return self.scrivi([("ONDA", [str(k), str(len(righe))])] + list(righe))

    def gruppo_passo(self, k, c, righe):
        return self.scrivi([("PASSO", [str(k), str(c), str(len(righe))])] + list(righe))

    def chiudi(self):
        os.close(self.fd)
