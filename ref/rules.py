"""Move generation for Italian draughts, written as literally as possible
from docs/REGOLE.md (sections 3, 4 and 5).

Outline of `legal_moves(position)`:

1. For every piece of the side to move, enumerate recursively ALL complete
   capture sequences (REGOLE 4, 5.1).
2. If there is at least one, captures are compulsory (5.2.1): compute the
   key K(S) = (N, Q, D, V) of every sequence as a Python tuple, keep the
   sequences whose key equals the maximum (5.2.2-3).
3. Otherwise, generate the simple moves (REGOLE 3).

`successors(position)` turns the legal moves into the set of distinct
resulting positions (REGOLE 5.5).  Speed is not a goal.
"""

from coords import ALL_DIRECTIONS, rc_to_square, step
from position import Position, forward, opponent, promotion_row


class Move:
    """A legal move (simple move or complete capture sequence).

    origin    -- starting square (row, col)
    landings  -- tuple of squares where the piece lands (one for a simple move)
    captured  -- tuple of squares of the captured pieces, in capture order
                 (empty for a simple move)
    piece     -- the moving piece (colour, is_king) before the move
    captured_pieces -- the pieces (colour, is_king) taken, in capture order
    """

    __slots__ = ("origin", "landings", "captured", "piece", "captured_pieces")

    def __init__(self, origin, landings, captured, piece, captured_pieces):
        self.origin = origin
        self.landings = tuple(landings)
        self.captured = tuple(captured)
        self.piece = piece
        self.captured_pieces = tuple(captured_pieces)

    def is_capture(self):
        return len(self.captured) > 0

    def key(self):
        """K(S) = (N, Q, D, V) of REGOLE 5.1, compared lexicographically, bigger is better."""
        n = len(self.captured)
        q = 1 if self.piece[1] else 0
        d = sum(1 for (_colour, is_king) in self.captured_pieces if is_king)
        v = tuple(1 if is_king else 0 for (_colour, is_king) in self.captured_pieces)
        return (n, q, d, v)

    def notation(self):
        """FID notation, extended form for captures: '21-17', '29x22x13x6'."""
        squares = [rc_to_square(self.origin)] + [rc_to_square(t) for t in self.landings]
        sep = "x" if self.is_capture() else "-"
        return sep.join(str(n) for n in squares)

    def __repr__(self):
        return "Move(%s)" % self.notation()


def piece_directions(piece):
    """Directions in which a piece may step or jump (REGOLE 3 and 4.1)."""
    colour, is_king = piece
    if is_king:
        return ALL_DIRECTIONS
    f = forward(colour)
    return tuple(d for d in ALL_DIRECTIONS if d[0] == f)


def complete_capture_sequences(position, origin):
    """All complete capture sequences of the piece standing on `origin`.

    Captured pieces stay on the board until the sequence is finished
    (REGOLE 4.3); they cannot be jumped twice (1.1.6.4).  The starting
    square is empty as soon as the piece leaves it (REGOLE 4.2, 9.2).
    A man that reaches the opponent's base stops there (REGOLE 4.4).
    """
    piece = position.piece_at(origin)
    colour, is_king = piece
    directions = piece_directions(piece)
    results = []

    def occupant(rc):
        # The moving piece is no longer on its starting square.
        if rc == origin:
            return None
        return position.piece_at(rc)

    def extend(current, landings, captured):
        # A man arriving on the opponent's base during a capture: the capture ends.
        if not is_king and landings and current[0] == promotion_row(colour):
            results.append(Move(origin, landings, captured, piece,
                                [position.piece_at(m) for m in captured]))
            return
        jumped_somewhere = False
        for d in directions:
            middle = step(current, d)
            if middle is None:
                continue
            target = step(middle, d)
            if target is None:
                continue
            victim = occupant(middle)
            if victim is None:
                continue                      # nothing to jump
            if victim[0] == colour:
                continue                      # own pieces cannot be jumped
            if middle in captured:
                continue                      # a piece cannot be jumped twice
            if not is_king and victim[1]:
                continue                      # a man cannot capture a king
            if occupant(target) is not None:
                continue                      # landing square must be empty
            jumped_somewhere = True
            extend(target, landings + [target], captured + [middle])
        if not jumped_somewhere and captured:
            results.append(Move(origin, landings, captured, piece,
                                [position.piece_at(m) for m in captured]))

    extend(origin, [], [])
    return results


def simple_moves(position, origin):
    """Non-capturing moves of the piece on `origin` (REGOLE 3)."""
    piece = position.piece_at(origin)
    moves = []
    for d in piece_directions(piece):
        target = step(origin, d)
        if target is not None and position.piece_at(target) is None:
            moves.append(Move(origin, [target], [], piece, []))
    return moves


def all_complete_captures(position):
    """The set C of REGOLE 5.2: complete sequences of all pieces of the side to move."""
    sequences = []
    for rc, piece in position.pieces():
        if piece[0] == position.side:
            sequences.extend(complete_capture_sequences(position, rc))
    return sequences


def legal_moves(position):
    """All legal moves (as sequences; several may lead to the same position)."""
    captures = all_complete_captures(position)
    if captures:
        best = max(s.key() for s in captures)
        return [s for s in captures if s.key() == best]
    moves = []
    for rc, piece in position.pieces():
        if piece[0] == position.side:
            moves.extend(simple_moves(position, rc))
    return moves


def apply_move(position, move):
    """The position after `move` (REGOLE 5.5): move the piece from o to t_k,
    remove p_1..p_k, promote a man that ends on the opponent's base, pass the turn."""
    board = position.board_copy()
    colour, is_king = board.pop(move.origin)
    for m in move.captured:
        del board[m]
    final = move.landings[-1]
    if not is_king and final[0] == promotion_row(colour):
        is_king = True
    assert final not in board
    board[final] = (colour, is_king)
    return Position(opponent(colour), board)


def successors(position):
    """Set of distinct legal successor positions."""
    return {apply_move(position, m) for m in legal_moves(position)}


def perft(position, depth):
    """Number of paths of exactly `depth` edges in the graph of distinct successors."""
    if depth == 0:
        return 1
    succ = successors(position)
    if depth == 1:
        return len(succ)
    return sum(perft(p, depth - 1) for p in succ)
