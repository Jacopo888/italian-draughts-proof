"""docs/CAMPAIGN.md 31: the environment of a parallel attempt (replacement lever, Kingsrow's choice of X's moves).

CONFIG rimpiazzo2p 1: every parallel attempt gets DAMA_SATURA_RIMPIAZZO=1.  CONFIG kr_tentativo K > 0: attempt k >= K
of an exit (an exit that did not close at its earlier attempts: "hard") gets Kingsrow's order of X's moves:

- round 1: Kingsrow (unmodified engine under Wine, the command given to `esegui` / `aiuta` with --kr-comando, run as
  `<command> <positions file> <seconds> <scores tsv> <engines>`) scores the root's children (the reference generator
  of ref/, canonical FEN = the solver's text form) at kr_secondi seconds -> <id>.lista, X's moves best first, ties
  in the generator's order;
- round 2 (kr_livelli 2): under each of the first n listed root moves, the X node Kingsrow expects (forced moves
  played out; each reply of the opponent's first real choice followed through its forced moves to an X position
  with two or more moves; the reply whose X position is worst for X by Kingsrow): Kingsrow scores the children of
  every candidate X node -> <id>.livello2-n<n>, one node per root move ("node <X node> <root move>" then its moves),
  exactly the placement of tools/gara/livello2.py (opus/gara-satura a6eae39, docs/worklog/X_MOVE_RACE.md 5b);
- both rounds run on the lane the attempt is about to use, one engine per core, BEFORE the team starts: the time
  is logged and never taken from the attempt's cap (--max-secondi is the worker's own clock);
- every file is computed ONCE per exit in <state>/kingsrow/ and reused by later attempts (guide or helper);
- the worker runs with DAMA_GARA_DIVISA=1 DAMA_GARA_KR=n DAMA_GARA_MORBIDE DAMA_GARA_RIESAME DAMA_GARA_ELENCO
  (n = min(first value of kr_linee, number of root moves)) and, with level 2, DAMA_GARA_LIVELLO2;
- kr_salta s > 0 (docs/CAMPAIGN.md 41, per size): the worker's list is <id>.lista-s<s>, Kingsrow's order with its first s
  moves moved to the end (the leader takes move s+1; a skipped move can still get a line once a listed one ends, and is
  open to the leader once its move is refuted), and level 2 is <id>.livello2-n<n>-s<s>, under the moves searched; both
  derived from <id>.lista (no new root round).  s is reduced so that the attempt keeps its n lines.

Never a stop: a single root move (level 1 only; with level 2 the node still gets its line), the opponent to move at the root, a team under 4 cores, a non-dama instance, no
command, or a Kingsrow call that fails, times out or leaves a position without a score -> the plain worker (with the
lever if configured), and one line in lanci.log saying why.  A failed call is tried again at the exit's next
attempt.  Kingsrow only orders moves: the certificate is the worker's ordinary one, checked by the unmodified
verifier.  The files under kingsrow/ are derived from Kingsrow: they live in the state folder, never in git.
"""
import hashlib
import os
import shlex
import signal
import subprocess
import sys
import time

from . import durevole

QUI = os.path.dirname(os.path.abspath(__file__))


def figli(fen):
    """Distinct children in canonical FEN (the reference generator of ref/, trusted base, read only)."""
    sys.path.insert(0, os.path.join(QUI, "..", "..", "ref"))
    import dama_ref
    return [x for x in dama_ref.succ_lines(fen) if x.strip()]


def nome(u):
    return hashlib.sha256(u.encode()).hexdigest()[:24]


def livello(cfg, j=None):
    """docs/CAMPAIGN.md 38: Kingsrow's depth for an attempt of size j (1-based, as core2p / soglie): kr_livelli is one value
    per size ("-" or 0 = no Kingsrow at that size, 1 = root only, 2 = root and second level) or one value for every size;
    the last value holds beyond the list.  Without j (old callers): the first value."""
    v = [x.strip() for x in str(cfg.get("kr_livelli", "1")).split(",") if x.strip()] or ["1"]
    x = v[min(j or 1, len(v)) - 1]
    return 0 if x in ("-", "0") else int(x)


def salto(cfg, j=None):
    """docs/CAMPAIGN.md 41: Kingsrow's first root moves an attempt of size j leaves aside (kr_salta, per size as
    kr_livelli; default 0)."""
    v = [x.strip() for x in str(cfg.get("kr_salta", "0")).split(",") if x.strip()] or ["0"]
    return int(v[min(j or 1, len(v)) - 1])


def traccia(cfg, j=None):
    """docs/CAMPAIGN.md 42: whether a Kingsrow attempt of size j writes the worker's root trace (kr_traccia, per size as
    kr_livelli; default 0)."""
    v = [x.strip() for x in str(cfg.get("kr_traccia", "0")).split(",") if x.strip()] or ["0"]
    return v[min(j or 1, len(v)) - 1] == "1"


def per_taglia(cfg, j):
    """The CONFIG seen by one attempt of size j: kr_livelli, kr_salta and kr_traccia reduced to that size's values."""
    return dict(cfg, kr_livelli=str(livello(cfg, j)), kr_salta=str(salto(cfg, j)), kr_traccia="1" if traccia(cfg, j) else "0")


def linee(cfg):
    """Moves per level (kr_linee, one value per level; a single value applies to every level), for the depth of
    kr_livelli (a single value: see per_taglia)."""
    v = [int(x) for x in str(cfg.get("kr_linee", "2")).split(",") if x.strip()]
    n = livello(cfg)
    return (v * n)[:n] if len(v) == 1 else v[:n]


def salto_effettivo(cfg, mosse):
    """The skip of a single-size CONFIG for a root with `mosse` moves: reduced so that the attempt keeps its lines."""
    return min(salto(cfg), max(0, mosse - linee(cfg)[0]))


def leggi_punteggi(tsv, secondi):
    """{fen: score for White} of the rows at `secondi` with a numeric score (the tsv of kr_punteggi.py)."""
    out = {}
    for r in open(tsv, errors="replace").read().splitlines()[1:]:
        t = r.split("\t")
        if len(t) < 3:
            continue
        try:
            if abs(float(t[1]) - secondi) > 1e-9:
                continue
            out[t[0]] = int(float(t[2]))
        except ValueError:
            continue
    return out


def ordina(nodo, kids, punti):
    """Children by the score of the side to move at `nodo` (best first); ties keep the generator's order."""
    segno = 1 if nodo[0] == "W" else -1
    return sorted(kids, key=lambda f: (-segno * punti[f], kids.index(f)))


def punteggi(base, posizioni, cfg, comando, cpus, fermo=None):
    """One Kingsrow batch: ({fen: score for White}, None) or (None, reason)."""
    pos = base + ".posizioni"
    durevole.scrivi(pos, "".join(k + "\n" for k in posizioni).encode())
    tsv = base + ".tsv.tmp"
    if os.path.exists(tsv):
        os.remove(tsv)
    sec = float(cfg.get("kr_secondi", 1.0))
    attesa = float(cfg.get("kr_attesa", 300.0))
    motori = max(1, len(cpus) if cpus else 2)
    argv = shlex.split(comando) + [pos, "%g" % sec, tsv, str(motori)]

    def prima():
        if cpus:
            try:
                os.sched_setaffinity(0, cpus)
            except OSError:
                pass
    t0 = time.time()
    with open(base + ".log", "ab") as log:
        log.write(("# %s %d posizioni: %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), len(posizioni),
                                                " ".join(shlex.quote(x) for x in argv))).encode())
        log.flush()
        try:
            pr = subprocess.Popen(argv, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                  start_new_session=True, preexec_fn=prima)
        except OSError as e:
            return None, "Kingsrow non avviato: %s" % e
        def uccidi():
            try:
                os.killpg(pr.pid, signal.SIGKILL)       # the whole group: python driver, apptainer, wine
            except OSError:
                pass
            pr.wait()
        try:
            while True:
                try:
                    rc = pr.wait(0.5)
                    break
                except subprocess.TimeoutExpired:
                    pass
                if fermo is not None and fermo():
                    uccidi()                            # the guide (or helper) is stopping: Kingsrow goes with it
                    return None, "fermata durante Kingsrow"
                if time.time() - t0 > attesa:
                    uccidi()
                    return None, "Kingsrow oltre %gs" % attesa
        except BaseException:
            uccidi()
            raise
    if rc != 0:
        return None, "Kingsrow codice %d dopo %.0fs (vedere kingsrow/%s.log)" % (rc, time.time() - t0, os.path.basename(base))
    try:
        punti = leggi_punteggi(tsv, sec)
    except OSError:
        return None, "Kingsrow senza tabella dei punteggi"
    manca = [k for k in posizioni if k not in punti]
    if manca:
        return None, "Kingsrow: %d posizioni su %d senza punteggio" % (len(manca), len(posizioni))
    os.replace(tsv, base + ".tsv")
    return punti, None


def forzate(pos):
    """Play out single legal moves (forced captures); the first position with zero or several moves, and its
    children (tools/gara/livello2.py `forced`, opus/gara-satura a6eae39)."""
    kids = figli(pos)
    for _ in range(200):
        if len(kids) != 1:
            break
        pos = kids[0]
        kids = figli(pos)
    return pos, kids


def candidati_livello2(m, x):
    """The X nodes Kingsrow may expect under root move m: forced moves played out; at the opponent's first real
    choice each reply followed through its forced moves to the next X position with at least two moves.
    [(node, its children)] (tools/gara/livello2.py `posizioni`)."""
    nodo, risposte = forzate(m)
    out = []
    for r in ([None] if nodo[0] == x else risposte):
        p, kids = forzate(r) if r else (nodo, figli(nodo))
        if p[0] == x and len(kids) >= 2:
            out.append((p, kids))
    return out


def scegli_livello2(x, candidati, punti):
    """The opponent's reply is the one whose X node is worst for X (X's best child there by Kingsrow); that node and
    its children in X's order (tools/gara/livello2.py `ordina`), or None."""
    segno = 1 if x == "W" else -1
    best = None
    for p, kids in candidati:
        v = max(segno * punti[c] for c in kids)
        if best is None or v < best[0]:
            best = (v, p, kids)
    return None if best is None else (best[1], ordina(best[1], best[2], punti))


def liste(cartella, u, cfg, comando, cpus=None, fermo=None):
    """docs/CAMPAIGN.md 31.  (root list path or None, level-2 file path or None, note).  Round 1: Kingsrow on the
    root's children -> <id>.lista.  Round 2 (kr_livelli 2): Kingsrow on the children of the candidate X nodes under
    the first n root moves -> <id>.livello2-n<n> (one node per root move, the format of DAMA_GARA_LIVELLO2).  Each
    file is computed once per exit and reused by every later attempt; a failed round is tried again next time.
    A failed round 2 leaves the root split alone (logged)."""
    d = os.path.join(cartella, "kingsrow")
    os.makedirs(d, exist_ok=True)
    base = os.path.join(d, nome(u))
    note = []
    if not os.path.exists(base + ".lista"):
        if not comando:
            return None, None, "nessun comando di Kingsrow (preparazione fallita o non data)"
        t0 = time.time()
        kids = figli(u)
        punti, perche = punteggi(base + ".radice", kids, cfg, comando, cpus, fermo)
        if punti is None:
            return None, None, perche
        sec = float(cfg.get("kr_secondi", 1.0))
        righe = ["# %s: root moves by Kingsrow at %g s (score for %s)" % (u, sec, u[0])] + ordina(u, kids, punti)
        durevole.scrivi(base + ".lista", ("\n".join(righe) + "\n").encode())
        note.append("radice: %d posizioni in %.0fs" % (len(kids), time.time() - t0))
    else:
        note.append("radice gia' calcolata")
    lista = base + ".lista"
    ordine = [r.strip() for r in open(lista) if r.strip() and not r.startswith("#")]
    s = salto_effettivo(cfg, len(ordine))
    if s:
        # docs/CAMPAIGN.md 41: Kingsrow's first s moves to the end; <id>.lista itself is never rewritten
        ordine = ordine[s:] + ordine[:s]
        lista = base + ".lista-s%d" % s
        testo = ("\n".join(["# %s: root moves by Kingsrow, the first %d moved to the end (kr_salta)" % (u, s)] + ordine)
                 + "\n").encode()
        if not os.path.exists(lista) or open(lista, "rb").read() != testo:
            durevole.scrivi(lista, testo)
    if len(linee(cfg)) < 2:
        return lista, None, "; ".join(note)
    n = min(linee(cfg)[0], len(ordine))
    l2 = base + ".livello2-n%d" % n + ("-s%d" % s if s else "")
    if os.path.exists(l2):
        note.append("secondo livello gia' calcolato")
        return lista, l2, "; ".join(note)
    if not comando:
        note.append("secondo livello SALTATO: nessun comando di Kingsrow")
        return lista, None, "; ".join(note)
    t0 = time.time()
    cand = {m: candidati_livello2(m, u[0]) for m in ordine[:n]}
    pos = list(dict.fromkeys(c for m in ordine[:n] for _, kids in cand[m] for c in kids))
    righe = ["# %s: level-2 X nodes (Kingsrow's expected reply under each searched root move)" % u]
    if pos:
        punti, perche = punteggi(base + ".livello2" + ("-s%d" % s if s else ""), pos, cfg, comando, cpus, fermo)
        if punti is None:
            note.append("secondo livello SALTATO: " + perche)
            return lista, None, "; ".join(note)
        for m in ordine[:n]:
            sc = scegli_livello2(u[0], cand[m], punti)
            if sc:
                righe.append("node %s %s" % (sc[0], m))
                righe += sc[1]
    durevole.scrivi(l2, ("\n".join(righe) + "\n").encode())
    note.append("secondo livello: %d posizioni in %.0fs" % (len(pos), time.time() - t0))
    return lista, l2, "; ".join(note)


def _base(u):
    return os.path.join("kingsrow", nome(u))


def da_preparare(camp, u, k, core, j=None):
    """docs/CAMPAIGN.md 33: True when attempt k (size j) of u is a Kingsrow attempt whose lists are not on disk yet (and
    a Kingsrow command exists): the stage then prepares them in the background on the attempt's lane.  Only the rounds
    of that size's depth (docs 38: depth 1 never computes the second level)."""
    cfg = per_taglia(camp.cfg, j)
    kt = int(cfg.get("kr_tentativo", 0))
    if not kt or k < kt or not livello(cfg) or cfg.get("istanza") != "dama" or u[0] != cfg["obiettivo"] or core < 4:
        return False
    if not getattr(camp, "kr_comando", None):
        return False
    base = os.path.join(camp.cartella, _base(u))
    if not os.path.exists(base + ".lista"):
        return True
    if len(linee(cfg)) < 2:
        return False
    try:
        ordine = [r.strip() for r in open(base + ".lista") if r.strip() and not r.startswith("#")]
    except OSError:
        return True
    s = salto_effettivo(cfg, len(ordine))
    return not os.path.exists(base + ".livello2-n%d" % min(linee(cfg)[0], len(ordine)) + ("-s%d" % s if s else ""))


def prepara(camp, u, cpus, j=None):
    """The Kingsrow rounds of u for an attempt of size j (run in a thread by the stage): (True|False, note).  Never
    raises."""
    cfg = per_taglia(camp.cfg, j)
    try:
        if len(figli(u)) < 2 and len(linee(cfg)) < 2:
            return False, "una mossa sola"
        p, _, perche = liste(camp.cartella, u, cfg, getattr(camp, "kr_comando", None), cpus,
                             lambda: getattr(camp, "fermati", False))
        return p is not None, perche
    except Exception as e:                                  # never a stop for the order of the moves
        return False, "errore %s" % e


def ambiente(camp, u, k, core, cpus=None, calcola=True, motivo=None, j=None, uscita=None):
    """({variable: value} for the worker of attempt k of exit u, one-line note for lanci.log or None).
    `cpus`: the lane the attempt will use (Kingsrow runs there before the team starts).  calcola=False: the lists
    were prepared in the background (docs/CAMPAIGN.md 33); Kingsrow is not called again here, and `motivo` is the
    reason a failed preparation gave.  j: the attempt's size (docs/CAMPAIGN.md 38: Kingsrow's depth per size).
    uscita: the worker's --uscita folder; with kr_traccia 1 at size j a Kingsrow attempt writes its root trace there
    (docs/CAMPAIGN.md 42)."""
    cfg = per_taglia(camp.cfg, j)
    env = {}
    if int(cfg.get("rimpiazzo2p", 0)):
        env["DAMA_SATURA_RIMPIAZZO"] = "1"
    if int(cfg.get("cancello2p", 0)):
        env["DAMA_TT_BUCKET_GATE"] = "1"            # docs/CAMPAIGN.md 39
    kt = int(cfg.get("kr_tentativo", 0))
    if not kt or k < kt or not livello(cfg):
        return env, None
    pre = "kingsrow %s tentativo %d: " % (u, k)
    if cfg.get("istanza") != "dama":
        return env, pre + "istanza %s: lavoratore semplice" % cfg.get("istanza")
    if u[0] != cfg["obiettivo"]:
        return env, pre + "muove l'avversario alla radice: lavoratore semplice"
    if core < 4:
        return env, pre + "squadra di %d core (la divisione ne vuole 4): lavoratore semplice" % core
    try:
        kids = figli(u)
    except Exception as e:                                  # never a stop for the order of the moves
        return env, pre + "figli non generati (%s): lavoratore semplice" % e
    if len(kids) < 2 and len(linee(cfg)) < 2:
        return env, pre + "%d mossa alla radice: lavoratore semplice, nessuna divisione" % len(kids)
    if not kids:
        return env, pre + "nessuna mossa alla radice: lavoratore semplice"
    if cpus is None:
        st = getattr(camp, "_stadio", None)
        cpus = st.riserva if st is not None and st.riserva else None
    try:
        p, l2, perche = liste(camp.cartella, u, cfg, getattr(camp, "kr_comando", None) if calcola else None, cpus,
                             lambda: getattr(camp, "fermati", False))
    except (OSError, ValueError) as e:
        p, l2, perche = None, None, "errore %s" % e
    if p is None:
        return env, pre + "RIPIEGO sul lavoratore semplice: " + (motivo or perche)
    ordine = [r.strip() for r in open(p) if r.strip() and not r.startswith("#")]
    chiesto = linee(cfg)[0]
    n = min(chiesto, len(ordine))
    env.update(DAMA_GARA_DIVISA="1", DAMA_GARA_KR=str(n), DAMA_GARA_MORBIDE=str(int(cfg.get("kr_morbide", 1))),
               DAMA_GARA_RIESAME=str(int(cfg.get("kr_riesame", 1000000))), DAMA_GARA_ELENCO=p)
    sc, s = salto(cfg), salto_effettivo(cfg, len(ordine))
    nota = pre + "%s; %d linee su %d mosse%s%s; prime %s" % (
        perche, n, len(ordine), "" if n == chiesto else " (meno mosse delle linee chieste: %d)" % chiesto,
        "" if not sc else "; salto %d (chiesto %d%s)" % (s, sc, "" if s == sc else ", ridotto: %d mosse per %d linee" % (
            len(ordine), chiesto)), " ".join(ordine[:n]))
    nota += "; profondita' %d" % livello(cfg)
    if l2:
        nodi = sum(1 for r in open(l2) if r.startswith("node "))
        if nodi:
            env["DAMA_GARA_LIVELLO2"] = l2
        nota += "; secondo livello: %d nodi di X" % nodi
    if traccia(cfg) and uscita:
        # docs/CAMPAIGN.md 42: the worker's root trace, inside the attempt's own folder
        passo = float(cfg.get("kr_traccia_passo", 10.0))
        env.update(DAMA_GARA_TRACCIA=os.path.join(uscita, "traccia_gara.tsv"), DAMA_GARA_PASSO="%g" % passo)
        nota += "; traccia ogni %g s" % passo
    return env, nota
