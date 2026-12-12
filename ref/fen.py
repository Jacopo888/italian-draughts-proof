"""FEN reading and writing, as specified in docs/INTERFACCIA_CLI.md section 1.

    <side>:W<white pieces>:B<black pieces>

Reading accepts: pieces in any order, one final dot, the wrapper
[FEN "..."], spaces around.  Writing produces only the canonical form.

Invalid: a square outside 1..32; two pieces on the same square; a white man
on 1..4 or a black man on 29..32; wrong syntax.  Nothing else is checked.

Accepted grammar (shared with core/ and verify/, checked by scripts/confronta.py):
    ws* ( F | '[FEN "' F '"]' ) ws*      F = fen, optionally followed by one '.'
* whitespace (space, tab, CR, LF) only around the whole string, never inside
  the FEN; the wrapper is written exactly as [FEN "..."] and the final dot
  goes inside it;
* the white list must come before the black one;
* the letters W, B, K must be upper case;
* square numbers must be written without leading zeros ("5", not "05").
"""

import re

from coords import rc_to_square, square_to_rc
from position import BLACK, WHITE, Position


class FenError(ValueError):
    pass


_WRAPPER = re.compile(r'\[FEN "(.*)"\]', re.DOTALL)
_SPACE = " \t\r\n"
_BODY = re.compile(r"^([WB]):W([^:]*):B([^:]*)$")
_ITEM = re.compile(r"^(K?)([1-9][0-9]?)$")


def _parse_list(text, colour, board):
    if text == "":
        return
    for item in text.split(","):
        m = _ITEM.fullmatch(item)
        if not m:
            raise FenError("bad piece %r" % item)
        is_king = m.group(1) == "K"
        n = int(m.group(2))
        if not (1 <= n <= 32):
            raise FenError("square %d out of range 1-32" % n)
        if not is_king:
            if colour == WHITE and n <= 4:
                raise FenError("white man on square %d (white promotion row)" % n)
            if colour == BLACK and n >= 29:
                raise FenError("black man on square %d (black promotion row)" % n)
        rc = square_to_rc(n)
        if rc in board:
            raise FenError("two pieces on square %d" % n)
        board[rc] = (colour, is_king)


def parse_fen(text):
    """Parse a FEN string into a Position; raise FenError if invalid."""
    s = text.strip(_SPACE)
    m = _WRAPPER.fullmatch(s)
    if m:
        s = m.group(1)
    if s.endswith("."):
        s = s[:-1]
    m = _BODY.fullmatch(s)
    if not m:
        raise FenError("bad syntax: %r" % text)
    board = {}
    _parse_list(m.group(2), WHITE, board)
    _parse_list(m.group(3), BLACK, board)
    return Position(m.group(1), board)


def to_fen(position):
    """Canonical FEN of a position."""
    lists = {WHITE: [], BLACK: []}
    for rc, (colour, is_king) in position.pieces():
        lists[colour].append((rc_to_square(rc), is_king))
    parts = []
    for colour in (WHITE, BLACK):
        items = sorted(lists[colour])
        parts.append(colour + ",".join(("K" if k else "") + str(n) for n, k in items))
    return position.side + ":" + parts[0] + ":" + parts[1]


INITIAL_FEN = "W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12"
