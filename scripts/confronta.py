#!/usr/bin/env python3
"""Differential tester for the three move generators (core, verify, ref).

Drives each implementation through its `batch` mode (docs/MOVE_GENERATOR_CLI.md),
one long-lived process per implementation (per worker), and compares the
outputs byte for byte.  Python 3, standard library only.  Run inside WSL.

The harness does NOT implement the rules of the game.  It only knows the board
geometry (square numbers, diagonal neighbours, which squares are promotion
rows) so that it can build positions where long and ambiguous captures are
frequent.  Everything it reports about moves is read from the outputs.

Position generators (all seeded, reproducible for a given --seed and --jobs):
  uniform   random valid positions, 2..24 pieces, varied share of kings
  playout   every position of random games from the initial position
            (the next move is chosen among the successors the implementations
            agreed on)
  capture   a capturing piece with chains/trees of enemy pieces and empty
            landing squares around it
  stress    targeted at the priority rules R1-R5 (REGOLE.md 5): kings with
            several routes of equal length over mixes of kings and men, loops
            back to / through the origin square, a man and a king with captures
            of the same length, captures ending on the promotion row

Checks:
  * `succ` identical across all included implementations, for every position;
  * when verify is included: its `maschere` command (the mask functions of
    verify/src/movegen.cpp used by the consistency scan: a capture for the side
    to move and for the other side, the moves without capture) against the
    agreed successor sets of the position and of the same position with the
    other side to move (see check_masks; --no-masks to skip);
  * `perft` at depths 1..3 identical across all, on a random subset;
  * `perft` at a deeper depth (4..--deep-max) identical for core and verify,
    on a smaller subset (depth chosen so the tree stays within --deep-budget);
  * input conformity: a table of odd inputs with the accept/reject outcome
    required by docs/MOVE_GENERATOR_CLI.md (only the `ERRORE` prefix is compared
    for errors; accepted inputs must give the same output as the canonical
    form), plus exit codes of the `succ`/`perft` subcommands.

On any mismatch the position, the query and each implementation's output are
printed (plus a greedily minimised position for `succ` mismatches) and the
program exits with code 1.

Examples:
  python3 scripts/confronta.py                              # all three, small sample
  python3 scripts/confronta.py --impls core,verify --n 100000 --jobs 6
  python3 scripts/confronta.py --gens stress:20000,capture:5000 --seed 7
"""

import argparse
import json
import multiprocessing
import os
import random
import subprocess
import sys
import time
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = os.path.expanduser("~")
IMPL_ORDER = ["core", "verify", "ref"]
DEFAULT_EXE = {
    "core": os.path.join(HOME, "dama-build", "core", "dama_core"),
    "verify": os.path.join(HOME, "dama-build", "verify", "dama_verify"),
    "ref": os.path.join(ROOT, "ref", "dama_ref.py"),
}
GENERATORS = ["uniform", "playout", "capture", "stress"]
INITIAL_FEN = "W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12"

# ---------------------------------------------------------------------------
# Board geometry only (REGOLE.md 2.2).  No move rules here.
# ---------------------------------------------------------------------------


def sq_rc(n):
    r = (n - 1) // 4
    return r, 2 * ((n - 1) % 4) + (r % 2)


def rc_sq(r, c):
    if 0 <= r < 8 and 0 <= c < 8 and (r + c) % 2 == 0:
        return 4 * r + c // 2 + 1
    return None


DIRS = [(-1, -1), (-1, 1), (1, -1), (1, 1)]  # up = towards row 0 (Black's side)
STEP = {}
for _n in range(1, 33):
    _r, _c = sq_rc(_n)
    for _d in DIRS:
        STEP[(_n, _d, 1)] = rc_sq(_r + _d[0], _c + _d[1])
        STEP[(_n, _d, 2)] = rc_sq(_r + 2 * _d[0], _c + 2 * _d[1])


def step(n, d, k=1):
    return STEP[(n, d, k)]


def forward_dirs(colour):
    return [(-1, -1), (-1, 1)] if colour == "w" else [(1, -1), (1, 1)]


def piece_ok(ch, n):
    """A man may not stand on its own promotion row (MOVE_GENERATOR_CLI.md 1)."""
    if ch == "w":
        return n > 4
    if ch == "b":
        return n < 29
    return True


def to_fen(side, board):
    ws, bs = [], []
    for n in sorted(board):
        ch = board[n]
        item = ("K" if ch.isupper() else "") + str(n)
        (ws if ch in "wW" else bs).append(item)
    return "%s:W%s:B%s" % (side, ",".join(ws), ",".join(bs))


def parse_canonical(fen):
    side, w, b = fen.split(":")
    board = {}
    for colour, lst in (("w", w[1:]), ("b", b[1:])):
        if lst:
            for item in lst.split(","):
                if item[0] == "K":
                    board[int(item[1:])] = colour.upper()
                else:
                    board[int(item)] = colour
    return side, board


# ---------------------------------------------------------------------------
# Implementations: long-lived `batch` processes.
# ---------------------------------------------------------------------------


class ImplDied(RuntimeError):
    pass


class Impl:
    def __init__(self, name, exe):
        self.name = name
        if exe.endswith(".py"):
            cmd = [sys.executable, exe, "batch"]
        else:
            cmd = [exe, "batch"]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     text=True, encoding="ascii", errors="replace", bufsize=1 << 16)

    def send(self, lines):
        try:
            self.proc.stdin.write("".join(line + "\n" for line in lines))
            self.proc.stdin.flush()
        except (BrokenPipeError, OSError) as e:
            raise ImplDied("%s: cannot write to batch process (%s)" % (self.name, e))

    def recv(self, count):
        out = []
        readline = self.proc.stdout.readline
        for _ in range(count):
            ans = []
            while True:
                line = readline()
                if line == "":
                    raise ImplDied("%s: batch process ended unexpectedly (exit code %s)"
                                   % (self.name, self.proc.poll()))
                if line.endswith("\n"):
                    line = line[:-1]
                if line == ".":
                    break
                ans.append(line)
            out.append(tuple(ans))
        return out

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=30)
        except Exception:
            self.proc.kill()


CHUNK = 64  # lines per pipelined chunk (well under any pipe buffer)


def run_all(impls, lines):
    """Send the same batch lines to every implementation; return {name: [answers]}."""
    res = {im.name: [] for im in impls}
    for i in range(0, len(lines), CHUNK):
        part = lines[i:i + CHUNK]
        for im in impls:
            im.send(part)
        for im in impls:
            res[im.name].extend(im.recv(len(part)))
    return res


def is_error(ans):
    return len(ans) == 1 and (ans[0] == "ERRORE" or ans[0].startswith("ERRORE "))


class Mismatch(Exception):
    def __init__(self, kind, query, outputs, fen=None, note=""):
        super().__init__(kind)
        self.info = {"kind": kind, "query": query, "outputs": outputs, "fen": fen, "note": note}


def check_same(kind, query, res, i, fen=None):
    outs = {name: res[name][i] for name in res}
    vals = list(outs.values())
    if any(v != vals[0] for v in vals[1:]):
        raise Mismatch(kind, query, {k: list(v) for k, v in outs.items()}, fen)
    return vals[0]


# ---------------------------------------------------------------------------
# Position generators.  Each returns (side, board) or None (retry).
# ---------------------------------------------------------------------------


def random_king_share(rng):
    x = rng.random()
    if x < 0.15:
        return 0.0
    if x < 0.30:
        return 1.0
    return rng.random()


def gen_uniform(rng):
    n = rng.randint(2, 24)
    pk = random_king_share(rng)
    pw = rng.random() if rng.random() < 0.5 else 0.5
    board = {}
    free = list(range(1, 33))
    for _ in range(n):
        colour = "w" if rng.random() < pw else "b"
        ch = colour.upper() if rng.random() < pk else colour
        cands = [s for s in free if piece_ok(ch, s)]
        s = rng.choice(cands)
        free.remove(s)
        board[s] = ch
    return rng.choice("WB"), board


class Builder:
    """Places capturing pieces and chains of enemy pieces (geometry only)."""

    def __init__(self, rng, side):
        self.rng = rng
        self.side = side
        self.me = "w" if side == "W" else "b"
        self.opp = "b" if side == "W" else "w"
        self.board = {}
        self.empty = set()  # landing squares that must stay empty

    def free(self, s):
        return s is not None and s not in self.board and s not in self.empty

    def add_piece_at(self, ch, cands):
        cands = [s for s in cands if self.free(s) and piece_ok(ch, s)]
        if not cands:
            return None
        s = self.rng.choice(cands)
        self.board[s] = ch
        return s

    def add_capturer(self, king, rows=None):
        ch = self.me.upper() if king else self.me
        cands = range(1, 33) if rows is None else [s for s in range(1, 33) if sq_rc(s)[0] in rows]
        return self.add_piece_at(ch, cands)

    def enemy(self, t):
        return self.opp.upper() if t == "K" else self.opp

    def _try_jump(self, origin, cur, d, t):
        mid, land = step(cur, d, 1), step(cur, d, 2)
        if mid is None or land is None:
            return None
        if mid in self.board or mid in self.empty:
            return None
        if land in self.board and land != origin:
            return None
        ch = self.enemy(t)
        if not piece_ok(ch, mid):
            return None
        return mid, land, ch

    def _commit(self, steps, origin):
        for mid, land, ch in steps:
            self.board[mid] = ch
            if land != origin:
                self.empty.add(land)

    def route(self, origin, start, types, man, tries=6):
        """Random chain of len(types) jumps from `start`; returns the landings or None."""
        dirs_all = forward_dirs(self.me) if man else DIRS
        for _ in range(tries):
            cur, steps, used = start, [], set()
            for t in types:
                dirs = list(dirs_all)
                self.rng.shuffle(dirs)
                for d in dirs:
                    j = self._try_jump(origin, cur, d, t)
                    if j and j[0] not in used:
                        steps.append(j)
                        used.add(j[0])
                        cur = j[1]
                        break
                else:
                    steps = None
                    break
            if steps:
                self._commit(steps, origin)
                return [s[1] for s in steps]
        return None

    def route_dirs(self, origin, start, dirs, types):
        """Chain with the given directions; all or nothing."""
        cur, steps, used = start, [], set()
        for d, t in zip(dirs, types):
            j = self._try_jump(origin, cur, d, t)
            if not j or j[0] in used:
                return None
            steps.append(j)
            used.add(j[0])
            cur = j[1]
        self._commit(steps, origin)
        return [s[1] for s in steps]

    def filler(self, k, pk):
        for _ in range(k):
            colour = self.rng.choice("wb")
            ch = colour.upper() if self.rng.random() < pk else colour
            self.add_piece_at(ch, range(1, 33))

    def result(self):
        return self.side, dict(self.board)


def random_types(rng, n, pk):
    return ["K" if rng.random() < pk else "m" for _ in range(n)]


def gen_capture(rng):
    side = rng.choice("WB")
    b = Builder(rng, side)
    pk = rng.random()
    made = 0
    for _ in range(rng.choice([1, 1, 2, 2, 3])):
        king = rng.random() < 0.5
        o = b.add_capturer(king)
        if o is None:
            continue
        lands = [o]
        for _ in range(rng.randint(1, 4)):
            start = rng.choice(lands)
            n = rng.randint(1, 4)
            if king:
                types = random_types(rng, n, pk)
            else:
                types = ["m" if rng.random() < 0.9 else "K" for _ in range(n)]
            res = b.route(o, start, types, man=not king)
            if res:
                lands += res
                made += 1
    if not made:
        return None
    b.filler(rng.randint(0, 8), random_king_share(rng))
    side_out, board = b.result()
    if rng.random() < 0.1:
        side_out = "B" if side_out == "W" else "W"
    return side_out, board


def stress_equal_routes(rng, b):
    """A king with several routes of the same length (R3/R4/R5)."""
    o = b.add_capturer(True)
    if o is None:
        return False
    n = rng.randint(1, 5)
    d_kings = rng.randint(0, n)
    routes = []
    for _ in range(rng.randint(2, 4)):
        dk = d_kings if rng.random() < 0.7 else max(0, min(n, d_kings + rng.choice([-1, 1])))
        types = ["K"] * dk + ["m"] * (n - dk)
        rng.shuffle(types)
        if routes and rng.random() < 0.35:
            base = rng.choice(routes)
            j = rng.randrange(len(base))
            rest = n - (j + 1)
            if rest <= 0:
                continue
            res = b.route(o, base[j], types[:rest], man=False)
        else:
            res = b.route(o, o, types, man=False)
        if res:
            routes.append(res)
    return len(routes) >= 2


def stress_loop(rng, b):
    """A king whose capture can return to (and possibly go on past) its origin."""
    o = b.add_capturer(True)
    if o is None:
        return False
    for _ in range(12):
        d1 = rng.choice(DIRS)
        d2 = rng.choice([(d1[0], -d1[1]), (-d1[0], d1[1])])
        a, c = rng.randint(1, 3), rng.randint(1, 3)
        nd1, nd2 = (-d1[0], -d1[1]), (-d2[0], -d2[1])
        dirs = [d1] * a + [d2] * c + [nd1] * a + [nd2] * c
        k = rng.randrange(len(dirs))
        dirs = dirs[k:] + dirs[:k]  # the king may start in the middle of a side
        pk = rng.random()
        types = random_types(rng, len(dirs), pk)
        if rng.random() < 0.5:  # lasso: a tail first, then the loop
            tail = b.route(o, o, random_types(rng, rng.randint(1, 2), pk), man=False)
            if not tail:
                continue
            loop = b.route_dirs(o, tail[-1], dirs, types)
        else:
            loop = b.route_dirs(o, o, dirs, types)
        if loop is None:
            continue
        if rng.random() < 0.6:  # go on past the origin / the loop corner
            b.route(o, loop[-1], random_types(rng, rng.randint(1, 3), pk), man=False)
        if rng.random() < 0.4:  # a competing route from the origin
            b.route(o, o, random_types(rng, rng.randint(1, len(dirs)), pk), man=False)
        return True
    return False


def stress_man_vs_king(rng, b):
    """A man and a king (or two men, two kings) with captures of similar length."""
    kinds = rng.choice([(False, True), (False, True), (False, False), (True, True)])
    n = rng.randint(1, 3)
    pk = rng.random()
    ok = 0
    for i, king in enumerate(kinds):
        o = b.add_capturer(king)
        if o is None:
            continue
        m = n if i == 0 else max(1, n + rng.choice([0, 0, 0, -1, 1]))
        types = random_types(rng, m, pk) if king else ["m"] * m
        if b.route(o, o, types, man=not king):
            ok += 1
    return ok >= 2


def stress_promotion(rng, b):
    """A man whose capture ends on the promotion row, with bait a king could take."""
    n = rng.randint(1, 3)
    row = 2 * n if b.me == "w" else 7 - 2 * n
    o = b.add_capturer(False, rows=[row])
    if o is None:
        return False
    lands = b.route(o, o, ["m"] * n, man=True)
    if not lands:
        return False
    last = lands[-1]
    pk = rng.random()
    for d in DIRS:  # pieces a king on `last` could jump next
        if rng.random() < 0.7:
            j = b._try_jump(o, last, d, "K" if rng.random() < pk else "m")
            if j:
                b._commit([j], o)
    if rng.random() < 0.6:  # a competitor with a capture of similar length
        king = rng.random() < 0.6
        o2 = b.add_capturer(king)
        if o2 is not None:
            m = max(1, n + rng.choice([0, 0, -1, 1]))
            b.route(o2, o2, random_types(rng, m, pk) if king else ["m"] * m, man=not king)
    return True


STRESS = [(stress_equal_routes, 4), (stress_loop, 3), (stress_man_vs_king, 2), (stress_promotion, 2)]


def gen_stress(rng):
    side = rng.choice("WB")
    b = Builder(rng, side)
    funcs = [f for f, w in STRESS for _ in range(w)]
    if not rng.choice(funcs)(rng, b):
        return None
    if rng.random() < 0.3:  # sometimes combine two scenarios
        rng.choice(funcs)(rng, b)
    b.filler(rng.choice([0, 0, 1, 2, 3, 4, 6]), random_king_share(rng))
    return b.result()


GEN_FUNCS = {"uniform": gen_uniform, "capture": gen_capture, "stress": gen_stress}

# ---------------------------------------------------------------------------
# Coverage statistics, computed from the (agreed) successor lists.
# ---------------------------------------------------------------------------

STAT_KEYS = [
    ("positions", "positions tested"),
    ("no_kings", "positions without kings"),
    ("all_kings", "positions with kings only"),
    ("no_moves", "positions with no legal move"),
    ("quiet", "positions with quiet moves only"),
    ("capture", "positions with a compulsory capture"),
    ("capture_2plus", "captures with 2+ legal successors"),
    ("removed_ge2", "captures removing 2+ pieces"),
    ("removed_ge3", "captures removing 3+ pieces"),
    ("removed_ge4", "captures removing 4+ pieces"),
    ("removed_ge5", "captures removing 5+ pieces"),
    ("by_king", "captures made by a king"),
    ("by_man", "captures made by a man"),
    ("king_takes_king", "a king capturing at least 1 king"),
    ("king_takes_2kings", "a king capturing at least 2 kings"),
    ("mixed", "a capture taking both kings and men"),
    ("king_2plus_equal", "king captures, N>=2, with 2+ legal successors"),
    ("loop", "captures ending on the origin square"),
    ("promo_capture", "a man promoting at the end of a capture"),
    ("promo_quiet", "a man promoting with a quiet move"),
    ("masks_checked", "positions with `maschere` (verify) checked"),
    ("masks_capture_other", "  of which the other side has a capture"),
    ("perft_checked", "positions with perft 1..3 compared"),
    ("deep_checked", "positions with deep perft compared (core vs verify)"),
    ("deep_leaves", "leaves counted by the deep perft checks"),
]


def classify(side, board, succs, st):
    st["positions"] += 1
    kings = sum(1 for ch in board.values() if ch.isupper())
    if kings == 0:
        st["no_kings"] += 1
    elif kings == len(board):
        st["all_kings"] += 1
    if not succs:
        st["no_moves"] += 1
        return
    me = "w" if side == "W" else "b"
    mine = {n: ch for n, ch in board.items() if ch.lower() == me}
    theirs = {n: ch for n, ch in board.items() if ch.lower() != me}
    flags = set()
    removed_max = 0
    for f in succs:
        _, after = parse_canonical(f)
        mine_a = {n for n, ch in after.items() if ch.lower() == me}
        theirs_a = {n for n, ch in after.items() if ch.lower() != me}
        orig = set(mine) - mine_a
        dest = mine_a - set(mine)
        captured = [n for n in theirs if n not in theirs_a]
        if len(orig) == 1 and len(dest) == 1:
            o, d = orig.pop(), dest.pop()
            mover = mine[o]
            promoted = mover.islower() and after[d].isupper()
        elif not orig and not dest:
            mover, promoted = me.upper(), False  # back on its own square: a king
            flags.add("loop")
        else:
            raise Mismatch("output", "succ " + to_fen(side, board), {"(all)": list(succs)},
                           note="cannot read the move from successor " + f)
        if not captured:
            if promoted:
                flags.add("promo_quiet")
            continue
        flags.add("capture")
        removed_max = max(removed_max, len(captured))
        ck = sum(1 for n in captured if theirs[n].isupper())
        if mover.isupper():
            flags.add("by_king")
            if ck >= 1:
                flags.add("king_takes_king")
            if ck >= 2:
                flags.add("king_takes_2kings")
        else:
            flags.add("by_man")
            if promoted:
                flags.add("promo_capture")
        if 0 < ck < len(captured):
            flags.add("mixed")
    if "capture" in flags:
        if len(succs) >= 2:
            flags.add("capture_2plus")
            if "by_king" in flags and removed_max >= 2:
                flags.add("king_2plus_equal")
        for k in (2, 3, 4, 5):
            if removed_max >= k:
                flags.add("removed_ge%d" % k)
        st["max_removed"] = max(st.get("max_removed", 0), removed_max)
    else:
        flags.add("quiet")
    for fl in flags:
        st[fl] += 1


# ---------------------------------------------------------------------------
# Testing a list of positions.
# ---------------------------------------------------------------------------


def test_positions(impls, deep_impls, positions, st, prng, cfg):
    """Compare succ (and perft on a subset); return the agreed successor lists."""
    fens = [to_fen(s, b) for s, b in positions]
    res = run_all(impls, ["succ " + f for f in fens])
    agreed = []
    for i, (f, (side, board)) in enumerate(zip(fens, positions)):
        ans = check_same("succ", "succ " + f, res, i, f)
        if is_error(ans):
            raise Mismatch("rejected", "succ " + f, {k: list(res[k][i]) for k in res}, f,
                           note="a valid generated position was rejected by every implementation")
        if list(ans) != sorted(set(ans)):
            raise Mismatch("format", "succ " + f, {k: list(res[k][i]) for k in res}, f,
                           note="output not sorted / has duplicates")
        classify(side, board, ans, st)
        agreed.append(ans)

    if cfg.masks:
        check_masks(impls, positions, fens, agreed, st)

    sel = [i for i in range(len(fens)) if prng.random() < cfg.perft_frac]
    if sel:
        lines = ["perft %s %d" % (fens[i], d) for i in sel for d in (1, 2, 3)]
        pres = run_all(impls, lines)
        deep_lines = []
        for j, i in enumerate(sel):
            st["perft_checked"] += 1
            for k, d in enumerate((1, 2, 3)):
                ans = check_same("perft", lines[3 * j + k], pres, 3 * j + k, fens[i])
                if d == 1 and ans != (str(len(agreed[i])),):
                    raise Mismatch("perft", lines[3 * j + k], {k2: list(pres[k2][3 * j + k]) for k2 in pres},
                                   fens[i], note="perft 1 differs from the number of succ lines")
            p3 = int(pres[impls[0].name][3 * j + 2][0])
            if deep_impls and prng.random() < cfg.deep_frac:
                d = deep_depth(p3, cfg.deep_max, cfg.deep_budget)
                if d:
                    deep_lines.append((fens[i], "perft %s %d" % (fens[i], d)))
        if deep_lines:
            dres = run_all(deep_impls, [q for _, q in deep_lines])
            for j, (f, q) in enumerate(deep_lines):
                ans = check_same("perft-deep", q, dres, j, f)
                st["deep_checked"] += 1
                st["deep_leaves"] += int(ans[0])
    return agreed


def check_masks(impls, positions, fens, agreed, st):
    """The mask functions of verify (movegen.cpp: has_capture for both sides and
    the moves without capture, used by the consistency scan, docs/COHERENCE_SCAN.md
    1.1) against the successor sets every implementation agreed on.

    Read from the outputs only: a successor with fewer pieces than the position
    is a capture (a move without capture never removes a piece, a capture
    always does).  So: "presa_al_tratto" must say whether some agreed successor
    has fewer pieces; "presa_avversaria" the same on the position with the other
    side to move (its succ is also compared across all implementations); and,
    without a capture, the moves without capture must be exactly the agreed
    successors."""
    verify = [im for im in impls if im.name == "verify"]
    if not verify or len(impls) < 2:
        return
    flipped = [to_fen("B" if s == "W" else "W", b) for s, b in positions]
    fres = run_all(impls, ["succ " + f for f in flipped])
    vres = run_all(verify, ["maschere " + f for f in fens])
    for i, (f, (side, board)) in enumerate(zip(fens, positions)):
        other = check_same("succ", "succ " + flipped[i], fres, i, flipped[i])
        ans = list(vres["verify"][i])
        n = len(board)
        cap_me = any(len(parse_canonical(s)[1]) < n for s in agreed[i])
        cap_other = any(len(parse_canonical(s)[1]) < n for s in other)
        ok = (len(ans) >= 3 and ans[0] == "presa_al_tratto %d" % cap_me and ans[1] == "presa_avversaria %d" % cap_other
              and ans[2] == "mosse_semplici %d" % (len(ans) - 3) and ans[3:] == sorted(ans[3:]))
        if ok and not cap_me:
            ok = ans[3:] == list(agreed[i])
        if not ok:
            raise Mismatch("maschere", "maschere " + f, {"verify": ans, "agreed succ": list(agreed[i]),
                                                         "agreed succ, other side to move": list(other)}, f,
                           note="mask functions of verify disagree with the agreed successor sets")
        st["masks_checked"] += 1
        if cap_other:
            st["masks_capture_other"] += 1


def deep_depth(p3, dmax, budget):
    if p3 <= 0:
        return 4  # trivial, but cheap and still a check
    b = max(p3, 1) ** (1.0 / 3.0)
    best = None
    for d in range(4, dmax + 1):
        if p3 * b ** (d - 3) <= budget:
            best = d
    if best is None and p3 * b <= 4 * budget:
        best = 4
    return best


def run_playouts(impls, deep_impls, n, rng, prng, st, cfg, parallel=32, max_plies=300):
    """Random games from the initial position; every position of every game is tested."""
    games = []  # [side, board, ply]
    done = 0
    while done < n:
        while len(games) < parallel:
            s, b = parse_canonical(INITIAL_FEN)
            games.append([s, b, 0])
        take = games[: n - done]
        agreed = test_positions(impls, deep_impls, [(g[0], g[1]) for g in take], st, prng, cfg)
        done += len(take)
        nxt = []
        for g, succs in zip(take, agreed):
            if succs and g[2] + 1 < max_plies:
                s, b = parse_canonical(rng.choice(succs))
                nxt.append([s, b, g[2] + 1])
            else:
                st["games"] += 1
        games = nxt + games[len(take):]


# ---------------------------------------------------------------------------
# Minimising a disagreement (removal of pieces / demotion of kings).
# ---------------------------------------------------------------------------


def succ_differs(impls, side, board):
    f = to_fen(side, board)
    res = run_all(impls, ["succ " + f])
    vals = [res[k][0] for k in res]
    return any(v != vals[0] for v in vals[1:])


def minimise(impls, fen):
    side, board = parse_canonical(fen)
    if not succ_differs(impls, side, board):
        return None
    changed = True
    while changed:
        changed = False
        for s in sorted(board):
            nb = dict(board)
            del nb[s]
            if succ_differs(impls, side, nb):
                board, changed = nb, True
        for s in sorted(board):
            if board[s].isupper() and piece_ok(board[s].lower(), s):
                nb = dict(board)
                nb[s] = board[s].lower()
                if succ_differs(impls, side, nb):
                    board, changed = nb, True
    f = to_fen(side, board)
    res = run_all(impls, ["succ " + f])
    return {"fen": f, "outputs": {k: list(res[k][0]) for k in res}}


def find_divergent_node(impls, fen, depth, cap=20000):
    """For a perft mismatch: a position below `fen` whose succ outputs differ."""
    frontier = [fen]
    for _ in range(depth):
        res = run_all(impls, ["succ " + f for f in frontier])
        nxt = set()
        for i, f in enumerate(frontier):
            vals = [res[k][i] for k in res]
            if any(v != vals[0] for v in vals[1:]):
                return f
            nxt.update(vals[0])
        frontier = sorted(nxt)[:cap]
    return None


# ---------------------------------------------------------------------------
# Workers.
# ---------------------------------------------------------------------------


def start_impls(names, exes):
    return [Impl(n, exes[n]) for n in names]


def quota(total, shard, jobs):
    return total // jobs + (1 if shard < total % jobs else 0)


def run_shard(args):
    cfg, shard = args
    impls = start_impls(cfg.impls, cfg.exes)
    deep_impls = [im for im in impls if im.name in ("core", "verify")]
    if len(deep_impls) < 2:
        deep_impls = []
    stats = {g: Counter() for g, _ in cfg.gens}
    t0 = time.time()
    try:
        for gen, total in cfg.gens:
            n = quota(total, shard, cfg.jobs)
            rng = random.Random("%s:%s:%d" % (cfg.seed, gen, shard))
            prng = random.Random("%s:%s:%d:perft" % (cfg.seed, gen, shard))
            st = stats[gen]
            if gen == "playout":
                run_playouts(impls, deep_impls, n, rng, prng, st, cfg)
                continue
            func = GEN_FUNCS[gen]
            made = 0
            while made < n:
                batch = []
                while len(batch) < min(256, n - made):
                    p = func(rng)
                    if p is None:
                        st["generator_retries"] += 1
                        continue
                    batch.append(p)
                test_positions(impls, deep_impls, batch, st, prng, cfg)
                made += len(batch)
    except Mismatch as m:
        info = dict(m.info)
        info["shard"] = shard
        try:
            target = info.get("fen")
            if target and info["kind"] in ("perft", "perft-deep"):
                depth = int(info["query"].split()[-1])
                sub = deep_impls if info["kind"] == "perft-deep" else impls
                node = find_divergent_node(sub, target, depth)
                info["divergent_node"] = node
                target = node
                if node:
                    info["minimised"] = minimise(sub, node)
            elif target and info["kind"] == "succ":
                info["minimised"] = minimise(impls, target)
        except Exception as e:  # minimisation is best effort
            info["minimise_error"] = repr(e)
        return {"fail": info, "stats": {g: dict(c) for g, c in stats.items()}, "time": time.time() - t0}
    except ImplDied as e:
        return {"fail": {"kind": "died", "note": str(e), "query": "", "outputs": {}, "shard": shard},
                "stats": {g: dict(c) for g, c in stats.items()}, "time": time.time() - t0}
    finally:
        for im in impls:
            im.close()
    return {"stats": {g: dict(c) for g, c in stats.items()}, "time": time.time() - t0}


# ---------------------------------------------------------------------------
# Input conformity (docs/MOVE_GENERATOR_CLI.md sections 1 and 2).
# ---------------------------------------------------------------------------

F = "W:W7,K14,28:B1"  # example E2
# (batch line, expected): expected is None for "must be rejected" (ERRORE),
# otherwise the canonical batch line whose output must be reproduced.
# Lines marked "choice" are cases MOVE_GENERATOR_CLI.md does not spell out
# literally; the outcome is the reading adopted by all three implementations.
CONFORMITY = [
    # --- accepted ---
    ("succ " + F, "succ " + F),
    ("succ W:W28,K14,7:B1", "succ " + F),                      # any order
    ("succ W:WK14,28,7:B1", "succ " + F),
    ("succ " + F + ".", "succ " + F),                          # final dot
    ('succ [FEN "%s"]' % F, "succ " + F),                      # wrapper
    ('succ [FEN "%s."]' % F, "succ " + F),                     # wrapper + dot (Gilbert)
    ("succ    " + F + "   ", "succ " + F),                     # spaces around
    ("succ\t" + F + "\t", "succ " + F),
    ('succ   [FEN "%s"]  ' % F, "succ " + F),
    ("   succ " + F, "succ " + F),                             # choice: line is trimmed
    ("succ " + F + "\r", "succ " + F),                         # choice: CRLF line end
    ("succ W:W:B", "succ W:W:B"),                              # both lists empty
    ("succ W:W:B.", "succ W:W:B"),
    ("succ W:W:B1", "succ W:W:B1"),
    ("succ B:W5:B", "succ B:W5:B"),
    ("succ W:WK1,K2,K3,K4:BK29,K30,K31,K32", "succ W:WK1,K2,K3,K4:BK29,K30,K31,K32"),
    ("succ B:W29,30:B4,3", "succ B:W29,30:B3,4"),             # men on their own back rows
    ("succ W:W13,21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12",
     "succ W:W13,21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12"),  # 13 men: no count check
    ("perft " + F + " 0", "perft " + F + " 0"),
    ("perft " + F + " 3", "perft " + F + " 3"),
    ("perft " + F + "   3", "perft " + F + " 3"),
    ("perft " + F + "\t3", "perft " + F + " 3"),
    ("perft " + F + " 03", "perft " + F + " 3"),               # choice: digits only, value 3
    ('perft [FEN "%s."] 2' % F, "perft " + F + " 2"),
    ("perft " + F + ". 2", "perft " + F + " 2"),
    ("perft W:W:B 1000", "perft W:W:B 1000"),                  # max depth
    ("perft W:W30:BK26,K27 1000", "perft W:W30:BK26,K27 1000"),
    # --- rejected: letters ---
    ("succ w:W7,K14,28:B1", None),
    ("succ W:w7,K14,28:B1", None),
    ("succ W:W7,K14,28:b1", None),
    ("succ W:W7,k14,28:B1", None),
    ("succ X:W7,K14,28:B1", None),
    # --- rejected: list order ---
    ("succ W:B1:W7,K14,28", None),
    ("succ B:B1:W7", None),
    # --- rejected: inner spaces ---
    ("succ W :W7,K14,28:B1", None),
    ("succ W: W7,K14,28:B1", None),
    ("succ W:W 7,K14,28:B1", None),
    ("succ W:W7,K14,28 :B1", None),
    ("succ W:W7,K14,28: B1", None),
    ("succ W:W7, K14,28:B1", None),
    ("succ W:W7 ,K14,28:B1", None),
    ("succ W:W7,K14,2 8:B1", None),
    ("succ W:W7,K 14,28:B1", None),
    ("succ W:W7,K14,28:B 1", None),
    ("succ W:W7,K14,28:B1 .", None),
    # --- rejected: leading zeros ---
    ("succ W:W07,K14,28:B1", None),
    ("succ W:W7,K014,28:B1", None),
    ("succ W:W7,K14,28:B01", None),
    ("succ W:W7,K14,28:B0", None),
    ("succ W:W00:B1", None),
    # --- rejected: duplicates ---
    ("succ W:W7,7:B1", None),
    ("succ W:W7,K7:B1", None),
    ("succ W:W7:B7", None),
    ("succ W:WK7:BK7", None),
    # --- rejected: men on their promotion row ---
    ("succ W:W3:B10", None),
    ("succ B:W4:B10", None),
    ("succ W:W10:B30", None),
    ("succ B:W10:B29", None),
    # --- rejected: ranges and syntax ---
    ("succ W:W33:B1", None),
    ("succ W:W100:B1", None),
    ("succ W:W-5:B1", None),
    ("succ W:W+5:B1", None),
    ("succ W:W5:B123456789012345678901234567890", None),
    ("succ W:W7:B1:", None),
    ("succ W:W7", None),
    ("succ W:W7:B1:W9", None),
    ("succ W:W7,:B1", None),
    ("succ W:W,7:B1", None),
    ("succ W:W7,,14:B1", None),
    ("succ W:WK:B1", None),
    ("succ W:WKK7:B1", None),
    ("succ WW7:B1", None),
    ("succ W:W7;B1", None),
    ("succ W:W7:B1..", None),
    ("succ .", None),
    ("succ W:W7:B1x", None),
    ("succ W:W7:B1 x", None),
    ("succ W", None),
    # --- rejected: wrapper ---
    ("succ [FEN W:W7:B1]", None),
    ('succ [FEN "W:W7:B1"', None),
    ('succ [FEN "W:W7:B1]', None),
    ('succ FEN "W:W7:B1"]', None),
    ('succ [fen "W:W7:B1"]', None),
    ('succ [FEN "w:W7:B1"]', None),
    ('succ [FEN "W:W7:B1"].', None),       # choice: the dot belongs inside the quotes
    ('succ [FEN  "W:W7:B1"]', None),       # choice: the wrapper is exactly [FEN "..."]
    ('succ [FEN"W:W7:B1"]', None),         # choice
    ('succ [FEN " W:W7:B1"]', None),       # choice: a space inside the quotes is inside the FEN
    ('succ [FEN "W:W7:B1 "]', None),       # choice
    ('succ [FEN "W:W7:B1" ]', None),       # choice
    ('succ [ FEN "W:W7:B1"]', None),       # choice
    ('succ [FEN ""]', None),
    # --- rejected: batch lines and depths ---
    ("", None),
    ("   ", None),
    ("succ", None),
    ("succ   ", None),
    ("perft", None),
    ("perft " + F, None),
    ("perft 3", None),
    ("perft " + F + " -1", None),
    ("perft " + F + " +1", None),
    ("perft " + F + " 1001", None),
    ("perft " + F + " 99999999999999999999999", None),
    ("perft " + F + " 1.5", None),
    ("perft " + F + " x", None),
    ("perft " + F + " 3 4", None),
    ("perft W:W07:B1 1", None),
    ("SUCC " + F, None),
    ("Succ " + F, None),
    ("succ" + F, None),
    ("foo " + F, None),
    ("selftest", None),
]

# Subcommands on the command line: (arguments, expected exit code).
CLI_CASES = [
    (["succ", F], 0),
    (["succ", "  " + F + "  "], 0),
    (["succ", '[FEN "%s."]' % F], 0),
    (["perft", F, "2"], 0),
    (["perft", F, "0"], 0),
    (["succ", "W:W07:B1"], 2),
    (["succ", "W:W7 ,K14:B1"], 2),
    (["succ", "W:W3:B10"], 2),
    (["succ"], 2),
    (["perft", F], 2),
    (["perft", F, "-1"], 2),
    (["perft", F, "1001"], 2),
    (["perft", F, "x"], 2),
    (["perft", "W:W7,7:B1", "1"], 2),
    ([], 2),
    (["frobnicate"], 2),
]


def run_conformity(names, exes):
    impls = start_impls(names, exes)
    failures = []
    try:
        queries = [q for q, _ in CONFORMITY] + sorted({c for _, c in CONFORMITY if c})
        res = run_all(impls, queries)
        idx = {q: i for i, q in enumerate(queries)}
        for q, canon in CONFORMITY:
            i = idx[q]
            for im in impls:
                ans = res[im.name][i]
                if canon is None:
                    ok = is_error(ans)
                    want = "ERRORE ..."
                else:
                    want_ans = res[im.name][idx[canon]]
                    ok = (not is_error(ans)) and ans == want_ans and not is_error(want_ans)
                    want = "same output as %r" % canon
                if not ok:
                    failures.append("batch %-45r %-7s got %r, want %s" % (q, im.name, list(ans), want))
            vals = [res[im.name][i] for im in impls]
            if canon is not None and any(v != vals[0] for v in vals[1:]):
                failures.append("batch %r: implementations differ: %r" % (q, {im.name: list(res[im.name][i]) for im in impls}))
    finally:
        for im in impls:
            im.close()
    for name in names:
        exe = exes[name]
        base = [sys.executable, exe] if exe.endswith(".py") else [exe]
        outs = {}
        for argv, want in CLI_CASES:
            p = subprocess.run(base + argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=120)
            if p.returncode != want:
                failures.append("cli %s %r: exit code %d, want %d" % (name, argv, p.returncode, want))
            if want == 2 and p.stdout:
                failures.append("cli %s %r: unexpected standard output %r" % (name, argv, p.stdout))
            outs[tuple(argv)] = p.stdout
        if outs.get(("succ", F)) != outs.get(("succ", "  " + F + "  ")) or outs.get(("succ", F)) != outs.get(("succ", '[FEN "%s."]' % F)):
            failures.append("cli %s: succ output depends on the accepted spelling" % name)
    return failures, len(CONFORMITY), len(CLI_CASES) * len(names)


# ---------------------------------------------------------------------------
# Main.
# ---------------------------------------------------------------------------


def print_failure(info):
    print("\n" + "=" * 78)
    print("MISMATCH (%s)%s" % (info.get("kind"), " in worker %s" % info.get("shard") if "shard" in info else ""))
    if info.get("note"):
        print("note:", info["note"])
    if info.get("fen"):
        print("position:", info["fen"])
    print("query:   ", info.get("query"))
    for name, out in info.get("outputs", {}).items():
        print("--- %s (%d lines)" % (name, len(out)))
        for line in out:
            print("    " + line)
    if "divergent_node" in info:
        print("first position below it whose succ differs:", info["divergent_node"])
    m = info.get("minimised")
    if m:
        print("minimised position (still disagrees):", m["fen"])
        for name, out in m["outputs"].items():
            print("--- %s (%d lines)" % (name, len(out)))
            for line in out:
                print("    " + line)
    if info.get("minimise_error"):
        print("minimisation failed:", info["minimise_error"])
    print("=" * 78)


def parse_gens(text, n_default):
    out = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        name, _, cnt = part.partition(":")
        if name not in GENERATORS:
            raise SystemExit("unknown generator %r (choose from %s)" % (name, ", ".join(GENERATORS)))
        out.append((name, int(cnt) if cnt else n_default))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", default="1", help="random seed (any string; default 1)")
    ap.add_argument("--n", type=int, default=500, help="positions per generator (default 500)")
    ap.add_argument("--gens", default=",".join(GENERATORS),
                    help="generators, optionally with counts: uniform:1000,stress:5000 (default all)")
    ap.add_argument("--impls", default="core,verify,ref", help="implementations to compare (default all three)")
    ap.add_argument("--jobs", type=int, default=1, help="parallel workers (default 1)")
    ap.add_argument("--perft-frac", type=float, default=0.05, help="share of positions with perft 1..3 (default 0.05)")
    ap.add_argument("--deep-frac", type=float, default=0.2,
                    help="share of the perft subset also checked deeper, core vs verify (default 0.2)")
    ap.add_argument("--deep-max", type=int, default=6, help="maximum deep perft depth (default 6)")
    ap.add_argument("--deep-budget", type=float, default=2e6, help="approximate leaf budget per deep perft (default 2e6)")
    ap.add_argument("--no-masks", dest="masks", action="store_false",
                    help="skip the check of verify's mask functions (`maschere`, docs/COHERENCE_SCAN.md 1.1)")
    ap.add_argument("--no-conformity", action="store_true", help="skip the input-conformity table")
    ap.add_argument("--only-conformity", action="store_true", help="run only the input-conformity table")
    ap.add_argument("--json", help="also write the statistics to this JSON file")
    for name in IMPL_ORDER:
        ap.add_argument("--%s-exe" % name, default=DEFAULT_EXE[name], help="path of the %s executable" % name)
    cfg = ap.parse_args(argv)
    cfg.impls = [x.strip() for x in cfg.impls.split(",") if x.strip()]
    for x in cfg.impls:
        if x not in IMPL_ORDER:
            raise SystemExit("unknown implementation %r" % x)
    if len(cfg.impls) < 2:
        raise SystemExit("need at least two implementations to compare")
    cfg.exes = {n: getattr(cfg, "%s_exe" % n) for n in IMPL_ORDER}
    for n in cfg.impls:
        if not os.path.exists(cfg.exes[n]):
            raise SystemExit("executable for %s not found: %s (build it first)" % (n, cfg.exes[n]))
    cfg.gens = parse_gens(cfg.gens, cfg.n)
    cfg.jobs = max(1, cfg.jobs)

    t0 = time.time()
    print("confronta.py: seed=%s impls=%s jobs=%d gens=%s" % (
        cfg.seed, ",".join(cfg.impls), cfg.jobs, ", ".join("%s:%d" % g for g in cfg.gens)))
    sys.stdout.flush()
    rc = 0
    summary = {"seed": cfg.seed, "impls": cfg.impls, "jobs": cfg.jobs, "gens": dict(cfg.gens)}

    if not cfg.no_conformity:
        fails, nrows, ncli = run_conformity(cfg.impls, cfg.exes)
        summary["conformity"] = {"batch_rows": nrows, "cli_cases": ncli, "failures": fails}
        if fails:
            print("\nINPUT CONFORMITY FAILURES (%d):" % len(fails))
            for f in fails:
                print("  " + f)
            rc = 1
        else:
            print("input conformity: %d batch lines and %d command-line cases OK" % (nrows, ncli))
        sys.stdout.flush()
    if cfg.only_conformity or rc:
        return rc

    stats = {g: Counter() for g, _ in cfg.gens}
    fail = None
    tasks = [(cfg, s) for s in range(cfg.jobs)]
    if cfg.jobs == 1:
        results = [run_shard(tasks[0])]
    else:
        results = []
        pool = multiprocessing.Pool(cfg.jobs)
        try:
            for r in pool.imap_unordered(run_shard, tasks):
                results.append(r)
                if "fail" in r:
                    pool.terminate()
                    break
            else:
                pool.close()
        finally:
            pool.join()
    for r in results:
        for g, c in r["stats"].items():
            mx = max(stats[g].get("max_removed", 0), c.get("max_removed", 0))
            stats[g].update({k: v for k, v in c.items() if k != "max_removed"})
            stats[g]["max_removed"] = mx
        if "fail" in r and fail is None:
            fail = r["fail"]
    elapsed = time.time() - t0

    total = Counter()
    for g, _ in cfg.gens:
        mx = max(total.get("max_removed", 0), stats[g].get("max_removed", 0))
        total.update({k: v for k, v in stats[g].items() if k != "max_removed"})
        total["max_removed"] = mx
    cols = [g for g, _ in cfg.gens] + ["total"]
    table = dict(stats)
    table["total"] = total
    print("\n%-52s" % "coverage (counted on the agreed outputs)" + "".join("%11s" % c for c in cols))
    extra = [("max_removed", "largest number of pieces removed by one capture"),
             ("games", "random games played (playout)"),
             ("generator_retries", "generator retries (rejected drafts)")]
    for key, label in STAT_KEYS + extra:
        print("%-52s" % label + "".join("%11d" % table[c].get(key, 0) for c in cols))
    print("elapsed: %.1f s" % elapsed)
    summary.update({"stats": {c: dict(table[c]) for c in cols}, "elapsed_s": round(elapsed, 1)})

    if fail:
        print_failure(fail)
        summary["result"] = "MISMATCH"
        summary["failure"] = fail
        rc = 1
    else:
        summary["result"] = "OK"
        print("RESULT: OK, no disagreement (%d positions)" % total["positions"])
    if cfg.json:
        with open(cfg.json, "w") as fh:
            json.dump(summary, fh, indent=1, sort_keys=True)
    return rc


if __name__ == "__main__":
    sys.exit(main())
