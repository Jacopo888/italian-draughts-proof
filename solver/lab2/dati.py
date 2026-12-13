"""Laboratory 2 (docs/worklog/LAB_2_LEARNED_ESTIMATES.md): reading the training rows.

A dump (`dama_solver risolvi ... --lab2-dump <file>`) is one text header line followed by
fixed 88-byte little-endian rows (solver/src/search.cpp, Session::lab2_dump):

  0 tipo     0 node of the uniform sample, 3 node of the large-work sample, 2 root, 1 child
  1 stato    TTState of the table entry at the end (0 absent, 1 aperto, 2 term_buono,
             3 term_cattivo, 4 indizio, 5 dim, 6 conf)
  2 flags    bits 0-2 of the entry (1 espanso, 2 bloccata, 4 classificata); 0x80 archive
             NON_PERDE record, 0x40 archive PERDE record
  3 pnl, 4 dnl  bit length of pn, dn of an open entry
  5 term     for a child absent from table and archive: 1 internal, 2 good, 3 bad certain,
             4 indizio (by classification)
  6 md (u16), 8 lavoro (u32: expansions below the entry over the whole job), 12 gruppo (u32)
  16 features: LAB2_NF int16 (solver/src/instance.hpp, enum Lab2Feature)
  70 white, 74 black, 78 kings (u32), 82 side (u8)
  83 sp16, 85 sd16 (int16): with a model loaded, its log2 factors of pn and dn after tau, in
     1/16 (the values the solver applies); 0 without a model

Only the standard library and numpy (the fitting runs offline, never in the solver).
"""

import gzip
import os

import numpy as np

NF = 27
NOMI = ["orn", "pezzi", "pezzi_q", "xm", "xk", "ym", "yk", "dmen", "dking", "xadv", "yadv", "tempo",
        "xnear", "ynear", "xback", "yback", "mob", "mob_altro", "presa", "presa_altro", "qclass",
        "xbloc", "ybloc", "xcentro", "ycentro", "sopra_db", "lato_max"]
assert len(NOMI) == NF
F = {n: i for i, n in enumerate(NOMI)}

ROW = np.dtype([("tipo", "u1"), ("stato", "u1"), ("flags", "u1"), ("pnl", "u1"), ("dnl", "u1"),
                ("term", "u1"), ("md", "<u2"), ("lavoro", "<u4"), ("gruppo", "<u4"), ("f", "<i2", (NF,)),
                ("white", "<u4"), ("black", "<u4"), ("kings", "<u4"), ("side", "u1"), ("sp16", "<i2"),
                ("sd16", "<i2"), ("pad", "u1")])
assert ROW.itemsize == 88

# TTState
APERTO, TERM_BUONO, TERM_CATTIVO, INDIZIO, DIM, CONF = 1, 2, 3, 4, 5, 6


def leggi(path):
    """(header dict, rows) of one dump file (plain or .gz)."""
    op = gzip.open if path.endswith(".gz") else open
    with op(path, "rb") as f:
        data = f.read()
    nl = data.index(b"\n")
    t = data[:nl].decode().split()
    assert t[:2] == ["LAB2-DUMP", "1"], path
    h = dict(zip(t[2::2], t[3::2]))
    assert int(h["nf"]) == NF and int(h["riga"]) == 88, path
    rows = np.frombuffer(data[nl + 1:], dtype=ROW)
    return h, rows


def leggi_pacco(path):
    """A pack written by banco.py: a sequence of (u32 length, dump bytes) records, gzip.
    Yields (job id, header, rows)."""
    with gzip.open(path, "rb") as f:
        data = f.read()
    i = 0
    while i < len(data):
        n = int.from_bytes(data[i:i + 4], "little")
        idlen = data[i + 4]
        job = data[i + 5:i + 5 + idlen].decode()
        blob = data[i + 5 + idlen:i + 4 + n]
        nl = blob.index(b"\n")
        t = blob[:nl].decode().split()
        h = dict(zip(t[2::2], t[3::2]))
        yield job, h, np.frombuffer(blob[nl + 1:], dtype=ROW)
        i += 4 + n


def esito_nodo(r):
    """+1 proved for X, -1 disproved, 0 open/unknown, for an array of rows."""
    st, fl, term = r["stato"], r["flags"], r["term"]
    pro = (st == DIM) | (st == TERM_BUONO) | ((fl & 0x80) != 0) | (term == 2)
    dis = (st == CONF) | (st == INDIZIO) | (st == TERM_CATTIVO) | ((fl & 0x40) != 0) | (term == 3) | (term == 4)
    return np.where(pro, 1, np.where(dis, -1, 0))


def baseline(f, a=32, b=4):
    """pn, dn of laboratory 1 (--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a a
    --lab-val-b b), from the features (float arrays)."""
    orn = f[:, F["orn"]] == 1
    bf = np.maximum(1, f[:, F["mob"]]).astype(np.float64)
    p = np.where(orn, 1.0, bf)
    q = np.where(orn, bf, 1.0)
    c = f[:, F["qclass"]].astype(np.float64)
    m = np.abs(c)
    q = np.where((c > 0) & orn, q * (1 + b * m), np.where((c > 0) & ~orn, q + a * m, q))
    p = np.where((c < 0) & orn, p + a * m, np.where((c < 0) & ~orn, p * (1 + b * m), p))
    return p, q


def pezzi_rule(f, a=1.5, soglia=10):
    """log2 factor of the hand rule --lab-pezzi 3/2 (and --lab-pezzi-dn 3/2)."""
    return np.maximum(0, f[:, F["pezzi_q"]] - soglia) * np.log2(a)


def chiave(r):
    return (r["white"].astype(np.uint64) << np.uint64(33)) ^ (r["black"].astype(np.uint64) << np.uint64(1)) ^ \
        r["side"].astype(np.uint64) ^ (r["kings"].astype(np.uint64) * np.uint64(0x9E3779B97F4A7C15))


if __name__ == "__main__":
    import sys
    for p in sys.argv[1:]:
        if p.endswith(".pacco.gz"):
            n = 0
            for job, h, r in leggi_pacco(p):
                n += len(r)
            print(p, "righe", n)
        else:
            h, r = leggi(p)
            e = esito_nodo(r)
            print(os.path.basename(p), h.get("esito"), "righe", len(r), "gruppi", h.get("gruppi"),
                  "nodi espansi", int(((r["flags"] & 1) != 0).sum()), "dim", int((e == 1).sum()), "conf", int((e == -1).sum()))
