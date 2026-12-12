"""Engine-free part of the Kingsrow experiment (docs/ORDINE_DELLE_MOSSE.md, "Kingsrow come oracolo").

Nothing here loads or calls the engine.  It holds everything that can be computed and tested
without it: the candidate mappings between our positions and the 8x8 board of the CheckerBoard
engine interface, the reading of the engine's reply strings, the sample positions of the
validations, the verdicts of the validations, the resume logic, the reading of the logs.
Used by kingsrow_guida.py (the driver) and kingsrow_analisi.py (the tables).  Standard library
and ref/ only.

The engine's answers are hints: nothing in the proof chain ever depends on them.
"""

import json
import math
import os
import random
import re
import sys

QUI = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.normpath(os.path.join(QUI, "..", ".."))
REF = os.path.join(BASE, "ref")
if REF not in sys.path:
    sys.path.insert(0, REF)
import coords  # noqa: E402
import fen as rf  # noqa: E402
import rules  # noqa: E402

CARTELLA = os.path.join(BASE, "_libro_carico", "ordine_mosse", "kingsrow")
CONVENZIONI = os.path.join(CARTELLA, "convenzioni.json")
INIZIO = rf.INITIAL_FEN

# CheckerBoard engine interface: piece codes and getmove return values.
CB_BIANCO, CB_NERO, CB_PEDINA, CB_DAMA = 1, 2, 4, 8
CB_RITORNO = {0: "DRAW", 1: "WIN", 2: "LOSS", 3: "UNKNOWN"}

# ------------------------------------------------------------------ board mappings
# A mapping sends our square (row r from Black's side, column c as seen by White; ref/coords.py)
# to the cell board[i][j] of the engine's int[8][8], and our colours to the engine's codes.
# The eight symmetries of the square; the colour convention: our White -> engine WHITE (n) or
# engine BLACK (s).  Sixteen candidates; the validation finds which one the engine uses.

SIMMETRIE = (lambda r, c: (r, c), lambda r, c: (r, 7 - c), lambda r, c: (7 - r, c), lambda r, c: (7 - r, 7 - c),
             lambda r, c: (c, r), lambda r, c: (c, 7 - r), lambda r, c: (7 - c, r), lambda r, c: (7 - c, 7 - r))
MAPPATURE = ["t%d%s" % (k, s) for k in range(8) for s in "ns"]


def _parti(m):
    return int(m[1]), m[2] == "s"


def codice_colore(colore, m):
    """Engine colour code of our colour 'W'/'B' under mapping m."""
    _, scambio = _parti(m)
    bianco = (colore == "W") != scambio
    return CB_BIANCO if bianco else CB_NERO


def colore_da_codice(codice, m):
    _, scambio = _parti(m)
    bianco = (codice == CB_BIANCO) != scambio
    return "W" if bianco else "B"


def codifica(fen, m):
    """(board as 8 lists of 8 ints, engine colour code of the side to move)."""
    k, _ = _parti(m)
    pos = rf.parse_fen(fen)
    b = [[0] * 8 for _ in range(8)]
    for (r, c), (col, re_) in pos.pieces():
        i, j = SIMMETRIE[k](r, c)
        b[i][j] = codice_colore(col, m) | (CB_DAMA if re_ else CB_PEDINA)
    return b, codice_colore(pos.side, m)


def decodifica(b, m, tratto):
    """Our canonical FEN of an engine board (tratto: our side to move), or None if a piece sits
    on a square that is not one of ours or the codes are not pieces."""
    k, _ = _parti(m)
    inv = {SIMMETRIE[k](r, c): (r, c) for r in range(8) for c in range(8)}
    bianchi, neri = [], []
    for i in range(8):
        for j in range(8):
            v = b[i][j]
            if not v:
                continue
            colcode = v & 3
            if colcode not in (CB_BIANCO, CB_NERO) or not (v & (CB_PEDINA | CB_DAMA)):
                return None
            r, c = inv[(i, j)]
            if not coords.is_dark_square(r, c):
                return None
            n = coords.rc_to_square((r, c))
            s = ("K" if v & CB_DAMA else "") + str(n)
            (bianchi if colore_da_codice(colcode, m) == "W" else neri).append((n, s))
    testo = "%s:W%s:B%s" % (tratto, ",".join(s for _, s in sorted(bianchi)), ",".join(s for _, s in sorted(neri)))
    try:
        return rf.to_fen(rf.parse_fen(testo))
    except rf.FenError:
        return None


def applica_cbmove(b, mossa):
    """The board after a CBmove {jumps, newpiece, from, to, del}: fallback when the engine leaves
    the board unchanged.  Cells are board[x][y] with (x, y) the move's coordinates."""
    n = [list(r) for r in b]
    fx, fy = mossa["from"]
    tx, ty = mossa["to"]
    n[fx][fy] = 0
    for x, y in mossa["del"][:max(0, mossa["jumps"])]:
        n[x][y] = 0
    n[tx][ty] = mossa["newpiece"]
    return n


def esito_mossa(fen, m, risposta):
    """Read one getmove answer (a log record) for position fen under mapping m: the successor FEN
    it implies (from the board the engine returned, else from its CBmove), and whether it is legal."""
    tratto_dopo = "B" if fen.startswith("W") else "W"
    legali = {rf.to_fen(s) for s in rules.successors(rf.parse_fen(fen))}
    dopo = None
    fonte = None
    if risposta.get("board_dopo") and risposta["board_dopo"] != risposta.get("board_prima"):
        dopo = decodifica(risposta["board_dopo"], m, tratto_dopo)
        fonte = "board"
    if (dopo is None or dopo not in legali) and risposta.get("mossa"):
        try:
            alt = decodifica(applica_cbmove(risposta["board_prima"], risposta["mossa"]), m, tratto_dopo)
        except (IndexError, KeyError, TypeError):
            alt = None
        if alt is not None and (dopo is None or alt in legali):
            dopo, fonte = alt, "cbmove"
    return {"dopo": dopo, "legale": dopo in legali, "fonte": fonte, "n_legali": len(legali)}


def specchio(fen):
    """The same game seen from the other side: rotate 180 degrees and swap the colours."""
    pos = rf.parse_fen(fen)
    b, n = [], []
    for (r, c), (col, re_) in pos.pieces():
        s = ("K" if re_ else "") + str(33 - coords.rc_to_square((r, c)))
        (n if col == "W" else b).append((33 - coords.rc_to_square((r, c)), s))
    t = "B" if pos.side == "W" else "W"
    return rf.to_fen(rf.parse_fen("%s:W%s:B%s" % (t, ",".join(s for _, s in sorted(b)), ",".join(s for _, s in sorted(n)))))


# ------------------------------------------------------------------ reply strings

_RE_VAL = re.compile(r"\b(?:value|eval|val|score|valore)\s*[=:]?\s*([+-]?\d+)", re.I)
_RE_DEPTH = re.compile(r"\b(?:depth|depth:|d)\s*[=:]?\s*(\d+)", re.I)
_RE_ESITO = re.compile(r"\b(win|loss|lose|draw|wins|loses)\b", re.I)


_RE_KR = re.compile(r"\bvalue\s*([=<>])\s*([+-]?\d+)")
_RE_PATTA_DB = re.compile(r"^\s*depth\s+\d+;\s+\d+[-x]\d+\*?\s+\(\d")


def leggi_punteggio(s):
    """{valore, relazione, profondita, parola} from the engine's status string.

    Forms seen in the logs (KingsrowItalianHelp.htm, valida/diagnosi):
      "value=-2,  depth 19/17.6/32, ..."  exact score (relazione "=");
      "value>4, ..." / "value<-2, ..."     a bound of an interrupted iteration (">" / "<"; with
                                            info 3, exact time) -- not an exact score;
      "depth 6; 19-22* (0.017), ..."        a database draw: the engine picks the move most likely
                                            to make the opponent err (valore 0, relazione "patta_db");
      "Illegal position." / "No moves"      no score.
    Positive scores are good for Black (help file); a man is 100; |v| > 2000: a win/loss seen."""
    s = s or ""
    k = _RE_KR.findall(s)
    if k:
        rel, v = k[-1]
        return {"valore": int(v), "relazione": rel, "profondita": _prof(s), "parola": None}
    if _RE_PATTA_DB.match(s):
        return {"valore": 0, "relazione": "patta_db", "profondita": _prof(s), "parola": "draw"}
    v = _RE_VAL.findall(s)
    e = _RE_ESITO.findall(s)
    return {"valore": int(v[-1]) if v else None, "relazione": "=" if v else None, "profondita": _prof(s),
            "parola": e[-1].lower() if e else None}


def _prof(s):
    d = _RE_DEPTH.findall(s)
    return int(d[-1]) if d else None


def punteggio_esatto(s):
    """The score only when it is exact (or a database draw); None for bounds and no score."""
    r = leggi_punteggio(s)
    return r["valore"] if r["relazione"] in ("=", "patta_db") else None


_RE_TUTTE = re.compile(r"(\d{1,2}(?:[-x]\d{1,2})+),(-?\d+)")


def leggi_tutti_i_punteggi(s):
    """With `set allscores 1` the help documents a line like "depth 15, 2.6s, 9-13,6 4-8,2 ... pv ...":
    {move: score} for every root move (the part before "pv").  Who the score is good for must be
    checked on the logs before relying on it."""
    s = (s or "").split(" pv ")[0]
    return {m: int(v) for m, v in _RE_TUTTE.findall(s)}


# ------------------------------------------------------------------ sample positions

def posizioni_forzate(n=32, seme=1):
    """Positions from random games where the side to move has exactly one legal successor and it
    is a capture; about half with each side to move."""
    rnd = random.Random(seme)
    out, visti = [], set()
    per_lato = {"W": 0, "B": 0}
    tentativi = 0
    while len(out) < n and tentativi < 20000:
        tentativi += 1
        p = rf.parse_fen(INIZIO)
        for _ in range(rnd.randint(4, 60)):
            mosse = rules.legal_moves(p)
            if not mosse:
                break
            succ = {rules.apply_move(p, mm) for mm in mosse}
            f = rf.to_fen(p)
            if mosse[0].is_capture() and len(succ) == 1 and f not in visti and per_lato[p.side] < (n + 1) // 2:
                visti.add(f)
                per_lato[p.side] += 1
                out.append(f)
                break
            p = rules.apply_move(p, rnd.choice(mosse))
    return out


def posizioni_vinte(n=20, seme=2, mie=4, sue=2):
    """Quiet positions with men only: the side to move has `mie` men, the other `sue`; the side
    to move has no capture.  With mie > sue the mover is clearly winning (endgame database)."""
    rnd = random.Random(seme)
    out = []
    while len(out) < n:
        tratto = rnd.choice("WB")
        caselle = rnd.sample(range(1, 33), mie + sue)
        w, b = [], []
        ok = True
        for i, q in enumerate(caselle):
            col = tratto if i < mie else ("B" if tratto == "W" else "W")
            if (col == "W" and q <= 4) or (col == "B" and q >= 29):
                ok = False
                break
            (w if col == "W" else b).append(q)
        if not ok:
            continue
        f = rf.to_fen(rf.parse_fen("%s:W%s:B%s" % (tratto, ",".join(map(str, sorted(w))), ",".join(map(str, sorted(b))))))
        mosse = rules.legal_moves(rf.parse_fen(f))
        if not mosse or mosse[0].is_capture() or f in out:
            continue
        out.append(f)
    return out


def posizioni_di_meta(n=50, seme=4):
    """Quiet middle-game positions from random games (8-40 plies, at least two legal moves, no
    capture): positions where a search does real work, for the speed measurement."""
    rnd = random.Random(seme)
    out, visti = [], set()
    tentativi = 0
    while len(out) < n and tentativi < 20000:
        tentativi += 1
        p = rf.parse_fen(INIZIO)
        k = rnd.randint(8, 40)
        for _ in range(k):
            mosse = rules.legal_moves(p)
            if not mosse:
                break
            p = rules.apply_move(p, rnd.choice(mosse))
        mosse = rules.legal_moves(p)
        f = rf.to_fen(p)
        if len(mosse) >= 2 and not mosse[0].is_capture() and f not in visti:
            visti.add(f)
            out.append(f)
    return out


def campione_libro(grafo, n=100, seme=3):
    """About n positions of the decoded book (grafo.tsv: idx fen valore ...), reached from the
    start, 12-24 pieces: half with |score| >= 30, half at random.  [(fen, score good for Black)]."""
    rnd = random.Random(seme)
    forti, tutti = [], []
    visti = 0
    with open(grafo) as f:
        for line in f:
            if line.startswith("#"):
                continue
            t = line.split()
            if len(t) < 7:
                continue
            fen, val, pezzi, ply = t[1], int(t[2]), int(t[5]), int(t[6])
            if ply < 0 or not (12 <= pezzi <= 24):
                continue
            visti += 1
            for lista, cond in ((forti, abs(val) >= 30), (tutti, True)):
                if not cond:
                    continue
                if len(lista) < n // 2:
                    lista.append((fen, val))
                else:   # reservoir sampling, uniform over the qualifying lines
                    k = rnd.randrange(visti)
                    if k < n // 2:
                        lista[k] = (fen, val)
    out, seen = [], set()
    for x in forti + tutti:
        if x[0] not in seen:
            seen.add(x[0])
            out.append(x)
    return out


# ------------------------------------------------------------------ verdicts

def bilancio_mappature(risultati):
    """risultati: [(mapping, fen, record)] -> {mapping: {chiamate, legali, forzate_giuste, ...}}.
    A forced position has one legal successor: a legal answer is the forced move."""
    out = {}
    for m, fen, rec in risultati:
        d = out.setdefault(m, {"chiamate": 0, "risposte": 0, "legali": 0, "errori": 0})
        d["chiamate"] += 1
        if not rec.get("ok"):
            d["errori"] += 1
            continue
        d["risposte"] += 1
        if esito_mossa(fen, m, rec)["legale"]:
            d["legali"] += 1
    return out


def coerenza_specchio(coppie):
    """coppie: [(fen, rec, fen_specchio, rec_specchio, m)] -> share of pairs whose answers mirror."""
    buone = tot = 0
    for fen, rec, fs, recs, m in coppie:
        a, b = esito_mossa(fen, m, rec), esito_mossa(fs, m, recs)
        tot += 1
        if a["legale"] and b["legale"] and specchio(a["dopo"]) == b["dopo"]:
            buone += 1
    return buone, tot


def segno_convenzione(voci):
    """voci: [(fen, punteggio grezzo, atteso_per_chi_muove: +1/-1)].  Which convention makes the
    sign right: 'muove' (positive good for the side to move), 'bianco', 'nero'."""
    conti = {}
    for conv in ("muove", "bianco", "nero"):
        giusti = n = 0
        for fen, v, atteso in voci:
            if v is None or v == 0:
                continue
            n += 1
            per_muove = v if conv == "muove" else (v if fen[0] == ("W" if conv == "bianco" else "B") else -v)
            giusti += (per_muove > 0) == (atteso > 0)
        conti[conv] = (giusti, n)
    return conti


def per_chi_muove(fen, v, conv):
    if v is None:
        return None
    if conv == "muove":
        return v
    return v if fen[0] == ("W" if conv == "bianco" else "B") else -v


def correlazioni(xs, ys):
    """(Pearson, Spearman, slope of y on x) of two equal-length lists."""
    n = len(xs)
    if n < 3:
        return None, None, None

    def pearson(a, b):
        ma, mb = sum(a) / n, sum(b) / n
        sa = math.sqrt(sum((x - ma) ** 2 for x in a))
        sb = math.sqrt(sum((y - mb) ** 2 for y in b))
        if not sa or not sb:
            return None
        return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb)

    def ranghi(a):
        o = sorted(range(n), key=lambda i: a[i])
        r = [0.0] * n
        i = 0
        while i < n:
            j = i
            while j + 1 < n and a[o[j + 1]] == a[o[i]]:
                j += 1
            for k in range(i, j + 1):
                r[o[k]] = (i + j) / 2.0
            i = j + 1
        return r
    mx = sum(xs) / n
    vx = sum((x - mx) ** 2 for x in xs)
    pend = (sum((x - mx) * (y - sum(ys) / n) for x, y in zip(xs, ys)) / vx) if vx else None
    return pearson(xs, ys), pearson(ranghi(xs), ranghi(ys)), pend


# ------------------------------------------------------------------ logs and resume

def leggi_log(percorso):
    out = []
    if not os.path.exists(percorso):
        return out
    with open(percorso, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    pass   # a torn last line after a kill
    return out


def chiave_richiesta(r):
    return (r.get("fen"), r.get("maxtime"), r.get("profondita"), r.get("mappatura"), r.get("scopo"))


def da_fare(richieste, log):
    """The requests without a successful answer in the log (resume)."""
    fatte = {chiave_richiesta(r) for r in log if r.get("tipo") == "mossa" and r.get("ok")}
    return [r for r in richieste if chiave_richiesta(r) not in fatte]


_RE_KNS = re.compile(r"(\d+)\s*kN/s")


def velocita_kns(s):
    """Thousands of nodes per second from the status string ("... 1709 kN/s ..."), else None."""
    k = _RE_KNS.findall(s or "")
    return int(k[-1]) if k else None


def pezzi(fen):
    return len(list(rf.parse_fen(fen).pieces()))


def campione_riferimento(log, tempo, n, seme=5):
    """From a reference log (the PC's lotto.jsonl): about n successful 'lotto' records at budget
    `tempo` (uniform, reproducible) and every 'tutte' (allscores) record at that budget.  One record
    per position (the first)."""
    mosse, tutte, visti = {}, {}, set()
    for r in log:
        if r.get("tipo") != "mossa" or not r.get("ok") or r.get("maxtime") != tempo:
            continue
        chiave = (r.get("scopo"), r["fen"])
        if chiave in visti:
            continue
        visti.add(chiave)
        if r.get("scopo") == "lotto":
            mosse[r["fen"]] = r
        elif r.get("scopo") == "tutte":
            tutte[r["fen"]] = r
    fens = sorted(mosse)
    random.Random(seme).shuffle(fens)
    return [mosse[f] for f in sorted(fens[:n])], [tutte[f] for f in sorted(tutte)]


def _mediana(xs):
    xs = sorted(xs)
    if not xs:
        return None
    k = len(xs) // 2
    return xs[k] if len(xs) % 2 else (xs[k - 1] + xs[k]) / 2.0


def _fascia(fen):
    n = pezzi(fen)
    return "<=10" if n <= 10 else ("11-14" if n <= 14 else ">=15")


def confronto(coppie, coppie_tutte=(), segno="nero", forte=30):
    """Compare the same engine on two machines.  coppie: [(record di riferimento, record nuovo)] of
    getmove calls on the same position; coppie_tutte: the same for allscores calls on X-nodes.
    Raw scores are compared directly (same DLL, same sign convention).  Returns a dict of counts,
    also per piece band (<=10 pieces is where a 2-10 database can change the answer)."""
    def vuoto():
        return {"coppie": 0, "mosse_legali": 0, "stessa_mossa": 0, "forti": 0, "segno_concorde": 0,
                "nuovo_zero": 0, "differenze": [], "rif": [], "nuovo": []}
    tot, fasce = vuoto(), {}
    kns = {}
    for rif, nuovo in coppie:
        fen = rif["fen"]
        a = esito_mossa(fen, rif.get("mappatura"), rif)
        b = esito_mossa(fen, nuovo.get("mappatura"), nuovo)
        va, vb = leggi_punteggio(rif.get("str"))["valore"], leggi_punteggio(nuovo.get("str"))["valore"]
        for d in (tot, fasce.setdefault(_fascia(fen), vuoto())):
            d["coppie"] += 1
            if a["legale"] and b["legale"]:
                d["mosse_legali"] += 1
                d["stessa_mossa"] += a["dopo"] == b["dopo"]
            if va is None or vb is None:
                continue
            d["rif"].append(va)
            d["nuovo"].append(vb)
            d["differenze"].append(abs(va - vb))
            if abs(va) >= forte:
                d["forti"] += 1
                d["segno_concorde"] += (va > 0) == (vb > 0) and vb != 0
                d["nuovo_zero"] += vb == 0
        ka, kb = velocita_kns(rif.get("str")), velocita_kns(nuovo.get("str"))
        if ka and kb:
            kns.setdefault(rif.get("paralleli") or 1, []).append((ka, kb))

    def chiudi(d):
        sp = correlazioni(d.pop("rif"), d.pop("nuovo"))[1] if len(d["differenze"]) >= 3 else None
        diff = d.pop("differenze")
        d["spearman"] = sp
        d["differenza_mediana"] = _mediana(diff)
        return d
    out = {"tutte": chiudi(tot), "fasce": {k: chiudi(v) for k, v in sorted(fasce.items())}}
    out["velocita"] = {str(k): {"n": len(v), "rif_mediana": _mediana([a for a, _ in v]),
                                "nuovo_mediana": _mediana([b for _, b in v]),
                                "rapporto_mediano": _mediana([b / float(a) for a, b in v])}
                       for k, v in sorted(kns.items())}
    nodi = {"nodi": 0, "stessa_prima": 0, "spearman": []}
    for rif, nuovo in coppie_tutte:
        a, b = leggi_tutti_i_punteggi(rif.get("str")), leggi_tutti_i_punteggi(nuovo.get("str"))
        comuni = sorted(set(a) & set(b))
        if not comuni:
            continue
        nodi["nodi"] += 1
        pa = {m: per_chi_muove(rif["fen"], a[m], segno) for m in comuni}
        pb = {m: per_chi_muove(rif["fen"], b[m], segno) for m in comuni}
        nodi["stessa_prima"] += max(comuni, key=lambda m: (pa[m], m)) == max(comuni, key=lambda m: (pb[m], m))
        if len(comuni) >= 3:
            s = correlazioni([pa[m] for m in comuni], [pb[m] for m in comuni])[1]
            if s is not None:
                nodi["spearman"].append(s)
    nodi["spearman_mediano"] = _mediana(nodi.pop("spearman"))
    out["nodi"] = nodi
    return out


def leggi_convenzioni(percorso=CONVENZIONI):
    if not os.path.exists(percorso):
        return None
    with open(percorso) as f:
        return json.load(f)
