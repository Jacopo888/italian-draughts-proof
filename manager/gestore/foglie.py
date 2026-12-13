"""Leaves of a proof by number of pieces, and references of certificates
(text and binary, CERTIFICATE_SPEC 5.3 and 5.5).

DESIGN 8 quater: the proof stops at database leaves with at most 10 pieces;
the labels at 9 and 10 pieces are trusted, not verified.  The manager counts
the `foglia` records with 9 and 10 pieces in the closure of the root
certificate (distinct positions over all the certificates of the closure).
Untrusted bookkeeping: it reads the files, it does not check them.
"""

import os
import struct

BK = 65536


def identita(percorso):
    """(type, goal, root key) declared by a certificate, or None.

    This is only a binding for reusing a full check, never a semantic check.
    A cached VALIDO belongs to these fields, not to arbitrary worker claims.
    """
    try:
        with open(percorso, "rb") as f:
            h = f.read(256)
            if h.startswith(b"CERTIFICATO"):
                f.seek(0)
                campi = {}
                for r in f:
                    t = r.split(b"#", 1)[0].split()
                    if t and t[0] in (b"rif", b"uscita", b"scelta", b"tutte", b"foglia", b"fine"):
                        break
                    if len(t) == 2 and t[0] in (b"tipo", b"obiettivo", b"radice"):
                        if t[0] in campi:
                            return None
                        campi[t[0]] = t[1].decode("ascii")
                return campi[b"tipo"], campi[b"obiettivo"], chiave(campi[b"radice"])
            if len(h) == 256 and h[:8] == b"DAMACERT" and h[11] in (1, 2) and h[12] in (0, 1):
                return ("NON_PERDE" if h[11] == 1 else "PERDE", "WB"[h[12]], h[16:29])
    except (OSError, UnicodeError, ValueError, KeyError, struct.error):
        pass
    return None


def pezzi_fen(fen):
    """Number of pieces of a canonical FEN (W:W..:B..); None for an abstract id."""
    parti = fen.split(":")
    if len(parti) != 3:
        return None
    n = 0
    for p in parti[1:]:
        n += len([v for v in p[1:].split(",") if v])
    return n


def _sezione(f, offset, n, lung):
    """Records of a block-structured section (each block of BK records is followed by 32 hash bytes)."""
    f.seek(offset)
    letti = 0
    while letti < n:
        k = min(BK, n - letti)
        dati = f.read(k * lung)
        f.read(32)
        for i in range(k):
            yield dati[i * lung:(i + 1) * lung]
        letti += k


def _intestazione(f):
    h = f.read(256)
    if len(h) < 256 or h[:8] != b"DAMACERT":
        return None
    r, u, m = struct.unpack(">QQQ", h[128:152])
    off_r, off_u, off_n = struct.unpack(">QQQ", h[160:184])
    return r, u, m, off_r, off_u, off_n


def riferimenti(percorso):
    """sha256 (hex) of the certificates referenced by a certificate file, text or binary."""
    out = []
    try:
        with open(percorso, "rb") as f:
            inizio = f.read(11)
            f.seek(0)
            if inizio == b"CERTIFICATO":
                for r in f:
                    t = r.split()
                    if t and t[0] == b"rif" and len(t) >= 3 and t[2].startswith(b"sha256:"):
                        out.append(t[2][7:].decode("ascii", "replace"))
                    elif t and t[0] in (b"uscita", b"scelta", b"tutte", b"foglia", b"fine"):
                        break
                return out
            h = _intestazione(f)
            if h is None:
                return out
            r, _, _, off_r, _, _ = h
            for rec in _sezione(f, off_r, r, 64):
                out.append(rec[:32].hex())
    except (OSError, struct.error):
        pass
    return out


def _bits(x):
    return bin(x).count("1")


def chiave(fen):
    """The 13-byte key of CERTIFICATE_SPEC 5.5.2 of a FEN (the same key as a binary record),
    or the id itself for an abstract node."""
    parti = fen.split(":")
    if len(parti) != 3:
        return fen.encode("ascii", "replace")
    m = [0, 0, 0]
    for parte, i in ((parti[1], 0), (parti[2], 1)):
        for v in filter(None, parte[1:].split(",")):
            n = int(v[1:] if v.startswith("K") else v)
            m[i] |= 1 << (n - 1)
            if v.startswith("K"):
                m[2] |= 1 << (n - 1)
    return struct.pack(">BIII", 0 if parti[0] == "W" else 1, m[0], m[1], m[2])


def foglie(percorso):
    """{position key (13 bytes): pieces} of the `foglia` records of one certificate file."""
    out = {}
    with open(percorso, "rb") as f:
        inizio = f.read(11)
        f.seek(0)
        if inizio == b"CERTIFICATO":
            for r in f:
                t = r.split()
                if len(t) >= 2 and t[0] == b"foglia":
                    fen = t[1].decode("ascii", "replace")
                    out[chiave(fen)] = pezzi_fen(fen)
            return out
        h = _intestazione(f)
        if h is None:
            return out
        _, _, m, _, _, off_n = h
        for rec in _sezione(f, off_n, m, 32):
            if rec[13] == 3:
                bianchi, neri = struct.unpack(">II", rec[1:9])
                out[rec[:13]] = _bits(bianchi | neri)
    return out


def conta(percorsi):
    """{pieces: number of distinct leaf positions} over several certificate files
    (pieces None for abstract instances)."""
    tutte = {}
    for p in percorsi:
        try:
            tutte.update(foglie(p))
        except OSError:
            pass
    out = {}
    for n in tutte.values():
        out[n] = out.get(n, 0) + 1
    return out


def chiusura(sha, trova):
    """Paths of the closure of certificate `sha` (following references); trova(sha) -> path or None."""
    visti, coda, out = {sha}, [sha], []
    while coda:
        s = coda.pop()
        p = trova(s)
        if p is None:
            continue
        out.append(p)
        for r in riferimenti(p):
            if r not in visti:
                visti.add(r)
                coda.append(r)
    return out


def riga_rapporto(conteggi):
    """`foglie_9_10 <n9> <n10> totale <n> per_pezzi <k:n,...>` (rapporto.txt, stato)."""
    tot = sum(conteggi.values())
    per = ",".join("%s:%d" % (k if k is not None else "-", v)
                   for k, v in sorted(conteggi.items(), key=lambda kv: (kv[0] is None, kv[0] or 0)))
    return "foglie_9_10 %d %d totale %d per_pezzi %s" % (conteggi.get(9, 0), conteggi.get(10, 0), tot, per or "-")
