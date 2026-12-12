"""Positions: who is to move and which piece stands on which square.

A position is (side to move, board).  The board maps a square, given as
(row, column), to a piece.  A piece is a pair (colour, is_king) where colour
is "W" (White) or "B" (Black).  Nothing else is stored (DESIGN.md 2.1: no
counters, no history).
"""

WHITE = "W"
BLACK = "B"


def opponent(colour):
    return BLACK if colour == WHITE else WHITE


def forward(colour):
    """Row increment of a forward step: White goes towards row 0, Black towards row 7."""
    return -1 if colour == WHITE else +1


def promotion_row(colour):
    """Row of the opponent's base, where a man of this colour becomes a king."""
    return 0 if colour == WHITE else 7


class Position:
    """Immutable position.  Equality and hashing are by content."""

    __slots__ = ("side", "_board", "_key")

    def __init__(self, side, board):
        if side not in (WHITE, BLACK):
            raise ValueError("side must be 'W' or 'B'")
        self.side = side
        self._board = dict(board)
        self._key = (side, frozenset(self._board.items()))

    def piece_at(self, rc):
        """The piece on square rc, or None if the square is empty."""
        return self._board.get(rc)

    def pieces(self):
        """List of (square, piece) pairs, in no particular order."""
        return list(self._board.items())

    def board_copy(self):
        return dict(self._board)

    def __eq__(self, other):
        return isinstance(other, Position) and self._key == other._key

    def __hash__(self):
        return hash(self._key)

    def __repr__(self):
        # Imported here to avoid a circular import at module load time.
        from fen import to_fen
        return "Position(%r)" % to_fen(self)
