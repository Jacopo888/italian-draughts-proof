"""Audit 4 (catena): independent re-check of the skeleton part of the two final principals and of the
identity of every file of the two closures, without dama_verify.

Untrusted audit tool.  It uses the project's THIRD rules implementation (ref/, Python) for the moves, and
reads the binary headers from the format of docs/CERTIFICATE_SPEC.md 5.5 (written from the document, not from
verify/).  It does NOT re-check the exit certificates' records (that needs the checker or a new checker).

    python3 -I -B catena.py <ref dir> <goal W|B> <final folder> <principal sha> [<sample files to hash fully>]

Checks, each reported with a count and OK/FAIL:
  P1 principal file name = SHA-256 of its bytes (CR LF -> LF)
  P2 header: istanza dama, tipo NON_PERDE, obiettivo = goal, radice = initial position (White to move),
     regole = SHA-256 of docs/REGOLE.md, database kingsrow2 98caf23f...
  P3 the root has a record; records and exits disjoint; no node twice
  P4 every `scelta`: X to move, witness among ref's successors, witness covered (record or exit)
  P5 every `tutte`: opponent to move, EVERY ref successor covered
  P6 every exit: its `rif` is NON_PERDE <goal> with declared root = the exit itself; every rif used once
  P7 every node of the principal reachable from the root through the certificate (informative)
  F1 the folder holds exactly the principal and the cited files, each named <sha>.bin
  F2 each cited file: magic, version 1, dama, NON_PERDE, goal, header hash, offsets/length, root key = the
     declared root, rules hash, kingsrow2 98caf23f..., trailer magic, trailer hash = file name = rif sha
  F3 distribution of R (references inside exit certificates) and of producer generators
  F4 a sample of cited files hashed in full: SHA-256(all bytes before the final 32) = final field
"""
import hashlib
import os
import random
import struct
import sys
from collections import Counter, deque

REGOLE = "8bfb2ad7694d4a3da4609365c09ba0e59f81e6d33446441995b07724da88d73f"
DB = "98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985"
INIZIALE = "W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12"
BK = 65536

esiti = []


def esito(nome, ok, testo):
    esiti.append((nome, ok))
    print("%s %s %s" % (nome, "OK" if ok else "FAIL", testo), flush=True)


def chiave_fen(k):
    """13-byte key of CERTIFICATE_SPEC 5.5.2 -> canonical FEN (MOVE_GENERATOR_CLI 1)."""
    lato = k[0]
    w, b, d = struct.unpack(">III", k[1:13])
    if lato not in (0, 1) or w & b or d & ~(w | b) & 0xFFFFFFFF:
        return None
    if (w & ~d) & 0xF or (b & ~d) & 0xF0000000:
        return None

    def lista(m):
        return ",".join(("K" if d >> (n - 1) & 1 else "") + str(n) for n in range(1, 33) if m >> (n - 1) & 1)

    return "%s:W%s:B%s" % ("WB"[lato], lista(w), lista(b))


def main():
    refdir, x, cartella, psha = sys.argv[1:5]
    campione = int(sys.argv[5]) if len(sys.argv) > 5 else 0
    sys.path.insert(0, refdir)
    from fen import parse_fen, to_fen
    from rules import successors

    def canon(s):
        return to_fen(parse_fen(s))

    succ_cache = {}

    def succ(f):
        if f not in succ_cache:
            succ_cache[f] = sorted(to_fen(p) for p in successors(parse_fen(f)))
        return succ_cache[f]

    # ---------------------------------------------------------------- principal
    pp = os.path.join(cartella, psha + ".txt")
    raw = open(pp, "rb").read()
    h = hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()
    esito("P1", h == psha, "sha %s, %d byte" % (h, len(raw)))
    righe = [r.split("#")[0].split() for r in raw.decode("ascii").splitlines()]
    righe = [r for r in righe if r]
    testa = {}
    refs, uscite, recs = {}, {}, {}
    doppi = 0
    for r in righe:
        t = r[0]
        if t in ("CERTIFICATO", "istanza", "tipo", "obiettivo", "radice", "regole", "nome"):
            testa[t] = " ".join(r[1:])
        elif t == "database":
            testa[t] = " ".join(r[1:])
        elif t == "rif":
            k = int(r[1])
            assert r[2].startswith("sha256:")
            refs[k] = (r[2][7:], r[3], r[4], r[5])
        elif t == "uscita":
            n = canon(r[1])
            doppi += n in uscite or n in recs
            uscite[n] = int(r[2])
        elif t == "scelta":
            n = canon(r[1])
            doppi += n in uscite or n in recs
            recs[n] = ("scelta", canon(r[2]))
        elif t == "tutte":
            n = canon(r[1])
            doppi += n in uscite or n in recs
            recs[n] = ("tutte", None)
        elif t == "fine":
            pass
        else:
            esito("P0", False, "riga sconosciuta %r" % r[:3])
    radice = canon(testa.get("radice", "-"))
    ok2 = (testa.get("CERTIFICATO") == "1" and testa.get("istanza") == "dama" and testa.get("tipo") == "NON_PERDE"
           and testa.get("obiettivo") == x and testa.get("radice") == INIZIALE and radice == INIZIALE
           and testa.get("regole") == REGOLE and testa.get("database") == "kingsrow2 " + DB)
    esito("P2", ok2, "testa %s" % sorted(testa.items()))
    esito("P3", radice in recs and doppi == 0, "record %d (scelta %d, tutte %d), uscite %d, rif %d, doppi %d" % (
        len(recs), sum(v[0] == "scelta" for v in recs.values()), sum(v[0] == "tutte" for v in recs.values()),
        len(uscite), len(refs), doppi))
    coperto = lambda n: n in recs or n in uscite  # noqa: E731
    bad4, bad5, nsucc, senza_mosse = [], [], 0, 0
    for n, (g, w) in recs.items():
        lato = n[0]
        s = succ(n)
        if g == "scelta":
            if lato != x or w not in s or not coperto(w):
                bad4.append(n)
        else:
            if lato == x:
                bad5.append(n)
            if not s:
                senza_mosse += 1
            for q in s:
                nsucc += 1
                if not coperto(q):
                    bad5.append((n, q))
    esito("P4", not bad4, "scelte errate %d %s" % (len(bad4), bad4[:3]))
    esito("P5", not bad5, "risposte rigenerate %d, nodi tutte senza mosse %d, mancanti %d %s" % (
        nsucc, senza_mosse, len(bad5), bad5[:3]))
    bad6, usati = [], Counter()
    for u, k in uscite.items():
        usati[k] += 1
        r = refs.get(k)
        if r is None or r[1] != "NON_PERDE" or r[2] != x or canon(r[3]) != u:
            bad6.append(u)
    shas = [r[0] for r in refs.values()]
    esito("P6", not bad6 and set(usati) == set(refs) and max(usati.values()) == 1 and len(set(shas)) == len(shas),
          "uscite con rif errato %d, rif non usati %d, sha distinti %d" % (len(bad6), len(set(refs) - set(usati)),
                                                                          len(set(shas))))
    vis, coda = {radice}, deque([radice])
    while coda:
        n = coda.popleft()
        if n not in recs:
            continue
        g, w = recs[n]
        for q in ([w] if g == "scelta" else succ(n)):
            if q not in vis:
                vis.add(q)
                coda.append(q)
    esito("P7", True, "raggiunti dalla radice: record %d/%d, uscite %d/%d" % (
        len(vis & set(recs)), len(recs), len(vis & set(uscite)), len(uscite)))

    # ---------------------------------------------------------------- the files
    nomi = sorted(os.listdir(cartella))
    attesi = sorted([psha + ".txt"] + [s + ".bin" for s in shas])
    esito("F1", nomi == attesi, "file nella cartella %d, attesi %d, in piu' %s, mancanti %s" % (
        len(nomi), len(attesi), sorted(set(nomi) - set(attesi))[:3], sorted(set(attesi) - set(nomi))[:3]))
    radice_di = {r[0]: canon(r[3]) for r in refs.values()}
    bad, rdist, gen, byte = [], Counter(), Counter(), 0
    for s in shas:
        p = os.path.join(cartella, s + ".bin")
        size = os.path.getsize(p)
        byte += size
        with open(p, "rb") as f:
            hd = f.read(256)
            f.seek(size - 40)
            coda40 = f.read(40)
        motivi = []
        if hd[:8] != b"DAMACERT" or struct.unpack(">H", hd[8:10])[0] != 1 or hd[10] != 1:
            motivi.append("magia/versione/istanza")
        if hd[11] != 1 or hd[12] != (0 if x == "W" else 1) or hd[13] != 0:
            motivi.append("tipo/obiettivo")
        if hashlib.sha256(hd[:224]).digest() != hd[224:256]:
            motivi.append("impronta intestazione")
        R, U, M = struct.unpack(">QQQ", hd[128:152])
        sec = lambda n, L: n * L + -(-n // BK) * 32  # noqa: E731
        o1 = 256
        o2 = o1 + sec(R, 64)
        o3 = o2 + sec(U, 20)
        tot = o3 + sec(M, 32) + 40
        if struct.unpack(">QQQQ", hd[160:192]) != (o1, o2, o3, tot) or tot != size or struct.unpack(">I", hd[152:156])[0] != BK:
            motivi.append("offset/lunghezza")
        if chiave_fen(hd[16:29]) != radice_di[s] or hd[29:32] != b"\0\0\0":
            motivi.append("radice %s" % chiave_fen(hd[16:29]))
        if hd[32:64].hex() != REGOLE:
            motivi.append("regole")
        if hd[14] != 1 or hd[96:128].hex() != DB:
            motivi.append("database")
        if coda40[:8] != b"FINECERT" or coda40[8:].hex() != s:
            motivi.append("coda")
        if motivi:
            bad.append((s, motivi))
        rdist[R] += 1
        gen[hd[64:96].hex()] += 1
    esito("F2", not bad, "file binari %d, %d byte (con il principale %d), difetti %d %s" % (
        len(shas), byte, byte + len(raw), len(bad), bad[:3]))
    esito("F3", True, "R nei certificati delle uscite %s; generatori %s" % (dict(rdist), dict(gen)))
    if campione:
        rnd = random.Random(4)
        scelti = rnd.sample(shas, min(campione, len(shas)))
        bad = []
        for s in scelti:
            p = os.path.join(cartella, s + ".bin")
            size = os.path.getsize(p)
            hh = hashlib.sha256()
            with open(p, "rb") as f:
                left = size - 32
                while left:
                    b = f.read(min(left, 1 << 24))
                    hh.update(b)
                    left -= len(b)
                fin = f.read(32)
            if hh.hexdigest() != s or fin.hex() != s:
                bad.append(s)
        esito("F4", not bad, "campione %d file hashati per intero, difformi %d %s" % (len(scelti), len(bad), bad[:3]))
    print("ESITO", "TUTTO_OK" if all(o for _, o in esiti) else "DIFETTI", flush=True)


if __name__ == "__main__":
    main()
