"""Independent Italian draughts move generator, written by auditor 1 from docs/REGOLE.md only
(sections 2-6), without reading the project's generators.

Position: (stm, pieces) with stm in 'W','B' and pieces a dict square(1..32) -> 'w','W','b','B'
(lower case = man, upper case = king). FEN as in REGOLE 7.3: "W:W21,K22:B1,K2".

successors(pos) -> set of canonical FEN strings of the legal successor positions (side to move flipped).
captures_with_keys(pos) -> list of (key, path, captured, fen) of all complete capture sequences (for debugging).
"""

# --- board geometry (REGOLE 2.2) -------------------------------------------------------------
def sq_to_rc(n):
    r = (n - 1) // 4
    c = 2 * ((n - 1) % 4) + (r % 2)
    return r, c


def rc_to_sq(r, c):
    if 0 <= r < 8 and 0 <= c < 8 and (r + c) % 2 == 0:
        return 4 * r + c // 2 + 1
    return None


# directions: (dr, dc); "up" = towards row 0 = towards Black
UP_L, UP_R, DN_L, DN_R = (-1, -1), (-1, 1), (1, -1), (1, 1)
ALL_DIRS = (UP_L, UP_R, DN_L, DN_R)


def step(n, d):
    r, c = sq_to_rc(n)
    return rc_to_sq(r + d[0], c + d[1])


def is_white(p):
    return p in 'wW'


def is_king(p):
    return p in 'WB'


def forward_dirs(colour):
    return (UP_L, UP_R) if colour == 'W' else (DN_L, DN_R)


def promo_row(colour):
    return 0 if colour == 'W' else 7


# --- FEN --------------------------------------------------------------------------------------
def parse_fen(s):
    s = s.strip().strip('"').rstrip('.')
    parts = s.split(':')
    stm = parts[0]
    pieces = {}
    for part in parts[1:]:
        if not part:
            continue
        col = part[0]
        body = part[1:]
        if not body:
            continue
        for tok in body.split(','):
            tok = tok.strip()
            if not tok:
                continue
            k = tok.startswith('K')
            n = int(tok[1:] if k else tok)
            if col == 'W':
                pieces[n] = 'W' if k else 'w'
            else:
                pieces[n] = 'B' if k else 'b'
    return stm, pieces


def to_fen(stm, pieces):
    w = [('K%d' % n if pieces[n] == 'W' else '%d' % n) for n in sorted(pieces) if is_white(pieces[n])]
    b = [('K%d' % n if pieces[n] == 'B' else '%d' % n) for n in sorted(pieces) if not is_white(pieces[n])]
    return '%s:W%s:B%s' % (stm, ','.join(w), ','.join(b))


# --- captures (REGOLE 4, 5) -------------------------------------------------------------------
def _own(p, colour):
    return p is not None and (is_white(p) == (colour == 'W'))


def _enemy(p, colour):
    return p is not None and (is_white(p) != (colour == 'W'))


def all_complete_captures(stm, pieces):
    """Every complete capture sequence of the side to move.
    Returns list of (origin, path(list of landing squares), captured(list of squares), capturer_is_king)."""
    out = []
    for o, p in pieces.items():
        if not _own(p, stm):
            continue
        king = is_king(p)
        dirs = ALL_DIRS if king else forward_dirs(stm)
        board = dict(pieces)
        del board[o]  # origin is free as soon as the piece leaves it (REGOLE 4.2)

        def dfs(cur, path, caps):
            extended = False
            # a man that reached the promotion row via capture stops (REGOLE 4.4)
            if not king and path and sq_to_rc(cur)[0] == promo_row(stm):
                out.append((o, list(path), list(caps), king))
                return
            for d in dirs:
                m = step(cur, d)
                if m is None:
                    continue
                t = step(m, d)
                if t is None:
                    continue
                q = board.get(m)
                if not _enemy(q, stm):
                    continue
                if m in caps:
                    continue  # never jump the same piece twice
                if not king and is_king(q):
                    continue  # a man cannot capture a king
                if board.get(t) is not None and t not in caps:
                    continue  # landing must be free; captured pieces stay until the end
                if t in caps:
                    # landing on a captured (still present) piece: impossible by parity, but be strict
                    continue
                extended = True
                path.append(t)
                caps.append(m)
                dfs(t, path, caps)
                path.pop()
                caps.pop()
            if not extended and path:
                out.append((o, list(path), list(caps), king))

        dfs(o, [], [])
    return out


def key_of(seq, pieces):
    o, path, caps, king = seq
    N = len(caps)
    Q = 1 if king else 0
    V = tuple(1 if is_king(pieces[c]) else 0 for c in caps)
    D = sum(V)
    return (N, Q, D, V)


def apply_capture(stm, pieces, seq):
    o, path, caps, king = seq
    newp = dict(pieces)
    p = newp.pop(o)
    for c in caps:
        del newp[c]
    dest = path[-1]
    if not king and sq_to_rc(dest)[0] == promo_row(stm):
        p = p.upper()
    newp[dest] = p
    return ('B' if stm == 'W' else 'W'), newp


def captures_with_keys(pos):
    stm, pieces = pos
    res = []
    for s in all_complete_captures(stm, pieces):
        k = key_of(s, pieces)
        res.append((k, [s[0]] + s[1], s[2], to_fen(*apply_capture(stm, pieces, s))))
    return res


def successors(pos):
    stm, pieces = pos
    caps = all_complete_captures(stm, pieces)
    if caps:
        keyed = [(key_of(s, pieces), s) for s in caps]
        best = max(k for k, _ in keyed)
        return {to_fen(*apply_capture(stm, pieces, s)) for k, s in keyed if k == best}
    res = set()
    for o, p in pieces.items():
        if not _own(p, stm):
            continue
        dirs = ALL_DIRS if is_king(p) else forward_dirs(stm)
        for d in dirs:
            t = step(o, d)
            if t is None or t in pieces:
                continue
            newp = dict(pieces)
            del newp[o]
            q = p
            if not is_king(p) and sq_to_rc(t)[0] == promo_row(stm):
                q = p.upper()
            newp[t] = q
            res.add(to_fen(('B' if stm == 'W' else 'W'), newp))
    return res


START = 'W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12'


def perft(fen, depth):
    """Perft counting successor POSITIONS (moves identified by resulting position, REGOLE 5.5)."""
    pos = parse_fen(fen)
    if depth == 0:
        return 1
    return sum(perft(s, depth - 1) for s in successors(pos))


if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == 'perft':
        d = int(sys.argv[2])
        # memoised perft by (fen, depth) for speed
        from functools import lru_cache

        @lru_cache(maxsize=None)
        def pf(f, dd):
            if dd == 0:
                return 1
            return sum(pf(s, dd - 1) for s in successors(parse_fen(f)))
        for dd in range(1, d + 1):
            print(dd, pf(START, dd), flush=True)
    else:
        for line in sys.stdin:
            line = line.strip()
            if line:
                print(line, '->', ' '.join(sorted(successors(parse_fen(line)))))
