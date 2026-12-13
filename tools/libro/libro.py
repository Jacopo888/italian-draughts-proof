#!/usr/bin/env python3
"""Command line of the Kingsrow book reader (UNTRUSTED tool, docs/worklog/BOOK_FORMAT.md,
docs/worklog/BOOK_AS_GUIDE.md).  Python 3, standard library only.

  libro.py controlla [--libro F]
      structural checks and counts (no move generator needed)
  libro.py grafo --verify EXE --uscita F.tsv [--libro F]
      every book position with its legal successors (from `EXE batch`, the interface
      of docs/MOVE_GENERATOR_CLI.md) and the indices of those that are in the book;
      also the distance in plies from the start along book moves.  Columns:
      idx fen valore mossa mossa2 pezzi ply n_successori figli(idx,...|-)
  libro.py campione --grafo F.tsv --seme S --uscita L.txt [--pezzi 12,14,16,18] [--per-classe N]
               [--budget B] [--secondi S] [--tabella M] [--figli N]
      the reliability sample (docs/worklog/BOOK_AS_GUIDE.md, part 2): book positions without
      kings stratified by piece count and score class, both goals, in the list format of
      solver/lab2/banco.py; with --figli N also N parents per rung with their best book
      child and a random non-book child (goal: the side to move at the parent)
  libro.py bersagli --grafo F.tsv --pezzi 20,22,24 --per-gradino N --seme S --uscita T.txt
      targets on book lines (positions with many book descendants)
  libro.py suggerimenti --grafo F.tsv --radici T.txt --uscita H.txt [--max N]
      the hint file: the book positions reachable along book moves from the roots
      (format in docs/worklog/BOOK_AS_GUIDE.md, section "file dei suggerimenti")
  libro.py uscite --grafo F.tsv --uscita U.tsv
      every exit of the proof skeleton of each goal (A: opponent reply outside the book, the
      position after it; B: X without a book move) and the in-book siblings (C, controls), with
      piece count, ply, parent's score, the reply, cheap features (docs/worklog/BOOK_EXITS.md)
  libro.py campione-uscite --popolazione U.tsv --seme S --uscita L.txt [--per-strato 40]
      the stratified sample (goal x piece stratum x tipo) in the list format of banco.py, and
      L.txt.strati.tsv with the population of every stratum

Book derived data (dumps, lists, hint files) must not be committed: write them under
_libro/ in the working copy or under $SCRATCH on the cluster.
"""

import argparse
import hashlib
import os
import random
import subprocess
import sys
from collections import Counter, deque

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import libro_kr as K  # noqa: E402

INIZIO = "W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12"


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def cmd_controlla(a):
    lib = K.Libro(a.libro)
    h = lib.intestazione
    print("file %s sha256 %s" % (lib.percorso, sha256_file(lib.percorso)))
    print("intestazione versione 4.01 posizioni %d caselle %d maschere %d campi_ignoti %d %d"
          % (h.posizioni, h.caselle, h.maschere, h.ignoto, h.ignoto2))
    c = Counter()
    chiavi = set()
    valori = Counter()
    pezzi = Counter()
    for v in lib.voci():
        c["voci"] += 1
        k = v.chiave()
        if k in chiavi:
            c["chiavi_ripetute"] += 1
        chiavi.add(k)
        if v.nero & v.bianco:
            c["sovrapposte"] += 1
        if v.dame & ~(v.nero | v.bianco):
            c["dama_senza_pezzo"] += 1
        if (v.nero & ~v.dame) >> 28 or (v.bianco & ~v.dame) & 15:
            c["pedina_sulla_promozione"] += 1
        if bin(v.nero).count("1") > 12 or bin(v.bianco).count("1") > 12:
            c["piu_di_12"] += 1
        if v.dame:
            c["con_dame"] += 1
        if v.fen() == INIZIO:
            c["inizio"] += 1
            print("inizio valore %d mossa %d" % (v.valore, v.mossa))
        valori[v.valore] += 1
        pezzi[v.pezzi()] += 1
    print(" ".join("%s %d" % kv for kv in sorted(c.items())))
    print("pezzi " + " ".join("%d:%d" % kv for kv in sorted(pezzi.items())))
    print("valori_piu_frequenti " + " ".join("%d:%d" % kv for kv in valori.most_common(20)))
    ok = (c["voci"] == h.posizioni and not c["chiavi_ripetute"] and not c["sovrapposte"]
          and not c["dama_senza_pezzo"] and not c["pedina_sulla_promozione"] and not c["piu_di_12"]
          and c["inizio"] == 1)
    print("ESITO", "OK" if ok else "ANOMALIE")
    return 0 if ok else 1


def successori(verify, fens):
    """Lists of successor FENs, through `verify batch` (docs/MOVE_GENERATOR_CLI.md)."""
    p = subprocess.Popen([verify, "batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         text=True, bufsize=1 << 20)
    import threading

    def nutri():
        for f in fens:
            p.stdin.write("succ " + f + "\n")
        p.stdin.close()
    t = threading.Thread(target=nutri)
    t.start()
    cur = []
    for riga in p.stdout:
        riga = riga.rstrip("\n")
        if riga == ".":
            yield cur
            cur = []
        elif riga.startswith("ERRORE"):
            raise K.ErroreLibro("generatore: " + riga)
        else:
            cur.append(riga)
    t.join()
    if p.wait() != 0:
        raise K.ErroreLibro("generatore uscito con codice %d" % p.returncode)


def cmd_grafo(a):
    lib = K.Libro(a.libro)
    voci = list(lib.voci())
    indice = {v.chiave(): i for i, v in enumerate(voci)}
    figli = []
    nsucc = []
    for i, succ in enumerate(successori(a.verify, (v.fen() for v in voci))):
        nsucc.append(len(succ))
        f = [indice[k] for k in (K.chiave_da_fen(s) for s in succ) if k in indice]
        figli.append(f)
    inizio = indice[K.chiave_da_fen(INIZIO)]
    ply = [-1] * len(voci)
    ply[inizio] = 0
    coda = deque([inizio])
    while coda:
        u = coda.popleft()
        for c in figli[u]:
            if ply[c] < 0:
                ply[c] = ply[u] + 1
                coda.append(c)
    tmp = a.uscita + ".tmp"
    with open(tmp, "w") as out:
        out.write("# libro %s sha256 %s\n" % (lib.percorso, sha256_file(lib.percorso)))
        for i, v in enumerate(voci):
            out.write("%d %s %d %d %d %d %d %d %s\n" % (
                i, v.fen(), v.valore, v.mossa, v.mossa2, v.pezzi(), ply[i], nsucc[i],
                ",".join(map(str, figli[i])) or "-"))
    os.replace(tmp, a.uscita)
    raggiunte = sum(1 for p in ply if p >= 0)
    print("posizioni %d raggiunte_dall_inizio %d archi_nel_libro %d" % (len(voci), raggiunte, sum(map(len, figli))))
    return 0


class Grafo:
    def __init__(self, percorso):
        self.fen, self.val, self.pezzi, self.ply, self.nsucc, self.figli = [], [], [], [], [], []
        self.mossa = []
        with open(percorso) as f:
            for riga in f:
                if riga.startswith("#"):
                    self.intestazione = riga.strip()
                    continue
                t = riga.split()
                self.fen.append(t[1])
                self.val.append(int(t[2]))
                self.mossa.append(int(t[3]))
                self.pezzi.append(int(t[5]))
                self.ply.append(int(t[6]))
                self.nsucc.append(int(t[7]))
                self.figli.append([] if t[8] == "-" else [int(x) for x in t[8].split(",")])
        self.indice = {f: i for i, f in enumerate(self.fen)}

    def tratto_bianco(self, i):
        return self.fen[i][0] == "W"

    def dame(self, i):
        return "K" in self.fen[i]


def classe(v):
    a = abs(v)
    if a <= 3:
        return "patta"
    if a < 30:
        return "piccolo"
    if a < 100:
        return "medio"
    return "grande"


def riga_lavoro(nome, fen, goal, a, gruppo):
    return "%s %s %s indizi completo - %d tabella=%d secondi=%d gruppo=%s" % (
        nome, fen, goal, a.budget, a.tabella, a.secondi, gruppo)


def cmd_campione(a):
    g = Grafo(a.grafo)
    rng = random.Random(a.seme)
    out = []
    pezzi = [int(x) for x in a.pezzi.split(",")]
    for n in pezzi:
        per = {}
        for i in range(len(g.fen)):
            if g.pezzi[i] == n and not g.dame(i):
                per.setdefault(classe(g.val[i]), []).append(i)
        for cl in ("patta", "piccolo", "medio", "grande"):
            cand = per.get(cl, [])
            scelte = rng.sample(cand, min(a.per_classe, len(cand)))
            for k, i in enumerate(scelte):
                for goal in "WB":
                    out.append(riga_lavoro("p%d_%s_%d%s" % (n, cl, k, goal), g.fen[i], goal, a, "p%d_%s" % (n, cl)))
        if a.figli:
            cand = [i for i in range(len(g.fen)) if g.pezzi[i] == n and not g.dame(i)
                    and g.figli[i] and g.nsucc[i] > len(g.figli[i]) and not any(g.dame(c) for c in g.figli[i])]
            scelte = rng.sample(cand, min(a.figli, len(cand)))
            for k, i in enumerate(scelte):
                x = "W" if g.tratto_bianco(i) else "B"
                segno = 1 if x == "B" else -1
                migliore = max(g.figli[i], key=lambda c: (segno * g.val[c], -c))
                altri = [s for s in successori_ref(g.fen[i]) if s not in g.indice]
                if not altri:
                    continue
                altro = rng.choice(sorted(altri))
                for nome, f in (("g", g.fen[i]), ("l", g.fen[migliore]), ("a", altro)):
                    out.append(riga_lavoro("m%d_%d%s%s" % (n, k, nome, x), f, x, a, "m%d_%s" % (n, nome)))
    with open(a.uscita, "w") as f:
        f.write("\n".join(out) + "\n")
    print("lavori %d" % len(out))
    return 0


def successori_ref(fen):
    """Successors with the reference generator ref/ (only for small samples)."""
    qui = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, os.path.join(qui, "..", "..", "ref"))
    import fen as rf
    import rules
    return [rf.to_fen(s) for s in rules.successors(rf.parse_fen(fen))]


def discendenti(g, radici, massimo):
    vis = set()
    coda = deque(radici)
    for r in radici:
        vis.add(r)
    while coda and len(vis) < massimo:
        u = coda.popleft()
        for c in g.figli[u]:
            if c not in vis:
                vis.add(c)
                coda.append(c)
    return vis


def cmd_bersagli(a):
    g = Grafo(a.grafo)
    rng = random.Random(a.seme)
    # size of the book subtree below each position (bounded count of descendants)
    out = []
    for n in [int(x) for x in a.pezzi.split(",")]:
        cand = [i for i in range(len(g.fen)) if g.pezzi[i] == n and not g.dame(i) and g.ply[i] >= 0]
        rng.shuffle(cand)
        scelti = []
        for i in cand:
            d = len(discendenti(g, [i], a.min_discendenti + 1))
            if d > a.min_discendenti:
                scelti.append(i)
            if len(scelti) >= a.per_gradino:
                break
        for k, i in enumerate(scelti):
            out.append("L%d_%d %s %d %d" % (n, k, g.fen[i], g.val[i], g.ply[i]))
    with open(a.uscita, "w") as f:
        f.write("\n".join(out) + "\n")
    print("bersagli %d" % len(out))
    return 0


def pezzi_entro(g, i, h):
    """Fewest pieces of a book position within h plies below i along book moves."""
    m = g.pezzi[i]
    livello = {i}
    for _ in range(h):
        nuovo = set()
        for u in livello:
            nuovo.update(g.figli[u])
        if not nuovo:
            break
        m = min(m, min(g.pezzi[c] for c in nuovo))
        livello = nuovo
    return m


def profondita_libro(g, radici):
    """Longest path (plies) below each position reachable from `radici` along book moves
    (cycles cut where they close)."""
    prof = {}
    for r in radici:
        if r in prof:
            continue
        pila = [(r, 0)]
        sul = {r}
        while pila:
            u, k = pila[-1]
            f = g.figli[u]
            if k < len(f):
                pila[-1] = (u, k + 1)
                c = f[k]
                if c not in prof and c not in sul:
                    sul.add(c)
                    pila.append((c, 0))
                continue
            prof[u] = 1 + max([prof[c] for c in f if c in prof], default=-1)
            sul.discard(u)
            pila.pop()
    return prof


def leggi_gilbert(percorso):
    """[(difficulty, [three moves], note)] of papers/gil_ital_book.txt (the 174 ballots)."""
    import re
    righe = [l.strip().replace("&nbsp;", "").strip() for l in open(percorso, encoding="latin-1")]
    righe = [l for l in righe if l]
    out, i, visti = [], 0, set()
    while i < len(righe) - 3:
        if re.fullmatch(r"\d+", righe[i]) and re.fullmatch(r"\d+-\d+", righe[i + 1]) and \
                re.fullmatch(r"\d+-\d+ \d+-\d+", righe[i + 2]):
            nota = righe[i + 3] if not re.fullmatch(r"\d+-\d+ \d+-\d+ \d+-\d+", righe[i + 3]) else ""
            mosse = [righe[i + 1]] + righe[i + 2].split()
            if tuple(mosse) not in visti:
                visti.add(tuple(mosse))
                out.append((int(righe[i]), mosse, nota))
            i += 3
        else:
            i += 1
    return out


def gioca(fen, mosse):
    """FEN after the moves in from-to notation (ref/ generator)."""
    qui = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, os.path.join(qui, "..", "..", "ref"))
    import fen as rf
    import rules
    from coords import rc_to_square
    p = rf.parse_fen(fen)
    for m in mosse:
        a, b = map(int, m.split("-"))
        c = [x for x in rules.legal_moves(p) if rc_to_square(x.origin) == a and rc_to_square(x.landings[-1]) == b]
        if not c:
            raise ValueError("mossa illegale %s" % m)
        p = rules.apply_move(p, c[0])
    return rf.to_fen(p)


NON_BALLOTTAGGIO = 10 ** 5   # difficulty of a 3-ply position outside Gilbert's list (= outside the book)


def cmd_aperture(a):
    """docs/worklog/BOOK_AS_GUIDE.md: the 3-ply positions each goal's proof needs, under the book's
    choices (best score for the proving side) and under Gilbert's difficulty as a prior."""
    g = Grafo(a.grafo)
    ball = leggi_gilbert(a.gilbert)
    diff = {}
    for d, m, nota in ball:
        diff[gioca(INIZIO, m)] = (d, " ".join(m), nota)
    print("ballottaggi %d, nel libro %d" % (len(ball), sum(1 for f in diff if f in g.indice)))
    r = g.indice[INIZIO]
    tre = [i for i in range(len(g.fen)) if g.ply[i] == 3]
    prof = profondita_libro(g, tre)
    dimensione = {i: len(discendenti(g, [i], 10 ** 7)) for i in tre}

    def d_di(f):
        return diff.get(f, (NON_BALLOTTAGGIO,))[0]
    for scelta in ("libro", "difficolta"):
        for x in "WB":
            insieme = []
            if x == "W":   # White: one first move, then for every Black reply one third move
                cand = []
                for m1 in g.figli[r]:
                    tot, scelte = 0, []
                    for b in successori_ref(g.fen[m1]):
                        terzi = g.figli[g.indice[b]] if b in g.indice else []
                        if not terzi:
                            scelte.append(b)
                            tot += NON_BALLOTTAGGIO
                            continue
                        if scelta == "libro":
                            t = min(terzi, key=lambda c: (g.val[c], c))     # best for White: lowest score
                            tot += g.val[t]
                        else:
                            t = min(terzi, key=lambda c: (d_di(g.fen[c]), c))
                            tot += d_di(g.fen[t])
                        scelte.append(g.fen[t])
                    cand.append((max(tot, -10 ** 9), m1, scelte))
                insieme = min(cand, key=lambda t: (t[0], t[1]))[2]
            else:          # Black: for every first move one reply, then every third move of White
                for m1 in g.figli[r]:
                    best = None
                    for bi in g.figli[m1]:
                        terzi = successori_ref(g.fen[bi])
                        if scelta == "libro":
                            k = (-g.val[bi], bi)                           # best for Black: highest score
                        else:
                            k = (max(d_di(t) for t in terzi), sum(d_di(t) for t in terzi), bi)
                        if best is None or k < best[0]:
                            best = (k, terzi)
                    insieme += best[1]
            insieme = sorted(set(insieme))
            fuori = [f for f in insieme if f not in g.indice]
            print("\n== obiettivo %s, scelta %s: %d posizioni a 3 semimosse, %d fuori dal libro" % (
                x, scelta, len(insieme), len(fuori)))
            print("| posizione | apertura | difficolta | nota | pezzi | valore | profondita del libro | posizioni del libro sotto |")
            print("|---|---|---:|---|---:|---:|---:|---:|")
            for f in insieme:
                if f in fuori:
                    print("| %s | - | - | fuori dal libro | %d | - | 0 | 0 |" % (f, sum(1 for s in f.replace(":", ",").split(",") if s.lstrip("WBK").isdigit())))
                    continue
                t = g.indice[f]
                d = diff.get(f, ("-", "-", ""))
                print("| %s | %s | %s | %s | %d | %d | %d | %d |" % (f, d[1], d[0], d[2] or "", g.pezzi[t], g.val[t],
                                                                 prof.get(t, 0), dimensione.get(t, 0)))
    return 0


def cmd_esaurimento(a):
    """docs/worklog/BOOK_AS_GUIDE.md: where the book runs out."""
    g = Grafo(a.grafo)
    r = g.indice[INIZIO]
    foglie = [i for i in range(len(g.fen)) if not g.figli[i] and g.ply[i] >= 0]
    print("foglie del libro %d" % len(foglie))
    print("per semimossa " + " ".join("%d:%d" % kv for kv in sorted(Counter(g.ply[i] for i in foglie).items())))
    print("per pezzi " + " ".join("%d:%d" % kv for kv in sorted(Counter(g.pezzi[i] for i in foglie).items())))
    # proof skeleton of each goal: X follows its best book child, the opponent every legal reply
    for x in "WB":
        segno = 1 if x == "B" else -1
        vis = {r}
        coda = deque([r])
        uscite, uscite_ply, pezzi_u = Counter(), Counter(), Counter()
        while coda:
            u = coda.popleft()
            if g.fen[u][0] == x:
                if not g.figli[u]:
                    uscite["X al tratto senza mossa del libro"] += 1
                    uscite_ply[g.ply[u]] += 1
                    pezzi_u[g.pezzi[u]] += 1
                    continue
                prossimi = [max(g.figli[u], key=lambda c: (segno * g.val[c], -c))]
            else:
                fuori = g.nsucc[u] - len(g.figli[u])
                if fuori:
                    uscite["risposte dell'avversario fuori dal libro"] += fuori
                    uscite_ply[g.ply[u] + 1] += fuori
                    pezzi_u[g.pezzi[u]] += fuori
                prossimi = g.figli[u]
            for c in prossimi:
                if c not in vis:
                    vis.add(c)
                    coda.append(c)
        tot = sum(pezzi_u.values())
        print("\n== scheletro di prova per %s: %d posizioni del libro, %d uscite" % (x, len(vis), tot))
        print("  " + ", ".join("%s %d" % kv for kv in uscite.items()))
        print("  uscite per semimossa " + " ".join("%d:%d" % kv for kv in sorted(uscite_ply.items())))
        print("  uscite per pezzi (della posizione da cui si esce) " + " ".join("%d:%d" % kv for kv in sorted(pezzi_u.items())))
        for soglia in (24, 22, 20, 18, 16):
            n = sum(k for p, k in pezzi_u.items() if p <= soglia)
            print("  uscite con al piu %d pezzi: %d (%.1f%%)" % (soglia, n, 100.0 * n / max(1, tot)))
    return 0


def scheletro(g, x):
    """Proof skeleton of goal x (docs/worklog/BOOK_AS_GUIDE.md 3.1), the same visit as `esaurimento`:
    (visited book positions, X nodes without a book move, opponent nodes) in visit order."""
    segno = 1 if x == "B" else -1
    r = g.indice[INIZIO]
    vis, ordine = {r}, [r]
    coda = deque([r])
    senza, avv = [], []
    while coda:
        u = coda.popleft()
        if g.fen[u][0] == x:
            if not g.figli[u]:
                senza.append(u)
                continue
            prossimi = [max(g.figli[u], key=lambda c: (segno * g.val[c], -c))]
        else:
            avv.append(u)
            prossimi = g.figli[u]
        for c in prossimi:
            if c not in vis:
                vis.add(c)
                ordine.append(c)
                coda.append(c)
    return ordine, senza, avv


def pezzi_fen(f):
    return sum(1 for s in f.replace(":", ",").split(",") if s.lstrip("WBK").isdigit())


def tratti_ref(fen):
    """(position, {successor FEN: first move notation}, captures?) with the ref/ generator."""
    qui = os.path.dirname(os.path.abspath(__file__))
    if os.path.join(qui, "..", "..", "ref") not in sys.path:
        sys.path.insert(0, os.path.join(qui, "..", "..", "ref"))
    import fen as rf
    import rules
    p = rf.parse_fen(fen)
    mosse = rules.legal_moves(p)
    succ = {}
    for m in mosse:
        succ.setdefault(rf.to_fen(rules.apply_move(p, m)), m.notation())
    return p, succ, bool(mosse) and mosse[0].is_capture()


def materiale(fen, x):
    """(men of X - men of the opponent, kings of X - kings of the opponent)."""
    _, wl, bl = fen.split(":")
    c = {}
    for lista, col in ((wl[1:], "W"), (bl[1:], "B")):
        for s in filter(None, lista.split(",")):
            k = "K" if s[0] == "K" else "m"
            c[col + k] = c.get(col + k, 0) + 1
    o = "B" if x == "W" else "W"
    return c.get(x + "m", 0) - c.get(o + "m", 0), c.get(x + "K", 0) - c.get(o + "K", 0)


COLONNE_USCITE = ("goal tipo fen pezzi ply molteplicita val_padre val_pos mossa presa_risposta "
                  "presa_x mosse_x materiale_x dame_x pezzi_padre padre").split()


def cmd_uscite(a):
    """docs/worklog/BOOK_EXITS.md: every exit of the proof skeleton of each goal, plus the
    in-book skeleton positions that are siblings of an exit (the control population).
    tipo A = opponent reply outside the book (the position after it, X to move);
    tipo B = X to move without a book move (the book leaf itself);
    tipo C = control: X to move, in the book, reached by an opponent book reply from an
             opponent node that also has at least one exit.
    Scores are Kingsrow's (positive good for Black); val_padre is the opponent node's score
    (for B: the position's own), val_pos the control's own score ('-' outside the book)."""
    g = Grafo(a.grafo)
    righe = []
    for x in "WB":
        _, senza, avv = scheletro(g, x)
        uscite, controlli = {}, {}
        n_archi = 0
        for u in avv:
            fuori = g.nsucc[u] - len(g.figli[u])
            if not fuori:
                continue
            _, succ, presa = tratti_ref(g.fen[u])
            esterni = [s for s in succ if s not in g.indice]
            if len(esterni) != fuori:
                raise SystemExit("successori incoerenti con il grafo in %s: %d contro %d" % (g.fen[u], len(esterni), fuori))
            n_archi += fuori
            for s in esterni:
                if s in uscite:
                    uscite[s]["molteplicita"] += 1
                    continue
                uscite[s] = dict(tipo="A", fen=s, ply=g.ply[u] + 1, val_padre=g.val[u], val_pos="-",
                                 mossa=succ[s], presa_risposta=int(presa), padre=g.fen[u],
                                 pezzi_padre=g.pezzi[u], molteplicita=1)
            for c in g.figli[u]:
                if g.fen[c][0] == x and g.figli[c] and c not in controlli:
                    controlli[c] = dict(tipo="C", fen=g.fen[c], ply=g.ply[c], val_padre=g.val[u], val_pos=g.val[c],
                                        mossa="-", presa_risposta=int(presa), padre=g.fen[u],
                                        pezzi_padre=g.pezzi[u], molteplicita=1)
        b = {}
        for u in senza:
            b[g.fen[u]] = dict(tipo="B", fen=g.fen[u], ply=g.ply[u], val_padre=g.val[u], val_pos=g.val[u], mossa="-",
                               presa_risposta=0, padre="-", pezzi_padre=g.pezzi[u], molteplicita=1)
        for d in list(uscite.values()) + list(b.values()) + list(controlli.values()):
            _, succ, presa_x = tratti_ref(d["fen"])
            mu, md = materiale(d["fen"], x)
            d.update(goal=x, pezzi=pezzi_fen(d["fen"]), presa_x=int(presa_x), mosse_x=len(succ),
                     materiale_x=mu, dame_x=md)
            righe.append(d)
        print("obiettivo %s: uscite A %d archi, %d posizioni distinte; B %d; controlli C %d" % (
            x, n_archi, len(uscite), len(b), len(controlli)))
    tmp = a.uscita + ".tmp"
    with open(tmp, "w") as f:
        f.write("# uscite dallo scheletro di prova, grafo %s\n" % g.intestazione.split()[-1])
        f.write("\t".join(COLONNE_USCITE) + "\n")
        for d in righe:
            f.write("\t".join(str(d[k]) for k in COLONNE_USCITE) + "\n")
    os.replace(tmp, a.uscita)
    return 0


def strato(n):
    """Piece-count stratum of a position to prove: odd counts go with the next even one
    (a 19-piece exit is in '19-20'); <= 10 is the database (no job); 11-14 together."""
    if n <= 10:
        return "db"
    if n <= 14:
        return "11-14"
    m = n + (n % 2)
    return "%d-%d" % (m - 1, m)


def cmd_campione_uscite(a):
    """Stratified sample of the exit population (output of `uscite`), by goal x stratum x tipo,
    in the list format of solver/lab2/banco.py, and the population table of the strata."""
    rng = random.Random(a.seme)
    pop = {}
    with open(a.popolazione) as f:
        for riga in f:
            if riga.startswith("#") or riga.startswith("goal\t"):
                continue
            d = dict(zip(COLONNE_USCITE, riga.rstrip("\n").split("\t")))
            pop.setdefault((d["goal"], strato(int(d["pezzi"])), d["tipo"]), []).append(d)
    per = {"11-14": a.per_strato_basso}
    out, tab = [], []
    for k in sorted(pop):
        x, st, t = k
        cand = sorted(pop[k], key=lambda d: d["fen"])
        archi = sum(int(d["molteplicita"]) for d in cand)
        m = 0 if st == "db" else min(per.get(st, a.per_strato), len(cand))
        scelte = rng.sample(cand, m)
        tab.append("%s\t%s\t%s\t%d\t%d\t%d" % (x, st, t, len(cand), archi, m))
        for i, d in enumerate(scelte):
            nome = "%s%s_%s_%02d" % (t, x, st.replace("-", "_"), i)
            out.append("%s %s %s indizi completo - %d tabella=%d secondi=%d gruppo=%s%s_%s" % (
                nome, d["fen"], x, a.budget, a.tabella, a.secondi, t, x, st))
    with open(a.uscita, "w") as f:
        f.write("\n".join(out) + "\n")
    with open(a.uscita + ".strati.tsv", "w") as f:
        f.write("goal\tstrato\ttipo\tposizioni\tarchi\tcampione\n" + "\n".join(tab) + "\n")
    print("lavori %d" % len(out))
    print("\n".join(tab))
    return 0


def cmd_suggerimenti(a):
    g = Grafo(a.grafo)
    radici = []
    for riga in open(a.radici):
        t = riga.split()
        if len(t) >= 2 and t[1] in g.indice:
            radici.append(g.indice[t[1]])
        elif len(t) >= 2:
            print("radice fuori dal libro: %s" % t[1], file=sys.stderr)
    vis = discendenti(g, radici, a.max)
    righe = ["SUGGERIMENTI 1", "fonte kr_italian.odb %s" % g.intestazione.split()[-1],
             "valore kingsrow_nero_positivo", "pezzi minimo_entro %d semimosse" % a.orizzonte]
    for i in sorted(vis, key=lambda i: g.fen[i]):
        righe.append("pos %s %d %d" % (g.fen[i], g.val[i], pezzi_entro(g, i, a.orizzonte)))
    righe.append("fine")
    tmp = a.uscita + ".tmp"
    with open(tmp, "w") as f:
        f.write("\n".join(righe) + "\n")
    os.replace(tmp, a.uscita)
    print("posizioni %d sha256 %s" % (len(vis), sha256_file(a.uscita)))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    c = s.add_parser("controlla")
    c.add_argument("--libro")
    c = s.add_parser("grafo")
    c.add_argument("--libro")
    c.add_argument("--verify", required=True)
    c.add_argument("--uscita", required=True)
    c = s.add_parser("campione")
    c.add_argument("--grafo", required=True)
    c.add_argument("--seme", type=int, required=True)
    c.add_argument("--uscita", required=True)
    c.add_argument("--pezzi", default="12,14,16,18")
    c.add_argument("--per-classe", type=int, default=8)
    c.add_argument("--figli", type=int, default=0)
    c.add_argument("--budget", type=int, default=30000000)
    c.add_argument("--secondi", type=int, default=600)
    c.add_argument("--tabella", type=int, default=1024)
    c = s.add_parser("bersagli")
    c.add_argument("--grafo", required=True)
    c.add_argument("--pezzi", default="20,22,24")
    c.add_argument("--per-gradino", type=int, default=6)
    c.add_argument("--min-discendenti", type=int, default=200)
    c.add_argument("--seme", type=int, required=True)
    c.add_argument("--uscita", required=True)
    c = s.add_parser("suggerimenti")
    c.add_argument("--grafo", required=True)
    c.add_argument("--radici", required=True)
    c.add_argument("--uscita", required=True)
    c.add_argument("--max", type=int, default=200000)
    c.add_argument("--orizzonte", type=int, default=8)
    c = s.add_parser("aperture")
    c.add_argument("--grafo", required=True)
    c.add_argument("--gilbert", required=True, help="papers/gil_ital_book.txt")
    c = s.add_parser("esaurimento")
    c.add_argument("--grafo", required=True)
    c = s.add_parser("uscite")
    c.add_argument("--grafo", required=True)
    c.add_argument("--uscita", required=True)
    c = s.add_parser("campione-uscite")
    c.add_argument("--popolazione", required=True)
    c.add_argument("--seme", type=int, required=True)
    c.add_argument("--uscita", required=True)
    c.add_argument("--per-strato", type=int, default=40)
    c.add_argument("--per-strato-basso", type=int, default=20)
    c.add_argument("--budget", type=int, default=100000000)
    c.add_argument("--secondi", type=int, default=1800)
    c.add_argument("--tabella", type=int, default=1024)
    a = p.parse_args(argv)
    return {"controlla": cmd_controlla, "grafo": cmd_grafo, "campione": cmd_campione,
            "bersagli": cmd_bersagli, "suggerimenti": cmd_suggerimenti, "aperture": cmd_aperture,
            "esaurimento": cmd_esaurimento, "uscite": cmd_uscite,
            "campione-uscite": cmd_campione_uscite}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
