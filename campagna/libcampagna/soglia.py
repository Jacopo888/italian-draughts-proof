"""The threshold fallback of the campaign (docs/CAMPAGNA.md 16): a pure function of the skeleton,
the ledger replay and CONFIG.  No clock, no file other than the ones passed in: the same ledger
gives the same plan.

Rule (the owner's, 17 November 2026):
- every exit has a threshold of manager minutes (soglia0 in round 0);
- when an exit of the current skeleton exceeds it, the X node right above it (its X parent) gets a
  record with its ordered moves m[0] = the skeleton's move, then the other admissible book moves;
- move m[i] is a FAN: it succeeds when every exit below it is proved, it fails as soon as one of
  its exits exceeds the threshold (or is lost); then move m[i+1] at the same threshold;
- when the moves of the node are over, the threshold doubles (round + 1) and the moves are tried
  again from m[0]; an exit tried again RESUMES its parked manager state (cumulative minutes);
- never higher than the X parent: no record is ever opened above an existing one;
- after `giri` rounds the node is exhausted (ESAURITO): reported, nothing else is tried there.
Parameters left to data: soglia0, giri, raddoppio_avanza (an advancing exit gets the doubled
threshold at once instead of passing through the other moves).

CONFIG ordine_ripiego (docs/CAMPAGNA.md 28, decision of 19 November): the rule above is the order "mosse".
The order "soglie" (default) has no records and changes no move: every exit of the current skeleton tries
the thresholds of CONFIG `soglie` in order (15, 30, 60 minutes), each attempt from zero; an exit beyond
the last one stays open ("oltre soglia") and is reported; its siblings are not blocked.  A move changes
only by the coordinator's explicit `campagna.py cambia-mossa`.

CONFIG ordine_ripiego (docs/CAMPAGNA.md 28, decision of 19 November): the rule above is the order "mosse".
The order "soglie" (default) has no records and changes no move: every exit of the current skeleton tries
the thresholds of CONFIG `soglie` in order (15, 30, 60 minutes), each attempt from zero; an exit beyond
the last one stays open ("oltre soglia") and is reported; its siblings are not blocked.  A move changes
only by the coordinator's explicit `campagna.py cambia-mossa`.
"""

EPS = 1e-3          # a run stopped at its limit has cumulative minutes >= threshold (written with 3 decimals)
UGUALE = "="        # the "move" of a node where nothing can change (no X parent, or one admissible move)


def padri(sk):
    p = {}
    for n in sorted(sk.nodi()):
        for s in sk.successori(n):
            p.setdefault(s, set()).add(n)
    return p


def nodi_sopra(sk, u, pd=None):
    """The X parents of an exit: the X node whose move leads to u, or to the opponent node above u.
    An opponent node without an X parent (the root of a goal where the opponent moves first) is
    returned itself: there only the threshold can change."""
    pd = padri(sk) if pd is None else pd
    out = set()
    for q in pd.get(u, ()):
        if q in sk.x:
            out.add(q)
        else:
            xs = {r for r in pd.get(q, ()) if r in sk.x}
            out |= xs if xs else {q}
    return sorted(out)


def ventaglio(sk, p):
    from .scheletro import raggiungibili
    if p not in sk.nodi():
        return []
    return sorted(n for n in raggiungibili(sk, p) if n in sk.uscite)


def ordine_soglie(cfg):
    """docs/CAMPAGNA.md 28: the threshold rule in the order "soglie" (no automatic move change).  A CONFIG
    written before the key existed keeps the old order."""
    return cfg.get("ripiego") == "soglia" and cfg.get("ordine_ripiego", "mosse") == "soglie"


def lista_soglie(cfg):
    return [float(x) for x in str(cfg.get("soglie") or "").split(",") if x.strip()]


def indice_soglia(cfg, minuti):
    """Index of a threshold in CONFIG soglie (the size of the parallel attempt); beyond the list: the last."""
    l = lista_soglie(cfg)
    for i, x in enumerate(l):
        if abs(x - minuti) <= EPS:
            return i
    return max(0, len([x for x in l if x < minuti - EPS]) - 1) if l else 0


def soglie_fallite(st, u):
    """Thresholds this exit already reached without closing (CORSA2 at or beyond its threshold)."""
    return [c[1] for c in st.corse2.get(u, []) if c[2] >= c[1] - EPS]


def ripetizioni(cfg):
    """docs/CAMPAGNA.md 30: how many attempts at each threshold (CONFIG ripetizioni, aligned to soglie; empty: 1 each)."""
    r = [int(x) for x in str(cfg.get("ripetizioni") or "").split(",") if x.strip()]
    return r if r else [1] * len(lista_soglie(cfg))


def piano_tentativi(cfg):
    """docs/CAMPAGNA.md 30: the attempts of an exit in order, [(minutes, size index)]: threshold i (its size is the
    i-th of core2p, tabella2p, ...) repeated ripetizioni[i] times, each attempt from zero."""
    out = []
    for i, (t, n) in enumerate(zip(lista_soglie(cfg), ripetizioni(cfg))):
        out += [(t, i + 1)] * n
    return out


def passo(st, cfg, u):
    """How far exit u is along piano_tentativi: the attempts that reached their threshold without closing (CORSA2),
    in order; a failure below the threshold the plan expects there (older history) does not move it.  An attempt
    killed without an outcome writes no CORSA2: it never consumes a repetition."""
    piano = piano_tentativi(cfg)
    p = 0
    for x in soglie_fallite(st, u):
        if p < len(piano) and x >= piano[p][0] - EPS:
            p += 1
    return p


def prossima_soglia(st, cfg, u):
    """docs/CAMPAGNA.md 28, 30: the threshold (minutes) of the next attempt of exit u, or None: after the last
    repetition of the last threshold, or stopped as FERMA (a PERDE_INDIZIO of the parallel worker, to be looked at
    by a person)."""
    if any(x[4] == "FERMA" for x in st.corse2.get(u, [])):
        return None
    piano, p = piano_tentativi(cfg), passo(st, cfg, u)
    return piano[p][0] if p < len(piano) else None


def taglia_dovuta(st, cfg, u):
    """The size index (1-based) of the next attempt of exit u: the one of its threshold in piano_tentativi."""
    piano, p = piano_tentativi(cfg), passo(st, cfg, u)
    return piano[min(p, len(piano) - 1)][1] if piano else 1


def _da_fare(st, cfg, u):
    return (not st.prova(u) and not persa(st, u, cfg["max_errori"])
            and st.stato(u, cfg["max_errori"]) in ("da_gestore", "aperta", "ferma"))


def da_lavorare_soglie(uscite, st, cfg):
    """[(exit, threshold)] of the order "soglie": every exit beyond stage 1, not proved, not lost, no verdict
    pending, with an attempt left; in the order of the plan (all at the 1st threshold, then the 2nd, ...; the
    repetitions of a threshold after its 1st attempts), then by exit."""
    out = []
    for u in sorted(uscite):
        if _da_fare(st, cfg, u):
            t = prossima_soglia(st, cfg, u)
            if t is not None:
                out.append((passo(st, cfg, u), u, t))
    return [(u, t) for _, u, t in sorted(out)]


def oltre_soglia(uscite, st, cfg):
    """Exits open beyond the last threshold (or stopped as FERMA): what the order "soglie" reports."""
    return [u for u in sorted(uscite) if _da_fare(st, cfg, u) and soglie_fallite(st, u)
            and prossima_soglia(st, cfg, u) is None]


def soglia_giro(cfg, giro):
    return cfg["soglia0"] * (2 ** giro)


def attive(st):
    return sorted(n for n, p in st.prove.items() if p["fine"] is None)


def soglia_di(sk, st, cfg, u, fans=None):
    """The threshold of exit u now: the highest of the active fans that contain it, else round 0."""
    t = cfg["soglia0"]
    for p in attive(st):
        f = fans[p] if fans is not None else ventaglio(sk, p)
        if u in f:
            t = max(t, st.prove[p]["soglia"])
    return t


def persa(st, u, max_errori):
    return st.stato(u, max_errori) in ("persa", "errore", "vietata")


def fallita_dopo(st, u, seq, soglia, max_errori):
    """u failed in a test that started at ledger position seq: lost / in error / forbidden, or a
    threshold run after seq that reached the threshold or was stopped as stuck (FERMA)."""
    if st.prova(u):
        return False
    if persa(st, u, max_errori):
        return True
    c = st.corse2.get(u, [])
    # the cumulative minutes of its LATEST run (a state removed for disk restarts from zero)
    if c and c[-1][2] >= soglia - EPS:
        return True
    return any(s > seq and esito == "FERMA" for s, _, _, _, esito in c)


def avanza(st, u):
    c = st.corse2.get(u)
    return bool(c) and c[-1][3]


def esito_prova(sk, st, cfg, p, fan=None):
    """('RIUSCITA', None) | ('FALLITA', exit) | (None, None) for the active test at node p."""
    pr = st.prove[p]
    fan = ventaglio(sk, p) if fan is None else fan
    cadute = [u for u in fan if fallita_dopo(st, u, pr["seq"], pr["soglia"], cfg["max_errori"])]
    if cadute:
        return "FALLITA", cadute[0]
    # docs/CAMPAGNA.md 28: an EMPTY fan (the node left the skeleton when a move above it changed) is not a
    # success: nothing was proved there (in gen 2 of the White campaign 8 records "succeeded" that way)
    if fan and all(st.prova(u) for u in fan):
        return "RIUSCITA", None
    return None, None


def altro_giro(cfg, g):
    """giri 0 = no limit (decision of 18 November: the threshold keeps doubling, the node never stops)."""
    if cfg.get("soglia_max", 0) and soglia_giro(cfg, g + 1) > cfg["soglia_max"]:
        return False                # docs/CAMPAGNA.md 22: no threshold beyond soglia_max (exhausted)
    return cfg["giri"] == 0 or g + 1 < cfg["giri"]


def prossima(st, cfg, p, colpevole, duri=None):
    """Next (round, index) after the failure of the test at p, or None: exhausted.
    duri (ordine_mosse assaggio, docs/CAMPAGNA.md 18.4): {index: exits beyond the single-job budget in
    that move's fan after stage 1}; the untried move of this round with the fewest goes first (ties
    and untasted moves: book order).  Without it: book order (the owner's rule)."""
    pr = st.prove[p]
    g, i, n = pr["giro"], pr["indice"], len(st.mosse[p])
    if cfg.get("raddoppio_avanza", 0) > 0 and colpevole and avanza(st, colpevole) and altro_giro(cfg, g):
        return g + 1, i
    if cfg.get("ordine_mosse", "libro") == "assaggio" and duri is not None:
        chiave = lambda k: (duri.get(k) is None, duri.get(k) or 0, k)
        provate = {k for gg, k in st.provate.get(p, []) if gg == g}
        resto = [k for k in range(n) if k not in provate]
        if resto:
            return g, min(resto, key=chiave)
        if altro_giro(cfg, g):
            return g + 1, min(range(n), key=chiave)
        return None
    if i + 1 < n:
        return g, i + 1
    if altro_giro(cfg, g):
        return g + 1, 0
    return None


def mossa(st, p):
    pr = st.prove[p]
    return st.mosse[p][pr["indice"]]


def da_aprire(sk, st, cfg, fans=None):
    """Exits failed at round 0 outside every active fan -> {X parent: first failed exit}; and the
    failures with no remedy left (their node already ended its record)."""
    fans = dict(fans or {p: ventaglio(sk, p) for p in attive(st)})
    for p in st.prove:                  # ended records too: never a new record inside any fan
        if p not in fans:
            fans[p] = ventaglio(sk, p)
    coperte = set()
    for f in fans.values():
        coperte |= set(f)
    pd = padri(sk)
    nuovi, senza = {}, []
    for u in sorted(sk.uscite):
        if not fallita_dopo(st, u, 0, cfg["soglia0"], cfg["max_errori"]):
            continue
        if u in coperte:
            # inside an ended record (exhausted): no remedy left under this rule
            for p in sorted(fans):
                if u in fans[p] and st.prove[p]["fine"] == "ESAURITO":
                    senza.append((u, p))
            continue
        for p in nodi_sopra(sk, u, pd):
            nuovi.setdefault(p, u)
    return nuovi, senza


def forzate(st):
    """{node: move} that every rebuild must keep: the move under test, the move that succeeded, the
    last move of an exhausted node."""
    return {p: mossa(st, p) for p in sorted(st.prove) if mossa(st, p) != UGUALE}


def unita(sk, st, u, fans=None, pd=None, cfg=None):
    """The unit that fails together with u: the active fan holding it, else its X parent.  In the order
    "soglie" (docs/CAMPAGNA.md 28) nothing fails together: the unit is the exit itself."""
    if cfg is not None and ordine_soglie(cfg):
        return u
    fans = {p: ventaglio(sk, p) for p in attive(st)} if fans is None else fans
    f = [p for p in sorted(fans) if u in fans[p]]
    return f[0] if f else (nodi_sopra(sk, u, pd) or [u])[0]


def da_lavorare(sk, st, cfg):
    """Stage-2 work under the rule, in order: [(exit, threshold)].  An exit already at its threshold
    waits for the planner; the remaining exits of a fan that already failed are not started (the fan
    fails as soon as one of its exits exceeds the threshold).  Order "soglie": da_lavorare_soglie."""
    if ordine_soglie(cfg):
        return da_lavorare_soglie(sk.uscite, st, cfg)
    fans = {p: ventaglio(sk, p) for p in attive(st)}
    caduti ={p for p in fans if esito_prova(sk, st, cfg, p, fans[p])[0] == "FALLITA"}
    # outside the active fans an exit's unit is its X parent (the node the rule would change)
    pd = padri(sk)
    coperte = set().union(*fans.values()) if fans else set()
    caduti0 = set()
    for u in sorted(sk.uscite):
        if u not in coperte and fallita_dopo(st, u, 0, cfg["soglia0"], cfg["max_errori"]):
            caduti0 |= set(nodi_sopra(sk, u, pd))
    out = []
    for u in sorted(sk.uscite):
        if st.prova(u) or persa(st, u, cfg["max_errori"]):
            continue
        s = st.stato(u, cfg["max_errori"])
        if s not in ("da_gestore", "aperta", "ferma"):
            continue
        if any(u in fans[p] for p in caduti):
            continue
        if u not in coperte and set(nodi_sopra(sk, u, pd)) & caduti0:
            continue
        t = soglia_di(sk, st, cfg, u, fans)
        c = st.corse2.get(u, [])
        if c and c[-1][2] >= t - EPS:
            continue
        # not under any active fan and already failed at round 0: the planner must act first
        if not any(u in fans[p] for p in fans) and fallita_dopo(st, u, 0, cfg["soglia0"], cfg["max_errori"]):
            continue
        out.append((u, t))
    return out


def duri_del_ventaglio(st, uscite, max_errori):
    """Exits of a fan beyond the single-job budget (stage 1 IGNOTO, not proved), lost ones counted
    too; None while some exit has no stage-1 result yet (not tasted)."""
    n = 0
    for u in uscite:
        if st.prova(u):
            continue
        s = st.stato(u, max_errori)
        if s == "non_provata":
            return None
        n += 1
    return n
