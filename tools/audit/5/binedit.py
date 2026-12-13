#!/usr/bin/env python3
"""Read / write binary certificates (CERTIFICATE_SPEC 5.5) and make mutated copies (audit 5).

Own writer (from the documentation only), used to build mutated certificates whose block hashes, header
hash and trailer are recomputed, so that a checker must find the semantic defect, not a checksum.

usage:
  binedit.py info <in.bin>
  binedit.py mutate <in.bin> <outdir> <seed>     writes several mutants <outdir>/<digest>.bin and prints
                                                 "<mutant name> <expected error> <file name>"
  binedit.py fromtext <in.txt> <out dir>         text (dama instance, sha256 refs) -> binary
"""
import hashlib
import os
import random
import struct
import sys

BK = 65536


def sec_bytes(n, L):
    return n * L + ((n + BK - 1) // BK) * 32


def read(path):
    d = open(path, "rb").read()
    assert d[:8] == b"DAMACERT"
    h = {}
    h["type"], h["goal"], h["dbtype"] = d[11], d[12], d[14]
    h["root"] = d[16:29]
    h["rules"] = d[32:64]
    h["gen"] = d[64:96]
    h["dbhash"] = d[96:128]
    R, U, M = struct.unpack(">QQQ", d[128:152])
    oR, oU, oM = struct.unpack(">QQQ", d[160:184])

    def recs(off, n, L):
        out = []
        for i in range(n):
            b, j = divmod(i, BK)
            p = off + b * (BK * L + 32) + j * L
            out.append(d[p:p + L])
        return out
    h["refs"] = recs(oR, R, 64)
    h["exits"] = recs(oU, U, 20)
    h["nodes"] = recs(oM, M, 32)
    return h


def write(h):
    refs = sorted(h["refs"], key=lambda r: r[:32])
    exits = sorted(h["exits"], key=lambda r: r[:13])
    nodes = sorted(h["nodes"], key=lambda r: r[:13])
    R, U, M = len(refs), len(exits), len(nodes)
    oR = 256
    oU = oR + sec_bytes(R, 64)
    oM = oU + sec_bytes(U, 20)
    end = oM + sec_bytes(M, 32) + 40
    hd = bytearray(256)
    hd[0:8] = b"DAMACERT"
    hd[8:10] = b"\x00\x01"
    hd[10] = 1
    hd[11] = h["type"]
    hd[12] = h["goal"]
    hd[13] = 0
    hd[14] = h["dbtype"]
    hd[16:29] = h["root"]
    hd[32:64] = h["rules"]
    hd[64:96] = h["gen"]
    hd[96:128] = h["dbhash"]
    hd[128:152] = struct.pack(">QQQ", R, U, M)
    hd[152:156] = struct.pack(">I", BK)
    hd[160:192] = struct.pack(">QQQQ", oR, oU, oM, end)
    hd[224:256] = hashlib.sha256(bytes(hd[:224])).digest()
    out = bytearray(hd)
    for lst in (refs, exits, nodes):
        for i in range(0, len(lst), BK):
            blk = b"".join(lst[i:i + BK])
            out += blk + hashlib.sha256(blk).digest()
    out += b"FINECERT"
    out += hashlib.sha256(bytes(out)).digest()
    assert len(out) == end
    return bytes(out)


def key_of(fen):
    stm, ws, bs = fen.split(":")
    w = b = k = 0
    for lst, isw in ((ws[1:], True), (bs[1:], False)):
        for t in [x for x in lst.split(",") if x]:
            king = t.startswith("K")
            n = int(t[1:] if king else t)
            if isw:
                w |= 1 << (n - 1)
            else:
                b |= 1 << (n - 1)
            if king:
                k |= 1 << (n - 1)
    return bytes([0 if stm == "W" else 1]) + struct.pack(">III", w, b, k)


def save(data, outdir):
    name = hashlib.sha256(data[:-32]).hexdigest() + ".bin"
    open(os.path.join(outdir, name), "wb").write(data)
    return name


def mutate(path, outdir, seed):
    rnd = random.Random(seed)
    h = read(path)
    nodes = h["nodes"]
    sc = [i for i, r in enumerate(nodes) if r[13] == 1]
    tu = [i for i, r in enumerate(nodes) if r[13] == 2]
    fo = [i for i, r in enumerate(nodes) if r[13] == 3]
    res = []

    def emit(tag, expect, newnodes=None, hh=None):
        g = dict(h if hh is None else hh)
        if newnodes is not None:
            g["nodes"] = newnodes
        res.append((tag, expect, save(write(g), outdir)))

    # 0: identical rewrite (must be accepted; checks the writer)
    emit("identity", "OK")
    if sc:
        i = rnd.choice(sc)
        r = bytearray(nodes[i]); r[14:27] = r[0:13]           # witness = the node itself: never legal
        nn = list(nodes); nn[i] = bytes(r)
        emit("witness_self", "E_TESTIMONE_ILLEGALE", nn)
        r = bytearray(nodes[i]); r[13] = 2; r[14:27] = bytes(13)  # scelta -> tutte on X's node
        nn = list(nodes); nn[i] = bytes(r)
        emit("scelta_to_tutte", "E_TIPO_NODO", nn)
    if tu:
        i = rnd.choice(tu)
        r = bytearray(nodes[i]); r[13] = 3                     # tutte -> foglia (big positions: out of domain)
        nn = list(nodes); nn[i] = bytes(r)
        emit("tutte_to_foglia", "E_FOGLIA_FUORI_DOMINIO|E_FOGLIA_FALSA|OK", nn)
        # delete a record that is the witness of some scelta -> E_TESTIMONE_FUORI or E_RISPOSTA_MANCANTE
    if sc:
        i = rnd.choice(sc)
        wk = nodes[i][14:27]
        nn = [r for r in nodes if r[:13] != wk]
        if len(nn) < len(nodes):
            emit("delete_witness_target", "E_TESTIMONE_FUORI|E_RISPOSTA_MANCANTE|E_RADICE_ASSENTE", nn)
    if fo:
        i = rnd.choice(fo)
        r = bytearray(nodes[i]); r[0] ^= 1                     # flip side to move of a leaf
        nn = sorted(set(list(nodes[:i]) + [bytes(r)] + list(nodes[i + 1:])), key=lambda x: x[:13])
        emit("leaf_flip_side", "any_error", nn)
    # delete the root record
    nn = [r for r in nodes if r[:13] != h["root"]]
    emit("delete_root", "E_RADICE_ASSENTE", nn)
    # wrong goal in the header
    g = dict(h); g["goal"] = 1 - h["goal"]
    emit("goal_swapped", "E_TIPO_NODO", hh=g)
    for t in res:
        print(*t)


def fromtext(path, outdir):
    lines = [l.split("#")[0].split() for l in open(path)]
    lines = [l for l in lines if l]
    h = {"refs": [], "exits": [], "nodes": [], "gen": bytes(32), "dbhash": bytes(32), "dbtype": 0}
    refidx = {}
    for t in lines:
        if t[0] == "tipo":
            h["type"] = 1 if t[1] == "NON_PERDE" else 2
        elif t[0] == "obiettivo":
            h["goal"] = 0 if t[1] == "W" else 1
        elif t[0] == "radice":
            h["root"] = key_of(t[1])
        elif t[0] == "regole":
            h["rules"] = bytes.fromhex(t[1])
        elif t[0] == "database" and t[1] == "kingsrow2":
            h["dbtype"] = 1; h["dbhash"] = bytes.fromhex(t[2])
        elif t[0] == "rif":
            dig = bytes.fromhex(t[2][7:])
            refidx[int(t[1])] = dig
            h["refs"].append(dig + bytes([1 if t[3] == "NON_PERDE" else 2, 0 if t[4] == "W" else 1, 0, 0]) + key_of(t[5]) + bytes(15))
        elif t[0] in ("scelta", "tutte", "foglia"):
            g = {"scelta": 1, "tutte": 2, "foglia": 3}[t[0]]
            wit = key_of(t[2]) if g == 1 else bytes(13)
            rank = int(t[-1]) if "rango" in t else 0
            h["nodes"].append(key_of(t[1]) + bytes([g]) + wit + b"\x00" + struct.pack(">I", rank))
        elif t[0] == "uscita":
            h["exits"].append((key_of(t[1]), refidx[int(t[2])]))
    srt = sorted(h["refs"], key=lambda r: r[:32])
    pos = {r[:32]: i for i, r in enumerate(srt)}
    h["exits"] = [k + bytes(3) + struct.pack(">I", pos[d]) for k, d in h["exits"]]
    print(save(write(h), outdir))


if __name__ == "__main__":
    if sys.argv[1] == "info":
        h = read(sys.argv[2])
        print("type", h["type"], "goal", h["goal"], "R", len(h["refs"]), "U", len(h["exits"]), "M", len(h["nodes"]))
    elif sys.argv[1] == "mutate":
        mutate(sys.argv[2], sys.argv[3], int(sys.argv[4]))
    elif sys.argv[1] == "fromtext":
        fromtext(sys.argv[2], sys.argv[3])
