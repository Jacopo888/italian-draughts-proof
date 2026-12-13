#!/usr/bin/env python3
"""Differential tester of the two certificate checkers (docs/CERTIFICATE_SPEC.md).

Every case is run through BOTH checkers with the command line of 7.3:

  verify  ~/dama-build/verify/dama_verify cert ...   (the trusted C++ checker)
  ref     python3 ref/dama_ref.py cert ...           (the Python reference checker;
          called in process through ref/cli_certificati.py, or as a separate
          process with --ref-processo; the corpus and extra cases always use
          the separate process)

and the two outputs are compared: exit code, first line (verdict; for
NON_VALIDO code, certificate and node), the PREMESSA lines and the AVVISO
lines (CERTIFICATE_SPEC 9.4 fixes their format).  Python 3, standard library only.
Run inside WSL.

Sources of cases:

  corpus    corpus/certificati/MANIFEST.tsv (the 123 cases of 8.2-8.3), with
            the expected result of the manifest;
  extra     verify/tests/cert/CASI_EXTRA.txt (cases of the C++ author);
  astratti  random abstract graphs (ref/generatore.py): cycles,
            transpositions, self-loops, nodes without moves for either
            player, database leaves true / lying / out of domain, certified
            or not; correct certificates of both types and goals (every
            construction mode of the generator), every mutation kind of the
            generator with its expected code, random mutations judged by the
            independent local conditions (8.4 point 2), natural candidates
            for non-certifiable roots, splits into 2-4 certificates with
            references (by name and by hash; NON_PERDE splits may be
            cyclic), PERDE reference cycles (E_CICLO_PERDE) and NON_PERDE
            cycles with and without closure (8.4 point 3), lemmas across
            goals (4.2, D8), duplicated / missing / unrelated package files,
            version and text-format fuzzing, graph fuzzing, usage errors;
  dama      real positions: the closed universe of positions with at most one
            piece per side (about 7,400 positions, every successor inside),
            or the full reachable graph of a random small position, with a
            random fake table (true and lying values, `?`, out-of-domain and
            uncovered entries, `cert` or not).  The abstract graph seen by the
            oracle has the real successors and, as `db` lines, the answers of
            the domain predicate of 3.3 on the table.  Certificates are built
            on that graph and translated to FEN; same mutations as above.
            Every dama case whose package converts to binary
            (`dama_verify converti`, references rewritten as sha256) is also
            checked in binary: same validity, same PREMESSA lines.

Checks, for every case:

  * the two checkers agree (exit code, first line, PREMESSA, AVVISO);
  * the agreed result matches the expectation when the case has one
    (corpus, extra, generator mutations, correct-by-construction
    certificates, local conditions of 8.4 point 2);
  * oracle: if a case is accepted, every record of every certificate of the
    closure is in the certifiable set (6.5) of its type and goal (NPc_X or
    PEc_X).  A certificate accepted for a node that the oracle says is not
    certifiable is reported;
  * no crash, no E_INTERNO, no exit code other than 0, 1, 2.

On a mismatch the case is printed (files, command lines, both outputs), a
greedy line-deletion minimisation is attempted, the case is kept on disk
(--conserva) and the exit code is 1.  Coverage statistics are printed at the
end (per error code, per certificate type, packages with several
certificates, packages with reference cycles, dama cases, binary checks).

Examples:
  python3 scripts/confronta_cert.py                         # moderate default
  python3 scripts/confronta_cert.py --grafi 600 --dama 160 --jobs 8 --seme 7
  python3 scripts/confronta_cert.py --solo corpus,extra
"""

import argparse
import functools
import io
import json
import multiprocessing
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import zlib
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(ROOT, "ref")
sys.path.insert(0, REF)

import certificati as rc          # noqa: E402
import cli_certificati            # noqa: E402
import generatore as gen          # noqa: E402
import oracolo                    # noqa: E402
import rules                      # noqa: E402
from fen import FenError, parse_fen, to_fen   # noqa: E402
from grafo import Grafo, GrafoMalformato, leggi_grafo, righe_con_errori   # noqa: E402

VERIFY_EXE = os.path.join(os.path.expanduser("~"), "dama-build", "verify", "dama_verify")
CORPUS = os.path.join(ROOT, "corpus", "certificati")
EXTRA = os.path.join(ROOT, "verify", "tests", "cert")
TIPI = ("NON_PERDE", "PERDE")
MODI = ("espandi", "foglie", "caso")
NODO_FALSO = "W:W2:B9"          # a white man on square 2: not a valid position
REGOLE = rc.impronta_regole()
SORGENTI = ("corpus", "extra", "astratti", "dama")

# ---------------------------------------------------------------------------
# Speed only: memoised fixed points (per graph object) and successors.  The
# functions are pure; the memo is cleared for every unit of work.
# ---------------------------------------------------------------------------

_MEMO = {}


def _memo(name, f):
    def w(g, x):
        key = (name, id(g), x)
        hit = _MEMO.get(key)
        if hit is not None and hit[0] is g:
            return hit[1]
        r = f(g, x)
        _MEMO[key] = (g, r)
        return r
    return w


NPC = _memo("npc", oracolo.npc_set)
PEC = _memo("pec", oracolo.pec_set)
gen.npc_set = NPC
gen.pec_set = PEC

_successori_veri = rules.successors


@functools.lru_cache(maxsize=400000)
def _successori_memo(p):
    return tuple(_successori_veri(p))


rules.successors = lambda p: list(_successori_memo(p))


def insieme(g, tipo, x):
    return NPC(g, x) if tipo == "NON_PERDE" else PEC(g, x)[0]


# ---------------------------------------------------------------------------
# Cases and their execution
# ---------------------------------------------------------------------------

class Caso:
    """files: [(name, bytes)], the first is the principal; all go in the
    package folder.  atteso: None (no expectation), 'VALIDO', 'USO',
    'NON_VALIDO' (any code) or 'NON_VALIDO <code> <cert> <node>' with '*'
    wildcards.  g / fen2id: abstract graph (and FEN -> id) for the oracle."""

    def __init__(self, nome, sorgente, files, richiesta, grafo=None, tabella=None,
                 usa_db=True, atteso=None, premesse=None, contiene=(), corretto=False,
                 condizioni=None, g=None, fen2id=None, binario=False, ref_processo=False,
                 argomenti_extra=()):
        self.nome, self.sorgente, self.files, self.richiesta = nome, sorgente, files, richiesta
        self.grafo, self.tabella, self.usa_db = grafo, tabella, usa_db
        self.atteso, self.premesse, self.contiene = atteso, premesse, list(contiene)
        self.corretto, self.condizioni = corretto, condizioni
        self.g, self.fen2id, self.binario = g, fen2id, binario
        self.ref_processo = ref_processo
        self.argomenti_extra = list(argomenti_extra)

    def copia(self, **kw):
        c = Caso(self.nome, self.sorgente, list(self.files), self.richiesta, self.grafo,
                 self.tabella, self.usa_db, self.atteso, self.premesse, self.contiene,
                 self.corretto, self.condizioni, self.g, self.fen2id, self.binario,
                 self.ref_processo, self.argomenti_extra)
        for k, v in kw.items():
            setattr(c, k, v)
        return c


class Esito:
    def __init__(self, code, out, err):
        self.code, self.out, self.err = code, out, err
        self.lines = [l for l in out.split("\n") if l.strip() != ""]

    def prima(self):
        return self.lines[0] if self.lines else ""

    def testa(self):
        t = self.prima().split()
        return tuple(t[:4]) if t and t[0] == "NON_VALIDO" else tuple(t[:1])

    def firma(self):
        return (self.code, self.testa(),
                tuple(l for l in self.lines if l.startswith("PREMESSA ")),
                tuple(l for l in self.lines if l.startswith("AVVISO ")))

    def codice(self):
        t = self.testa()
        if self.code == 2 and not t:
            return "USO"
        if t and t[0] == "NON_VALIDO" and len(t) > 1:
            return t[1]
        return t[0] if t else "?"

    def mostra(self):
        return "exit %d\n%s%s" % (self.code, self.out, ("stderr: " + self.err) if self.err else "")


def materializza(caso, d):
    pac = os.path.join(d, "pac")
    os.makedirs(pac)
    for name, data in caso.files:
        with open(os.path.join(pac, name), "wb") as f:
            f.write(data)
    args = ["--richiesta"] + list(caso.richiesta)
    if caso.grafo is not None:
        p = os.path.join(d, "grafo.txt")
        with open(p, "wb") as f:
            f.write(caso.grafo)
        args += ["--grafo", p]
    if caso.tabella is not None and caso.usa_db:
        p = os.path.join(d, "tabella.txt")
        with open(p, "wb") as f:
            f.write(caso.tabella)
        args += ["--db", "finta", p]
    args += caso.argomenti_extra
    args += ["--pacchetto", pac, os.path.join(pac, caso.files[0][0])]
    return args


def esegui_verify(cfg, args):
    try:
        p = subprocess.run([cfg.verify, "cert"] + args, capture_output=True, text=True,
                           timeout=600)
        return Esito(p.returncode, p.stdout, p.stderr)
    except subprocess.TimeoutExpired:
        return Esito(124, "", "timeout")


def esegui_ref(args, processo):
    if processo:
        try:
            p = subprocess.run([sys.executable, os.path.join(REF, "dama_ref.py"), "cert"] + args,
                               capture_output=True, text=True, timeout=1800)
            return Esito(p.returncode, p.stdout, p.stderr)
        except subprocess.TimeoutExpired:
            return Esito(124, "", "timeout")
    out, err = io.StringIO(), io.StringIO()
    try:
        code = cli_certificati.main("cert", list(args), out, err)
    except Exception:
        return Esito(99, out.getvalue(), "eccezione:\n" + traceback.format_exc())
    return Esito(code, out.getvalue(), err.getvalue())


def esegui_entrambi(cfg, caso, tmp):
    d = tempfile.mkdtemp(dir=tmp)
    try:
        args = materializza(caso, d)
        ev = esegui_verify(cfg, args)
        er = esegui_ref(args, caso.ref_processo or cfg.ref_processo)
        extra = {}
        if caso.binario and ev.code in (0, 1) and er.code in (0, 1):
            extra["binario"] = controlla_binario(cfg, caso, d, args, ev)
        return ev, er, extra
    finally:
        shutil.rmtree(d, ignore_errors=True)


# ---------------------------------------------------------------------------
# Package analysis (closure, cycles) and the oracle check
# ---------------------------------------------------------------------------

def analizza(files):
    info = {}
    for name, data in files:
        c = dict(nome=None, tipo=None, x=None, rec=[], rif=[], imp=rc.impronta_testo(data))
        for _n, sym, err in righe_con_errori(data):
            k = sym[0]
            if k == "nome" and len(sym) == 2 and c["nome"] is None:
                c["nome"] = sym[1]
            elif k == "tipo" and len(sym) == 2:
                c["tipo"] = sym[1]
            elif k == "obiettivo" and len(sym) == 2:
                c["x"] = sym[1]
            elif k in ("scelta", "tutte", "foglia") and len(sym) >= 2:
                c["rec"].append(sym[1])
            elif k == "rif" and len(sym) >= 3:
                c["rif"].append(sym[2])
        info[name] = c
    return info


def chiusura(info, principale):
    order, archi, i = [principale], {}, 0
    while i < len(order):
        f = order[i]
        i += 1
        archi[f] = []
        for t in info[f]["rif"]:
            if t.startswith("nome:"):
                tg = [h for h in info if info[h]["nome"] == t[5:]]
            elif t.startswith("sha256:"):
                tg = [h for h in info if info[h]["imp"] == t[7:]]
            else:
                tg = []
            if tg:
                archi[f].append(tg[0])
                if tg[0] not in order:
                    order.append(tg[0])
    return order, archi


def ha_ciclo(order, archi, ammessi=None):
    ammessi = set(order) if ammessi is None else ammessi
    for s in order:
        if s not in ammessi:
            continue
        stack, seen = [t for t in archi.get(s, []) if t in ammessi], set()
        while stack:
            q = stack.pop()
            if q == s:
                return True
            if q in seen:
                continue
            seen.add(q)
            stack.extend(t for t in archi.get(q, []) if t in ammessi)
    return False


def controllo_oracolo(caso, info, order):
    g = caso.g
    if g is None and caso.grafo is not None:
        try:
            g = leggi_grafo(caso.grafo)
        except GrafoMalformato:
            return []
    if g is None:
        return []
    out = []
    for f in order:
        c = info[f]
        if c["tipo"] not in TIPI or c["x"] not in ("W", "B"):
            continue
        Z = insieme(g, c["tipo"], c["x"])
        for node in c["rec"]:
            q = caso.fen2id.get(node) if caso.fen2id is not None else node
            if q is None or q not in g.tratto:
                out.append("oracolo: record %s di %s fuori dal grafo dell'oracolo" % (node, f))
            elif q not in Z:
                out.append("oracolo: %s accettato con il record %s (%s), che non e' in %s_%s"
                           % (f, node, q, "NPc" if c["tipo"] == "NON_PERDE" else "PEc", c["x"]))
    return out


# ---------------------------------------------------------------------------
# Binary (dama): same validity and premises after `converti`
# ---------------------------------------------------------------------------

def controlla_binario(cfg, caso, d, args, ev):
    info = analizza(caso.files)
    by_name = {}
    for f, c in info.items():
        if c["nome"] is not None:
            by_name.setdefault(c["nome"], []).append(f)
    deps = {}
    for f, c in info.items():
        deps[f] = []
        for t in c["rif"]:
            if not t.startswith("nome:"):
                return "saltato"
            tg = by_name.get(t[5:], [])
            if len(tg) != 1:
                return "saltato"
            deps[f].append(tg[0])
    principale = caso.files[0][0]
    needed, todo = [], [principale]
    while todo:
        f = todo.pop()
        if f not in needed:
            needed.append(f)
            todo.extend(deps[f])
    order, state = [], {}

    def visit(f):
        if state.get(f) == 1:
            raise ValueError("ciclo")
        if state.get(f) == 2:
            return
        state[f] = 1
        for t in deps[f]:
            visit(t)
        state[f] = 2
        order.append(f)
    try:
        for f in needed:
            visit(f)
    except ValueError:
        return "saltato"
    data = dict(caso.files)
    bdir, tdir = os.path.join(d, "bin"), os.path.join(d, "bintesto")
    os.makedirs(bdir)
    os.makedirs(tdir)
    hashes = {}
    for f in order:
        lines = []
        for line in data[f].decode("latin-1").split("\n"):
            t = line.split()
            if t and t[0] == "rif" and len(t) >= 3 and t[2].startswith("nome:"):
                t[2] = "sha256:" + hashes[by_name[t[2][5:]][0]]
                line = " ".join(t)
            lines.append(line)
        tp = os.path.join(tdir, f)
        with open(tp, "wb") as fh:
            fh.write("\n".join(lines).encode("latin-1"))
        bp = os.path.join(bdir, f + ".bin")
        p = subprocess.run([cfg.verify, "converti", tp, bp], capture_output=True, text=True)
        if p.returncode != 0:
            return "saltato"
        hashes[f] = p.stdout.strip()
    bargs = list(args)
    i = bargs.index("--pacchetto")
    bargs[i + 1] = bdir
    bargs[-1] = os.path.join(bdir, principale + ".bin")
    eb = esegui_verify(cfg, bargs)
    problems = []
    if (eb.code == 0) != (ev.code == 0) or eb.code not in (0, 1):
        problems.append("binario: testo %r, binario %r" % (ev.prima(), eb.prima()))
    elif eb.code == 0:
        pt = [l for l in ev.lines if l.startswith("PREMESSA")]
        pb = [l for l in eb.lines if l.startswith("PREMESSA")]
        if pt != pb:
            problems.append("binario: premesse diverse %r / %r" % (pt, pb))
    rr = random.Random(hashes[principale])
    if not problems and rr.random() < 0.25:
        em = esegui_verify(cfg, bargs[:-1] + ["--memoria", "1", bargs[-1]])
        if em.firma()[:2] != eb.firma()[:2]:
            problems.append("binario: --memoria 1 %r, predefinita %r" % (em.prima(), eb.prima()))
    if not problems and rr.random() < 0.3:
        problems += mutazioni_binarie(cfg, rr, bargs, eb)
    return problems or "ok"


def _be(b, at, n):
    return int.from_bytes(b[at:at + n], "big")


def rihash(f):
    """Recompute the block, header and file hashes of a binary certificate (5.5)."""
    import hashlib
    f = bytearray(f)
    for cnt_at, off_at, ln in ((128, 160, 64), (136, 168, 20), (144, 176, 32)):
        n, off = _be(f, cnt_at, 8), _be(f, off_at, 8)
        b = 0
        while b * 65536 < n:
            k = min(65536, n - b * 65536) * ln
            at = off + b * (65536 * ln + 32)
            f[at + k:at + k + 32] = hashlib.sha256(bytes(f[at:at + k])).digest()
            b += 1
    f[224:256] = hashlib.sha256(bytes(f[:224])).digest()
    f[-32:] = hashlib.sha256(bytes(f[:-32])).digest()
    return bytes(f)


def mutazioni_binarie(cfg, rr, bargs, eb):
    """8.4 point 1 on generated files (verify only, ref has no binary reader):
    any changed byte is never VALIDO; records swapped or repeated with the
    hashes recomputed give E_ORDINE / E_DUPLICATO; version 2 gives E_VERSIONE."""
    path = bargs[-1]
    with open(path, "rb") as fh:
        orig = fh.read()
    out = []
    muts = []
    i = rr.randrange(len(orig))
    flipped = bytearray(orig)
    flipped[i] ^= 1 << rr.randrange(8)
    muts.append(("byte %d cambiato" % i, bytes(flipped), None))
    m, off = _be(orig, 144, 8), _be(orig, 176, 8)
    if 2 <= m <= 65536:
        j = rr.randrange(m - 1)
        a, b = off + 32 * j, off + 32 * (j + 1)
        sw = bytearray(orig)
        sw[a:a + 32], sw[b:b + 32] = orig[b:b + 32], orig[a:a + 32]
        muts.append(("record %d e %d scambiati" % (j, j + 1), rihash(sw), "E_ORDINE"))
        du = bytearray(orig)
        du[b:b + 32] = orig[a:a + 32]
        muts.append(("record %d ripetuto" % j, rihash(du), "E_DUPLICATO"))
    if eb.codice() in ("E_TIPO_ERRATO", "E_OBIETTIVO_ERRATO", "E_RADICE_ERRATA", "E_REGOLE",
                       "E_DATABASE"):
        muts = [(w, d, None) for w, d, _c in muts]      # phase 0 comes first (7.1)
    v2 = bytearray(orig)
    v2[9] = 2
    muts.append(("versione 2", bytes(v2), "E_VERSIONE"))
    for what, data, code in muts:
        with open(path, "wb") as fh:
            fh.write(data)
        e = esegui_verify(cfg, bargs)
        got = e.codice()
        STATS_BIN["binario-mutato:" + got] += 1
        if e.code != 1 or (code is not None and got != code):
            out.append("binario mutato (%s): atteso %s, ottenuto %r" % (what, code or "NON_VALIDO", e.prima()))
    with open(path, "wb") as fh:
        fh.write(orig)
    return out


STATS_BIN = Counter()


# ---------------------------------------------------------------------------
# Judging one case
# ---------------------------------------------------------------------------

def confronta_atteso(atteso, e):
    if atteso is None:
        return True
    if atteso == "USO":
        return e.code == 2 and not e.lines
    if atteso == "VALIDO":
        return e.code == 0 and e.testa() == ("VALIDO",)
    t = atteso.split()
    if t == ["NON_VALIDO"]:
        return e.code in (1, 2) and e.testa()[:1] == ("NON_VALIDO",)
    got = e.testa()
    if len(got) != len(t):
        return False
    return all(a == "*" or a == b for a, b in zip(t, got))


def giudica(caso, ev, er, extra, stats):
    problemi = []
    for nome, e in (("verify", ev), ("ref", er)):
        if e.code not in (0, 1, 2) or "E_INTERNO" in e.prima():
            problemi.append("crash/E_INTERNO in %s" % nome)
    divergenza = ev.firma() != er.firma()
    if divergenza:
        problemi.append("divergenza tra verify e ref")
    else:
        if not confronta_atteso(caso.atteso, ev):
            problemi.append("atteso %r, entrambi danno %r" % (caso.atteso, ev.prima() or "exit %d" % ev.code))
        if caso.premesse is not None and ev.code == 0:
            got = sorted(l for l in ev.lines if l.startswith("PREMESSA "))
            if got != sorted(caso.premesse):
                problemi.append("premesse attese %r, ottenute %r" % (caso.premesse, got))
        for line in caso.contiene:
            if line not in ev.lines:
                problemi.append("manca la riga %r" % line)
        if caso.corretto and ev.code != 0:
            problemi.append("SEMANTICA: certificato corretto per costruzione rifiutato")
        if caso.condizioni is not None and (ev.code == 0) != caso.condizioni:
            problemi.append("SEMANTICA: condizioni locali (8.4.2) %s, verdetto %r"
                            % (caso.condizioni, ev.prima()))
    info = analizza(caso.files)
    order, archi = chiusura(info, caso.files[0][0])
    for nome, e in (("verify", ev), ("ref", er)):
        if e.code == 0:
            for p in controllo_oracolo(caso, info, order):
                problemi.append("SEMANTICA (%s): %s" % (nome, p))
    b = extra.get("binario")
    if isinstance(b, list):
        problemi.extend(b)
    # statistics (of the verify result when the two agree)
    stats["casi"] += 1
    stats["sorgente:" + caso.sorgente] += 1
    stats["genere:" + (caso.nome if caso.sorgente in ("astratti", "dama") else caso.sorgente)] += 1
    stats["codice:" + ev.codice()] += 1
    if caso.richiesta and caso.richiesta[0] in TIPI:
        stats["tipo:" + caso.richiesta[0]] += 1
        stats["tipo+codice:%s %s" % (caso.richiesta[0], ev.codice())] += 1
    if len(order) >= 2:
        stats["pacchetti con piu' certificati (chiusura >= 2)"] += 1
        if ev.code == 0:
            stats["pacchetti con piu' certificati, VALIDO"] += 1
    if ha_ciclo(order, archi):
        stats["chiusure con un ciclo di riferimenti"] += 1
        perde = {f for f in order if info[f]["tipo"] == "PERDE"}
        if ha_ciclo(order, archi, perde):
            stats["chiusure con un ciclo PERDE"] += 1
        elif ev.code == 0:
            stats["cicli NON_PERDE accettati"] += 1
    if caso.grafo is None:
        stats["casi dama"] += 1
    if b is not None:
        stats["binario:" + ("ok" if b == "ok" else "saltato" if b == "saltato" else "problema")] += 1
    for l in ev.lines:
        if l.startswith("PREMESSA "):
            stats["premessa:" + " ".join(l.split()[:2])] += 1
        if l.startswith("AVVISO "):
            stats["avviso:" + l.split()[1]] += 1
    return problemi


# ---------------------------------------------------------------------------
# Minimisation of a divergence (greedy deletion of lines)
# ---------------------------------------------------------------------------

def minimizza(cfg, caso, tmp, budget=400):
    def diverge(c):
        ev, er, _ = esegui_entrambi(cfg, c.copia(binario=False), tmp)
        return ev.firma() != er.firma()

    cur = caso.copia(binario=False)
    changed = True
    while changed and budget > 0:
        changed = False
        # whole package files other than the principal
        for i in range(len(cur.files) - 1, 0, -1):
            if budget <= 0:
                break
            cand = cur.copia(files=cur.files[:i] + cur.files[i + 1:])
            budget -= 1
            if diverge(cand):
                cur, changed = cand, True
        for fi in range(len(cur.files)):
            name, data = cur.files[fi]
            lines = data.split(b"\n")
            j = len(lines) - 1
            while j >= 0 and budget > 0:
                trial = lines[:j] + lines[j + 1:]
                files = list(cur.files)
                files[fi] = (name, b"\n".join(trial))
                budget -= 1
                if diverge(cur.copia(files=files)):
                    lines, changed = trial, True
                    cur = cur.copia(files=files)
                j -= 1
        if cur.grafo is not None:
            lines = cur.grafo.split(b"\n")
            j = len(lines) - 1
            while j >= 0 and budget > 0:
                trial = lines[:j] + lines[j + 1:]
                budget -= 1
                cand = cur.copia(grafo=b"\n".join(trial), g=None)
                if diverge(cand):
                    lines, changed, cur = trial, True, cand
                j -= 1
    return cur


# ---------------------------------------------------------------------------
# Source 1: the corpus of section 8 (MANIFEST.tsv)
# ---------------------------------------------------------------------------

def leggi(path):
    with open(path, "rb") as f:
        return f.read()


def sostituisci(data, sub):
    for k, v in sub.items():
        data = data.replace(k, v)
    return data


def casi_corpus():
    import corpus as cmod
    sub = cmod.sostituzioni(CORPUS)
    out = []
    for row in cmod.manifesto(CORPUS):
        files = [(os.path.basename(row["principale"]),
                  sostituisci(leggi(os.path.join(CORPUS, row["principale"])), sub))]
        if row["pacchetto"] != "-":
            for p in row["pacchetto"].split(","):
                files.append((os.path.basename(p), sostituisci(leggi(os.path.join(CORPUS, p)), sub)))
        grafo = leggi(os.path.join(CORPUS, row["grafo"])) if row["grafo"] != "-" else None
        tab = None
        if row["db"] != "-":
            tab = leggi(os.path.join(CORPUS, row["db"].split(" ", 1)[1]))
        if row["atteso"] == "VALIDO":
            atteso = "VALIDO"
            prem = [] if row["premesse"] == "-" else [
                sostituisci(p.encode(), sub).decode() for p in row["premesse"].split(";")]
        else:
            atteso = "NON_VALIDO %s %s %s" % (row["codice"], row["certificato"], row["nodo"])
            prem = None
        out.append(Caso("corpus/" + row["caso"], "corpus", files,
                        (row["tipo"], row["obiettivo"], row["radice"]), grafo, tab,
                        atteso=atteso, premesse=prem, ref_processo=True,
                        binario=grafo is None))
    return out


# ---------------------------------------------------------------------------
# Source 2: the extra cases of the C++ author (CASI_EXTRA.txt)
# ---------------------------------------------------------------------------

def casi_extra():
    sub = {b"@REGOLE@": REGOLE.encode()}
    for t in ("T1", "T2"):
        sub[("@%s@" % t).encode()] = rc.impronta_testo(
            leggi(os.path.join(EXTRA, "tabelle", t + ".txt"))).encode()
    out = []
    cur = None
    for line in leggi(os.path.join(EXTRA, "CASI_EXTRA.txt")).decode().split("\n"):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        t = line.split()
        if t[0] == "caso":
            cur = dict(id=t[1], grafo=None, principale=None, pacchetto=[], db=None,
                       richiesta=None, atteso=None, premesse=[], contiene=[])
        elif t[0] == "fine":
            sotto = "certificati" if cur["grafo"] else "dama"
            files = []
            for f in [cur["principale"]] + cur["pacchetto"]:
                p = os.path.join(EXTRA, "extra", f + ".txt")
                if not os.path.exists(p):
                    p = os.path.join(EXTRA, sotto, f + ".txt")
                files.append((f + ".txt", sostituisci(leggi(p), sub)))
            grafo = leggi(os.path.join(EXTRA, "grafi", cur["grafo"] + ".txt")) if cur["grafo"] else None
            tab = leggi(os.path.join(EXTRA, "tabelle", cur["db"] + ".txt")) if cur["db"] else None
            atteso = sostituisci(cur["atteso"].encode(), sub).decode()
            prem = [sostituisci(p.encode(), sub).decode() for p in cur["premesse"]]
            out.append(Caso("extra/" + cur["id"], "extra", files, tuple(cur["richiesta"]), grafo, tab,
                            atteso=atteso, premesse=prem if atteso == "VALIDO" else None,
                            contiene=cur["contiene"], ref_processo=True))
        elif t[0] == "grafo":
            cur["grafo"] = t[1]
        elif t[0] == "principale":
            cur["principale"] = t[1]
        elif t[0] == "pacchetto":
            cur["pacchetto"] = t[1:]
        elif t[0] == "db":
            cur["db"] = t[2]
        elif t[0] == "richiesta":
            cur["richiesta"] = t[1:]
        elif t[0] == "atteso":
            cur["atteso"] = " ".join(t[1:])
        elif t[0] == "premessa":
            cur["premesse"].append(" ".join(t[1:]))
        elif t[0] == "contiene":
            cur["contiene"].append(" ".join(t[1:]))
        else:
            raise ValueError("CASI_EXTRA.txt: riga sconosciuta %r" % line)
    return out


# ---------------------------------------------------------------------------
# Generated certificates: helpers shared by the abstract and dama sources
# ---------------------------------------------------------------------------

def riferiti(g, r):
    gen_, q, w, _k = r
    return [w] if gen_ == "scelta" else list(g.succ[q]) if gen_ == "tutte" else []


def dividi(g, c, rng, k):
    """Split a correct single certificate into k parts with references.
    PERDE: parts by rank intervals, references only towards lower ranks
    (acyclic).  NON_PERDE: random parts (references may form cycles).
    Return (main, others) or None.  Parts not reachable from the main one
    stay in the package as unrelated files."""
    recs = [list(r) for r in c.record]
    if len(recs) < 2:
        return None
    if c.tipo == "PERDE":
        ranks = sorted({r[3] for r in recs})
        if len(ranks) < 2:
            return None
        cuts = sorted(rng.sample(ranks[1:], min(k - 1, len(ranks) - 1)))
        part = {r[1]: sum(1 for t in cuts if r[3] >= t) for r in recs}
    else:
        part = {r[1]: rng.randrange(k) for r in recs}
    used = sorted(set(part.values()))
    if len(used) < 2:
        return None
    certs = {}
    for p in used:
        mine = [r for r in recs if part[r[1]] == p]
        radice = c.radice if part[c.radice] == p else mine[0][1]
        ct = gen.CT("%sp%d" % (c.nome, p), c.tipo, c.x, radice, c.database, c.istanza)
        ct.record = mine
        certs[p] = ct
    for p, ct in certs.items():
        idx = {}
        for r in ct.record:
            for t in riferiti(g, r):
                j = part.get(t, p)
                if j == p:
                    continue
                if j not in idx:
                    dst = certs[j]
                    ct.rif.append(["nome:" + dst.nome, dst.tipo, dst.x, dst.radice])
                    idx[j] = len(ct.rif)
                if [t, idx[j]] not in ct.uscite:
                    ct.uscite.append([t, idx[j]])
        if rng.random() < 0.5:
            rng.shuffle(ct.record)
        if rng.random() < 0.3:
            rng.shuffle(ct.uscite)
    main = certs[part[c.radice]]
    return main, [certs[p] for p in used if certs[p] is not main]


def a_sha256(main, others, testo=None):
    """Rewrite name references as sha256 references (hash of the text written
    by `testo`), bottom-up.  Return (main, others) as new CT objects, or None
    if the references are cyclic."""
    testo_di = testo or (lambda c: c.testo().encode())
    allc = [main] + others
    by = {c.nome: c.copia() for c in allc}
    done, testo = set(), {}

    def visit(n, stack):
        if n in done:
            return True
        if n in stack:
            return False
        stack.add(n)
        c = by[n]
        for r in c.rif:
            if r[0].startswith("nome:"):
                if not visit(r[0][5:], stack):
                    return False
                r[0] = "sha256:" + rc.impronta_testo(testo[r[0][5:]])
        stack.discard(n)
        testo[n] = testo_di(c)
        done.add(n)
        return True
    for c in allc:
        if not visit(c.nome, set()):
            return None
    return by[main.nome], [by[c.nome] for c in others]


TOKENS = ["CERTIFICATO", "1", "2", "01", "nome", "istanza", "astratta", "dama", "tipo",
          "NON_PERDE", "PERDE", "obiettivo", "W", "B", "radice", "regole", "generatore",
          "database", "nessuno", "grafo", "finta", "kingsrow2", "a" * 64, "A" * 64, "rif",
          "uscita", "scelta", "tutte", "foglia", "fine", "rango", "0", "7", "4294967295",
          "4294967296", "-1", "x", "Nome", "nome:c", "nome:Zz", "sha256:" + "0" * 64,
          "sha256:", "zz", NODO_FALSO, "W:W30:BK27,K26", "W:W30:BK26,K27", "@REGOLE@", "#"]


def fuzz_testo(rng, data, nodi):
    """1-3 random edits of a text file: lines deleted, repeated, swapped;
    tokens replaced, deleted, inserted; CR, control and non-ASCII bytes;
    truncation."""
    lines = data.split(b"\n")
    for _ in range(rng.randint(1, 3)):
        op = rng.randrange(11)
        i = rng.randrange(len(lines)) if lines else 0
        if not lines:
            lines = [b""]
        if op == 0 and len(lines) > 1:
            del lines[i]
        elif op == 1:
            lines.insert(i, lines[i])
        elif op == 2 and len(lines) > 1:
            j = min(i + 1, len(lines) - 1)
            lines[i], lines[j] = lines[j], lines[i]
        elif op in (3, 4, 5):
            t = lines[i].split()
            pool = TOKENS + list(nodi)
            if op == 3 and t:
                t[rng.randrange(len(t))] = rng.choice(pool).encode()
            elif op == 4 and t:
                del t[rng.randrange(len(t))]
            else:
                t.insert(rng.randint(0, len(t)), rng.choice(pool).encode())
            lines[i] = b" ".join(t)
        elif op == 6:
            lines[i] = lines[i] + rng.choice([b"\r", b" # commento \xe8\x01", b"\t", b"  "])
        elif op == 7:
            pos = rng.randint(0, len(lines[i]))
            lines[i] = lines[i][:pos] + rng.choice([b"\r", b"\x01", b"\xc3\xa8", b"\x7f", b"\t"]) \
                + lines[i][pos:]
        elif op == 8:
            blob = b"\n".join(lines)
            blob = blob[:rng.randint(0, len(blob))]
            lines = blob.split(b"\n")
        elif op == 9:
            lines.insert(i, rng.choice([b"", b"# solo commento", b"   ", b"fine", b"rif 1 nome:c PERDE W a"]))
        else:
            lines = [l.replace(b"\n", b"") + b"\r" for l in lines]
    return b"\n".join(lines)


def files_di(main, pac, traduci=None):
    out, seen = [], set()
    for i, c in enumerate([main] + list(pac)):
        name = "%02d_%s.txt" % (i, c.nome or "x")
        while name in seen:
            name = "_" + name
        seen.add(name)
        out.append((name, traduci(c) if traduci else c.testo().encode()))
    return out


def premesse_di(g, main, pac, traduttore=None):
    p = gen.premesse_attese(gen.Caso("", g, main, list(pac), None, "VALIDO"))
    return [traduttore.premessa(x) for x in p] if traduttore else p


def mutazioni_locali(g, c, rng):
    """8.4 point 2: random edits of a single certificate; the expected
    validity is gen.condizioni_locali (independent of both checkers)."""
    m = c.copia()
    for _step in range(rng.randint(1, 2)):
        op = rng.randrange(5)
        r = rng.choice(m.record) if m.record else None
        if op == 0 and r is not None:
            m.record.remove(r)
        elif op == 1 and r is not None:
            r[0] = "scelta"
            r[2] = rng.choice(g.ordine)
        elif op == 2 and r is not None:
            r[0] = rng.choice(["scelta", "tutte", "foglia"])
            r[2] = rng.choice(g.ordine) if r[0] == "scelta" else None
        elif op == 3 and r is not None and m.tipo == "PERDE":
            r[3] = rng.randint(0, r[3])
        elif op == 4:
            m.x = oracolo.altro(m.x)
    rng.shuffle(m.record)
    return m


def lemma_parziale(g, c, rng):
    """NON_PERDE c for G_X: one PERDE certificate for G_Y with root s in
    PEc_Y (built from the strategy, not the whole set), and the records of c
    that it holds replaced by exits.  None if no such s."""
    if c.tipo != "NON_PERDE":
        return None
    y = oracolo.altro(c.x)
    Z, _ = PEC(g, y)
    cand = [q for q in c.nodi() if q in Z and q != c.radice]
    if not cand:
        return None
    s = rng.choice(cand)
    lem = gen.genera(g, "PERDE", y, s, rng, modo=rng.choice(MODI), nome="lem" + c.nome)
    if lem is None:
        return None
    held = set(lem.nodi())
    m = c.copia()
    m.nome = c.nome + "l"
    m.record = [r for r in m.record if r[1] not in held or r[1] == c.radice]
    if not any(r[1] in held for r in c.record if r[1] != c.radice):
        return None
    m.rif.append(["nome:" + lem.nome, "PERDE", y, lem.radice])
    for q in c.nodi():
        if q in held and q != c.radice:
            m.uscite.append([q, len(m.rif)])
    return m, lem


def casi_da_certificato(rng, g, c, req, aggiungi, cfg, piccolo=True, traduttore=None):
    """All the derived cases of one correct certificate c (CT with ids)."""
    tipo, x = c.tipo, c.x
    aggiungi("corretto", c, [], req, atteso="VALIDO", premesse=premesse_di(g, c, [], traduttore),
             corretto=True)
    # every mutation kind of the generator, with its expected first line
    if len(c.record) <= cfg.max_record_mutazioni:
        for k in gen.mutazioni(g, c, rng):
            if traduttore is not None and k.grafo is not g:
                continue        # relabelling the graph's 'db' line has no draughts analogue
            atteso = k.atteso if k.atteso is not None else "NON_VALIDO"
            prem = premesse_di(k.grafo, k.principale, k.pacchetto, traduttore) \
                if atteso == "VALIDO" else None
            aggiungi("mut:" + k.nome, k.principale, k.pacchetto, k.richiesta, atteso=atteso,
                     premesse=prem, corretto=atteso == "VALIDO", g=k.grafo)
    # random mutations judged by the local conditions (8.4 point 2)
    for _ in range(cfg.mutazioni_locali):
        m = mutazioni_locali(g, c, rng)
        r = (m.tipo, m.x, m.radice) if rng.random() < 0.5 else req
        aggiungi("locale", m, [], r, condizioni=gen.condizioni_locali(g, m) and r == (m.tipo, m.x, m.radice))
    # splits into several certificates (8.4 point 3)
    for _ in range(cfg.divisioni):
        sp = dividi(g, c, rng, rng.randint(2, 4))
        if sp is None:
            break
        main, others = sp
        rng.shuffle(others)
        aggiungi("divisione", main, others, req, atteso="VALIDO",
                 premesse=premesse_di(g, main, others, traduttore), corretto=True)
        sh = a_sha256(main, others, traduttore)
        if sh is not None and rng.random() < 0.5:
            aggiungi("divisione-sha256", sh[0], sh[1], req, atteso="VALIDO",
                     premesse=premesse_di(g, main, others, traduttore), corretto=True)
        if main.rif:
            # back reference from another part to the main one: a cycle if that
            # part is in the closure (PERDE: E_CICLO_PERDE; NON_PERDE: allowed)
            others2 = [o.copia() for o in others]
            o = rng.choice(others2)
            back = [i for i, r in enumerate(o.rif, 1) if r[0] == "nome:" + main.nome]
            if not back:    # (if o already refers to the main part, the cycle is there)
                o.rif.append(["nome:" + main.nome, main.tipo, main.x, main.radice])
                if [main.radice, len(o.rif)] not in o.uscite and \
                        main.radice not in [u[0] for u in o.uscite]:
                    o.uscite.append([main.radice, len(o.rif)])
            fs = files_di(main, others2)
            info = analizza(fs)
            order, archi = chiusura(info, fs[0][0])
            ciclo = ha_ciclo(order, archi)
            if tipo == "PERDE":
                atteso = "NON_VALIDO E_CICLO_PERDE * -" if ciclo else "VALIDO"
            else:
                atteso = "VALIDO"
            aggiungi("divisione-ciclo-%s" % ("perde" if tipo == "PERDE" else "non-perde"),
                     main, others2, req, atteso=atteso, corretto=atteso == "VALIDO")
            # a referred certificate loses a record that an exit points to
            t = rng.choice(others)
            if len(t.record) > 1:
                others3 = [o.copia() for o in others]
                t3 = [o for o in others3 if o.nome == t.nome][0]
                del t3.record[rng.randrange(len(t3.record))]
                aggiungi("divisione-record-tolto", main, others3, req)
            # duplicated name (different content), same content twice, missing file
            target = [o for o in others if "nome:" + o.nome == main.rif[0][0]]
            if target:
                t = target[0]
                dup_files = files_di(main, others) + [("zz_gemello.txt", t.testo().encode() +
                                                       b"# gemello\n")]
                aggiungi("nome-ripetuto", main, others, req,
                         atteso="NON_VALIDO E_DUPLICATO %s -" % t.nome, file_extra=dup_files)
                same = files_di(main, others) + [("zz_copia.txt", t.testo().encode())]
                aggiungi("stesso-contenuto-due-volte", main, others, req, atteso="VALIDO",
                         corretto=True, file_extra=same)
                rest = [o for o in others if o is not t]
                aggiungi("rif-mancante", main, rest, req,
                         atteso="NON_VALIDO E_RIF_MANCANTE %s -" % main.nome)
                # the same certificate referred to once by name and once by
                # hash (9.4: allowed; the unused one is a warning)
                testo_di = traduttore or (lambda z: z.testo().encode())
                m2 = main.copia()
                m2.rif.append(["sha256:" + rc.impronta_testo(testo_di(t)), t.tipo, t.x, t.radice])
                aggiungi("rif-per-nome-e-per-impronta", m2, others, req, atteso="VALIDO", corretto=True,
                         contiene=["AVVISO riferimento-non-usato %s sha256:%s"
                                   % (main.nome, rc.impronta_testo(testo_di(t)))])
                # a referred certificate in the closure with another rules hash
                if traduttore is not None:
                    def regole_errate(files, nome=t.nome):
                        out = []
                        for n, d in files:
                            if d.startswith(b"CERTIFICATO 1\nnome %s\n" % nome.encode()):
                                d = d.replace(REGOLE.encode(), b"0" * 64)
                            out.append((n, d))
                        return out
                    aggiungi("regole-di-un-riferito", main, others, req,
                             atteso="NON_VALIDO E_REGOLE %s -" % t.nome, file_finali=regole_errate)
                # text fuzzing of a referred file
                def fuzz_riferito(files, nome=t.nome):
                    return [(n, fuzz_testo(rng, d, []) if d.startswith(b"CERTIFICATO 1\nnome %s\n"
                                                                       % nome.encode()) else d)
                            for n, d in files]
                aggiungi("fuzz-riferito", main, others, req, file_finali=fuzz_riferito)
    # lemmas across goals (4.2, D8)
    if tipo == "NON_PERDE":
        lp = lemma_parziale(g, c, rng)
        if lp is not None:
            aggiungi("lemma-avversario", lp[0], [lp[1]], req, atteso="VALIDO",
                     premesse=premesse_di(g, lp[0], [lp[1]], traduttore), corretto=True)
        if piccolo:
            la = gen.lemma_avversario(g, c, nome="lemmatot")
            if la is not None:
                aggiungi("lemma-avversario-intero", la[0], [la[1]], req, atteso="VALIDO",
                         premesse=premesse_di(g, la[0], [la[1]], traduttore), corretto=True)
    # a certificate without 'nome' is named by its content hash
    anon = c.copia()
    anon.nome = None
    aggiungi("senza-nome", anon, [], req, atteso="VALIDO", corretto=True,
             premesse=premesse_di(g, c, [], traduttore))
    m = c.copia()
    m.nome = None
    if m.record:
        del m.record[0]
        aggiungi("senza-nome-mutato", m, [], req)
    # unrelated files in the package folder (9.4: closure, not package)
    decoy = c.copia()
    decoy.nome = "esca"
    decoy.database = rng.choice(["finta " + "1" * 64, "kingsrow2 " + "2" * 64, "grafo"])
    aggiungi("file-estranei", c, [], req, atteso="VALIDO", corretto=True,
             premesse=premesse_di(g, c, [], traduttore),
             file_extra=files_di(c, [decoy]) + [("zz_rotto.bin", b"DAMACERT\x00\x07rotto"),
                                                ("zz_vuoto.txt", b"")])
    # version and header edits (9.4: magic, version, other fields, hash)
    for first, atteso in ((b"CERTIFICATO 2", "NON_VALIDO E_VERSIONE * -"),
                          (b"CERTIFICATO 2 nuovo formato", "NON_VALIDO E_VERSIONE * -"),
                          (b"CERTIFICATO 01", "NON_VALIDO E_VERSIONE * -"),
                          (b"CERTIFICATO 1 x", "NON_VALIDO E_FORMATO * -"),
                          (b"CERTIFICATO uno", "NON_VALIDO E_FORMATO * -")):
        if rng.random() < 0.3:
            aggiungi("versione", c, [], req, atteso=atteso, testo_principale=lambda b, f=first:
                     f + b[b.index(b"\n"):])
    # text fuzzing of the principal (no expectation: the two must agree)
    nodi = [traduttore.nodo(q) for q in g.ordine[:6]] if traduttore else g.ordine[:6]
    for _ in range(cfg.fuzz):
        aggiungi("fuzz-testo", c, [], req, testo_principale=lambda b: fuzz_testo(rng, b, nodi))


# ---------------------------------------------------------------------------
# Source 3: random abstract graphs
# ---------------------------------------------------------------------------

def fuzz_grafo(rng, data):
    lines = data.split(b"\n")
    op = rng.randrange(6)
    i = rng.randrange(len(lines))
    if op == 0 and len(lines) > 2:
        del lines[i]
    elif op == 1:
        lines.insert(i, lines[i])
    elif op == 2:
        t = lines[i].split()
        if t:
            t[rng.randrange(len(t))] = rng.choice([b"W", b"B", b"->", b"n0", b"Z", b"db", b"fuori",
                                                   b"V", b"cert", b"nodo", b"fine"])
        lines[i] = b" ".join(t)
    elif op == 3:
        lines.insert(i, rng.choice([b"db n0 P", b"db n1 V cert", b"db n0 fuori", b"nodo n0 W ->",
                                    b"nodo nuovo B -> n0", b"# commento \xff"]))
    elif op == 4:
        lines[i] = lines[i] + b"\r"
    else:
        lines[i] = lines[i] + b" n0"
    return b"\n".join(lines)


def unita_astratta(rng, cfg):
    n = rng.randint(1, 12) if rng.random() < 0.8 else rng.randint(13, cfg.max_nodi)
    g = gen.grafo_casuale(rng, n=n, p_db=rng.choice([0.0, 0.3, 0.6]),
                          p_bugia=rng.choice([0.0, 0.4, 0.8]))
    gt = g.testo().encode()
    casi = []

    def aggiungi(nome, main, pac, req, g=g, file_extra=None, testo_principale=None,
                 file_finali=None, **kw):
        files = file_extra if file_extra is not None else files_di(main, pac)
        if file_finali is not None:
            files = file_finali(files)
        if testo_principale is not None:
            files = [(files[0][0], testo_principale(files[0][1]))] + files[1:]
        casi.append(Caso("astratto/" + nome, "astratti", files, req,
                         g.testo().encode() if g is not None else gt, g=g, **kw))

    for tipo in TIPI:
        for x in "WB":
            Z = insieme(g, tipo, x)
            inside = [q for q in g.ordine if q in Z]
            q = rng.choice(inside) if inside and rng.random() < 0.8 else rng.choice(g.ordine)
            c = gen.genera(g, tipo, x, q, rng, modo=rng.choice(MODI), tutti=rng.random() < 0.3)
            if c is None:
                for cand in gen.candidati_naturali(g, tipo, x, q):
                    aggiungi("candidato", cand, [], (tipo, x, q), atteso="NON_VALIDO",
                             condizioni=False)
                continue
            casi_da_certificato(rng, g, c, (tipo, x, q), aggiungi, cfg)
    # the certificate of 6.6 (oracolo.py --certificato) for a random node, each
    # type and goal: it exists iff the node is certifiable, and then it passes
    q = rng.choice(g.ordine)
    for tipo in TIPI:
        for x in "WB":
            testo = oracolo.certificato(g, tipo, x, q)
            if testo is None:
                if q in insieme(g, tipo, x):
                    casi.append(Caso("astratto/oracolo-6.6", "astratti", [("o.txt", b"")], (tipo, x, q),
                                     gt, g=g, atteso="VALIDO"))   # reported: 6.6 gave NESSUNO
                continue
            casi.append(Caso("astratto/oracolo-6.6", "astratti", [("o.txt", testo.encode())], (tipo, x, q),
                             gt, g=g, atteso="VALIDO", corretto=True))
    # exhaustive enumeration on tiny graphs (8.4 point 2)
    if len(g.ordine) <= 2 and rng.random() < 0.3:
        tipo, x, q = rng.choice(TIPI), rng.choice("WB"), rng.choice(g.ordine)
        for c in gen.enumerazione(g, tipo, x, q, limite=40):
            aggiungi("enumerazione", c, [], (tipo, x, q), condizioni=gen.condizioni_locali(g, c))
    # graph fuzzing, usage errors
    base = [k for k in casi if k.nome == "astratto/corretto"]
    if base:
        k = rng.choice(base)
        gf = fuzz_grafo(rng, gt)
        try:
            g2 = leggi_grafo(gf)
        except GrafoMalformato:
            g2 = None
        casi.append(k.copia(nome="astratto/fuzz-grafo", grafo=gf, g=g2, atteso=None, premesse=None,
                            corretto=False))
        casi.append(k.copia(nome="astratto/uso-radice-assente",
                            richiesta=(k.richiesta[0], k.richiesta[1], "zz_assente"), atteso="USO",
                            premesse=None, corretto=False))
        dama = ("CERTIFICATO 1\nnome d\nistanza dama\ntipo PERDE\nobiettivo W\nradice W:W30:BK26,K27\n"
                "regole %s\ndatabase nessuno\ntutte W:W30:BK26,K27 rango 0\nfine\n" % REGOLE).encode()
        casi.append(k.copia(nome="astratto/uso-istanza-del-principale", files=[("d.txt", dama)],
                            atteso="USO", premesse=None, corretto=False))
        casi.append(k.copia(nome="astratto/uso-db-con-grafo", tabella=b"TABELLA-FINTA 1\ncopertura 1\nfine\n",
                            atteso="USO", premesse=None, corretto=False))
    return casi


# ---------------------------------------------------------------------------
# Source 4: real positions
# ---------------------------------------------------------------------------

_UNIVERSO = {}


def _canon(f):
    try:
        return to_fen(parse_fen(f))
    except FenError:
        return None


def universo_1v1():
    """Every position with at most one piece per side (closed under moves)."""
    if "1v1" in _UNIVERSO:
        return _UNIVERSO["1v1"]
    w_opts = [""] + [str(s) for s in range(5, 33)] + ["K%d" % s for s in range(1, 33)]
    b_opts = [""] + [str(s) for s in range(1, 29)] + ["K%d" % s for s in range(1, 33)]
    fens = []
    for side in "WB":
        for a in w_opts:
            for b in b_opts:
                if a and b and a.lstrip("K") == b.lstrip("K"):
                    continue
                f = _canon("%s:W%s:B%s" % (side, a, b))
                if f is not None:
                    fens.append(f)
    _UNIVERSO["1v1"] = _grafo_da(fens)
    return _UNIVERSO["1v1"]


def _grafo_da(fens):
    ist = rc.IstanzaDama(None)
    fen2id = {f: "q%d" % i for i, f in enumerate(fens)}
    g = Grafo()
    for f in fens:
        succ = ist.succ(f)
        for s in succ:
            if s not in fen2id:
                raise AssertionError("universo non chiuso: %s -> %s" % (f, s))
        g.aggiungi(fen2id[f], ist.tratto(f), [fen2id[s] for s in succ])
    id2fen = {v: k for k, v in fen2id.items()}
    return g, id2fen, fen2id, oracolo.valori_veri(g)


def grafo_piccolo(rng, cap):
    """Full reachable graph of a random position with 2-5 pieces, or None."""
    ist = rc.IstanzaDama(None)
    for _ in range(25):
        n = rng.randint(2, 5)
        squares = rng.sample(range(1, 33), n)
        w, b = [], []
        for i, s in enumerate(squares):
            col = "W" if i == 0 else "B" if i == 1 else rng.choice("WB")
            king = rng.random() < 0.08
            if not king and ((col == "W" and s <= 4) or (col == "B" and s >= 29)):
                king = True
            (w if col == "W" else b).append(("K" if king else "") + str(s))
        f = _canon("%s:W%s:B%s" % (rng.choice("WB"), ",".join(w), ",".join(b)))
        if f is None:
            continue
        order, seen, i = [f], {f}, 0
        while i < len(order) and len(order) <= cap:
            for s in ist.succ(order[i]):
                if s not in seen:
                    seen.add(s)
                    order.append(s)
            i += 1
        if len(order) <= cap and len(order) >= 6:
            return _grafo_da(order)
    return None


def valore_vero(vv, g, q):
    v = vv[q][0]
    if v == "P":
        return "P"
    return "V" if (v == "VW") == (g.tratto[q] == "W") else "S"


class Traduttore:
    def __init__(self, id2fen, db_hash):
        self.id2fen, self.db_hash = id2fen, db_hash

    def nodo(self, t):
        return self.id2fen.get(t, NODO_FALSO)

    def premessa(self, p):
        return p.replace(" grafo", " finta " + self.db_hash)

    def riga(self, atteso):
        if atteso is None or atteso in ("VALIDO", "USO", "NON_VALIDO"):
            return atteso
        t = atteso.split()
        if len(t) == 4 and t[3] not in ("-", "*"):
            t[3] = self.nodo(t[3])
        return " ".join(t)

    def __call__(self, c):
        # the optional 'generatore' line (informative, D9) in one file out of four
        generatore = zlib.crc32((c.nome or "").encode()) % 4 == 0
        out = ["CERTIFICATO 1"]
        if c.nome is not None:
            out.append("nome " + c.nome)
        db = c.database
        if db == "grafo":
            db = "finta " + self.db_hash
        out += ["istanza dama", "tipo " + c.tipo, "obiettivo " + c.x, "radice " + self.nodo(c.radice),
                "regole " + REGOLE]
        if generatore:
            out.append("generatore " + "ab" * 32)
        out.append("database " + db)
        for i, (t, tipo, ob, rad) in enumerate(c.rif, 1):
            out.append("rif %d %s %s %s %s" % (i, t, tipo, ob, self.nodo(rad)))
        for q, i in c.uscite:
            out.append("uscita %s %d" % (self.nodo(q), i))
        for gen_, q, w, k in c.record:
            line = gen_ + " " + self.nodo(q)
            if w is not None:
                line += " " + self.nodo(w)
            if k is not None:
                line += " rango %d" % k
            out.append(line)
        out.append("fine")
        return ("\n".join(out) + "\n").encode()


def unita_dama(rng, cfg):
    small = None
    if rng.random() < 0.35:
        small = grafo_piccolo(rng, cfg.dama_cap)
    g0, id2fen, fen2id, vv = small if small is not None else universo_1v1()
    # roots: positions with moves and a piece per side
    def due_parti(f):
        parts = f.split(":")
        return len(parts[1]) > 1 and len(parts[2]) > 1
    live = [q for q in g0.ordine if g0.succ[q] and due_parti(id2fen[q])]
    roots = rng.sample(live, min(len(live), cfg.radici_per_unita)) if live else [g0.ordine[0]]
    # fake table: entries near the roots and a few others; true or lying values
    near = set()
    for r in roots:
        frontier = [r]
        for _d in range(rng.randint(1, 4)):
            nxt = []
            for q in frontier:
                for s in g0.succ[q]:
                    if s not in near:
                        near.add(s)
                        nxt.append(s)
            frontier = nxt
        near.add(r)
    entries = [q for q in sorted(near, key=g0.ordine.index) if rng.random() < 0.6]
    entries += rng.sample(g0.ordine, min(len(g0.ordine), 20))
    p_bugia = rng.choice([0.0, 0.2, 0.5])
    copertura = rng.choice([0, 1, 1, 1, 2, 5])
    righe_tab, seen = [], set()
    for q in entries:
        if q in seen:
            continue
        seen.add(q)
        v = valore_vero(vv, g0, q)
        if rng.random() < p_bugia:
            v = rng.choice("VPS")
        if rng.random() < 0.05:
            v = "?"
        righe_tab.append("%s %s%s" % (id2fen[q], v, " cert" if rng.random() < 0.6 else ""))
    tab = ("TABELLA-FINTA 1\ncopertura %d\n" % copertura + "".join(l + "\n" for l in righe_tab)
           + "fine\n").encode()
    tabella = rc.TabellaFinta(tab)
    ist = rc.IstanzaDama(REGOLE, tabella)
    g = g0.copia()
    for q in seen:
        if g.succ[q]:
            f = ist.foglia(id2fen[q])
            g.db[q] = (f[1], f[2]) if f[0] == "FOGLIA" else "fuori"
    tr = Traduttore(id2fen, rc.impronta_testo(tab))
    casi = []

    def aggiungi(nome, main, pac, req, g=g, file_extra=None, testo_principale=None,
                 file_finali=None, **kw):
        files = file_extra if file_extra is not None else files_di(main, pac, tr)
        if file_extra is not None:
            files = [(n, tr_testo(d)) for n, d in files]
        if file_finali is not None:
            files = file_finali(files)
        if testo_principale is not None:
            files = [(files[0][0], testo_principale(files[0][1]))] + files[1:]
        if "atteso" in kw:
            kw["atteso"] = tr.riga(kw["atteso"])
        req2 = (req[0], req[1], tr.nodo(req[2]))
        casi.append(Caso("dama/" + nome, "dama", files, req2, None, tab, g=g, fen2id=fen2id,
                         binario=True, **kw))

    def tr_testo(d):
        # files given as abstract text (file_extra): re-read as CT is not
        # possible in general; translate token by token
        out = []
        for line in d.split(b"\n"):
            t = line.split()
            t = [tr.nodo(x.decode()).encode() if x.decode() in id2fen else x for x in t]
            if t[:1] == [b"istanza"]:
                t = [b"istanza", b"dama"]
            if t[:2] == [b"database", b"grafo"]:
                t = [b"database", b"finta", tr.db_hash.encode()]
            line = b" ".join(t)
            out.append(line)
            if t[:2] == [b"istanza", b"dama"]:
                pass
        res = b"\n".join(out)
        # add the rules line after 'radice' (instance dama)
        lines = res.split(b"\n")
        for i, l in enumerate(lines):
            if l.startswith(b"radice "):
                lines.insert(i + 1, b"regole " + REGOLE.encode())
                break
        return b"\n".join(lines)

    for root in roots:
        for tipo in TIPI:
            for x in "WB":
                c = None
                for modo in rng.sample(MODI, 3):
                    c = gen.genera(g, tipo, x, root, rng, modo=modo,
                                   tutti=len(g.ordine) <= 60 and rng.random() < 0.3)
                    if c is not None and len(c.record) <= cfg.dama_max_record:
                        break
                    c = None
                if c is None:
                    Z = insieme(g, tipo, x)
                    if root not in Z and len(g.ordine) <= cfg.dama_cap:
                        for cand in gen.candidati_naturali(g, tipo, x, root)[1::2]:
                            if len(cand.record) <= cfg.dama_max_record:
                                aggiungi("candidato", cand, [], (tipo, x, root), atteso="NON_VALIDO",
                                         condizioni=False)
                    continue
                req = (tipo, x, root)
                casi_da_certificato(rng, g, c, req, aggiungi, cfg, piccolo=len(g.ordine) <= 60,
                                    traduttore=tr)
                # dama-specific: request root not canonical, other database
                # identities, no table loaded, usage errors
                base = [z for z in casi if z.nome == "dama/corretto"][-1]
                casi.append(base.copia(nome="dama/radice-non-canonica",
                                       richiesta=(tipo, x, base.richiesta[2] + ".")))
                rad = base.richiesta[2].encode()
                data = base.files[0][1].replace(b"radice " + rad + b"\n", b"radice " + rad + b".\n")
                casi.append(base.copia(nome="dama/radice-dichiarata-non-canonica",
                                       files=[(base.files[0][0], data)],
                                       atteso="NON_VALIDO E_RADICE_ERRATA %s %s." % (c.nome, rad.decode()),
                                       premesse=None, corretto=False))
                if c.database != "nessuno":
                    casi.append(base.copia(nome="dama/senza-tabella", usa_db=False,
                                           atteso="NON_VALIDO E_DATABASE %s -" % c.nome,
                                           premesse=None, corretto=False))
                    for altro_db, code in ((b"kingsrow2 " + tr.db_hash.encode(), "E_DATABASE"),
                                           (b"finta " + b"0" * 64, "E_DATABASE"),
                                           (b"grafo", "E_FORMATO")):
                        data = base.files[0][1].replace(b"finta " + tr.db_hash.encode(), altro_db)
                        nodo = "-"
                        casi.append(base.copia(nome="dama/database-" + code, files=[(base.files[0][0], data)],
                                               atteso="NON_VALIDO %s * %s" % (code, nodo), premesse=None,
                                               corretto=False))
                else:
                    casi.append(base.copia(nome="dama/nessun-database-senza-tabella", usa_db=False))
    if casi:
        base = casi[0]
        casi.append(base.copia(nome="dama/uso-radice-non-valida",
                               richiesta=(base.richiesta[0], base.richiesta[1], NODO_FALSO),
                               atteso="USO", premesse=None, corretto=False, binario=False))
        astr = ("CERTIFICATO 1\nnome a\nistanza astratta\ntipo PERDE\nobiettivo W\nradice a\n"
                "database nessuno\ntutte a rango 0\nfine\n").encode()
        casi.append(base.copia(nome="dama/uso-istanza-del-principale", files=[("a.txt", astr)],
                               atteso="USO", premesse=None, corretto=False, binario=False))
        bad = fuzz_testo(rng, tab, [])
        casi.append(base.copia(nome="dama/fuzz-tabella", tabella=bad, atteso=None, premesse=None,
                               corretto=False, g=None, binario=False))
    return casi


# ---------------------------------------------------------------------------
# Workers
# ---------------------------------------------------------------------------

def esegui_casi(cfg, casi, tmp, etichetta):
    stats = Counter()
    problemi = []
    for caso in casi:
        ev, er, extra = esegui_entrambi(cfg, caso, tmp)
        p = giudica(caso, ev, er, extra, stats)
        if p:
            rep = dict(unita=etichetta, nome=caso.nome, problemi=p, richiesta=caso.richiesta,
                       files=[(n, d.decode("latin-1")) for n, d in caso.files],
                       grafo=caso.grafo.decode("latin-1") if caso.grafo is not None else None,
                       tabella=caso.tabella.decode("latin-1") if caso.tabella is not None else None,
                       usa_db=caso.usa_db, argomenti_extra=caso.argomenti_extra,
                       verify=ev.mostra(), ref=er.mostra())
            if ev.firma() != er.firma() and cfg.minimizza:
                try:
                    m = minimizza(cfg, caso, tmp)
                    mv, mr, _ = esegui_entrambi(cfg, m, tmp)
                    rep["minimo"] = dict(files=[(n, d.decode("latin-1")) for n, d in m.files],
                                         grafo=m.grafo.decode("latin-1") if m.grafo else None,
                                         verify=mv.mostra(), ref=mr.mostra())
                except Exception:
                    rep["minimo"] = "minimizzazione fallita: " + traceback.format_exc()
            problemi.append(rep)
    stats.update(STATS_BIN)
    STATS_BIN.clear()
    return stats, problemi


FETTE_FISSE = 16


def casi_fissi(cfg):
    out = []
    if "corpus" in cfg.sorgenti:
        out += casi_corpus()
    if "extra" in cfg.sorgenti:
        out += casi_extra()
    return out


def lavora(job):
    cfg, kind, i = job
    _MEMO.clear()
    tmp = tempfile.mkdtemp(prefix="confronta_cert_", dir=cfg.tmp)
    try:
        rng = random.Random("%s/%s/%d" % (cfg.seme, kind, i))
        try:
            if kind == "fissi":
                casi = casi_fissi(cfg)[i::FETTE_FISSE]
            elif kind == "astratti":
                casi = unita_astratta(rng, cfg)
            else:
                casi = unita_dama(rng, cfg)
        except Exception:
            return Counter({"errori del generatore": 1}), [dict(
                unita="%s/%d" % (kind, i), nome="generatore", problemi=["eccezione nel generatore"],
                dettaglio=traceback.format_exc())]
        return esegui_casi(cfg, casi, tmp, "%s/%d" % (kind, i))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def stampa_problema(rep, out):
    out.write("\n" + "=" * 78 + "\n")
    out.write("PROBLEMA in %s, caso %s\n" % (rep.get("unita"), rep.get("nome")))
    for p in rep.get("problemi", []):
        out.write("  - %s\n" % p)
    if "dettaglio" in rep:
        out.write(rep["dettaglio"])
        return
    out.write("richiesta: %s%s%s\n" % (" ".join(rep["richiesta"]),
                                      "" if rep.get("usa_db", True) else "  (tabella non passata)",
                                      ("  " + " ".join(rep["argomenti_extra"])) if rep.get("argomenti_extra") else ""))
    if rep.get("grafo") is not None:
        out.write("--- grafo ---\n%s" % rep["grafo"])
    if rep.get("tabella") is not None:
        out.write("--- tabella ---\n%s" % rep["tabella"])
    for n, d in rep["files"]:
        out.write("--- %s ---\n%s\n" % (n, d))
    out.write("--- verify ---\n%s\n--- ref ---\n%s\n" % (rep["verify"], rep["ref"]))
    if isinstance(rep.get("minimo"), dict):
        m = rep["minimo"]
        out.write("--- caso minimizzato ---\n")
        if m.get("grafo"):
            out.write("grafo:\n%s\n" % m["grafo"])
        for n, d in m["files"]:
            out.write("%s:\n%s\n" % (n, d))
        out.write("verify: %s\nref: %s\n" % (m["verify"], m["ref"]))
    elif rep.get("minimo"):
        out.write(rep["minimo"])


def conserva(rep, base, k):
    d = os.path.join(base, "problema_%03d" % k)
    os.makedirs(os.path.join(d, "pac"), exist_ok=True)
    for n, data in rep.get("files", []):
        with open(os.path.join(d, "pac", n), "wb") as f:
            f.write(data.encode("latin-1"))
    args = ["--richiesta"] + list(rep.get("richiesta", ()))
    if rep.get("grafo") is not None:
        with open(os.path.join(d, "grafo.txt"), "wb") as f:
            f.write(rep["grafo"].encode("latin-1"))
        args += ["--grafo", "grafo.txt"]
    if rep.get("tabella") is not None:
        with open(os.path.join(d, "tabella.txt"), "wb") as f:
            f.write(rep["tabella"].encode("latin-1"))
        if rep.get("usa_db", True):
            args += ["--db", "finta", "tabella.txt"]
    args += rep.get("argomenti_extra", [])
    if rep.get("files"):
        args += ["--pacchetto", "pac", "pac/" + rep["files"][0][0]]
    with open(os.path.join(d, "LEGGIMI.txt"), "w") as f:
        f.write("caso %s (%s)\n" % (rep.get("nome"), rep.get("unita")))
        for p in rep.get("problemi", []):
            f.write("  - %s\n" % p)
        f.write("\ncd '%s'\n'%s' cert %s\npython3 '%s' cert %s\n" % (
            d, VERIFY_EXE, " ".join(args), os.path.join(REF, "dama_ref.py"), " ".join(args)))
    return d


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seme", default="1", help="seed (any string; default 1)")
    ap.add_argument("--grafi", type=int, default=60, help="random abstract graphs (default 60)")
    ap.add_argument("--dama", type=int, default=12, help="units of real positions (default 12)")
    ap.add_argument("--max-nodi", type=int, default=24, help="largest random abstract graph (default 24)")
    ap.add_argument("--radici-per-unita", type=int, default=3, help="roots per dama unit (default 3)")
    ap.add_argument("--dama-cap", type=int, default=300,
                    help="largest reachable graph of a random small position (default 300)")
    ap.add_argument("--dama-max-record", type=int, default=150,
                    help="largest dama certificate generated (default 150 records)")
    ap.add_argument("--max-record-mutazioni", type=int, default=150,
                    help="largest certificate given to the generator's mutations (default 150)")
    ap.add_argument("--mutazioni-locali", type=int, default=3, help="local-condition mutations per certificate")
    ap.add_argument("--divisioni", type=int, default=2, help="splits per certificate")
    ap.add_argument("--fuzz", type=int, default=3, help="text-fuzzed principals per certificate")
    ap.add_argument("--solo", default=",".join(SORGENTI), help="sources to run (default all)")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 1, help="parallel workers")
    ap.add_argument("--verify", default=VERIFY_EXE, help="path of dama_verify")
    ap.add_argument("--ref-processo", action="store_true",
                    help="run ref as a separate process for every case (slower)")
    ap.add_argument("--no-minimizza", dest="minimizza", action="store_false")
    ap.add_argument("--conserva", default=os.path.join(os.path.expanduser("~"), "dama-build",
                                                       "confronta_cert_problemi"),
                    help="folder where failing cases are kept")
    ap.add_argument("--tmp", default=None, help="folder for temporary files (default: system)")
    ap.add_argument("--json", help="also write the statistics to this JSON file")
    cfg = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(newline="\n")
    sorgenti = [s for s in cfg.solo.split(",") if s]
    for s in sorgenti:
        if s not in SORGENTI:
            ap.error("sorgente sconosciuta: " + s)
    if not os.access(cfg.verify, os.X_OK):
        ap.error("dama_verify non trovato: %s (compilare verify/)" % cfg.verify)
    t0 = time.time()
    stats, problemi = Counter(), []
    cfg.sorgenti = sorgenti
    jobs = []
    if "corpus" in sorgenti or "extra" in sorgenti:
        jobs += [(cfg, "fissi", i) for i in range(FETTE_FISSE)]
    if "astratti" in sorgenti:
        jobs += [(cfg, "astratti", i) for i in range(cfg.grafi)]
    if "dama" in sorgenti:
        jobs += [(cfg, "dama", i) for i in range(cfg.dama)]
    if jobs:
        if cfg.jobs > 1:
            with multiprocessing.Pool(cfg.jobs) as pool:
                for s, p in pool.imap_unordered(lavora, jobs):
                    stats.update(s)
                    problemi += p
        else:
            for j in jobs:
                s, p = lavora(j)
                stats.update(s)
                problemi += p
    elapsed = time.time() - t0

    out = sys.stdout
    for k, rep in enumerate(problemi[:30]):
        stampa_problema(rep, out)
    if problemi:
        os.makedirs(cfg.conserva, exist_ok=True)
        for k, rep in enumerate(problemi):
            conserva(rep, cfg.conserva, k)
    out.write("\n=== confronta_cert: seme %s, %d grafi astratti, %d unita' dama, %.0f s ===\n"
              % (cfg.seme, cfg.grafi if "astratti" in sorgenti else 0,
                 cfg.dama if "dama" in sorgenti else 0, elapsed))
    groups = [("casi per sorgente", "sorgente:"), ("casi per esito (codice)", "codice:"),
              ("casi per tipo richiesto", "tipo:"), ("tipo e codice", "tipo+codice:"),
              ("premesse", "premessa:"), ("avvisi", "avviso:"), ("binario (dama)", "binario:"),
              ("binario mutato (solo verify)", "binario-mutato:"),
              ("generi di caso", "genere:")]
    out.write("casi: %d\n" % stats["casi"])
    for title, pref in groups:
        items = sorted((k[len(pref):], v) for k, v in stats.items() if k.startswith(pref))
        if items:
            out.write("%s:\n" % title)
            for k, v in items:
                out.write("  %-58s %7d\n" % (k, v))
    for k in sorted(stats):
        if ":" not in k and k != "casi":
            out.write("%-60s %7d\n" % (k, stats[k]))
    codes = ["E_FORMATO", "E_VERSIONE", "E_CHECKSUM", "E_ORDINE", "E_DUPLICATO", "E_RECORD_MALFORMATO",
             "E_NODO_NON_VALIDO", "E_TIPO_ERRATO", "E_OBIETTIVO_ERRATO", "E_RADICE_ERRATA",
             "E_RADICE_ASSENTE", "E_REGOLE", "E_DATABASE", "E_FOGLIA_SENZA_DATABASE", "E_TIPO_NODO",
             "E_X_SENZA_MOSSE", "E_AVVERSARIO_SENZA_MOSSE", "E_TESTIMONE_ILLEGALE", "E_TESTIMONE_FUORI",
             "E_RISPOSTA_MANCANTE", "E_RANGO_NON_DECRESCENTE", "E_FOGLIA_FUORI_DOMINIO", "E_FOGLIA_FALSA",
             "E_SCONFITTA_NON_CERTIFICATA", "E_RIF_MANCANTE", "E_RIF_NON_VERIFICATO", "E_RIF_INCOMPATIBILE",
             "E_USCITA_NON_COPERTA", "E_CICLO_PERDE", "E_GRAFO_MALFORMATO", "E_INTERNO"]
    never = [c for c in codes if stats["codice:" + c] == 0]
    out.write("codici mai prodotti nel testo: %s\n" % (" ".join(never) or "nessuno"))
    if cfg.json:
        with open(cfg.json, "w") as f:
            json.dump(dict(seme=cfg.seme, secondi=elapsed, problemi=len(problemi),
                           statistiche=dict(stats)), f, indent=1, sort_keys=True)
    if problemi:
        out.write("PROBLEMI: %d (casi conservati in %s)\n" % (len(problemi), cfg.conserva))
        return 1
    out.write("nessun problema\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
